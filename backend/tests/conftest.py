"""테스트 공통 설정.

테스트는 실제 PostgreSQL의 테스트 전용 DB에서 돌립니다 (기본: capstone_test).
다른 DB를 쓰려면 환경 변수나 .env에 TEST_DATABASE_URL을 적으세요.
테스트마다 테이블을 비우므로, 이름에 test가 들어간 DB만 허용합니다 (tests/db_guard.py).
"""

import os

from tests.db_guard import read_dotenv, resolve_test_database_url

TEST_DATABASE_URL = resolve_test_database_url(os.environ, read_dotenv())

# app을 불러오기 전에 환경 변수를 맞춰야 설정과 DB 연결이 테스트 DB를 봅니다.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "local"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["EMAIL_BACKEND"] = "console"
os.environ["LLM_PROVIDER"] = "off"  # .env에 실제 AI 키가 있어도 테스트는 외부 AI를 부르지 않음 (AI 테스트는 가짜를 직접 끼움)
os.environ["SCHEDULER_ENABLED"] = "false"  # 테스트에서는 판정을 직접 호출합니다

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import get_settings, normalize_database_url  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
import app.models  # noqa: E402,F401  모든 테이블을 Base.metadata에 등록
from app.main import app  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def _migrate_test_db():
    """테스트 DB를 비우고 마이그레이션을 처음부터 적용합니다. 마이그레이션 자체도 함께 검사됩니다."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", normalize_database_url(TEST_DATABASE_URL).replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def settings():
    return get_settings()


VERIFY_CODES: dict[str, str] = {}  # 이메일 → 마지막으로 보낸 인증 코드


@pytest.fixture(autouse=True)
def _capture_verification_codes(monkeypatch):
    """인증 메일을 가로채서 코드를 기억 (진짜 사용자처럼 메일로 받은 코드를 입력하게)."""
    VERIFY_CODES.clear()

    def fake_send(to: str, code: str, expire_minutes: int) -> None:
        VERIFY_CODES[to] = code

    monkeypatch.setattr("app.services.auth.send_verification_email", fake_send)
    return VERIFY_CODES


def verify(client: TestClient, email: str, token: str):
    return client.post(
        "/api/auth/email-verification/confirm", json={"code": VERIFY_CODES[email]}, headers=auth_header(token)
    )


@pytest.fixture
def sent_emails(monkeypatch) -> list[dict]:
    """메일 발송을 가로채서 보낸 메일 목록을 돌려줍니다."""
    sent: list[dict] = []

    def fake_send(to: str, reset_link: str, expire_minutes: int) -> None:
        sent.append({"to": to, "link": reset_link})

    monkeypatch.setattr("app.services.auth.send_password_reset_email", fake_send)
    return sent


def signup(client: TestClient, email="junho@example.com", password="password123", name="문준호"):
    return client.post("/api/auth/signup", json={"email": email, "password": password, "name": name})


def login(client: TestClient, email="junho@example.com", password="password123"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


class Person:
    """테스트용 사용자: 가입하고 토큰을 들고 있음."""

    def __init__(self, client: TestClient, name: str, email: str):
        res = signup(client, email=email, name=name)
        assert res.status_code == 201, res.text
        body = res.json()
        assert verify(client, email, body["access_token"]).status_code == 200
        self.id = body["user"]["id"]
        self.name = name
        self.headers = auth_header(body["access_token"])


@pytest.fixture
def people(client):
    """minjun(조장 역할로 쓰기 좋음), seoyeon, hyunwoo, outsider 네 명."""
    return {
        key: Person(client, name, f"{key}@example.com")
        for key, name in [("minjun", "민준"), ("seoyeon", "서연"), ("hyunwoo", "현우"), ("outsider", "외부인")]
    }


@pytest.fixture
def project(client, people):
    """민준이 만들고 서연·현우가 참여한 프로젝트."""
    res = client.post("/api/projects", json={"name": "리트리버 팀", "description": "캡스톤"}, headers=people["minjun"].headers)
    assert res.status_code == 201, res.text
    body = res.json()
    for key in ("seoyeon", "hyunwoo"):
        r = client.post("/api/projects/join", json={"invite_code": body["invite_code"]}, headers=people[key].headers)
        assert r.status_code == 200, r.text
    return body
