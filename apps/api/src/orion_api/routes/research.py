"""Research creation and read routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import SessionDep, SettingsDep
from orion_core.domain.enums import ExperimentStatus, ResearchStage, ResearchStatus
from orion_core.errors import ConflictError
from orion_core.events import (
    EVENT_WORKFLOW_CANCEL_REQUESTED,
    EVENT_WORKFLOW_CANCELLED,
    EVENT_WORKFLOW_PAUSE_REQUESTED,
)
from orion_core.schemas import Page
from orion_core.time import utcnow
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import Experiment
from orion_research import research as research_service
from orion_research.jobs import enqueue_workflow_job, list_workflow_jobs
from orion_research.schemas import (
    ResearchCreate,
    ResearchEventRead,
    ResearchRead,
    ResearchTaskRead,
    WorkflowJobRead,
)
from orion_research.streaming import research_event_stream, validate_event_cursor
from orion_research.workflow import phase_for_stage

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


def _pending_experiment_count(
    session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID
) -> int:
    return int(
        session.scalar(
            select(func.count(Experiment.id)).where(
                Experiment.workspace_id == workspace_id,
                Experiment.research_id == research_id,
                Experiment.status == ExperimentStatus.PROPOSED,
            )
        )
        or 0
    )


@router.get(
    "/research/{research_id}/events/stream",
    summary="Stream new research events over Server-Sent Events",
    description=(
        "Authenticated SSE stream of append-only research events. Use `after=<event_id>` "
        "with the newest event from the REST timeline to receive only newer events. The "
        "stream ends when the research reaches COMPLETED, FAILED, or CANCELLED. Browser "
        "clients must use fetch/streaming with an Authorization header (EventSource cannot "
        "set that header)."
    ),
    responses={
        200: {"content": {"text/event-stream": {}}},
    },
)
def stream_research_events(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    request: Request,
    session: SessionDep,
    after: Annotated[uuid.UUID | None, Query(description="Last received event id")] = None,
) -> StreamingResponse:
    # Validate scope and cursor before opening the streaming response.
    research_service.get_research(session, principal.workspace_id, research_id)
    validate_event_cursor(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        after_event_id=after,
    )
    database = request.app.state.database
    stream = research_event_stream(
        database.session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        after_event_id=after,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/research/{research_id}/jobs",
    response_model=Page[WorkflowJobRead],
    summary="List durable workflow jobs for a research",
)
def list_research_jobs(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[WorkflowJobRead]:
    return list_workflow_jobs(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/research/{research_id}/start",
    response_model=ResearchRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start the research workflow",
)
def start_research(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    settings: SettingsDep,
) -> ResearchRead:
    research = research_service.get_research_record(session, principal.workspace_id, research_id)
    if research.status not in {
        ResearchStatus.DRAFT,
        ResearchStatus.FAILED,
        ResearchStatus.PLANNED,
    }:
        raise ConflictError(
            "Only draft, planned, or failed research can be started.",
            code="research_not_startable",
        )
    phase = (
        phase_for_stage(research.stage) if research.status == ResearchStatus.FAILED else "initial"
    )
    if research.status != ResearchStatus.PLANNED:
        research_service.transition_research_status(
            session, research=research, target=ResearchStatus.PLANNED, actor="user", commit=False
        )
    research_service.transition_research_status(
        session,
        research=research,
        target=ResearchStatus.RUNNING,
        actor="user",
        stage=ResearchStage.PLANNING if phase == "initial" else research.stage,
        commit=False,
    )
    research.pause_requested = False
    research.cancel_requested = False
    research.error_message = None
    research.updated_at = utcnow()
    enqueue_workflow_job(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        phase=phase,
        max_attempts=settings.workflow_job_max_attempts,
        actor="user",
    )
    session.commit()
    return research_service.get_research(session, principal.workspace_id, research_id)


@router.post(
    "/research/{research_id}/pause",
    response_model=ResearchRead,
    summary="Request a checkpoint pause",
)
def pause_research(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ResearchRead:
    research = research_service.get_research_record(session, principal.workspace_id, research_id)
    if research.status == ResearchStatus.PAUSED:
        return research_service.get_research(session, principal.workspace_id, research_id)
    if research.status != ResearchStatus.RUNNING:
        raise ConflictError(
            "Only a running research workflow can be paused.", code="research_not_running"
        )
    research.pause_requested = True
    research.updated_at = utcnow()
    record_research_event(
        session,
        research_id=research_id,
        workspace_id=principal.workspace_id,
        event_type=EVENT_WORKFLOW_PAUSE_REQUESTED,
        stage=research.stage,
        actor="user",
        payload={"stage": research.stage.value},
    )
    session.commit()
    return research_service.get_research(session, principal.workspace_id, research_id)


@router.post(
    "/research/{research_id}/resume",
    response_model=ResearchRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Resume a paused research workflow",
)
def resume_research(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    settings: SettingsDep,
) -> ResearchRead:
    research = research_service.get_research_record(session, principal.workspace_id, research_id)
    if research.status != ResearchStatus.PAUSED:
        raise ConflictError(
            "Only a paused research workflow can be resumed.", code="research_not_paused"
        )
    phase = phase_for_stage(research.stage)
    research_service.transition_research_status(
        session, research=research, target=ResearchStatus.RUNNING, actor="user", commit=False
    )
    research.pause_requested = False
    research.error_message = None
    research.updated_at = utcnow()
    enqueue_workflow_job(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        phase=phase,
        max_attempts=settings.workflow_job_max_attempts,
        actor="user",
    )
    session.commit()
    return research_service.get_research(session, principal.workspace_id, research_id)


@router.post(
    "/research/{research_id}/cancel",
    response_model=ResearchRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Cancel a research workflow",
)
def cancel_research(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ResearchRead:
    research = research_service.get_research_record(session, principal.workspace_id, research_id)
    if research.status in {ResearchStatus.COMPLETED, ResearchStatus.CANCELLED}:
        raise ConflictError(
            "Completed or already cancelled research cannot be cancelled.",
            code="research_not_cancellable",
        )
    if research.status == ResearchStatus.RUNNING:
        research.cancel_requested = True
        research.updated_at = utcnow()
        record_research_event(
            session,
            research_id=research_id,
            workspace_id=principal.workspace_id,
            event_type=EVENT_WORKFLOW_CANCEL_REQUESTED,
            stage=research.stage,
            actor="user",
            payload={"stage": research.stage.value},
        )
        session.commit()
        return research_service.get_research(session, principal.workspace_id, research_id)
    research_service.transition_research_status(
        session, research=research, target=ResearchStatus.CANCELLED, actor="user", commit=False
    )
    research.cancel_requested = True
    research.pause_requested = False
    research.updated_at = utcnow()
    record_research_event(
        session,
        research_id=research_id,
        workspace_id=principal.workspace_id,
        event_type=EVENT_WORKFLOW_CANCELLED,
        stage=research.stage,
        actor="user",
        payload={"previous_status": "cancelled"},
    )
    session.commit()
    return research_service.get_research(session, principal.workspace_id, research_id)


@router.post(
    "/research/{research_id}/continue",
    response_model=ResearchRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Continue after human review of proposed experiments",
)
def continue_research(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    settings: SettingsDep,
) -> ResearchRead:
    research = research_service.get_research_record(session, principal.workspace_id, research_id)
    if research.status != ResearchStatus.REVIEWING:
        raise ConflictError(
            "Research can only continue from the review stage.",
            code="research_not_reviewing",
        )
    pending = _pending_experiment_count(session, principal.workspace_id, research_id)
    if pending:
        raise ConflictError(
            "Proposed experiments must be approved or rejected before continuing.",
            code="pending_experiment_review",
            details={"pending_experiments": pending},
        )
    research_service.transition_research_status(
        session,
        research=research,
        target=ResearchStatus.RUNNING,
        actor="user",
        stage=ResearchStage.EXPERIMENT_EXECUTION,
        commit=False,
    )
    research.updated_at = utcnow()
    enqueue_workflow_job(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        phase="continue",
        max_attempts=settings.workflow_job_max_attempts,
        actor="user",
    )
    session.commit()
    return research_service.get_research(session, principal.workspace_id, research_id)
