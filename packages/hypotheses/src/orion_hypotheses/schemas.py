"""Hypothesis API DTOs."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field, field_validator

from orion_core.domain.enums import HypothesisStatus, SourceVerificationStatus, VariableRole
from orion_core.domain.types import UTCDateTime


def _strip_required(value: str, field: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field} must not be blank")
    return stripped


class HypothesisVariableCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    role: VariableRole
    data_type: str = Field(default="unknown", min_length=1, max_length=60)
    description: str | None = Field(default=None, max_length=1_000)
    operationalization: str | None = Field(default=None, max_length=1_000)

    @field_validator("name", "data_type")
    @classmethod
    def _validate_text(cls, value: str) -> str:
        return _strip_required(value, "variable field")


class HypothesisCreate(BaseModel):
    statement: str = Field(min_length=10, max_length=2_000)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    expected_observations: list[str] = Field(min_length=1, max_length=10)
    falsification_criteria: list[str] = Field(min_length=1, max_length=10)
    proposed_experiment: str | None = Field(default=None, max_length=2_000)
    variables: list[HypothesisVariableCreate] = Field(min_length=1, max_length=10)
    source_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)

    @field_validator("statement")
    @classmethod
    def _validate_statement(cls, value: str) -> str:
        return _strip_required(value, "statement")

    @field_validator("assumptions", "expected_observations", "falsification_criteria")
    @classmethod
    def _clean_lists(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            stripped = value.strip()
            if not stripped:
                raise ValueError("list entries must not be blank")
            if len(stripped) > 1_000:
                raise ValueError("list entries must be at most 1,000 characters")
            cleaned.append(stripped)
        return cleaned

    @field_validator("variables")
    @classmethod
    def _unique_variables(
        cls, values: list[HypothesisVariableCreate]
    ) -> list[HypothesisVariableCreate]:
        names = [item.name.lower() for item in values]
        if len(names) != len(set(names)):
            raise ValueError("variable names must be unique within a hypothesis")
        return values

    @field_validator("source_ids")
    @classmethod
    def _unique_sources(cls, values: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(values) != len(set(values)):
            raise ValueError("source_ids must not contain duplicates")
        return values


class HypothesisVariableRead(BaseModel):
    id: uuid.UUID
    name: str
    role: VariableRole
    data_type: str
    description: str | None
    operationalization: str | None


class SourceRef(BaseModel):
    id: uuid.UUID
    title: str
    doi: str | None
    url: str | None
    publication_year: int | None
    verification_status: SourceVerificationStatus


class HypothesisRead(BaseModel):
    id: uuid.UUID
    research_id: uuid.UUID
    statement: str
    assumptions: list[str]
    expected_observations: list[str]
    falsification_criteria: list[str]
    proposed_experiment: str | None
    status: HypothesisStatus
    origin: str
    variables: list[HypothesisVariableRead]
    supporting_sources: list[SourceRef]
    experiment_count: int
    created_at: UTCDateTime
    updated_at: UTCDateTime
    reviewed_at: UTCDateTime | None
