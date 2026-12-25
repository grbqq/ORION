"""Verification models: audit records and findings."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from orion_core.domain.enums import (
    AuditResult,
    AuditSeverity,
    AuditStatus,
    VerificationMethod,
)
from orion_core.time import utcnow
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models.common import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
    WorkspaceScopedMixin,
    enum_type,
    json_type,
)


class AuditRecord(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "audit_records"
    __table_args__ = (Index("ix_audit_records_research_created", "research_id", "created_at"),)

    research_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("researches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[AuditStatus] = mapped_column(
        enum_type(AuditStatus, "audit_status"),
        nullable=False,
        default=AuditStatus.PASSED,
    )
    audit_type: Mapped[str] = mapped_column(String(32), nullable=False, default="deterministic")
    model_assisted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    summary: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditFinding(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "audit_findings"
    __table_args__ = (Index("ix_audit_findings_record_check", "audit_record_id", "check_id"),)

    audit_record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("audit_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    check_id: Mapped[str] = mapped_column(String(80), nullable=False)
    check_description: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[AuditResult] = mapped_column(
        enum_type(AuditResult, "audit_result"), nullable=False
    )
    severity: Mapped[AuditSeverity] = mapped_column(
        enum_type(AuditSeverity, "audit_severity"), nullable=False
    )
    evidence: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    verification_method: Mapped[VerificationMethod] = mapped_column(
        enum_type(VerificationMethod, "audit_finding_verification_method"), nullable=False
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
