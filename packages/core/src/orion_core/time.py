"""UTC time helpers.

All persisted timestamps are timezone-aware UTC. SQLite drops timezone information;
``ensure_utc`` re-attaches UTC when data crosses that boundary.
"""

from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""

    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Return a timezone-aware UTC datetime, assuming UTC for naive values."""

    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def isoformat_utc(value: datetime) -> str:
    """Render a datetime as an ISO-8601 UTC string with a ``Z`` suffix."""

    return ensure_utc(value).isoformat().replace("+00:00", "Z")
