"""Provider-specific errors. Messages are safe for API clients and logs."""

from __future__ import annotations

from typing import Any

from orion_core.errors import ProviderError


class ProviderConfigurationError(ProviderError):
    code = "provider_not_configured"
    status_code = 503
    default_message = "The selected model provider is not configured."


class ProviderAuthenticationError(ProviderError):
    code = "provider_authentication_failed"
    status_code = 502
    default_message = "The model provider rejected the configured credential."


class ProviderTimeoutError(ProviderError):
    code = "provider_timeout"
    status_code = 504
    default_message = "The model provider did not respond within the configured timeout."


class ProviderRateLimitError(ProviderError):
    code = "provider_rate_limited"
    status_code = 503
    default_message = "The model provider rate limit was exceeded."

    def __init__(
        self,
        message: str | None = None,
        *,
        retry_after_seconds: float | None = None,
    ) -> None:
        details: dict[str, Any] = {}
        if retry_after_seconds is not None:
            details["retry_after_seconds"] = retry_after_seconds
        super().__init__(message, details=details)


class ProviderUnavailableError(ProviderError):
    code = "provider_unavailable"
    status_code = 503
    default_message = "The model provider is temporarily unavailable."


class ProviderRequestError(ProviderError):
    code = "provider_invalid_request"
    status_code = 502
    default_message = "The model provider rejected the request."


class ProviderResponseError(ProviderError):
    code = "provider_invalid_response"
    status_code = 502
    default_message = "The model provider returned an invalid response."


class ProviderStructuredOutputError(ProviderResponseError):
    """The provider response was not valid JSON for the requested schema.

    ``raw_content`` is retained for an in-process repair attempt. It is untrusted
    model output and must not be logged or returned to an API client.
    """

    code = "provider_structured_output_invalid"
    default_message = "The model provider's structured output did not match the schema."

    def __init__(
        self,
        message: str | None = None,
        *,
        raw_content: str = "",
        response: Any | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.raw_content = raw_content
        self.response = response
        super().__init__(message, details=details or {})
