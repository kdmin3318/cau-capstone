"""메일 발송: console은 로그로, smtp는 실제 SMTP 서버로 (가짜 서버로 확인)."""

import pytest

from app.core.config import get_settings
from app.services import email as email_service


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port, self.timeout = host, port, timeout
        self.started_tls = False
        self.logged_in = None
        self.sent = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.started_tls = True

    def login(self, user, password):
        self.logged_in = (user, password)

    def send_message(self, msg):
        self.sent.append(msg)


@pytest.fixture
def smtp_settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "EMAIL_BACKEND", "smtp")
    monkeypatch.setattr(s, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(s, "SMTP_PORT", 587)
    monkeypatch.setattr(s, "SMTP_USERNAME", "team@gmail.com")
    monkeypatch.setattr(s, "SMTP_PASSWORD", "app-password")
    monkeypatch.setattr(s, "SMTP_FROM", "")
    FakeSMTP.instances.clear()
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", FakeSMTP)
    return s


def test_smtp_sends_with_starttls_and_login(smtp_settings):
    email_service.send_password_reset_email("junho@example.com", "http://x/reset?token=abc", 30)
    server = FakeSMTP.instances[0]
    assert (server.host, server.port) == ("smtp.gmail.com", 587)
    assert server.started_tls is True
    assert server.logged_in == ("team@gmail.com", "app-password")
    msg = server.sent[0]
    assert msg["To"] == "junho@example.com"
    assert "team@gmail.com" in msg["From"]
    assert "비밀번호 재설정" in str(msg["Subject"])
    assert "http://x/reset?token=abc" in msg.get_content()


def test_smtp_ssl_port_skips_starttls(smtp_settings, monkeypatch):
    monkeypatch.setattr(smtp_settings, "SMTP_USE_SSL", True)
    monkeypatch.setattr(smtp_settings, "SMTP_PORT", 465)
    email_service.send_email("a@b.com", "제목", "본문")
    assert FakeSMTP.instances[0].started_tls is False


def test_smtp_does_not_log_reset_link(smtp_settings, caplog):
    with caplog.at_level("INFO", logger="app.email"):
        email_service.send_password_reset_email("a@b.com", "http://x/reset?token=SECRET", 30)
    assert "SECRET" not in caplog.text


def test_smtp_requires_host(monkeypatch):
    from pydantic import ValidationError

    from app.core.config import Settings

    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("EMAIL_BACKEND", "smtp")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_smtp_headers_and_spam_footer(smtp_settings):
    """새 Gmail 계정으로 보내 스팸함에 갈 수 있어서: Date·Message-ID 넣고, '스팸 아님' 안내를 붙임 (11/10)."""
    email_service.send_email("junho@example.com", "[팀온] 테스트", "본문")
    msg = FakeSMTP.instances[0].sent[0]
    assert msg["Date"] and msg["Message-ID"].endswith("@gmail.com>")
    assert "본문" in msg.get_content() and "스팸 아님" in msg.get_content()
    assert msg["From"].startswith("=?utf-8?") or "팀온" in str(msg["From"])
