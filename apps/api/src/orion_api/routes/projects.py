"""Project CRUD routes. Authentication and workspace scoping are mandatory."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import SessionDep
from orion_core.domain.enums import ProjectStatus
from orion_core.schemas import Page
from orion_research import projects as project_service
from orion_research.schemas import ProjectCreate, ProjectRead, ProjectUpdate

router = APIRouter(tags=["projects"])


@router.post(
    "/projects",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a research project",
)
def create_project(
    payload: ProjectCreate,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ProjectRead:
    return project_service.create_project(
        session,
        workspace_id=principal.workspace_id,
        user_id=principal.user_id,
        data=payload,
    )


@router.get(
    "/projects",
    response_model=Page[ProjectRead],
    summary="List research projects in the authenticated workspace",
)
def list_projects(
    principal: CurrentPrincipal,
    session: SessionDep,
    status_filter: Annotated[
        ProjectStatus | None, Query(alias="status", description="Filter by project status")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ProjectRead]:
    return project_service.list_projects(
        session,
        principal.workspace_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/projects/{project_id}",
    response_model=ProjectRead,
    summary="Get a research project",
)
def get_project(
    project_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ProjectRead:
    return project_service.get_project(session, principal.workspace_id, project_id)


@router.patch(
    "/projects/{project_id}",
    response_model=ProjectRead,
    summary="Update a research project",
)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ProjectRead:
    return project_service.update_project(
        session,
        workspace_id=principal.workspace_id,
        project_id=project_id,
        data=payload,
    )


@router.delete(
    "/projects/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an empty project",
    description=(
        "Deletes a project only when it has no research. Projects with research must be "
        "archived so experiment history is preserved."
    ),
)
def delete_project(
    project_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> Response:
    project_service.delete_project(
        session,
        workspace_id=principal.workspace_id,
        project_id=project_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
