"""Research creation and read routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import SessionDep
from orion_core.schemas import Page
from orion_research import research as research_service
from orion_research.schemas import (
    ResearchCreate,
    ResearchEventRead,
    ResearchRead,
    ResearchTaskRead,
)

router = APIRouter(tags=["research"])


@router.post(
    "/projects/{project_id}/research",
    response_model=ResearchRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a research investigation under a project",
)
def create_research(
    project_id: uuid.UUID,
    payload: ResearchCreate,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ResearchRead:
    return research_service.create_research(
        session,
        workspace_id=principal.workspace_id,
        user_id=principal.user_id,
        project_id=project_id,
        data=payload,
    )


@router.get(
    "/projects/{project_id}/research",
    response_model=Page[ResearchRead],
    summary="List research investigations in a project",
)
def list_research(
    project_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ResearchRead]:
    return research_service.list_research(
        session,
        workspace_id=principal.workspace_id,
        project_id=project_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/research/{research_id}",
    response_model=ResearchRead,
    summary="Get a research investigation with its primary question",
)
def get_research(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ResearchRead:
    return research_service.get_research(session, principal.workspace_id, research_id)


@router.get(
    "/research/{research_id}/tasks",
    response_model=Page[ResearchTaskRead],
    summary="List research tasks",
)
def list_research_tasks(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ResearchTaskRead]:
    return research_service.list_tasks(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/research/{research_id}/events",
    response_model=Page[ResearchEventRead],
    summary="List the research event timeline",
)
def list_research_events(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ResearchEventRead]:
    return research_service.list_events(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
    )
