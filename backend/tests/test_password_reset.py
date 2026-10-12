from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.security import hash_reset_token
from app.main import app
from app.models import PasswordResetToken
from tests.conftest import auth_header, login, signup

REQUEST = "/api/auth/password-reset/request"
CONFIRM = "/api/auth/password-reset/confirm"


def token_from(email: dict) -> str:
    return parse_qs(urlparse(email["link"]).query)["token"][0]


def test_request_for_known_email_sends_link(client, sent_emails, settings):
    signup(client)
    res = client.post(REQUEST, json={"email": "JUNHO@example.com"})
    assert res.status_code == 202
    assert len(sent_emails) == 1
    assert sent_emails[0]["to"] == "junho@example.com"
    assert sent_emails[0]["link"].startswith(f"{settings.FRONTEND_URL}/reset-password?token=")


def test_request_for_unknown_email_gives_same_response_and_sends_nothing(client, sent_emails, db):
    signup(client)
    known = client.post(REQUEST, json={"email": "junho@example.com"})
    unknown = client.post(REQUEST, json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert len(sent_emails) == 1
    assert db.scalar(select(PasswordResetToken).where(PasswordResetToken.user_id != 1)) is None


def test_token_is_stored_as_hash_only(client, sent_emails, db):
    signup(client)
    client.post(REQUEST, json={"email": "junho@example.com"})
    raw = token_from(sent_emails[0])
    row = db.scalar(select(PasswordResetToken))
    assert row.token_hash == hash_reset_token(raw)
    assert raw not in row.token_hash


def test_confirm_changes_password_and_logs_out_old_sessions(client, sent_emails):
    old_token = signup(client).json()["access_token"]
    client.post(REQUEST, json={"email": "junho@example.com"})
    res = client.post(CONFIRM, json={"token": token_from(sent_emails[0]), "new_password": "newpassword456"})
    assert res.status_code == 204

    assert login(client).status_code == 401
    assert login(client, password="newpassword456").status_code == 200
    # 재설정 전에 받은 로그인 토큰은 더 이상 안 됨
    assert client.get("/api/users/me", headers=auth_header(old_token)).status_code == 401


def test_token_can_be_used_only_once(client, sent_emails):
    signup(client)
    client.post(REQUEST, json={"email": "junho@example.com"})
    raw = token_from(sent_emails[0])
    assert client.post(CONFIRM, json={"token": raw, "new_password": "newpassword456"}).status_code == 204
    again = client.post(CONFIRM, json={"token": raw, "new_password": "another12345"})
    assert again.status_code == 400
    assert again.json()["code"] == "RESET_TOKEN_INVALID"


def test_expired_token_is_rejected(client, sent_emails, db):
    signup(client)
    client.post(REQUEST, json={"email": "junho@example.com"})
    db.execute(text("UPDATE password_reset_tokens SET expires_at = now() - interval '1 second'"))
    db.commit()
    res = client.post(CONFIRM, json={"token": token_from(sent_emails[0]), "new_password": "newpassword456"})
    assert res.status_code == 400


def test_unknown_token_is_rejected(client):
    res = client.post(CONFIRM, json={"token": "x" * 43, "new_password": "newpassword456"})
    assert res.status_code == 400
    assert res.json()["code"] == "RESET_TOKEN_INVALID"


def test_new_request_invalidates_older_link(client, sent_emails, settings, monkeypatch):
    monkeypatch.setattr(settings, "PASSWORD_RESET_RESEND_SECONDS", 0)
    signup(client)
    client.post(REQUEST, json={"email": "junho@example.com"})
    client.post(REQUEST, json={"email": "junho@example.com"})
    assert len(sent_emails) == 2
    first, second = token_from(sent_emails[0]), token_from(sent_emails[1])
    assert client.post(CONFIRM, json={"token": first, "new_password": "newpassword456"}).status_code == 400
    assert client.post(CONFIRM, json={"token": second, "new_password": "newpassword456"}).status_code == 204


def test_repeated_requests_within_resend_window_send_one_email(client, sent_emails):
    signup(client)
    for _ in range(3):
        assert client.post(REQUEST, json={"email": "junho@example.com"}).status_code == 202
    assert len(sent_emails) == 1


def test_weak_new_password_is_rejected_and_token_stays_usable(client, sent_emails):
    signup(client)
    client.post(REQUEST, json={"email": "junho@example.com"})
    raw = token_from(sent_emails[0])
    assert client.post(CONFIRM, json={"token": raw, "new_password": "short"}).status_code == 422
    assert client.post(CONFIRM, json={"token": raw, "new_password": "newpassword456"}).status_code == 204


def test_deleted_user_cannot_reset(client, sent_emails, db):
    signup(client)
    client.post(REQUEST, json={"email": "junho@example.com"})
    db.execute(text("UPDATE users SET deleted_at = now()"))
    db.commit()
    res = client.post(CONFIRM, json={"token": token_from(sent_emails[0]), "new_password": "newpassword456"})
    assert res.status_code == 400
    # 탈퇴한 회원은 재설정 요청을 해도 메일이 가지 않음
    client.post(REQUEST, json={"email": "junho@example.com"})
    assert len(sent_emails) == 1


def test_link_expiry_uses_setting(client, sent_emails, db, settings):
    signup(client)
    before = datetime.now(UTC)
    client.post(REQUEST, json={"email": "junho@example.com"})
    row = db.scalar(select(PasswordResetToken))
    expected = before + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)
    assert abs((row.expires_at - expected).total_seconds()) < 5


def test_failed_email_does_not_save_token_or_cooldown(client, db, monkeypatch):
    """리뷰 4: 메일 발송이 실패하면 토큰도 대기시간도 남지 않아서, 바로 다시 요청할 수 있어야 함."""
    signup(client)

    def broken_send(*args, **kwargs):
        raise ConnectionError("SMTP down")

    monkeypatch.setattr("app.services.auth.send_password_reset_email", broken_send)
    failing = TestClient(app, raise_server_exceptions=False)
    res = failing.post(REQUEST, json={"email": "junho@example.com"})
    assert res.status_code == 500
    assert res.json()["code"] == "INTERNAL_ERROR"
    assert db.scalar(select(PasswordResetToken)) is None

    # 발송이 복구되면 대기시간 없이 바로 다시 요청해서 메일을 받을 수 있음
    sent = []
    monkeypatch.setattr(
        "app.services.auth.send_password_reset_email",
        lambda to, link, minutes: sent.append(link),
    )
    assert client.post(REQUEST, json={"email": "junho@example.com"}).status_code == 202
    assert len(sent) == 1


def test_failed_email_keeps_previous_link_valid(client, db, monkeypatch, settings, sent_emails):
    """발송이 실패한 요청 때문에 이전에 받은 링크가 무효가 되면 안 됨."""
    monkeypatch.setattr(settings, "PASSWORD_RESET_RESEND_SECONDS", 0)
    signup(client)
    client.post(REQUEST, json={"email": "junho@example.com"})
    first = token_from(sent_emails[0])

    def broken_send(*args, **kwargs):
        raise ConnectionError("SMTP down")

    monkeypatch.setattr("app.services.auth.send_password_reset_email", broken_send)
    TestClient(app, raise_server_exceptions=False).post(REQUEST, json={"email": "junho@example.com"})
    assert client.post(CONFIRM, json={"token": first, "new_password": "newpassword456"}).status_code == 204
