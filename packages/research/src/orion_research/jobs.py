"""Durable workflow job queue operations.

Jobs are persisted before execution. A worker claims a job with a lease, renews it while
working, and either finishes it or leaves it to be reclaimed after lease expiry. The
queue is intentionally PostgreSQL-friendly (``FOR UPDATE SKIP LOCKED``) and also works
with SQLite for local use and tests; on SQLite a single worker per process/database is
recommended.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from orion_core.domain.enums import (
    ResearchStatus,
    TaskStatus,
    WorkflowJobStatus,
    WorkflowPhase,
)
from orion_core.errors import ConflictError, DomainValidationError, NotFoundError
from orion_core.events import (
    EVENT_WORKFLOW_FAILED,
    EVENT_WORKFLOW_JOB_CANCELLED,
    EVENT_WORKFLOW_JOB_CLAIMED,
    EVENT_WORKFLOW_JOB_COMPLETED,
    EVENT_WORKFLOW_JOB_ENQUEUED,
    EVENT_WORKFLOW_JOB_FAILED,
    EVENT_WORKFLOW_JOB_RECLAIMED,
    EVENT_WORKFLOW_JOB_REQUEUED,
)
from orion_core.schemas import Page
from orion_core.security import redact_text
from orion_core.time import utcnow
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import Research, ResearchTask, WorkflowJob
from orion_research.pagination import validate_pagination
from orion_research.research import get_research_record
from orion_research.schemas import WorkflowJobRead

_ACTIVE_STATUSES = (WorkflowJobStatus.QUEUED, WorkflowJobStatus.RUNNING)
_TERMINAL_STATUSES = {
    WorkflowJobStatus.SUCCEEDED,
    WorkflowJobStatus.FAILED,
    WorkflowJobStatus.CANCELLED,
}


def _phase(value: str | WorkflowPhase) -> WorkflowPhase:
    try:
        return value if isinstance(value, WorkflowPhase) else WorkflowPhase(value)
    except ValueError as exc:
        raise DomainValidationError("Workflow phase must be 'initial' or 'continue'.") from exc


def _job_event(
    session: Session,
    *,
    job: WorkflowJob,
    event_type: str,
    actor: str,
    payload: dict[str, Any] | None = None,
) -> None:
    record_research_event(
        session,
        research_id=job.research_id,
        workspace_id=job.workspace_id,
        event_type=event_type,
        stage=None,
        actor=actor[:80],
        payload={
            "job_id": str(job.id),
            "phase": job.phase.value if hasattr(job.phase, "value") else str(job.phase),
            "status": job.status.value if hasattr(job.status, "value") else str(job.status),
            "attempts": job.attempts,
            **(payload or {}),
        },
    )


def enqueue_workflow_job(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    phase: str | WorkflowPhase,
    max_attempts: int = 3,
    available_at: datetime | None = None,
    actor: str = "user",
) -> WorkflowJob:
    """Create (or return the existing) active job for a research phase.

    The caller is responsible for committing the surrounding transaction. A partial
    unique index in the database also prevents two active jobs for the same phase.
    """

    resolved_phase = _phase(phase)
    if max_attempts < 1 or max_attempts > 10:
        raise DomainValidationError("max_attempts must be between 1 and 10.")
    research = session.scalar(
        select(Research).where(Research.id == research_id, Research.workspace_id == workspace_id)
    )
    if research is None:
        raise NotFoundError("Research not found.")
    if research.status != ResearchStatus.RUNNING:
        raise ConflictError(
            "Workflow jobs can only be enqueued for a running research.",
            code="research_not_running",
        )
    existing = session.scalar(
        select(WorkflowJob).where(
            WorkflowJob.workspace_id == workspace_id,
            WorkflowJob.research_id == research_id,
            WorkflowJob.phase == resolved_phase,
            WorkflowJob.status.in_(_ACTIVE_STATUSES),
        )
    )
    if existing is not None:
        return existing
    job = WorkflowJob(
        workspace_id=workspace_id,
        research_id=research_id,
        phase=resolved_phase,
        status=WorkflowJobStatus.QUEUED,
        attempts=0,
        max_attempts=max_attempts,
        available_at=available_at or utcnow(),
    )
    session.add(job)
    session.flush()
    _job_event(session, job=job, event_type=EVENT_WORKFLOW_JOB_ENQUEUED, actor=actor)
    return job


def claim_next_job(
    session: Session,
    *,
    worker_id: str,
    lease_seconds: int,
    now: datetime | None = None,
) -> WorkflowJob | None:
    """Atomically claim the next queued or lease-expired job."""

    if not worker_id or len(worker_id) > 128:
        raise DomainValidationError("worker_id must be 1-128 characters.")
    if lease_seconds < 1:
        raise DomainValidationError("lease_seconds must be positive.")
    at = now or utcnow()
    filters = or_(
        and_(
            WorkflowJob.status == WorkflowJobStatus.QUEUED,
            WorkflowJob.available_at <= at,
        ),
        and_(
            WorkflowJob.status == WorkflowJobStatus.RUNNING,
            or_(
                WorkflowJob.lease_expires_at.is_(None),
                WorkflowJob.lease_expires_at < at,
            ),
        ),
    )
    query = (
        select(WorkflowJob)
        .where(filters, WorkflowJob.attempts < WorkflowJob.max_attempts)
        .order_by(WorkflowJob.available_at.asc(), WorkflowJob.created_at.asc())
        .limit(1)
    )
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    job = session.scalar(query)
    if job is None:
        return None
    reclaimed = job.status == WorkflowJobStatus.RUNNING
    job.status = WorkflowJobStatus.RUNNING
    job.attempts += 1
    job.worker_id = worker_id
    job.started_at = at
    job.completed_at = None
    job.lease_expires_at = at + timedelta(seconds=lease_seconds)
    job.available_at = at
    session.flush()
    _job_event(
        session,
        job=job,
        event_type=EVENT_WORKFLOW_JOB_RECLAIMED if reclaimed else EVENT_WORKFLOW_JOB_CLAIMED,
        actor="worker",
        payload={"worker_id": worker_id, "lease_expires_at": job.lease_expires_at.isoformat()},
    )
    session.commit()
    return job


def heartbeat_job(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    lease_seconds: int,
    now: datetime | None = None,
) -> bool:
    """Extend a job lease if this worker still owns a running job."""

    at = now or utcnow()
    result = session.execute(
        update(WorkflowJob)
        .where(
            WorkflowJob.id == job_id,
            WorkflowJob.status == WorkflowJobStatus.RUNNING,
            WorkflowJob.worker_id == worker_id,
        )
        .values(lease_expires_at=at + timedelta(seconds=lease_seconds))
    )
    session.commit()
    return getattr(result, "rowcount", 0) == 1


def finish_job(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    status: WorkflowJobStatus,
    error: str | None = None,
) -> bool:
    """Finish a job owned by this worker. Returns False if ownership was lost."""

    if status not in _TERMINAL_STATUSES:
        raise DomainValidationError("finish_job requires a terminal job status.")
    job = session.scalar(
        select(WorkflowJob).where(
            WorkflowJob.id == job_id,
            WorkflowJob.status == WorkflowJobStatus.RUNNING,
            WorkflowJob.worker_id == worker_id,
        )
    )
    if job is None:
        return False
    safe_error = redact_text(error)[:2_000] if error else None
    job.status = status
    job.completed_at = utcnow()
    job.lease_expires_at = None
    job.last_error = safe_error if status == WorkflowJobStatus.FAILED else None
    session.flush()
    event_type = {
        WorkflowJobStatus.SUCCEEDED: EVENT_WORKFLOW_JOB_COMPLETED,
        WorkflowJobStatus.FAILED: EVENT_WORKFLOW_JOB_FAILED,
        WorkflowJobStatus.CANCELLED: EVENT_WORKFLOW_JOB_CANCELLED,
    }[status]
    _job_event(
        session,
        job=job,
        event_type=event_type,
        actor="worker",
        payload={"worker_id": worker_id, "error": safe_error},
    )
    session.commit()
    return True


def requeue_job(
    session: Session, *, job_id: uuid.UUID, worker_id: str, error: str | None = None
) -> bool:
    """Release a claimed job back to the queue during graceful worker shutdown."""

    job = session.scalar(
        select(WorkflowJob).where(
            WorkflowJob.id == job_id,
            WorkflowJob.status == WorkflowJobStatus.RUNNING,
            WorkflowJob.worker_id == worker_id,
        )
    )
    if job is None:
        return False
    job.status = WorkflowJobStatus.QUEUED
    job.worker_id = None
    job.lease_expires_at = None
    job.available_at = utcnow()
    job.started_at = None
    job.completed_at = None
    job.attempts = max(0, job.attempts - 1)
    job.last_error = redact_text(error)[:2_000] if error else None
    session.flush()
    _job_event(
        session,
        job=job,
        event_type=EVENT_WORKFLOW_JOB_REQUEUED,
        actor="worker",
        payload={"worker_id": worker_id, "reason": "worker_shutdown"},
    )
    session.commit()
    return True


def reap_exhausted_jobs(session: Session, *, now: datetime | None = None) -> int:
    """Fail lease-expired jobs that have no attempts left and fail their research."""

    at = now or utcnow()
    jobs = list(
        session.scalars(
            select(WorkflowJob).where(
                WorkflowJob.status == WorkflowJobStatus.RUNNING,
                or_(
                    WorkflowJob.lease_expires_at.is_(None),
                    WorkflowJob.lease_expires_at < at,
                ),
                WorkflowJob.attempts >= WorkflowJob.max_attempts,
            )
        )
    )
    reaped = 0
    for job in jobs:
        job.status = WorkflowJobStatus.FAILED
        job.completed_at = at
        job.lease_expires_at = None
        job.last_error = "worker lease expired after maximum attempts"
        _job_event(
            session,
            job=job,
            event_type=EVENT_WORKFLOW_JOB_FAILED,
            actor="worker",
            payload={"error": job.last_error, "reason": "lease_expired"},
        )
        research = session.scalar(
            select(Research).where(
                Research.id == job.research_id, Research.workspace_id == job.workspace_id
            )
        )
        if research is not None and research.status == ResearchStatus.RUNNING:
            research.status = ResearchStatus.FAILED
            research.error_message = "Workflow worker lease expired after maximum attempts."
            research.updated_at = at
            tasks = session.scalars(
                select(ResearchTask).where(
                    ResearchTask.workspace_id == job.workspace_id,
                    ResearchTask.research_id == job.research_id,
                    ResearchTask.status == TaskStatus.RUNNING,
                )
            ).all()
            for task in tasks:
                task.status = TaskStatus.FAILED
                task.completed_at = at
                task.result = {"error": "worker_lease_expired"}
            record_research_event(
                session,
                research_id=job.research_id,
                workspace_id=job.workspace_id,
                event_type=EVENT_WORKFLOW_FAILED,
                stage=research.stage,
                actor="worker",
                payload={
                    "reason": "worker_lease_expired",
                    "job_id": str(job.id),
                    "error": research.error_message,
                },
            )
        reaped += 1
    if reaped:
        session.commit()
    return reaped


def list_workflow_jobs(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> Page[WorkflowJobRead]:
    validate_pagination(limit, offset)
    get_research_record(session, workspace_id, research_id)
    filters = (
        WorkflowJob.workspace_id == workspace_id,
        WorkflowJob.research_id == research_id,
    )
    total = int(session.scalar(select(func.count(WorkflowJob.id)).where(*filters)) or 0)
    jobs = list(
        session.scalars(
            select(WorkflowJob)
            .where(*filters)
            .order_by(WorkflowJob.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return Page(
        items=[WorkflowJobRead.model_validate(job) for job in jobs],
        total=total,
        limit=limit,
        offset=offset,
    )


def has_active_job(session: Session, *, workspace_id: uuid.UUID, research_id: uuid.UUID) -> bool:
    return (
        session.scalar(
            select(WorkflowJob.id).where(
                WorkflowJob.workspace_id == workspace_id,
                WorkflowJob.research_id == research_id,
                WorkflowJob.status.in_(_ACTIVE_STATUSES),
            )
        )
        is not None
    )
