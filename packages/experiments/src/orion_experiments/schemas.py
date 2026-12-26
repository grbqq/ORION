"""Experiment, run, artifact, and dataset DTOs."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from orion_core.domain.enums import (
    DatasetFormat,
    ExperimentRunStatus,
    ExperimentStatus,
)
from orion_core.domain.types import UTCDateTime
from orion_experiments.registry import ExperimentTypeName

CriterionOperator = Literal[">=", "<=", ">", "<", "==", "!="]


class CriterionInput(BaseModel):
    metric: str = Field(min_length=1, max_length=80)
    operator: CriterionOperator
    threshold: float = Field(ge=0.0, le=1.0)
    description: str | None = Field(default=None, max_length=300)


class ProtocolInput(BaseModel):
    design: str = Field(min_length=10, max_length=4_000)
    variables: list[str] = Field(min_length=1, max_length=10)
    controls: list[str] = Field(default_factory=list, max_length=10)
    evaluation_criteria: list[CriterionInput] = Field(min_length=1, max_length=6)
    limitations: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("variables", "controls", "limitations")
    @classmethod
    def _clean_list(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            stripped = value.strip()
            if not stripped:
                raise ValueError("protocol list entries must not be blank")
            cleaned.append(stripped[:1_000])
        return cleaned


class ExperimentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    objective: str = Field(min_length=10, max_length=2_000)
    experiment_type: ExperimentTypeName
    protocol: ProtocolInput
    parameters: dict[str, Any]
    dataset_id: uuid.UUID | None = None

    @field_validator("title", "objective")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped


class ExperimentRejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1_000)


class ExperimentConfigurationRead(BaseModel):
    id: uuid.UUID
    version: int
    parameters: dict[str, Any]
    evaluation_criteria: list[dict[str, Any]]
    checksum: str
    created_at: UTCDateTime


class ExperimentRead(BaseModel):
    id: uuid.UUID
    research_id: uuid.UUID
    hypothesis_id: uuid.UUID
    title: str
    objective: str
    experiment_type: str
    status: ExperimentStatus
    protocol: dict[str, Any]
    dataset_id: uuid.UUID | None
    configuration: ExperimentConfigurationRead | None
    approved_by_id: uuid.UUID | None
    approved_at: UTCDateTime | None
    rejection_reason: str | None
    run_count: int
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ArtifactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    created_at: UTCDateTime


class ExperimentRunRead(BaseModel):
    id: uuid.UUID
    experiment_id: uuid.UUID
    configuration_id: uuid.UUID
    run_number: int
    status: ExperimentRunStatus
    seed: int | None
    provider: str | None
    model_id: str | None
    prompt_template_versions: dict[str, Any]
    app_version: str | None
    git_commit: str | None
    environment: dict[str, Any]
    result: dict[str, Any] | None
    error: str | None
    started_at: UTCDateTime | None
    completed_at: UTCDateTime | None
    created_at: UTCDateTime
    artifacts: list[ArtifactRead]


class DatasetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    version: str
    description: str | None
    format: DatasetFormat
    checksum: str
    size_bytes: int
    row_count: int | None
    column_names: list[str]
    license: str | None
    source: str | None
    is_synthetic: bool
    created_at: UTCDateTime
