"""Evaluation models: metric definitions, evaluation runs, metric results."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from orion_core.domain.enums import (
    EvaluationRunStatus,
    EvaluationScope,
    MetricSubjectType,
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


class MetricDefinition(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "metric_definitions"
    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_metric_definitions_name_version"),
        CheckConstraint("version > 0", name="metric_definition_version_positive"),
    )

    name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    formula: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    interpretation: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    higher_is_better: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class EvaluationRun(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (Index("ix_evaluation_runs_research_scope", "research_id", "scope"),)

    research_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("researches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    experiment_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("experiment_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    scope: Mapped[EvaluationScope] = mapped_column(
        enum_type(EvaluationScope, "evaluation_scope"), nullable=False
    )
    status: Mapped[EvaluationRunStatus] = mapped_column(
        enum_type(EvaluationRunStatus, "evaluation_run_status"),
        nullable=False,
        default=EvaluationRunStatus.RUNNING,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class MetricResult(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "metric_results"
    __table_args__ = (
        UniqueConstraint(
            "evaluation_run_id",
            "metric_definition_id",
            "subject_type",
            "subject_id",
            name="uq_metric_results_run_definition_subject",
        ),
        Index("ix_metric_results_subject", "subject_type", "subject_id"),
    )

    evaluation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    metric_definition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("metric_definitions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    subject_type: Mapped[MetricSubjectType] = mapped_column(
        enum_type(MetricSubjectType, "metric_subject_type"), nullable=False
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    numerator: Mapped[float | None] = mapped_column(Float, nullable=True)
    denominator: Mapped[float | None] = mapped_column(Float, nullable=True)
    sample_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
