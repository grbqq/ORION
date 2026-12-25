"""Literature client and service errors. Messages are safe for API clients."""

from __future__ import annotations

from typing import Any

from orion_core.errors import OrionError


class LiteratureProviderError(OrionError):
    """A single scholarly metadata provider failed or returned an invalid response."""

    code = "literature_provider_error"
    status_code = 502
    default_message = "The literature provider request failed."

    def __init__(
        self,
        message: str | None = None,
        *,
        provider: str,
        reason: str | None = None,
        status: int | None = None,
        retry_after_seconds: float | None = None,
    ) -> None:
        details: dict[str, Any] = {"provider": provider}
        if reason:
            details["reason"] = reason
        if status is not None:
            details["status_code"] = status
        if retry_after_seconds is not None:
            details["retry_after_seconds"] = retry_after_seconds
        super().__init__(message, details=details)
        self.provider = provider
        self.reason = reason
        self.upstream_status = status


class LiteratureSearchError(OrionError):
    """All requested literature providers failed; no results were fabricated."""

    code = "literature_search_failed"
    status_code = 502
    default_message = "No literature provider completed the search."

    def __init__(
        self,
        message: str | None = None,
        *,
        providers_failed: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message, details={"providers_failed": providers_failed or []})
