"""테스트가 쓸 DB 주소를 정하고, 개발 DB를 비우는 사고를 막습니다 (리뷰 5).

conftest.py가 app을 불러오기 전에 이 함수를 씁니다.
"""

from collections.abc import Mapping
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://capstone:capstone@localhost:5432/capstone_test"
DEFAULT_DEV_DATABASE_URL = "postgresql+psycopg://capstone:capstone@localhost:5432/capstone_dev"


def read_dotenv() -> dict[str, str | None]:
    """앱 설정과 같은 순서로 읽습니다: 레포 루트 .env, 그다음 backend/.env가 덮어씀."""
    return {**dotenv_values(REPO_ROOT / ".env"), **dotenv_values(BACKEND_DIR / ".env")}


def _target(url: str):
    from app.core.config import normalize_database_url

    u = make_url(normalize_database_url(url))
    return (u.host or "localhost", u.port or 5432, u.database or "")


def resolve_test_database_url(environ: Mapping[str, str], dotenv: Mapping[str, str | None]) -> str:
    url = (
        environ.get("TEST_DATABASE_URL")
        or dotenv.get("TEST_DATABASE_URL")
        or DEFAULT_TEST_DATABASE_URL
    )
    host, port, database = _target(url)
    # 쿼리 문자열(?application_name=pytest 등)에 test가 있어도 속지 않도록 DB 이름만 봅니다.
    if "test" not in database:
        raise RuntimeError(
            f"테스트 DB 이름에 test가 들어가야 해요 (지금: {database!r}). "
            "테스트는 테이블을 비우기 때문에, 개발 DB를 지우지 않도록 막는 장치예요."
        )
    dev_url = environ.get("DATABASE_URL") or dotenv.get("DATABASE_URL") or DEFAULT_DEV_DATABASE_URL
    if _target(dev_url) == (host, port, database):
        raise RuntimeError("TEST_DATABASE_URL이 개발용 DATABASE_URL과 같은 DB를 가리켜요. 테스트 전용 DB를 따로 쓰세요.")
    return url
