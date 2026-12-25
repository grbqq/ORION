"""Shared annotated types for application DTOs."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BeforeValidator

from orion_core.time import ensure_utc


def _to_utc(value: datetime) -> datetime:
    return ensure_utc(value)


UTCDateTime = Annotated[datetime, BeforeValidator(_to_utc)]
