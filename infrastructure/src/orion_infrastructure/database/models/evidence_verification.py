"""Model-assisted and human-reviewed claim support assessments."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from orion_core.domain.enums import SupportReviewStatus, SupportVerdict, VerificationMethod
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models.common import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    WorkspaceScopedMixin,
    enum_type,
)


class ClaimSupportAssessment(UUIDPrimaryKeyMixin, WorkspaceScopedMixin, TimestampMixin, Base):
    """One source-level support judgement for a claim.

    Model proposals are advisory and are marked ``MODEL_REVIEW``. A human can accept or
    reject a proposal; accepted assessments never silently rewrite the claim's
    ``support_status`` (they are separate, inspectable evidence assessments).
    """

    __tablename__ = "claim_support_assessments"
    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="support_assessment_confidence_range",
        ),
        CheckConstraint(
            "length(trim(rationale)) > 0", name="support_assessment_rationale_not_empty"
        ),
        Index("ix_support_assessments_claim_created", "claim_id", "created_at"),
        Index("ix_support_assessments_research_status", "research_id", "review_status"),
    )

    research_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("researches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    citation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("citations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    verdict: Mapped[SupportVerdict] = mapped_column(
        enum_type(SupportVerdict, "support_verdict"), nullable=False
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    excerpt_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    review_status: Mapped[SupportReviewStatus] = mapped_column(
        enum_type(SupportReviewStatus, "support_review_status"),
        nullable=False,
        default=SupportReviewStatus.PROPOSED,
    )
    verification_method: Mapped[VerificationMethod] = mapped_column(
        enum_type(VerificationMethod, "support_assessment_method"),
        nullable=False,
        default=VerificationMethod.MODEL_REVIEW,
    )
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
