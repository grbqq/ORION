"""Hypothesis models: hypotheses, variables, and source links."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from orion_core.domain.enums import HypothesisStatus, VariableRole
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models.common import (
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    WorkspaceScopedMixin,
    enum_type,
    json_type,
)


class Hypothesis(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, TimestampMixin, Base):
    __tablename__ = "hypotheses"
    __table_args__ = (
        CheckConstraint("origin IN ('agent', 'user')", name="hypothesis_origin_valid"),
        CheckConstraint("length(trim(statement)) > 0", name="hypothesis_statement_not_empty"),
        Index("ix_hypotheses_research_status", "research_id", "status"),
    )

    research_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("researches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    assumptions: Mapped[list[str]] = mapped_column(json_type(), nullable=False, default=list)
    expected_observations: Mapped[list[str]] = mapped_column(
        json_type(), nullable=False, default=list
    )
    falsification_criteria: Mapped[list[str]] = mapped_column(
        json_type(), nullable=False, default=list
    )
    proposed_experiment: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[HypothesisStatus] = mapped_column(
        enum_type(HypothesisStatus, "hypothesis_status"),
        nullable=False,
        default=HypothesisStatus.PROPOSED,
    )
    origin: Mapped[str] = mapped_column(String(32), nullable=False, default="agent")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class HypothesisVariable(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "hypothesis_variables"
    __table_args__ = (
        UniqueConstraint("hypothesis_id", "name", name="uq_hypothesis_variables_name"),
    )

    hypothesis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hypotheses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[VariableRole] = mapped_column(
        enum_type(VariableRole, "hypothesis_variable_role"), nullable=False
    )
    data_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    operationalization: Mapped[str | None] = mapped_column(Text, nullable=True)


class HypothesisSource(CreatedAtMixin, Base):
    __tablename__ = "hypothesis_sources"
    __table_args__ = (Index("ix_hypothesis_sources_source", "source_id"),)

    hypothesis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hypotheses.id", ondelete="CASCADE"),
        primary_key=True,
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        primary_key=True,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


__all__ = ["Hypothesis", "HypothesisSource", "HypothesisVariable"]
