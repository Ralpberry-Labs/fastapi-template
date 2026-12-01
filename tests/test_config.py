import pytest
from pydantic import SecretStr

from app.core.config import Settings


def test_production_rejects_default_secret_and_sqlite():
    s = Settings(environment="production", _env_file=None)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        s.validate_for_production()


def test_production_accepts_safe_settings():
    s = Settings(
        environment="production",
        secret_key=SecretStr("x" * 48),
        database_url="postgresql+psycopg://app:pw@db:5432/app",
        _env_file=None,
    )
    s.validate_for_production()  # does not raise


def test_cors_origin_list_parsing():
    s = Settings(cors_origins=" https://a.example.com, https://b.example.com ,", _env_file=None)
    assert s.cors_origin_list == ["https://a.example.com", "https://b.example.com"]


def test_secret_is_not_printed():
    assert "test-secret" not in repr(Settings(secret_key=SecretStr("test-secret-value"), _env_file=None))
