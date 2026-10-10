from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select, text

from app.models import User
from tests.conftest import auth_header, login, signup


# ---------- 가입 (US-01 ①②) ----------

def test_signup_returns_token_and_user(client):
    res = signup(client, email="Junho@Example.COM")
    assert res.status_code == 201
    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["expires_in"] == 24 * 60 * 60
    assert body["user"]["email"] == "junho@example.com"  # 소문자로 저장
    assert body["user"]["name"] == "문준호"
    assert body["user"]["role"] == "STUDENT"
    assert "password" not in str(body) and "password_hash" not in body["user"]


def test_signup_stores_bcrypt_hash_not_plain_password(client, db):
    signup(client)
    user = db.scalar(select(User))
    assert user.password_hash != "password123"
    assert user.password_hash.startswith("$2")


def test_signup_duplicate_email_is_rejected_case_insensitive(client):
    assert signup(client).status_code == 201
    res = signup(client, email="JUNHO@example.com")
    assert res.status_code == 409
    assert res.json()["code"] == "EMAIL_TAKEN"


def test_db_blocks_duplicate_email_even_without_api_check(client, db):
    """API 검사를 건너뛴 동시 가입도 DB 인덱스가 막는지 확인 (설계서 6.1 lower(email) UNIQUE)."""
    signup(client)
    try:
        db.execute(text(
            "INSERT INTO users (email, password_hash, name) VALUES ('Junho@example.com', 'x', 'y')"
        ))
        db.commit()
        raised = False
    except Exception:
        db.rollback()
        raised = True
    assert raised


def test_signup_validation_errors_are_korean_and_per_field(client):
    res = client.post("/api/auth/signup", json={"email": "not-email", "password": "short", "name": "  "})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "VALIDATION_ERROR"
    fields = {e["field"]: e["message"] for e in body["errors"]}
    assert fields["email"] == "이메일 형식이 올바르지 않아요."
    assert "8자 이상" in fields["password"]
    assert fields["name"] == "이름을 입력해 주세요."


def test_signup_rejects_password_longer_than_bcrypt_limit(client):
    res = signup(client, password="가" * 25)  # 25자지만 75바이트
    assert res.status_code == 422


def test_signup_missing_fields(client):
    res = client.post("/api/auth/signup", json={})
    assert res.status_code == 422
    assert {e["field"] for e in res.json()["errors"]} == {"email", "password", "name"}


# ---------- 로그인 (US-01 ③④) ----------

def test_login_success(client):
    signup(client)
    res = login(client, email="  JUNHO@example.com ")
    assert res.status_code == 200
    assert res.json()["user"]["email"] == "junho@example.com"


def test_login_wrong_password_and_unknown_email_get_same_message(client):
    signup(client)
    wrong = login(client, password="wrong-password")
    unknown = login(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["code"] == "INVALID_CREDENTIALS"


def test_deleted_user_cannot_login(client, db):
    signup(client)
    db.execute(text("UPDATE users SET deleted_at = now()"))
    db.commit()
    assert login(client).status_code == 401


# ---------- 내 정보, 토큰 검사 ----------

def test_me_with_token(client):
    token = signup(client).json()["access_token"]
    res = client.get("/api/users/me", headers=auth_header(token))
    assert res.status_code == 200
    assert res.json()["email"] == "junho@example.com"


def test_me_without_token(client):
    res = client.get("/api/users/me")
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHORIZED"
    assert res.headers["www-authenticate"] == "Bearer"


def test_me_rejects_garbage_token(client):
    assert client.get("/api/users/me", headers=auth_header("not-a-jwt")).status_code == 401


def test_me_rejects_token_signed_with_other_secret(client):
    user_id = signup(client).json()["user"]["id"]
    now = datetime.now(UTC)
    forged = jwt.encode(
        {"sub": str(user_id), "ver": 0, "type": "access", "iat": now, "exp": now + timedelta(hours=1)},
        "attacker-secret-key-0123456789-abcdefghij",
        algorithm="HS256",
    )
    assert client.get("/api/users/me", headers=auth_header(forged)).status_code == 401


def test_me_rejects_expired_token(client, settings):
    user_id = signup(client).json()["user"]["id"]
    past = datetime.now(UTC) - timedelta(days=2)
    expired = jwt.encode(
        {"sub": str(user_id), "ver": 0, "type": "access", "iat": past, "exp": past + timedelta(hours=1)},
        settings.SECRET_KEY,
        algorithm="HS256",
    )
    res = client.get("/api/users/me", headers=auth_header(expired))
    assert res.status_code == 401
    assert "만료" in res.json()["message"]


def test_me_rejects_token_of_deleted_user(client, db):
    token = signup(client).json()["access_token"]
    db.execute(text("UPDATE users SET deleted_at = now()"))
    db.commit()
    assert client.get("/api/users/me", headers=auth_header(token)).status_code == 401


def test_me_rejects_algorithm_none_token(client):
    user_id = signup(client).json()["user"]["id"]
    now = datetime.now(UTC)
    unsigned = jwt.encode(
        {"sub": str(user_id), "ver": 0, "type": "access", "iat": now, "exp": now + timedelta(hours=1)},
        key="",
        algorithm="none",
    )
    assert client.get("/api/users/me", headers=auth_header(unsigned)).status_code == 401


# ---------- 로그아웃 ----------

def test_logout(client):
    token = signup(client).json()["access_token"]
    assert client.post("/api/auth/logout", headers=auth_header(token)).status_code == 204
    assert client.post("/api/auth/logout").status_code == 401


# ---------- 기타 ----------

def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_unknown_route_uses_error_format(client):
    res = client.get("/api/nope")
    assert res.status_code == 404
    assert res.json()["code"] == "NOT_FOUND"


# ---------- 설정 ----------

def test_production_refuses_default_or_short_secret(monkeypatch):
    import pytest

    from app.core.config import DEV_SECRET_KEY, Settings

    for bad in (DEV_SECRET_KEY, "short"):
        with pytest.raises(ValueError):
            Settings(APP_ENV="production", SECRET_KEY=bad)
    ok = Settings(APP_ENV="production", SECRET_KEY="x" * 40)
    assert ok.SECRET_KEY == "x" * 40


def test_database_url_prefixes_are_normalized():
    from app.core.config import normalize_database_url

    expected = "postgresql+psycopg://u:p@h:5432/d"
    assert normalize_database_url("postgres://u:p@h:5432/d") == expected
    assert normalize_database_url("postgresql://u:p@h:5432/d") == expected
    assert normalize_database_url(expected) == expected


def test_empty_env_values_fall_back_to_defaults(monkeypatch):
    """.env.example을 그대로 복사해 DATABASE_URL=, SECRET_KEY= 가 비어 있어도 기본값으로 동작."""
    from app.core.config import DEV_SECRET_KEY, Settings

    monkeypatch.setenv("SECRET_KEY", "")
    monkeypatch.setenv("DATABASE_URL", "")
    s = Settings(_env_file=None)
    assert s.SECRET_KEY == DEV_SECRET_KEY
    assert s.DATABASE_URL.startswith("postgresql+psycopg://")
