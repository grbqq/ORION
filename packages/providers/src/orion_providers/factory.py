"""Provider construction from non-secret configuration and environment credentials."""

from __future__ import annotations

import httpx

from orion_core.config import Settings
from orion_providers.base import ModelProvider
from orion_providers.config import ProviderConfig, ProviderDefaults
from orion_providers.deepseek import DeepSeekProvider
from orion_providers.errors import ProviderConfigurationError
from orion_providers.mock import MockProvider

_MOCK_MODEL = "mock-orion-v1"


def config_from_settings(settings: Settings) -> ProviderConfig:
    """Build a provider configuration for the process default provider."""

    provider = settings.default_provider
    if provider == "deepseek":
        model = settings.deepseek_default_model
        base_url = settings.deepseek_base_url
    else:
        model = _MOCK_MODEL
        base_url = None
    return ProviderConfig(
        provider=provider,
        model=model,
        base_url=base_url,
        defaults=ProviderDefaults(
            temperature=0.0,
            max_tokens=2048,
            timeout_seconds=settings.provider_timeout_seconds,
            max_retries=settings.provider_max_retries,
            thinking=False,
        ),
    )


def build_provider(
    config: ProviderConfig,
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> ModelProvider:
    """Construct a provider adapter.

    Credentials are read from ``settings`` (environment) only. The returned provider
    may own an HTTP client; callers should ``await provider.aclose()``.
    """

    if config.provider == "mock":
        return MockProvider(model_id=config.model)

    secret = settings.deepseek_api_key
    if secret is None or not secret.get_secret_value().strip():
        raise ProviderConfigurationError(
            "DEEPSEEK_API_KEY is not configured for the DeepSeek provider."
        )
    base_url = config.base_url or settings.deepseek_base_url
    return DeepSeekProvider(
        api_key=secret,
        model=config.model,
        base_url=base_url,
        timeout_seconds=config.defaults.timeout_seconds,
        max_retries=config.defaults.max_retries,
        default_temperature=config.defaults.temperature,
        default_max_tokens=config.defaults.max_tokens,
        enable_thinking=config.defaults.thinking,
        http_client=http_client,
    )
