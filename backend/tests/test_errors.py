"""리뷰 2: 예상 못 한 에러도 {code, message} 형식 + CORS 헤더로 나가는지."""

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app

FRONT = "http://localhost:5173"


def _raise_db_down(*args, **kwargs):
    raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_unexpected_error_uses_error_format_and_keeps_cors(monkeypatch):
    monkeypatch.setattr("app.services.auth.signup", _raise_db_down)
    client = TestClient(app, raise_server_exceptions=False)
    res = client.post(
        "/api/auth/signup",
        json={"email": "a@b.com", "password": "password123", "name": "테스트"},
        headers={"Origin": FRONT},
    )
    assert res.status_code == 500
    assert res.json() == {"code": "INTERNAL_ERROR", "message": "잠시 후 다시 시도해 주세요."}
    # CORS 헤더가 있어야 브라우저에서 프론트가 body.code를 읽을 수 있음
    assert res.headers.get("access-control-allow-origin") == FRONT


def test_unexpected_error_is_logged(monkeypatch, caplog):
    monkeypatch.setattr("app.services.auth.signup", _raise_db_down)
    client = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level("ERROR", logger="app.errors"):
        client.post("/api/auth/signup", json={"email": "a@b.com", "password": "password123", "name": "x"})
    assert any("처리하지 못한 에러" in r.getMessage() for r in caplog.records)


def test_known_errors_still_keep_cors():
    client = TestClient(app)
    res = client.get("/api/users/me", headers={"Origin": FRONT})
    assert res.status_code == 401
    assert res.headers.get("access-control-allow-origin") == FRONT


def test_field_named_body_is_kept():
    from app.core.errors import _field_name

    assert _field_name(("body", "due_date")) == "due_date"
    assert _field_name(("body", "body")) == "body"
    assert _field_name(("query", "from")) == "from"
    assert _field_name(("body", "completion_criteria", 1)) == "completion_criteria.1"
