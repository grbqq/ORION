"""Provider-independent model interface and ORION's initial adapters."""

from orion_providers.base import (
    ChatMessage,
    GenerationRequest,
    ModelProvider,
    ModelResponse,
    StructuredGeneration,
    TokenUsage,
)
from orion_providers.config import ProviderConfig, ProviderDefaults
from orion_providers.deepseek import DeepSeekProvider
from orion_providers.errors import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderStructuredOutputError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from orion_providers.factory import build_provider, config_from_settings
from orion_providers.mock import MockProvider

__all__ = [
    "ChatMessage",
    "DeepSeekProvider",
    "GenerationRequest",
    "MockProvider",
    "ModelProvider",
    "ModelResponse",
    "ProviderAuthenticationError",
    "ProviderConfig",
    "ProviderConfigurationError",
    "ProviderDefaults",
    "ProviderRateLimitError",
    "ProviderRequestError",
    "ProviderResponseError",
    "ProviderStructuredOutputError",
    "ProviderTimeoutError",
    "ProviderUnavailableError",
    "StructuredGeneration",
    "TokenUsage",
    "build_provider",
    "config_from_settings",
]
