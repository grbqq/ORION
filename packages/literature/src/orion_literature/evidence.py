"""Claims, citations, and evidence-record services.

Retrieving a citation only establishes that a claim links to a source. It does not
establish that the source supports the claim. Claim support, citation verification, and
evidence direction are separate fields and must not be collapsed into one another.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orion_core.domain.enums import (
    CitationVerificationStatus,
    ClaimOrigin,
    ClaimSupportStatus,
    ClaimType,
    EvidenceDirection,
    EvidenceType,
    VerificationMethod,
)
from orion_core.errors import DomainValidationError, NotFoundError
from orion_core.events import EVENT_CITATION_ADDED, EVENT_CLAIM_CREATED
from orion_core.schemas import Page
from orion_core.time import utcnow
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import (
    Citation,
    Claim,
    EvidenceRecord,
    ExperimentRun,
    Hypothesis,
    Research,
    Source,
)
from orion_literature.errors import LiteratureProviderError  # re-exported error family
from orion_literature.schemas import (
    CitationRead,
    ClaimDetail,
    ClaimRead,
    EvidenceRead,
)

__all__ = [
    "LiteratureProviderError",
    "add_citation",
    "add_evidence_record",
    "create_claim",
    "get_claim_detail",
    "list_claims",
]


def _validate_pagination(limit: int, offset: int) -> None:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")


def _get_research(session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID) -> Research:
    research = session.scalar(
        select(Research).where(Research.id == research_id, Research.workspace_id == workspace_id)
    )
    if research is None:
        raise NotFoundError("Research not found.")
    return research


def _get_claim(session: Session, workspace_id: uuid.UUID, claim_id: uuid.UUID) -> Claim:
    claim = session.scalar(
        select(Claim).where(Claim.id == claim_id, Claim.workspace_id == workspace_id)
    )
    if claim is None:
        raise NotFoundError("Claim not found.")
    return claim


def _get_source(session: Session, workspace_id: uuid.UUID, source_id: uuid.UUID) -> Source:
    source = session.scalar(
        select(Source).where(Source.id == source_id, Source.workspace_id == workspace_id)
    )
    if source is None:
        raise NotFoundError("Source not found.")
    return source


def _claim_read(claim: Claim, citation_count: int, evidence_count: int) -> ClaimRead:
    return ClaimRead(
        id=claim.id,
        research_id=claim.research_id,
        hypothesis_id=claim.hypothesis_id,
        statement=claim.statement,
        claim_type=claim.claim_type,
        origin=claim.origin,
        evidence_required=claim.evidence_required,
        support_status=claim.support_status,
        citation_count=citation_count,
        evidence_count=evidence_count,
        created_at=claim.created_at,
        updated_at=claim.updated_at,
    )


def _citation_read(citation: Citation, source: Source) -> CitationRead:
    return CitationRead(
        id=citation.id,
        source_id=citation.source_id,
        source_title=source.title,
        source_verification_status=source.verification_status,
        locator=citation.locator,
        quoted_text=citation.quoted_text,
        verification_status=citation.verification_status,
        verification_method=citation.verification_method,
        verified_at=citation.verified_at,
        created_at=citation.created_at,
    )


def create_claim(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    statement: str,
    claim_type: ClaimType = ClaimType.FINDING,
    origin: ClaimOrigin = ClaimOrigin.MODEL_GENERATED,
    evidence_required: bool = True,
    support_status: ClaimSupportStatus = ClaimSupportStatus.UNVERIFIED,
    hypothesis_id: uuid.UUID | None = None,
    actor: str = "system",
    commit: bool = True,
) -> ClaimRead:
    _get_research(session, workspace_id, research_id)
    text = statement.strip()
    if not text:
        raise DomainValidationError("Claim statement must not be blank.")
    if len(text) > 20_000:
        raise DomainValidationError("Claim statement must be at most 20,000 characters.")
    if hypothesis_id is not None:
        hypothesis = session.scalar(
            select(Hypothesis).where(
                Hypothesis.id == hypothesis_id,
                Hypothesis.workspace_id == workspace_id,
                Hypothesis.research_id == research_id,
            )
        )
        if hypothesis is None:
            raise DomainValidationError(
                "The hypothesis must belong to the same workspace and research."
            )
    claim = Claim(
        workspace_id=workspace_id,
        research_id=research_id,
        hypothesis_id=hypothesis_id,
        statement=text,
        claim_type=claim_type,
        origin=origin,
        evidence_required=evidence_required,
        support_status=support_status,
    )
    session.add(claim)
    session.flush()
    record_research_event(
        session,
        research_id=research_id,
        workspace_id=workspace_id,
        event_type=EVENT_CLAIM_CREATED,
        actor=actor,
        payload={
            "claim_id": str(claim.id),
            "claim_type": claim_type.value,
            "origin": origin.value,
            "evidence_required": evidence_required,
            "support_status": support_status.value,
        },
    )
    if commit:
        session.commit()
    return _claim_read(claim, 0, 0)


def add_citation(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    claim_id: uuid.UUID,
    source_id: uuid.UUID,
    locator: str | None = None,
    quoted_text: str | None = None,
    actor: str = "system",
    commit: bool = True,
) -> CitationRead:
    claim = _get_claim(session, workspace_id, claim_id)
    source = _get_source(session, workspace_id, source_id)
    if claim.research_id != source.research_id:
        raise DomainValidationError("A claim and its source must belong to the same research.")
    existing = session.scalar(
        select(Citation).where(
            Citation.claim_id == claim.id,
            Citation.source_id == source.id,
            Citation.workspace_id == workspace_id,
        )
    )
    if existing is not None:
        return _citation_read(existing, source)

    clean_locator = locator.strip() if isinstance(locator, str) and locator.strip() else None
    clean_quote = (
        quoted_text.strip() if isinstance(quoted_text, str) and quoted_text.strip() else None
    )
    if clean_locator is not None and len(clean_locator) > 500:
        raise DomainValidationError("Citation locator must be at most 500 characters.")
    if clean_quote is not None and len(clean_quote) > 20_000:
        raise DomainValidationError("Quoted text must be at most 20,000 characters.")

    citation = Citation(
        workspace_id=workspace_id,
        claim_id=claim.id,
        source_id=source.id,
        locator=clean_locator,
        quoted_text=clean_quote,
        verification_status=CitationVerificationStatus.UNVERIFIED,
        verification_method=None,
        verified_at=None,
    )
    session.add(citation)
    if claim.support_status == ClaimSupportStatus.UNVERIFIED:
        claim.support_status = ClaimSupportStatus.EVIDENCE_LINKED
    claim.updated_at = utcnow()
    session.flush()
    record_research_event(
        session,
        research_id=claim.research_id,
        workspace_id=workspace_id,
        event_type=EVENT_CITATION_ADDED,
        actor=actor,
        payload={
            "claim_id": str(claim.id),
            "citation_id": str(citation.id),
            "source_id": str(source.id),
        },
    )
    if commit:
        session.commit()
    return _citation_read(citation, source)


def add_evidence_record(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    claim_id: uuid.UUID,
    evidence_type: EvidenceType,
    verification_method: VerificationMethod,
    source_id: uuid.UUID | None = None,
    citation_id: uuid.UUID | None = None,
    experiment_run_id: uuid.UUID | None = None,
    excerpt: str | None = None,
    direction: EvidenceDirection = EvidenceDirection.UNASSESSED,
    commit: bool = True,
) -> EvidenceRead:
    claim = _get_claim(session, workspace_id, claim_id)
    if source_id is None and citation_id is None and experiment_run_id is None:
        raise DomainValidationError(
            "An evidence record requires a source, citation, or experiment run."
        )

    citation: Citation | None = None
    if citation_id is not None:
        citation = session.scalar(
            select(Citation).where(
                Citation.id == citation_id, Citation.workspace_id == workspace_id
            )
        )
        if citation is None:
            raise DomainValidationError("The citation does not exist in this workspace.")
        if citation.claim_id != claim.id:
            raise DomainValidationError("The citation belongs to a different claim.")
        if source_id is None:
            source_id = citation.source_id
        elif source_id != citation.source_id:
            raise DomainValidationError("Citation and source do not match.")

    if source_id is not None:
        source = _get_source(session, workspace_id, source_id)
        if source.research_id != claim.research_id:
            raise DomainValidationError(
                "A claim and its evidence source must belong to the same research."
            )

    if experiment_run_id is not None:
        run = session.scalar(
            select(ExperimentRun).where(
                ExperimentRun.id == experiment_run_id,
                ExperimentRun.workspace_id == workspace_id,
            )
        )
        if run is None:
            raise DomainValidationError("The experiment run does not exist in this workspace.")
        if run.research_id != claim.research_id:
            raise DomainValidationError(
                "The experiment run and claim must belong to the same research."
            )

    clean_excerpt = excerpt.strip() if isinstance(excerpt, str) and excerpt.strip() else None
    if clean_excerpt is not None and len(clean_excerpt) > 20_000:
        raise DomainValidationError("Evidence excerpt must be at most 20,000 characters.")

    record = EvidenceRecord(
        workspace_id=workspace_id,
        claim_id=claim.id,
        source_id=source_id,
        citation_id=citation.id if citation is not None else None,
        experiment_run_id=experiment_run_id,
        evidence_type=evidence_type,
        excerpt=clean_excerpt,
        direction=direction,
        verification_method=verification_method,
    )
    session.add(record)
    session.flush()
    if commit:
        session.commit()
    return EvidenceRead(
        id=record.id,
        source_id=record.source_id,
        citation_id=record.citation_id,
        experiment_run_id=record.experiment_run_id,
        evidence_type=record.evidence_type,
        excerpt=record.excerpt,
        direction=record.direction,
        verification_method=record.verification_method,
        created_at=record.created_at,
    )


def list_claims(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> Page[ClaimRead]:
    _validate_pagination(limit, offset)
    _get_research(session, workspace_id, research_id)
    citation_counts = (
        select(
            Citation.claim_id.label("claim_id"),
            func.count(Citation.id).label("count"),
        )
        .where(Citation.workspace_id == workspace_id)
        .group_by(Citation.claim_id)
        .subquery()
    )
    evidence_counts = (
        select(
            EvidenceRecord.claim_id.label("claim_id"),
            func.count(EvidenceRecord.id).label("count"),
        )
        .where(EvidenceRecord.workspace_id == workspace_id)
        .group_by(EvidenceRecord.claim_id)
        .subquery()
    )
    filters: list[Any] = [
        Claim.workspace_id == workspace_id,
        Claim.research_id == research_id,
    ]
    total = int(session.scalar(select(func.count(Claim.id)).where(*filters)) or 0)
    rows = session.execute(
        select(
            Claim,
            func.coalesce(citation_counts.c.count, 0),
            func.coalesce(evidence_counts.c.count, 0),
        )
        .outerjoin(citation_counts, citation_counts.c.claim_id == Claim.id)
        .outerjoin(evidence_counts, evidence_counts.c.claim_id == Claim.id)
        .where(*filters)
        .order_by(Claim.created_at.desc(), Claim.id.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        _claim_read(claim, int(citations or 0), int(evidence or 0))
        for claim, citations, evidence in rows
    ]
    return Page(items=items, total=total, limit=limit, offset=offset)


def get_claim_detail(
    session: Session, *, workspace_id: uuid.UUID, claim_id: uuid.UUID
) -> ClaimDetail:
    claim = _get_claim(session, workspace_id, claim_id)
    citation_rows = session.execute(
        select(Citation, Source)
        .join(Source, Source.id == Citation.source_id)
        .where(
            Citation.claim_id == claim.id,
            Citation.workspace_id == workspace_id,
            Source.workspace_id == workspace_id,
        )
        .order_by(Citation.created_at.asc())
    ).all()
    citations = [_citation_read(citation, source) for citation, source in citation_rows]
    evidence_rows = session.scalars(
        select(EvidenceRecord)
        .where(
            EvidenceRecord.claim_id == claim.id,
            EvidenceRecord.workspace_id == workspace_id,
        )
        .order_by(EvidenceRecord.created_at.asc())
    ).all()
    evidence = [EvidenceRead.model_validate(record) for record in evidence_rows]
    base = _claim_read(claim, len(citations), len(evidence))
    return ClaimDetail(**base.model_dump(), citations=citations, evidence=evidence)
