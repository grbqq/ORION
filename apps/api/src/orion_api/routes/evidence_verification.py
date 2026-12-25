"""Evidence verification 2.0: source-level support assessment and human review."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import ProviderFactoryDep, SessionDep
from orion_auditor.evidence_verification import (
    list_support_assessments,
    review_support_assessment,
    verify_claim_support,
)
from orion_auditor.schemas import (
    EvidenceVerificationResult,
    SupportAssessmentRead,
    SupportAssessmentReviewRequest,
)
from orion_core.schemas import Page

router = APIRouter(tags=["evidence"])


@router.post(
    "/claims/{claim_id}/evidence-verification",
    response_model=EvidenceVerificationResult,
    status_code=status.HTTP_201_CREATED,
    summary="Ask the evidence verifier to assess source support for a claim",
    description=(
        "Runs the dedicated EVIDENCE_VERIFIER agent over each cited source and the "
        "supplied abstract/text. Proposals are advisory (`MODEL_REVIEW`) and are stored "
        "as PROPOSED assessments; they never automatically change claim support. Model "
        "quotes are retained only when they occur verbatim in the supplied source text."
    ),
)
async def verify_evidence(
    claim_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    provider_factory: ProviderFactoryDep,
) -> EvidenceVerificationResult:
    provider = provider_factory(session, principal.workspace_id)
    try:
        return await verify_claim_support(
            session,
            workspace_id=principal.workspace_id,
            claim_id=claim_id,
            provider=provider,
            actor="user",
        )
    finally:
        await provider.aclose()


@router.get(
    "/claims/{claim_id}/support-assessments",
    response_model=Page[SupportAssessmentRead],
    summary="List source-level support assessments for a claim",
)
def list_evidence_assessments(
    claim_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    include_superseded: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[SupportAssessmentRead]:
    return list_support_assessments(
        session,
        workspace_id=principal.workspace_id,
        claim_id=claim_id,
        include_superseded=include_superseded,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/support-assessments/{assessment_id}/review",
    response_model=SupportAssessmentRead,
    summary="Accept or reject a proposed support assessment",
    description=(
        "Records a human review decision. Accepting an assessment does not automatically "
        "rewrite the claim's support_status; the assessment remains a separate, "
        "inspectable semantic review record."
    ),
)
def review_evidence_assessment(
    assessment_id: uuid.UUID,
    payload: SupportAssessmentReviewRequest,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> SupportAssessmentRead:
    return review_support_assessment(
        session,
        workspace_id=principal.workspace_id,
        assessment_id=assessment_id,
        reviewer_id=principal.user_id,
        decision=payload.decision,
        note=payload.note,
    )
