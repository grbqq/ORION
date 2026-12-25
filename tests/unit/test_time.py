from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from orion_core.time import ensure_utc, isoformat_utc, utcnow


def test_utcnow_is_aware() -> None:
    now = utcnow()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)


def test_ensure_utc_treats_naive_as_utc() -> None:
    naive = datetime(2026, 1, 2, 3, 4, 5)
    aware = ensure_utc(naive)
    assert aware.tzinfo == UTC
    assert aware.hour == 3


def test_ensure_utc_converts_offsets() -> None:
    value = datetime(2026, 1, 2, 5, 0, 0, tzinfo=timezone(timedelta(hours=2)))
    assert ensure_utc(value).hour == 3


def test_isoformat_uses_z_suffix() -> None:
    value = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert isoformat_utc(value) == "2026-01-02T03:04:05Z"
