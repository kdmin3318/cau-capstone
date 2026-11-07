"""설정(.env) 검사. 실제 .env 파일 영향을 받지 않도록 _env_file=None으로 만듭니다."""

import pytest
from pydantic import ValidationError

from app.core.config import DEV_SECRET_KEY, Settings, normalize_database_url

STRONG_KEY = "x" * 40


def make(monkeypatch, **env):
    for key in ("APP_ENV", "SECRET_KEY", "DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return Settings(_env_file=None)


def test_local_works_with_dev_key(monkeypatch):
    s = make(monkeypatch, APP_ENV="local")
    assert s.SECRET_KEY == DEV_SECRET_KEY


def test_production_refuses_default_or_short_secret(monkeypatch):
    for bad in (DEV_SECRET_KEY, "short"):
        with pytest.raises(ValidationError):
            make(monkeypatch, APP_ENV="production", SECRET_KEY=bad)
    with pytest.raises(ValidationError):
        make(monkeypatch, APP_ENV="production")  # SECRET_KEY 없음 → 개발용 키
    assert make(monkeypatch, APP_ENV="production", SECRET_KEY=STRONG_KEY).SECRET_KEY == STRONG_KEY


@pytest.mark.parametrize("typo", ["prod", "Production", "PRODUCTION", "dev", "locall"])
def test_app_env_typo_is_rejected(monkeypatch, typo):
    """리뷰 1: 오타가 나면 개발용 키로 뜨지 않고 아예 서버가 안 떠야 함."""
    with pytest.raises(ValidationError):
        make(monkeypatch, APP_ENV=typo, SECRET_KEY=STRONG_KEY)


@pytest.mark.parametrize("missing", [None, ""])
def test_app_env_is_required(monkeypatch, missing):
    """리뷰 1: APP_ENV를 빠뜨리거나 비워 두면 서버가 안 떠야 함."""
    env = {"SECRET_KEY": STRONG_KEY}
    if missing is not None:
        env["APP_ENV"] = missing
    with pytest.raises(ValidationError):
        make(monkeypatch, **env)


def test_get_settings_error_message_explains_fix(monkeypatch):
    from app.core import config

    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setattr(config.Settings, "model_config", {**config.Settings.model_config, "env_file": None})
    config.get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="APP_ENV"):
            config.get_settings()
    finally:
        config.get_settings.cache_clear()


def test_empty_env_values_fall_back_to_defaults(monkeypatch):
    """.env.example을 그대로 복사해 DATABASE_URL=, SECRET_KEY= 가 비어 있어도 기본값으로 동작."""
    s = make(monkeypatch, APP_ENV="local", SECRET_KEY="", DATABASE_URL="")
    assert s.SECRET_KEY == DEV_SECRET_KEY
    assert s.DATABASE_URL.startswith("postgresql+psycopg://")


def test_database_url_prefixes_are_normalized():
    expected = "postgresql+psycopg://u:p@h:5432/d"
    assert normalize_database_url("postgres://u:p@h:5432/d") == expected
    assert normalize_database_url("postgresql://u:p@h:5432/d") == expected
    assert normalize_database_url(expected) == expected
