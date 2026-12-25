"""Reporting models: reports and sections with explicit content origins."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from orion_core.domain.enums import ContentOrigin, ReportStatus
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models.common import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
    WorkspaceScopedMixin,
    enum_type,
    json_type,
)


class Report(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("research_id", "version", name="uq_reports_research_version"),
        Index("ix_reports_research_created", "research_id", "created_at"),
    )

    research_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("researches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[ReportStatus] = mapped_column(
        enum_type(ReportStatus, "report_status"),
        nullable=False,
        default=ReportStatus.DRAFT,
    )
    audit_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("audit_records.id", ondelete="SET NULL"),
        nullable=True,
    )
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReportSection(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "report_sections"
    __table_args__ = (
        UniqueConstraint("report_id", "key", name="uq_report_sections_key"),
        Index("ix_report_sections_report_order", "report_id", "order_index"),
    )

    report_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content_origin: Mapped[ContentOrigin] = mapped_column(
        enum_type(ContentOrigin, "report_section_content_origin"), nullable=False
    )
    evidence_refs: Mapped[list[dict[str, Any]]] = mapped_column(
        json_type(), nullable=False, default=list
    )
