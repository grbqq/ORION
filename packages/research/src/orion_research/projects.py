"""Research project management service.

All reads and writes are scoped by the authenticated workspace. Deleting a project
that contains research is refused so experiment history is never silently destroyed.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orion_core.domain.enums import ProjectStatus, ResearchStatus
from orion_core.domain.state_machines import validate_project_transition
from orion_core.errors import ConflictError, NotFoundError
from orion_core.schemas import Page
from orion_core.time import utcnow
from orion_infrastructure.database.models import Research, ResearchProject
from orion_research.pagination import validate_pagination
from orion_research.schemas import ProjectCreate, ProjectRead, ProjectUpdate

_ACTIVE_RESEARCH_EXCLUDED = (ResearchStatus.COMPLETED, ResearchStatus.CANCELLED)


def _count_research(session: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> int:
    count = session.scalar(
        select(func.count(Research.id)).where(
            Research.workspace_id == workspace_id,
            Research.project_id == project_id,
        )
    )
    return int(count or 0)


def _to_read(project: ResearchProject, research_count: int) -> ProjectRead:
    return ProjectRead.model_validate(project).model_copy(update={"research_count": research_count})


def _get_project(
    session: Session, workspace_id: uuid.UUID, project_id: uuid.UUID
) -> ResearchProject:
    project = session.scalar(
        select(ResearchProject).where(
            ResearchProject.id == project_id,
            ResearchProject.workspace_id == workspace_id,
        )
    )
    if project is None:
        raise NotFoundError("Project not found.")
    return project


def get_project(session: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> ProjectRead:
    project = _get_project(session, workspace_id, project_id)
    return _to_read(project, _count_research(session, workspace_id, project_id))


def list_projects(
    session: Session,
    workspace_id: uuid.UUID,
    *,
    status: ProjectStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> Page[ProjectRead]:
    validate_pagination(limit, offset)
    filters: list[Any] = [ResearchProject.workspace_id == workspace_id]
    if status is not None:
        filters.append(ResearchProject.status == status)
    total = int(session.scalar(select(func.count(ResearchProject.id)).where(*filters)) or 0)
    counts = (
        select(Research.project_id, func.count(Research.id).label("research_count"))
        .where(Research.workspace_id == workspace_id)
        .group_by(Research.project_id)
        .subquery()
    )
    rows = session.execute(
        select(ResearchProject, func.coalesce(counts.c.research_count, 0))
        .outerjoin(counts, counts.c.project_id == ResearchProject.id)
        .where(*filters)
        .order_by(ResearchProject.updated_at.desc(), ResearchProject.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [_to_read(project, int(count or 0)) for project, count in rows]
    return Page(items=items, total=total, limit=limit, offset=offset)


def create_project(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    data: ProjectCreate,
) -> ProjectRead:
    project = ResearchProject(
        workspace_id=workspace_id,
        title=data.title,
        description=data.description,
        status=ProjectStatus.DRAFT,
        created_by_id=user_id,
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return _to_read(project, 0)


def _active_research_count(session: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> int:
    count = session.scalar(
        select(func.count(Research.id)).where(
            Research.workspace_id == workspace_id,
            Research.project_id == project_id,
            Research.status.notin_(_ACTIVE_RESEARCH_EXCLUDED),
        )
    )
    return int(count or 0)


def update_project(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    data: ProjectUpdate,
) -> ProjectRead:
    project = _get_project(session, workspace_id, project_id)
    if project.status == ProjectStatus.ARCHIVED:
        raise ConflictError(
            "Archived projects are read-only.",
            code="project_archived",
        )
    fields = data.model_fields_set
    if "title" in fields and data.title is not None:
        project.title = data.title
    if "description" in fields:
        project.description = data.description
    if data.status is not None and data.status != project.status:
        validate_project_transition(project.status, data.status)
        if data.status in (ProjectStatus.ARCHIVED, ProjectStatus.COMPLETED):
            active = _active_research_count(session, workspace_id, project_id)
            if active > 0:
                raise ConflictError(
                    "The project still has non-terminal research and cannot be closed.",
                    code="project_has_active_research",
                    details={
                        "active_research_count": active,
                        "requested_status": data.status.value,
                    },
                )
        project.status = data.status
        project.updated_at = utcnow()
    project.updated_at = utcnow()
    session.commit()
    session.refresh(project)
    return _to_read(project, _count_research(session, workspace_id, project_id))


def delete_project(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
) -> None:
    project = _get_project(session, workspace_id, project_id)
    research_count = _count_research(session, workspace_id, project_id)
    if research_count > 0:
        raise ConflictError(
            "A project with research cannot be deleted. Archive it instead.",
            code="project_has_research",
            details={"research_count": research_count},
        )
    session.delete(project)
    session.commit()


def project_status_for_new_research(
    session: Session, *, workspace_id: uuid.UUID, project: ResearchProject
) -> None:
    """Activate a draft project when its first research is created.

    The caller is responsible for the transaction and event. Shared with the research
    service so the project lifecycle rule lives in one place.
    """

    if project.status == ProjectStatus.DRAFT:
        validate_project_transition(project.status, ProjectStatus.ACTIVE)
        project.status = ProjectStatus.ACTIVE
        project.updated_at = utcnow()
    elif project.status in (ProjectStatus.ARCHIVED, ProjectStatus.COMPLETED):
        raise ConflictError(
            "Research cannot be added to an archived or completed project.",
            code="project_not_editable",
        )
