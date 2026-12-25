"""Non-secret provider configuration models.

Credentials are deliberately absent: they are supplied from the process environment
when a provider is constructed.
"""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProviderName = Literal["deepseek", "mock"]


def _validate_http_url(value: str) -> str:
    stripped = value.strip().rstrip("/")
    parts = urlsplit(stripped)
    if parts.scheme not in {"http", "https"}:
        raise ValueError("base_url must use http or https")
    if not parts.hostname:
        raise ValueError("base_url must include a host")
    if parts.username is not None or parts.password is not None:
        raise ValueError("base_url must not contain embedded credentials")
    if parts.query or parts.fragment:
        raise ValueError("base_url must not contain a query string or fragment")
    return stripped


class ProviderDefaults(BaseModel):
    """Generation defaults applied when a request does not override them."""

    model_config = ConfigDict(extra="forbid")

    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=1, le=32_768)
    timeout_seconds: float = Field(default=60.0, gt=0.0, le=600.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    # DeepSeek's current API exposes an explicit thinking toggle. Other providers
    # ignore this field.
    thinking: bool = False


class ProviderConfig(BaseModel):
    """Provider selection and non-secret settings."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderName
    model: str = Field(min_length=1, max_length=128)
    base_url: str | None = None
    defaults: ProviderDefaults = Field(default_factory=ProviderDefaults)

    @field_validator("model")
    @classmethod
    def _validate_model(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("model must not be blank")
        return stripped

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_http_url(value)
