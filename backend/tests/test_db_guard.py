"""리뷰 5: 테스트 DB 안전장치."""

import pytest

from tests.db_guard import DEFAULT_TEST_DATABASE_URL, resolve_test_database_url

DEV = "postgresql://capstone:capstone@localhost:5432/capstone_dev"


def test_query_string_cannot_trick_the_guard():
    url = "postgresql://capstone:capstone@localhost:5432/capstone_dev?application_name=pytest"
    with pytest.raises(RuntimeError, match="test"):
        resolve_test_database_url({"TEST_DATABASE_URL": url}, {})


def test_reads_test_url_from_dotenv():
    url = "postgresql://u:p@db.example.com:5432/my_test"
    assert resolve_test_database_url({}, {"TEST_DATABASE_URL": url}) == url


def test_environment_variable_wins_over_dotenv():
    env_url = "postgresql://u:p@localhost:5432/env_test"
    dot_url = "postgresql://u:p@localhost:5432/dotenv_test"
    assert resolve_test_database_url({"TEST_DATABASE_URL": env_url}, {"TEST_DATABASE_URL": dot_url}) == env_url


def test_empty_value_in_dotenv_uses_default():
    assert resolve_test_database_url({}, {"TEST_DATABASE_URL": ""}) == DEFAULT_TEST_DATABASE_URL


def test_refuses_when_test_url_points_to_dev_database():
    same = "postgresql://other:pw@localhost:5432/shared_test"
    with pytest.raises(RuntimeError, match="같은 DB"):
        resolve_test_database_url({"TEST_DATABASE_URL": same, "DATABASE_URL": same}, {})


def test_default_is_allowed_with_default_dev_url():
    assert resolve_test_database_url({}, {"DATABASE_URL": DEV}) == DEFAULT_TEST_DATABASE_URL
