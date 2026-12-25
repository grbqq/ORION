"""Typed application DTOs shared by services and the HTTP layer.

These models are transport-agnostic: they contain no FastAPI dependencies.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from orion_core.domain.enums import (
    ProjectStatus,
    ResearchStage,
    ResearchStatus,
    TaskStatus,
    WorkflowJobStatus,
    WorkflowPhase,
)
from orion_core.domain.types import UTCDateTime


def _strip_required(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be blank")
    return stripped


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10_000)

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        return _strip_required(value, "title")

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10_000)
    status: ProjectStatus | None = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value, "title")

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @model_validator(mode="after")
    def _require_change(self) -> ProjectUpdate:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status must not be null")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("title must not be null")
        return self


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    status: ProjectStatus
    created_at: UTCDateTime
    updated_at: UTCDateTime
    research_count: int = 0


class ResearchCreate(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    question: str = Field(min_length=5, max_length=5_000)
    objectives: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value, "title")

    @field_validator("question")
    @classmethod
    def _validate_question(cls, value: str) -> str:
        return _strip_required(value, "question")

    @field_validator("objectives")
    @classmethod
    def _validate_objectives(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in values:
            stripped = item.strip()
            if not stripped:
                raise ValueError("objectives must not contain blank entries")
            if len(stripped) > 500:
                raise ValueError("each objective must be at most 500 characters")
            cleaned.append(stripped)
        return cleaned


class ResearchRead(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    status: ResearchStatus
    stage: ResearchStage
    question: str
    objectives: list[str]
    pause_requested: bool
    cancel_requested: bool
    analysis_summary: str | None
    error_message: str | None
    provider_configuration_id: uuid.UUID | None
    created_at: UTCDateTime
    updated_at: UTCDateTime
    started_at: UTCDateTime | None
    completed_at: UTCDateTime | None


class WorkflowJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    research_id: uuid.UUID
    phase: WorkflowPhase
    status: WorkflowJobStatus
    attempts: int
    max_attempts: int
    available_at: UTCDateTime
    started_at: UTCDateTime | None
    completed_at: UTCDateTime | None
    lease_expires_at: UTCDateTime | None
    worker_id: str | None
    last_error: str | None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ResearchTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_key: str
    stage: ResearchStage
    title: str
    description: str | None
    order_index: int
    status: TaskStatus
    result: dict[str, Any] | None
    started_at: UTCDateTime | None
    completed_at: UTCDateTime | None
    created_at: UTCDateTime


class ResearchEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    stage: str | None
    actor: str
    payload: dict[str, Any]
    created_at: UTCDateTime
