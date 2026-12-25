"""Research management service: questions, lifecycle creation, tasks, and events."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orion_core.domain.enums import ProjectStatus, ResearchStage, ResearchStatus
from orion_core.domain.state_machines import validate_research_transition
from orion_core.errors import ConflictError, NotFoundError
from orion_core.schemas import Page
from orion_core.time import utcnow
from orion_infrastructure.database.models import (
    ProviderConfiguration,
    Research,
    ResearchEvent,
    ResearchProject,
    ResearchQuestion,
    ResearchTask,
)
from orion_research.events import (
    EVENT_RESEARCH_CREATED,
    EVENT_RESEARCH_STATUS_CHANGED,
    record_research_event,
)
from orion_research.pagination import validate_pagination
from orion_research.projects import project_status_for_new_research
from orion_research.schemas import (
    ResearchCreate,
    ResearchEventRead,
    ResearchRead,
    ResearchTaskRead,
)


def _title_from_question(question: str) -> str:
    if len(question) <= 300:
        return question
    return f"{question[:296].rstrip()}..."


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


def get_research_record(
    session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID
) -> Research:
    research = session.scalar(
        select(Research).where(
            Research.id == research_id,
            Research.workspace_id == workspace_id,
        )
    )
    if research is None:
        raise NotFoundError("Research not found.")
    return research


def get_primary_question(
    session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID
) -> ResearchQuestion:
    question = session.scalar(
        select(ResearchQuestion).where(
            ResearchQuestion.research_id == research_id,
            ResearchQuestion.workspace_id == workspace_id,
            ResearchQuestion.is_primary.is_(True),
        )
    )
    if question is None:
        raise NotFoundError("Research question not found.")
    return question


def _to_read(research: Research, question: ResearchQuestion) -> ResearchRead:
    return ResearchRead(
        id=research.id,
        project_id=research.project_id,
        title=research.title,
        status=research.status,
        stage=research.stage,
        question=question.question,
        objectives=list(question.objectives),
        pause_requested=research.pause_requested,
        cancel_requested=research.cancel_requested,
        analysis_summary=research.analysis_summary,
        error_message=research.error_message,
        provider_configuration_id=research.provider_configuration_id,
        created_at=research.created_at,
        updated_at=research.updated_at,
        started_at=research.started_at,
        completed_at=research.completed_at,
    )


def create_research(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    project_id: uuid.UUID,
    data: ResearchCreate,
) -> ResearchRead:
    project = _get_project(session, workspace_id, project_id)
    project_status_for_new_research(session, workspace_id=workspace_id, project=project)
    title = data.title or _title_from_question(data.question)
    provider_configuration_id = session.scalar(
        select(ProviderConfiguration.id).where(
            ProviderConfiguration.workspace_id == workspace_id,
            ProviderConfiguration.is_default.is_(True),
        )
    )
    research = Research(
        workspace_id=workspace_id,
        project_id=project.id,
        title=title,
        status=ResearchStatus.DRAFT,
        stage=ResearchStage.CREATED,
        provider_configuration_id=provider_configuration_id,
        created_by_id=user_id,
        pause_requested=False,
        cancel_requested=False,
    )
    session.add(research)
    session.flush()
    question = ResearchQuestion(
        workspace_id=workspace_id,
        research_id=research.id,
        question=data.question,
        objectives=list(data.objectives),
        is_primary=True,
    )
    session.add(question)
    record_research_event(
        session,
        research_id=research.id,
        workspace_id=workspace_id,
        event_type=EVENT_RESEARCH_CREATED,
        stage=ResearchStage.CREATED,
        actor="user",
        payload={
            "title": title,
            "question": data.question,
            "objectives": list(data.objectives),
            "project_status": project.status.value,
        },
    )
    project.updated_at = utcnow()
    session.commit()
    session.refresh(research)
    session.refresh(question)
    return _to_read(research, question)


def get_research(session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID) -> ResearchRead:
    research = get_research_record(session, workspace_id, research_id)
    question = get_primary_question(session, workspace_id, research_id)
    return _to_read(research, question)


def list_research(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> Page[ResearchRead]:
    validate_pagination(limit, offset)
    _get_project(session, workspace_id, project_id)
    filters: list[Any] = [
        Research.workspace_id == workspace_id,
        Research.project_id == project_id,
    ]
    total = int(session.scalar(select(func.count(Research.id)).where(*filters)) or 0)
    rows = session.execute(
        select(Research, ResearchQuestion)
        .join(
            ResearchQuestion,
            (ResearchQuestion.research_id == Research.id) & (ResearchQuestion.is_primary.is_(True)),
        )
        .where(*filters)
        .order_by(Research.updated_at.desc(), Research.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [_to_read(research, question) for research, question in rows]
    return Page(items=items, total=total, limit=limit, offset=offset)


def list_tasks(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> Page[ResearchTaskRead]:
    validate_pagination(limit, offset)
    get_research_record(session, workspace_id, research_id)
    total = int(
        session.scalar(
            select(func.count(ResearchTask.id)).where(
                ResearchTask.workspace_id == workspace_id,
                ResearchTask.research_id == research_id,
            )
        )
        or 0
    )
    tasks = session.scalars(
        select(ResearchTask)
        .where(
            ResearchTask.workspace_id == workspace_id,
            ResearchTask.research_id == research_id,
        )
        .order_by(ResearchTask.order_index.asc(), ResearchTask.created_at.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=[ResearchTaskRead.model_validate(task) for task in tasks],
        total=total,
        limit=limit,
        offset=offset,
    )


def list_events(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> Page[ResearchEventRead]:
    validate_pagination(limit, offset)
    get_research_record(session, workspace_id, research_id)
    total = int(
        session.scalar(
            select(func.count(ResearchEvent.id)).where(
                ResearchEvent.workspace_id == workspace_id,
                ResearchEvent.research_id == research_id,
            )
        )
        or 0
    )
    events = session.scalars(
        select(ResearchEvent)
        .where(
            ResearchEvent.workspace_id == workspace_id,
            ResearchEvent.research_id == research_id,
        )
        .order_by(ResearchEvent.created_at.asc(), ResearchEvent.id.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=[ResearchEventRead.model_validate(event) for event in events],
        total=total,
        limit=limit,
        offset=offset,
    )


def transition_research_status(
    session: Session,
    *,
    research: Research,
    target: ResearchStatus,
    actor: str = "system",
    stage: ResearchStage | None = None,
    payload: dict[str, Any] | None = None,
    commit: bool = True,
) -> Research:
    """Apply a validated research status transition and record an event."""

    previous = research.status
    validate_research_transition(previous, target)
    research.status = target
    research.updated_at = utcnow()
    if target == ResearchStatus.RUNNING and research.started_at is None:
        research.started_at = utcnow()
    if target == ResearchStatus.COMPLETED:
        research.completed_at = utcnow()
    if target == ResearchStatus.CANCELLED:
        research.cancel_requested = True
    if stage is not None:
        research.stage = stage
    event_payload: dict[str, Any] = {
        "previous_status": previous.value,
        "new_status": target.value,
    }
    if payload:
        event_payload.update(payload)
    record_research_event(
        session,
        research_id=research.id,
        workspace_id=research.workspace_id,
        event_type=EVENT_RESEARCH_STATUS_CHANGED,
        stage=research.stage,
        actor=actor,
        payload=event_payload,
    )
    if commit:
        session.commit()
    return research


def require_editable_project(project: ResearchProject) -> None:
    if project.status in (ProjectStatus.ARCHIVED, ProjectStatus.COMPLETED):
        raise ConflictError(
            "The project is archived or completed and cannot be modified.",
            code="project_not_editable",
        )
