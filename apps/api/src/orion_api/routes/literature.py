"""Literature search, sources, claims, citations, and evidence read routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import SessionDep, get_literature_service
from orion_core.schemas import Page
from orion_literature import evidence as evidence_service
from orion_literature.schemas import (
    ClaimDetail,
    ClaimRead,
    SourceDetail,
    SourceRead,
    SourceSearchRequest,
    SourceSearchResponse,
)
from orion_literature.service import LiteratureService

router = APIRouter(tags=["literature"])


@router.post(
    "/research/{research_id}/sources/search",
    response_model=SourceSearchResponse,
    summary="Search OpenAlex and Crossref for scholarly metadata",
    description=(
        "Retrieves bibliographic metadata only (no full texts), normalises and "
        "deduplicates records, stores new sources as UNVERIFIED, and records a search "
        "event. Provider failures are reported explicitly; no results are fabricated. "
        "Results may come from the process-local TTL cache."
    ),
)
async def search_sources(
    research_id: uuid.UUID,
    payload: SourceSearchRequest,
    principal: CurrentPrincipal,
    session: SessionDep,
    service: Annotated[LiteratureService, Depends(get_literature_service)],
) -> SourceSearchResponse:
    return await service.search(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        request=payload,
        actor="user",
    )


@router.get(
    "/research/{research_id}/sources",
    response_model=Page[SourceRead],
    summary="List stored sources for a research investigation",
)
def list_sources(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    service: Annotated[LiteratureService, Depends(get_literature_service)],
    q: Annotated[
        str | None, Query(max_length=200, description="Optional title/abstract/venue filter")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[SourceRead]:
    return service.list_sources(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
        query=q,
    )


@router.get(
    "/sources",
    response_model=Page[SourceRead],
    summary="List sources across the workspace",
    description="Optionally filter by research; all records remain workspace-scoped.",
)
def list_workspace_sources(
    principal: CurrentPrincipal,
    session: SessionDep,
    service: Annotated[LiteratureService, Depends(get_literature_service)],
    research_id: Annotated[uuid.UUID | None, Query()] = None,
    q: Annotated[
        str | None, Query(max_length=200, description="Optional title/abstract/venue filter")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[SourceRead]:
    return service.list_workspace_sources(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
        query=q,
    )


@router.get(
    "/sources/{source_id}",
    response_model=SourceDetail,
    summary="Get a stored source with citation relationships",
)
def get_source(
    source_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    service: Annotated[LiteratureService, Depends(get_literature_service)],
) -> SourceDetail:
    return service.get_source_detail(
        session, workspace_id=principal.workspace_id, source_id=source_id
    )


@router.get(
    "/research/{research_id}/claims",
    response_model=Page[ClaimRead],
    summary="List claims for a research investigation",
)
def list_claims(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ClaimRead]:
    return evidence_service.list_claims(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/claims/{claim_id}",
    response_model=ClaimDetail,
    summary="Get a claim with citations and evidence records",
)
def get_claim(
    claim_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ClaimDetail:
    return evidence_service.get_claim_detail(
        session, workspace_id=principal.workspace_id, claim_id=claim_id
    )
