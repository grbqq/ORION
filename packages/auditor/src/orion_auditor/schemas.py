"""Audit DTOs."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict

from orion_core.domain.enums import (
    AuditResult,
    AuditSeverity,
    AuditStatus,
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
