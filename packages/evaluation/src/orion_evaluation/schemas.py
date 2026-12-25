"""Evaluation API DTOs."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel


class MetricResultRead(BaseModel):
    name: str
    version: int
    value: float
    numerator: float | None
    denominator: float | None
    sample_size: int | None
    unit: str
    higher_is_better: bool | None
    interpretation: str
    limitations: str
    details: dict[str, Any]


class RunMetricsResponse(BaseModel):
    run_id: uuid.UUID
    evaluation_run_id: uuid.UUID | None
    computed: bool
    items: list[MetricResultRead]
