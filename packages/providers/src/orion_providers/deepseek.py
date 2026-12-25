"""DeepSeek adapter for the OpenAI-compatible Chat Completions endpoint.

The adapter is isolated from ORION's research logic. It never logs prompts, response
bodies, or credentials. DeepSeek's current API does not expose a ``seed`` parameter,
so a requested seed is not transmitted; callers must record it as requested rather
than as honoured. JSON mode uses ``response_format={"type": "json_object"}`` and an
explicit JSON instruction supplied by the caller/base class.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from email.utils import parsedate_to_datetime
from typing import Any

import httpx
from pydantic import SecretStr

from orion_core.errors import ProviderError
from orion_core.logging import get_logger
from orion_core.time import ensure_utc, utcnow
from orion_providers.base import (
    GenerationRequest,
    ModelProvider,
    ModelResponse,
    TokenUsage,
)
from orion_providers.config import ProviderConfig, ProviderDefaults
from orion_providers.errors import (
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

logger = get_logger(__name__)

SleepFn = Callable[[float], Awaitable[None]]

_RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})
_REQUEST_ERROR_STATUS = frozenset({400, 404, 405, 413, 415, 422})
_DEFAULT_BASE_URL = "https://api.deepseek.com"
_DEFAULT_MODEL = "deepseek-flash"


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _parse_retry_after(headers: httpx.Headers) -> float | None:
    raw = headers.get("retry-after")
    if raw is None:
        return None
    candidate = raw.strip()
    if not candidate:
        return None
    try:
        return max(0.0, float(candidate))
    except ValueError:
        pass
    try:
        parsed = parsedate_to_datetime(candidate)
    except (TypeError, ValueError, OverflowError):
        return None
    return max(0.0, (ensure_utc(parsed) - utcnow()).total_seconds())


class DeepSeekProvider(ModelProvider):
    """Provider adapter for DeepSeek Chat Completions."""

    provider_name = "deepseek"
    supports_structured_output = True
    supports_seed = False

    def __init__(
        self,
        *,
        api_key: str | SecretStr,
        model: str = _DEFAULT_MODEL,
        base_url: str = _DEFAULT_BASE_URL,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        default_temperature: float = 0.0,
        default_max_tokens: int = 2048,
        enable_thinking: bool = False,
        retry_base_delay_seconds: float = 0.5,
        retry_max_delay_seconds: float = 8.0,
        max_retry_after_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
        sleep: SleepFn | None = None,
    ) -> None:
        raw_key = api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
        if not raw_key or not raw_key.strip():
            raise ProviderConfigurationError("A DeepSeek API key is not configured.")
        if "\r" in raw_key or "\n" in raw_key:
            raise ProviderConfigurationError("The DeepSeek API key contains invalid characters.")
        self._api_key = raw_key.strip()

        validated = ProviderConfig(
            provider="deepseek",
            model=model,
            base_url=base_url,
            defaults=ProviderDefaults(
                temperature=default_temperature,
                max_tokens=default_max_tokens,
                timeout_seconds=timeout_seconds,
                max_retries=max_retries,
                thinking=enable_thinking,
            ),
        )
        self._model_id = validated.model
        self._base_url = (validated.base_url or _DEFAULT_BASE_URL).rstrip("/")
        self._defaults = validated.defaults
        self._retry_base_delay_seconds = max(0.0, retry_base_delay_seconds)
        self._retry_max_delay_seconds = max(0.0, retry_max_delay_seconds)
        self._max_retry_after_seconds = max(0.0, max_retry_after_seconds)
        self._sleep: SleepFn = sleep or asyncio.sleep
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(self._defaults.timeout_seconds)
        )
        self._owns_client = http_client is None

    @property
    def model_id(self) -> str:
        return self._model_id

    def __repr__(self) -> str:
        return f"DeepSeekProvider(model={self._model_id!r}, base_url={self._base_url!r})"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _payload(self, request: GenerationRequest) -> dict[str, Any]:
        temperature = (
            request.temperature if request.temperature is not None else self._defaults.temperature
        )
        max_tokens = (
            request.max_tokens if request.max_tokens is not None else self._defaults.max_tokens
        )
        payload: dict[str, Any] = {
            "model": self._model_id,
            "messages": [
                {"role": message.role, "content": message.content} for message in request.messages
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
            "thinking": {"type": "enabled" if self._defaults.thinking else "disabled"},
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}
        # Deliberately no "seed": the current DeepSeek Chat Completions API does not
        # document a seed parameter. A requested seed is recorded by the caller as
        # requested, not as honoured.
        return payload

    def _retry_delay(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, self._max_retry_after_seconds)
        return min(
            self._retry_base_delay_seconds * (2**attempt),
            self._retry_max_delay_seconds,
        )

    def _parse_success(
        self,
        response: httpx.Response,
        *,
        request: GenerationRequest,
        retry_count: int,
        latency_ms: float,
    ) -> ModelResponse:
        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderResponseError("The provider returned a non-JSON response.") from exc
        if not isinstance(body, dict):
            raise ProviderResponseError("The provider returned an unexpected response shape.")
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderResponseError("The provider response contained no choices.")
        first = choices[0]
        if not isinstance(first, dict):
            raise ProviderResponseError("The provider returned a malformed choice.")
        message = first.get("message")
        if not isinstance(message, dict):
            raise ProviderResponseError("The provider returned a malformed message.")
        content = message.get("content")
        if content is None:
            content = ""
        if not isinstance(content, str):
            raise ProviderResponseError("The provider returned non-text content.")
        if not content.strip() and not request.json_mode:
            raise ProviderResponseError("The provider returned an empty response.")

        usage_raw = body.get("usage")
        usage = TokenUsage()
        if isinstance(usage_raw, dict):
            usage = TokenUsage(
                prompt_tokens=_optional_int(usage_raw.get("prompt_tokens")),
                completion_tokens=_optional_int(usage_raw.get("completion_tokens")),
                total_tokens=_optional_int(usage_raw.get("total_tokens")),
                estimated=False,
            )

        finish_reason = first.get("finish_reason")
        model_value = body.get("model")
        request_id = body.get("id")
        return ModelResponse(
            content=content,
            provider=self.provider_name,
            model_id=model_value
            if isinstance(model_value, str) and model_value
            else self._model_id,
            usage=usage,
            latency_ms=latency_ms,
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            provider_request_id=request_id if isinstance(request_id, str) and request_id else None,
            retry_count=retry_count,
        )

    def _status_error(self, status_code: int, *, retry_after: float | None) -> ProviderError:
        if status_code in (401, 403):
            return ProviderAuthenticationError(
                "The model provider rejected the configured credential."
            )
        if status_code == 429:
            return ProviderRateLimitError(retry_after_seconds=retry_after)
        if status_code in _REQUEST_ERROR_STATUS:
            return ProviderRequestError(details={"status_code": status_code})
        if status_code >= 500:
            return ProviderUnavailableError(details={"status_code": status_code})
        return ProviderResponseError(
            "The provider returned an unexpected status.",
            details={"status_code": status_code},
        )

    async def generate(self, request: GenerationRequest) -> ModelResponse:
        endpoint = f"{self._base_url}/chat/completions"
        payload = self._payload(request)
        timeout = request.timeout_seconds or self._defaults.timeout_seconds
        started = time.perf_counter()
        retries = 0
        max_attempts = self._defaults.max_retries + 1

        for attempt in range(max_attempts):
            attempt_started = time.perf_counter()
            retry_after: float | None = None
            retryable = False
            error: ProviderError
            try:
                response = await self._client.post(
                    endpoint,
                    json=payload,
                    headers=self._headers(),
                    timeout=timeout,
                )
            except httpx.TimeoutException:
                error = ProviderTimeoutError()
                retryable = True
                status_code: int | None = None
            except httpx.HTTPError:
                error = ProviderUnavailableError()
                retryable = True
                status_code = None
            else:
                status_code = response.status_code
                if status_code == 200:
                    return self._parse_success(
                        response,
                        request=request,
                        retry_count=retries,
                        latency_ms=(time.perf_counter() - started) * 1000.0,
                    )
                retry_after = _parse_retry_after(response.headers)
                error = self._status_error(status_code, retry_after=retry_after)
                retryable = status_code in _RETRYABLE_STATUS

            if retryable and attempt < max_attempts - 1:
                delay = self._retry_delay(attempt, retry_after)
                retries += 1
                logger.warning(
                    "provider_retrying",
                    extra={
                        "event": "provider_retrying",
                        "provider": self.provider_name,
                        "model_id": self._model_id,
                        "attempt": attempt + 1,
                        "error_code": error.code,
                        "http_status": status_code,
                        "retry_after_seconds": round(delay, 3),
                        "duration_ms": round((time.perf_counter() - attempt_started) * 1000.0, 3),
                    },
                )
                await self._sleep(delay)
                continue
            raise error
        raise ProviderUnavailableError()  # pragma: no cover - loop always returns/raises

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> DeepSeekProvider:
        return self

    async def __aexit__(self, *_exc_info: object) -> None:
        await self.aclose()
