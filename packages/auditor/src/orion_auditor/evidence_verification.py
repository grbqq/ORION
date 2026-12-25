"""Source-level support assessment: model proposal plus human acceptance.

A verifier compares each cited source's supplied abstract/text with the claim statement
and proposes a verdict. Model proposals are advisory (`MODEL_REVIEW`) and never rewrite
``claim.support_status``. Humans can accept or reject each proposal. The assessment is
stored as an inspectable record with its source, citation, rationale, confidence, quote
verification, model/agent provenance, and review history.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from orion_agents import AgentRuntime
from orion_agents.evidence import (
    EVIDENCE_VERIFIER_PROMPT,
    EvidenceVerificationOutput,
)
from orion_auditor.schemas import (
    EvidenceVerificationResult,
    SupportAssessmentRead,
)
from orion_core.domain.enums import (
    AgentRole,
    SupportReviewStatus,
    SupportVerdict,
    VerificationMethod,
)
from orion_core.errors import ConflictError, DomainValidationError, NotFoundError
from orion_core.events import (
    EVENT_EVIDENCE_ASSESSMENT_REVIEWED,
    EVENT_EVIDENCE_VERIFICATION_COMPLETED,
)
from orion_core.schemas import Page
from orion_core.time import utcnow
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import (
    Citation,
    Claim,
    ClaimSupportAssessment,
    Source,
)
from orion_providers import ModelProvider


def _get_claim(session: Session, workspace_id: uuid.UUID, claim_id: uuid.UUID) -> Claim:
    claim = session.scalar(
        select(Claim).where(Claim.id == claim_id, Claim.workspace_id == workspace_id)
    )
    if claim is None:
        raise NotFoundError("Claim not found.")
    return claim


def _get_assessment(
    session: Session, workspace_id: uuid.UUID, assessment_id: uuid.UUID
) -> ClaimSupportAssessment:
    assessment = session.scalar(
        select(ClaimSupportAssessment).where(
            ClaimSupportAssessment.id == assessment_id,
            ClaimSupportAssessment.workspace_id == workspace_id,
        )
    )
    if assessment is None:
        raise NotFoundError("Support assessment not found.")
    return assessment


def _assessment_read(assessment: ClaimSupportAssessment) -> SupportAssessmentRead:
    return SupportAssessmentRead.model_validate(assessment)


def _provided_source_text(source: Source, citation: Citation | None) -> str:
    parts = [source.abstract or ""]
    if citation is not None and citation.quoted_text:
        parts.append(citation.quoted_text)
    return "\n".join(part for part in parts if part)


async def verify_claim_support(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    claim_id: uuid.UUID,
    provider: ModelProvider,
    actor: str = "user",
) -> EvidenceVerificationResult:
    """Ask the verifier agent for source-level support proposals for one claim.

    A previous batch of ``PROPOSED`` assessments for the claim is marked
    ``SUPERSEDED`` once a new batch is validated. Accepted/rejected assessments remain
    immutable history. Missing assessments for a supplied citation are stored as
    conservative ``INCONCLUSIVE`` proposals rather than silently dropped.
    """

    claim = _get_claim(session, workspace_id, claim_id)
    rows = session.execute(
        select(Citation, Source)
        .join(Source, Source.id == Citation.source_id)
        .where(
            Citation.workspace_id == workspace_id,
            Citation.claim_id == claim.id,
            Source.workspace_id == workspace_id,
            Source.research_id == claim.research_id,
        )
        .order_by(Citation.created_at.asc(), Source.id.asc())
    ).all()
    if not rows:
        raise DomainValidationError(
            "The claim has no citations to assess.", code="claim_has_no_citations"
        )
    if len(rows) > 20:
        raise DomainValidationError(
            "A claim can have at most 20 cited sources per verification run.",
            code="too_many_citations",
        )
    citation_context: list[dict[str, Any]] = []
    by_key: dict[str, tuple[Citation, Source]] = {}
    for index, (citation, source) in enumerate(rows, start=1):
        key = f"S{index}"
        by_key[key] = (citation, source)
        citation_context.append(
            {
                "source_key": key,
                "title": source.title,
                "authors": [
                    item.get("name") for item in source.authors or [] if isinstance(item, dict)
                ][:5],
                "publication_year": source.publication_year,
                "venue": source.venue,
                "doi": source.doi,
                "abstract": (source.abstract or "")[:2_500] or None,
                "citation_locator": citation.locator,
                "citation_quoted_text": citation.quoted_text,
                "source_verification_status": source.verification_status.value,
            }
        )
    inputs = {
        "claim": {
            "statement": claim.statement,
            "claim_type": claim.claim_type.value,
            "origin": claim.origin.value,
            "evidence_required": claim.evidence_required,
        },
        "citations": citation_context,
        "instructions": [
            "Assess each citation against the claim statement using only supplied text.",
            "A source abstract that is silent or tangential must be INCONCLUSIVE.",
            "Use only supplied source keys; do not invent a citation or a quote.",
            "The claim is a candidate claim, not an established fact; do not judge whether it is true in general.",
        ],
    }
    runtime = AgentRuntime(
        provider,
        prompts={AgentRole.EVIDENCE_VERIFIER: EVIDENCE_VERIFIER_PROMPT},
    )
    result = await runtime.run(
        session,
        workspace_id=workspace_id,
        research_id=claim.research_id,
        task_id=None,
        role=AgentRole.EVIDENCE_VERIFIER,
        inputs=inputs,
        output_schema=EvidenceVerificationOutput,
        input_refs={
            "claim_id": str(claim.id),
            "source_keys": sorted(by_key),
            "task": "claim_support_assessment",
        },
    )
    drafts = list(result.data.assessments)
    keys = [draft.source_key for draft in drafts]
    if len(keys) != len(set(keys)):
        raise DomainValidationError(
            "The verifier returned duplicate source assessments.", code="duplicate_source_key"
        )
    unknown = set(keys) - set(by_key)
    if unknown:
        raise DomainValidationError(
            "The verifier referenced an unknown source key.",
            code="unknown_source_key",
            details={"unknown_source_keys": sorted(unknown)},
        )
    by_draft = {draft.source_key: draft for draft in drafts}

    # Only supersede proposals after the new batch has passed key/duplicate validation.
    session.execute(
        update(ClaimSupportAssessment)
        .where(
            ClaimSupportAssessment.workspace_id == workspace_id,
            ClaimSupportAssessment.claim_id == claim.id,
            ClaimSupportAssessment.review_status == SupportReviewStatus.PROPOSED,
        )
        .values(review_status=SupportReviewStatus.SUPERSEDED, updated_at=utcnow())
    )

    created: list[ClaimSupportAssessment] = []
    for key, (citation, source) in by_key.items():
        draft = by_draft.get(key)
        if draft is None:
            verdict = SupportVerdict.INCONCLUSIVE
            confidence: float | None = None
            rationale = "The verifier did not return an assessment for this citation."
            excerpt: str | None = None
            excerpt_verified: bool | None = None
        else:
            verdict = SupportVerdict(draft.verdict)
            confidence = float(draft.confidence)
            rationale = draft.rationale
            excerpt = None
            excerpt_verified = None
            if draft.excerpt:
                source_text = _provided_source_text(source, citation)
                if draft.excerpt in source_text:
                    excerpt = draft.excerpt
                    excerpt_verified = True
                else:
                    # Never persist an unverifiable model-invented quote as an excerpt.
                    excerpt_verified = False
        assessment = ClaimSupportAssessment(
            workspace_id=workspace_id,
            research_id=claim.research_id,
            claim_id=claim.id,
            citation_id=citation.id,
            source_id=source.id,
            agent_run_id=result.agent_run_id,
            verdict=verdict,
            confidence=confidence,
            rationale=rationale,
            excerpt=excerpt,
            excerpt_verified=excerpt_verified,
            review_status=SupportReviewStatus.PROPOSED,
            verification_method=VerificationMethod.MODEL_REVIEW,
            provider=provider.provider_name,
            model_id=provider.model_id,
        )
        session.add(assessment)
        created.append(assessment)
    session.flush()
    verdict_counts: dict[str, int] = {}
    for item in created:
        verdict_counts[item.verdict.value] = verdict_counts.get(item.verdict.value, 0) + 1
    record_research_event(
        session,
        research_id=claim.research_id,
        workspace_id=workspace_id,
        event_type=EVENT_EVIDENCE_VERIFICATION_COMPLETED,
        stage=None,
        actor=actor,
        payload={
            "claim_id": str(claim.id),
            "agent_run_id": str(result.agent_run_id),
            "assessment_count": len(created),
            "verdicts": verdict_counts,
        },
    )
    session.commit()
    return EvidenceVerificationResult(
        claim_id=claim.id,
        agent_run_id=result.agent_run_id,
        summary=result.data.summary,
        assessments=[_assessment_read(item) for item in created],
    )


def list_support_assessments(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    claim_id: uuid.UUID,
    include_superseded: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> Page[SupportAssessmentRead]:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")
    _get_claim(session, workspace_id, claim_id)
    filters: list[Any] = [
        ClaimSupportAssessment.workspace_id == workspace_id,
        ClaimSupportAssessment.claim_id == claim_id,
    ]
    if not include_superseded:
        filters.append(ClaimSupportAssessment.review_status != SupportReviewStatus.SUPERSEDED)
    total = int(session.scalar(select(func.count(ClaimSupportAssessment.id)).where(*filters)) or 0)
    rows = session.scalars(
        select(ClaimSupportAssessment)
        .where(*filters)
        .order_by(ClaimSupportAssessment.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=[_assessment_read(item) for item in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def review_support_assessment(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    assessment_id: uuid.UUID,
    reviewer_id: uuid.UUID,
    decision: str,
    note: str | None = None,
) -> SupportAssessmentRead:
    """Accept or reject a model-proposed assessment; never auto-promote claim support."""

    assessment = _get_assessment(session, workspace_id, assessment_id)
    if assessment.review_status != SupportReviewStatus.PROPOSED:
        raise ConflictError(
            "Only PROPOSED assessments can be reviewed.",
            code="assessment_not_reviewable",
        )
    if decision not in {"ACCEPT", "REJECT"}:
        raise DomainValidationError("decision must be ACCEPT or REJECT.")
    assessment.review_status = (
        SupportReviewStatus.ACCEPTED if decision == "ACCEPT" else SupportReviewStatus.REJECTED
    )
    assessment.reviewer_id = reviewer_id
    assessment.reviewed_at = utcnow()
    assessment.review_note = note.strip()[:2_000] if note and note.strip() else None
    assessment.updated_at = utcnow()
    record_research_event(
        session,
        research_id=assessment.research_id,
        workspace_id=workspace_id,
        event_type=EVENT_EVIDENCE_ASSESSMENT_REVIEWED,
        stage=None,
        actor="user",
        payload={
            "assessment_id": str(assessment.id),
            "claim_id": str(assessment.claim_id),
            "decision": decision,
            "verdict": assessment.verdict.value,
            "has_note": assessment.review_note is not None,
        },
    )
    session.commit()
    return _assessment_read(assessment)
