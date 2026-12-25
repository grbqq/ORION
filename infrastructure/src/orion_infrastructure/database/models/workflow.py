"""Durable workflow job records used by the worker runtime."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from orion_core.domain.enums import WorkflowJobStatus, WorkflowPhase
from orion_core.time import utcnow
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models.common import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    WorkspaceScopedMixin,
    enum_type,
)


class WorkflowJob(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, TimestampMixin, Base):
    """One durable orchestration attempt for a research phase.

    ``attempts`` is incremented when a worker claims the job. A worker that crashes
    leaves the job ``RUNNING``; after ``lease_expires_at`` another worker may reclaim it.
    The partial unique index keeps at most one active (queued/running) job for a
    research phase.
    """

    __tablename__ = "workflow_jobs"
    __table_args__ = (
        CheckConstraint("attempts >= 0", name="workflow_job_attempts_non_negative"),
        CheckConstraint("max_attempts >= 1", name="workflow_job_max_attempts_positive"),
        Index("ix_workflow_jobs_research_status", "research_id", "status"),
        Index("ix_workflow_jobs_available", "status", "available_at"),
        Index(
            "uq_workflow_jobs_active_phase",
            "research_id",
            "phase",
            unique=True,
            postgresql_where=text("status IN ('QUEUED', 'RUNNING')"),
            sqlite_where=text("status IN ('QUEUED', 'RUNNING')"),
        ),
    )

    research_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("researches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    phase: Mapped[WorkflowPhase] = mapped_column(
        enum_type(WorkflowPhase, "workflow_phase"), nullable=False
    )
    status: Mapped[WorkflowJobStatus] = mapped_column(
        enum_type(WorkflowJobStatus, "workflow_job_status"),
        nullable=False,
        default=WorkflowJobStatus.QUEUED,
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
