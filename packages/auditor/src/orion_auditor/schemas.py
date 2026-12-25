"""Audit DTOs."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from orion_core.domain.enums import (
    AuditResult,
    AuditSeverity,
    AuditStatus,
    SupportReviewStatus,
    SupportVerdict,
    VerificationMethod,
)
from orion_core.domain.types import UTCDateTime


class AuditFindingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    check_id: str
    check_description: str
    result: AuditResult
    severity: AuditSeverity
    evidence: dict[str, Any]
    verification_method: VerificationMethod
    message: str
    timestamp: UTCDateTime


class AuditRecordRead(BaseModel):
    id: uuid.UUID
    research_id: uuid.UUID
    status: AuditStatus
    audit_type: str
    model_assisted: bool
    summary: dict[str, Any]
    started_at: UTCDateTime
    completed_at: UTCDateTime | None
    created_at: UTCDateTime
    findings: list[AuditFindingRead]


class SupportAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    research_id: uuid.UUID
    claim_id: uuid.UUID
    citation_id: uuid.UUID | None
    source_id: uuid.UUID | None
    agent_run_id: uuid.UUID | None
    verdict: SupportVerdict
    confidence: float | None
    rationale: str
    excerpt: str | None
    excerpt_verified: bool | None
    review_status: SupportReviewStatus
    verification_method: VerificationMethod
    provider: str | None
    model_id: str | None
    reviewer_id: uuid.UUID | None
    reviewed_at: UTCDateTime | None
    review_note: str | None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class EvidenceVerificationResult(BaseModel):
    claim_id: uuid.UUID
    agent_run_id: uuid.UUID
    summary: str
    assessments: list[SupportAssessmentRead]


class SupportAssessmentReviewRequest(BaseModel):
    decision: Literal["ACCEPT", "REJECT"]
    note: str | None = Field(default=None, max_length=2_000)
