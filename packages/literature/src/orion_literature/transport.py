"""Bounded, polite JSON transport for scholarly metadata providers."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from orion_core.logging import get_logger
from orion_core.time import ensure_utc, utcnow
from orion_literature.errors import LiteratureProviderError

logger = get_logger(__name__)

SleepFn = Callable[[float], Awaitable[None]]
_RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})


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


class AsyncIntervalLimiter:
    """Serialize outbound requests so consecutive calls are spaced by an interval."""

    def __init__(
        self,
        interval_seconds: float,
        *,
        sleep: SleepFn | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._interval = max(0.0, interval_seconds)
        self._sleep: SleepFn = sleep or asyncio.sleep
        self._monotonic = monotonic
        self._lock = asyncio.Lock()
        self._last_request: float | None = None

    async def wait(self) -> None:
        if self._interval <= 0:
            return
        async with self._lock:
            now = self._monotonic()
            if self._last_request is not None:
                remaining = self._interval - (now - self._last_request)
                if remaining > 0:
                    await self._sleep(remaining)
            self._last_request = self._monotonic()


class AsyncJsonTransport:
    """GET JSON with timeouts, rate limiting, bounded retries, and safe errors."""

    def __init__(
        self,
        *,
        provider: str,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 20.0,
        max_retries: int = 2,
        retry_base_delay_seconds: float = 0.5,
        retry_max_delay_seconds: float = 8.0,
        max_retry_after_seconds: float = 30.0,
        rate_limit_interval_seconds: float = 0.2,
        user_agent: str = "ORION/0.1.0",
        sleep: SleepFn | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_retries < 0:
            raise ValueError("max_retries must not be negative")
        self._provider = provider
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._retry_base_delay_seconds = max(0.0, retry_base_delay_seconds)
        self._retry_max_delay_seconds = max(0.0, retry_max_delay_seconds)
        self._max_retry_after_seconds = max(0.0, max_retry_after_seconds)
        self._user_agent = user_agent
        self._sleep: SleepFn = sleep or asyncio.sleep
        self._limiter = AsyncIntervalLimiter(
            rate_limit_interval_seconds, sleep=self._sleep, monotonic=monotonic
        )
        self._client = http_client or httpx.AsyncClient(timeout=timeout_seconds)
        self._owns_client = http_client is None

    def _retry_delay(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(retry_after, self._max_retry_after_seconds)
        return min(
            self._retry_base_delay_seconds * (2**attempt),
            self._retry_max_delay_seconds,
        )

    def _error_for_status(
        self, status: int, *, retry_after: float | None
    ) -> LiteratureProviderError:
        reason = "rejected"
        message = "The literature provider rejected the request."
        if status == 404:
            reason = "not_found"
            message = "The literature provider found no matching record."
        elif status == 429:
            reason = "rate_limited"
            message = "The literature provider rate limit was exceeded."
        elif status >= 500:
            reason = "unavailable"
            message = "The literature provider is temporarily unavailable."
        return LiteratureProviderError(
            message,
            provider=self._provider,
            reason=reason,
            status=status,
            retry_after_seconds=retry_after,
        )

    async def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        headers = {"Accept": "application/json", "User-Agent": self._user_agent}
        max_attempts = self._max_retries + 1

        for attempt in range(max_attempts):
            attempt_started = time.perf_counter()
            retry_after: float | None = None
            retryable = False
            error: LiteratureProviderError
            await self._limiter.wait()
            try:
                response = await self._client.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self._timeout_seconds,
                )
            except httpx.TimeoutException:
                error = LiteratureProviderError(
                    "The literature provider did not respond in time.",
                    provider=self._provider,
                    reason="timeout",
                )
                retryable = True
                status: int | None = None
            except httpx.HTTPError:
                error = LiteratureProviderError(
                    "The literature provider could not be reached.",
                    provider=self._provider,
                    reason="network_error",
                )
                retryable = True
                status = None
            else:
                status = response.status_code
                if status == 200:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise LiteratureProviderError(
                            "The literature provider returned an invalid response.",
                            provider=self._provider,
                            reason="invalid_response",
                            status=status,
                        ) from exc
                retry_after = _parse_retry_after(response.headers)
                error = self._error_for_status(status, retry_after=retry_after)
                retryable = status in _RETRYABLE_STATUS

            if retryable and attempt < max_attempts - 1:
                delay = self._retry_delay(attempt, retry_after)
                logger.warning(
                    "literature_provider_retrying",
                    extra={
                        "event": "literature_provider_retrying",
                        "provider": self._provider,
                        "attempt": attempt + 1,
                        "error_code": f"literature_{error.reason or 'error'}",
                        "http_status": status,
                        "retry_after_seconds": round(delay, 3),
                        "duration_ms": round((time.perf_counter() - attempt_started) * 1000.0, 3),
                    },
                )
                await self._sleep(delay)
                continue
            raise error
        raise LiteratureProviderError(  # pragma: no cover - loop always returns/raises
            provider=self._provider, reason="unavailable"
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
