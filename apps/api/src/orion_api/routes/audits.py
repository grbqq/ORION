"""Deterministic audit routes with optional source metadata verification."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import ArtifactStoreDep, LiteratureServiceDep, SessionDep
from orion_auditor import AuditRecordRead, list_audits, run_audit
from orion_core.schemas import Page

router = APIRouter(tags=["audit"])


@router.post(
    "/research/{research_id}/audit",
    response_model=AuditRecordRead,
    status_code=status.HTTP_201_CREATED,
    summary="Run deterministic audit checks and source metadata verification",
    description=(
        "Runs the deterministic audit. Sources with a DOI are verified against the "
        "configured scholarly metadata providers. Model review is not invoked here; the "
        "workflow runs the auditor agent as an explicitly labelled advisory step."
    ),
)
async def run_research_audit(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    store: ArtifactStoreDep,
    literature_service: LiteratureServiceDep,
) -> AuditRecordRead:
    return await run_audit(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        store=store,
        literature_service=literature_service,
        actor="user",
        commit=True,
    )


@router.get(
    "/research/{research_id}/audits",
    response_model=Page[AuditRecordRead],
    summary="List audit records for a research investigation",
)
def list_research_audits(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[AuditRecordRead]:
    return list_audits(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
    )
