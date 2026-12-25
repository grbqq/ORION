"""Literature and evidence models: sources, claims, citations, evidence records."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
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

from orion_core.domain.enums import (
    CitationVerificationStatus,
    ClaimOrigin,
    ClaimSupportStatus,
    ClaimType,
    EvidenceDirection,
    EvidenceType,
    SourceVerificationStatus,
    VerificationMethod,
)
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models.common import (
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    WorkspaceScopedMixin,
    enum_type,
    json_type,
)


class Source(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="source_title_not_empty"),
        UniqueConstraint("research_id", "doi", name="uq_sources_research_doi"),
        UniqueConstraint("research_id", "openalex_id", name="uq_sources_research_openalex"),
        UniqueConstraint("research_id", "crossref_id", name="uq_sources_research_crossref"),
        Index("ix_sources_research_created", "research_id", "created_at"),
    )

    research_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("researches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    authors: Mapped[list[dict[str, Any]]] = mapped_column(json_type(), nullable=False, default=list)
    publication_year: Mapped[int | None] = mapped_column(nullable=True)
    venue: Mapped[str | None] = mapped_column(String(400), nullable=True)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    doi: Mapped[str | None] = mapped_column(String(255), nullable=True)
    openalex_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    crossref_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    semantic_scholar_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    pdf_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    license: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    verification_status: Mapped[SourceVerificationStatus] = mapped_column(
        enum_type(SourceVerificationStatus, "source_verification_status"),
        nullable=False,
        default=SourceVerificationStatus.UNVERIFIED,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_metadata: Mapped[dict[str, Any]] = mapped_column(
        json_type(), nullable=False, default=dict
    )


class Claim(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, TimestampMixin, Base):
    __tablename__ = "claims"
    __table_args__ = (
        CheckConstraint("length(trim(statement)) > 0", name="claim_statement_not_empty"),
        Index("ix_claims_research_origin", "research_id", "origin"),
    )

    research_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("researches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hypothesis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hypotheses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[ClaimType] = mapped_column(
        enum_type(ClaimType, "claim_type"), nullable=False, default=ClaimType.FINDING
    )
    origin: Mapped[ClaimOrigin] = mapped_column(
        enum_type(ClaimOrigin, "claim_origin"),
        nullable=False,
        default=ClaimOrigin.MODEL_GENERATED,
    )
    evidence_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    support_status: Mapped[ClaimSupportStatus] = mapped_column(
        enum_type(ClaimSupportStatus, "claim_support_status"),
        nullable=False,
        default=ClaimSupportStatus.UNVERIFIED,
    )


class Citation(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "citations"
    __table_args__ = (UniqueConstraint("claim_id", "source_id", name="uq_citations_claim_source"),)

    claim_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    locator: Mapped[str | None] = mapped_column(String(500), nullable=True)
    quoted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[CitationVerificationStatus] = mapped_column(
        enum_type(CitationVerificationStatus, "citation_verification_status"),
        nullable=False,
        default=CitationVerificationStatus.UNVERIFIED,
    )
    verification_method: Mapped[VerificationMethod | None] = mapped_column(
        enum_type(VerificationMethod, "citation_verification_method"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvidenceRecord(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, CreatedAtMixin, Base):
    __tablename__ = "evidence_records"
    __table_args__ = (
        CheckConstraint(
            "source_id IS NOT NULL OR citation_id IS NOT NULL OR experiment_run_id IS NOT NULL",
            name="evidence_requires_basis",
        ),
        Index("ix_evidence_records_claim", "claim_id", "created_at"),
    )

    claim_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    citation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("citations.id", ondelete="SET NULL"),
        nullable=True,
    )
    experiment_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("experiment_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    evidence_type: Mapped[EvidenceType] = mapped_column(
        enum_type(EvidenceType, "evidence_type"), nullable=False
    )
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    direction: Mapped[EvidenceDirection] = mapped_column(
        enum_type(EvidenceDirection, "evidence_direction"),
        nullable=False,
        default=EvidenceDirection.UNASSESSED,
    )
    verification_method: Mapped[VerificationMethod] = mapped_column(
        enum_type(VerificationMethod, "evidence_verification_method"), nullable=False
    )
