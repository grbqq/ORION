"""Environment-driven application configuration.

Security-sensitive values are never logged or serialised. ``deepseek_api_key`` is a
``SecretStr`` and is only unwrapped by the provider factory immediately before use.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from orion_core import APP_NAME, __version__

Environment = Literal["development", "test", "production"]
ProviderName = Literal["deepseek", "mock"]

DEFAULT_ALLOWED_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
DEFAULT_ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver", "api"]


def _parse_list(value: Any) -> Any:
    """Accept a JSON list or a comma-separated string for list settings."""

    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError("expected a JSON array or comma-separated values") from exc
            if not isinstance(parsed, list):
                raise ValueError("expected a list")
            return parsed
        return [item.strip() for item in stripped.split(",") if item.strip()]
    return value


class Settings(BaseSettings):
    """Runtime settings loaded from ``ORION_*`` environment variables and ``.env``."""

    model_config = SettingsConfigDict(
        env_prefix="ORION_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = APP_NAME
    environment: Environment = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = Field(
        default="sqlite:///./data/orion.db",
        validation_alias=AliasChoices("ORION_DATABASE_URL", "DATABASE_URL"),
    )
    storage_root: Path = Path("data")
    log_level: str = "INFO"
    log_json: bool = True
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_ALLOWED_ORIGINS)
    )
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_ALLOWED_HOSTS)
    )
    default_provider: ProviderName = "mock"
    deepseek_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("ORION_DEEPSEEK_API_KEY", "DEEPSEEK_API_KEY"),
    )
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_default_model: str = "deepseek-flash"
    # Paid providers are disabled unless the operator explicitly opts in. This prevents
    # accidental spend when credentials are present in the environment. Change this only
    # after reviewing provider pricing and the bounded agent/experiment limits.
    allow_paid_provider_calls: bool = False
    provider_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    provider_max_retries: int = Field(default=2, ge=0, le=5)
    literature_contact_email: str | None = None
    literature_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    literature_max_retries: int = Field(default=2, ge=0, le=5)
    workflow_max_seconds: int = Field(default=1800, ge=30, le=24 * 3600)
    # Durable workflow runtime. The API can embed a worker for easy local use; set
    # this false and run `orion-worker` separately for a dedicated worker process.
    workflow_inline_worker: bool = True
    workflow_worker_poll_seconds: float = Field(default=0.5, gt=0, le=60)
    workflow_job_lease_seconds: int = Field(default=300, ge=10, le=24 * 3600)
    workflow_job_max_attempts: int = Field(default=3, ge=1, le=10)
    expensive_rate_limit_per_minute: int = Field(default=30, ge=1, le=600)
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, gt=0, le=100 * 1024 * 1024)
    docs_enabled: bool = True
    git_commit: str | None = None

    @field_validator("allowed_origins", "allowed_hosts", mode="before")
    @classmethod
    def _validate_lists(cls, value: Any) -> Any:
        parsed = _parse_list(value)
        if isinstance(parsed, list) and not all(isinstance(item, str) for item in parsed):
            raise ValueError("all entries must be strings")
        return parsed

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        normalised = value.strip().upper()
        if normalised not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("log_level must be DEBUG, INFO, WARNING, ERROR, or CRITICAL")
        return normalised

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("database_url must not be empty")
        allowed = ("sqlite://", "postgresql://", "postgresql+psycopg://")
        if not stripped.startswith(allowed):
            raise ValueError(
                "database_url must use sqlite://, postgresql://, or postgresql+psycopg://"
            )
        return stripped

    @field_validator("deepseek_base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        stripped = value.strip().rstrip("/")
        if not stripped.startswith(("https://", "http://")):
            raise ValueError("deepseek_base_url must be an http(s) URL")
        return stripped

    @field_validator("literature_contact_email")
    @classmethod
    def _validate_contact_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            return None
        if "@" not in stripped or len(stripped) > 320:
            raise ValueError("literature_contact_email must look like an email address")
        return stripped

    @model_validator(mode="after")
    def _validate_environment(self) -> Settings:
        if self.environment == "production":
            if not self.database_url.startswith("postgresql"):
                raise ValueError("production requires a PostgreSQL database_url")
            if "*" in self.allowed_origins:
                raise ValueError("production must not allow wildcard CORS origins")
            if "*" in self.allowed_hosts:
                raise ValueError("production must not allow wildcard hosts")
            if self.default_provider == "deepseek" and self.deepseek_api_key is None:
                raise ValueError("production with provider=deepseek requires DEEPSEEK_API_KEY")
            if not self.log_json:
                raise ValueError("production requires structured JSON logging")
        if str(self.storage_root) == "/":
            raise ValueError("storage_root must not be the filesystem root")
        return self

    @property
    def app_version(self) -> str:
        return __version__

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_test(self) -> bool:
        return self.environment == "test"

    @property
    def database_backend(self) -> str:
        return "sqlite" if self.database_url.startswith("sqlite") else "postgresql"

    @property
    def deepseek_key_configured(self) -> bool:
        return self.deepseek_api_key is not None and bool(
            self.deepseek_api_key.get_secret_value().strip()
        )

    def safe_summary(self) -> dict[str, Any]:
        """A log/API-safe view of configuration containing no secret values."""

        return {
            "app_name": self.app_name,
            "app_version": self.app_version,
            "environment": self.environment,
            "database_backend": self.database_backend,
            "default_provider": self.default_provider,
            "deepseek_key_configured": self.deepseek_key_configured,
            "log_level": self.log_level,
            "docs_enabled": self.docs_enabled,
            "storage_root": str(self.storage_root),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached process settings. Tests should construct ``Settings`` directly."""

    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
