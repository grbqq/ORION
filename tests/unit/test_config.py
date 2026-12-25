from __future__ import annotations

import os

import pytest
from pydantic import ValidationError

from orion_core import __version__
from orion_core.config import Settings


def test_defaults_are_local_and_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    # Defaults must be tested independently of ambient CI/user environment variables.
    for key in list(os.environ):
        if key.startswith("ORION_") or key == "DEEPSEEK_API_KEY":
            monkeypatch.delenv(key, raising=False)
    settings = Settings(_env_file=None)
    assert settings.environment == "development"
    assert settings.database_backend == "sqlite"
    assert settings.default_provider == "mock"
    assert settings.deepseek_key_configured is False
    assert settings.is_production is False
    assert settings.app_version == __version__


def test_safe_summary_never_contains_secret() -> None:
    secret = "sk-this-must-never-appear-in-summary"
    settings = Settings(_env_file=None, deepseek_api_key=secret)
    summary = settings.safe_summary()
    assert summary["deepseek_key_configured"] is True
    assert secret not in repr(summary)
    assert secret not in repr(settings)
    assert "deepseek_api_key" not in summary


def test_env_aliases_and_comma_separated_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-secret")
    monkeypatch.setenv("ORION_ALLOWED_ORIGINS", "http://a.example,http://b.example")
    monkeypatch.setenv("ORION_ALLOWED_HOSTS", '["localhost", "api"]')
    monkeypatch.setenv("ORION_LOG_LEVEL", "debug")
    settings = Settings(_env_file=None)
    assert settings.deepseek_key_configured is True
    assert settings.allowed_origins == ["http://a.example", "http://b.example"]
    assert settings.allowed_hosts == ["localhost", "api"]
    assert settings.log_level == "DEBUG"


def test_orion_prefixed_deepseek_key_is_supported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORION_DEEPSEEK_API_KEY", "sk-prefixed")
    settings = Settings(_env_file=None)
    assert settings.deepseek_key_configured is True


def test_unknown_environment_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="staging")


def test_invalid_database_scheme_is_rejected() -> None:
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None, database_url="mysql://localhost/orion")


def test_root_storage_is_rejected() -> None:
    with pytest.raises(ValidationError, match="filesystem root"):
        Settings(_env_file=None, storage_root="/")


def test_production_rejects_sqlite() -> None:
    with pytest.raises(ValidationError, match="PostgreSQL"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="sqlite:///./data/orion.db",
            allowed_origins=["https://orion.example"],
        )


def test_production_rejects_wildcard_origin() -> None:
    with pytest.raises(ValidationError, match="wildcard CORS"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://orion:orion@localhost:5432/orion",
            allowed_origins=["*"],
        )


def test_production_deepseek_requires_key() -> None:
    with pytest.raises(ValidationError, match="DEEPSEEK_API_KEY"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://orion:orion@localhost:5432/orion",
            allowed_origins=["https://orion.example"],
            default_provider="deepseek",
            deepseek_api_key=None,
        )


def test_production_accepts_complete_configuration() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+psycopg://orion:orion@localhost:5432/orion",
        default_provider="deepseek",
        deepseek_api_key="sk-production-placeholder",
        allowed_origins=["https://orion.example"],
        log_json=True,
    )
    assert settings.is_production
    assert settings.database_backend == "postgresql"
    assert settings.deepseek_key_configured is True


def test_base_url_must_be_http() -> None:
    with pytest.raises(ValidationError, match="http"):
        Settings(_env_file=None, deepseek_base_url="file:///etc/passwd")


def test_provider_name_is_restricted() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, default_provider="unknown")
