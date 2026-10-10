"""테스트 공통 설정.

테스트는 실제 PostgreSQL의 테스트 전용 DB에서 돌립니다 (기본: capstone_test).
다른 DB를 쓰려면 TEST_DATABASE_URL 환경 변수를 설정하세요.
테스트마다 테이블을 비우므로, 이름에 test가 들어간 DB만 허용합니다.
"""

import os

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or (
    "postgresql+psycopg://capstone:capstone@localhost:5432/capstone_test"
)
if "test" not in TEST_DATABASE_URL.rsplit("/", 1)[-1]:
    raise RuntimeError("TEST_DATABASE_URL의 DB 이름에 test가 들어가야 해요. 개발 DB를 지우지 않도록 막는 장치예요.")

# app을 불러오기 전에 환경 변수를 맞춰야 설정과 DB 연결이 테스트 DB를 봅니다.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["EMAIL_BACKEND"] = "console"

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import get_settings, normalize_database_url  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def _migrate_test_db():
    """테스트 DB를 비우고 마이그레이션을 처음부터 적용합니다. 마이그레이션 자체도 함께 검사됩니다."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", normalize_database_url(TEST_DATABASE_URL))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE password_reset_tokens, users RESTART IDENTITY CASCADE"))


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
