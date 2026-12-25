"""Durable workflow job queue, leases, and crash-recovery semantics."""

from __future__ import annotations

import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from orion_core.config import Settings
from orion_core.domain.enums import (
    ResearchStage,
    ResearchStatus,
    WorkflowJobStatus,
)
from orion_core.time import ensure_utc, utcnow
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models import Research
from orion_infrastructure.database.session import Database
from orion_research import research as research_service
from orion_research.auth import bootstrap_workspace
from orion_research.jobs import (
    claim_next_job,
    enqueue_workflow_job,
    finish_job,
    heartbeat_job,
    list_workflow_jobs,
    reap_exhausted_jobs,
    requeue_job,
)
from orion_research.projects import create_project
from orion_research.schemas import ProjectCreate, ResearchCreate


@pytest.fixture
def runtime(test_settings: Settings, tmp_path: Path):
    setup = Database(test_settings.database_url)
    try:
        Base.metadata.create_all(setup.engine)
    finally:
        setup.dispose()
    database = Database(test_settings.database_url)
    session = database.session()
    try:
        boot = bootstrap_workspace(
            session,
            test_settings,
            workspace_name="Job Test Workspace",
            email="jobs@example.test",
            api_key_name="jobs",
            provider="mock",
        )
        project = create_project(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            data=ProjectCreate(title="Job tests"),
        )
        research = research_service.create_research(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            project_id=project.id,
            data=ResearchCreate(question="Do durable workflow jobs survive interruption?"),
        )
        record = research_service.get_research_record(
            session, uuid.UUID(boot.workspace_id), research.id
        )
        for target in (ResearchStatus.PLANNED, ResearchStatus.RUNNING):
            research_service.transition_research_status(
                session,
                research=record,
                target=target,
                actor="test",
                stage=ResearchStage.PLANNING if target == ResearchStatus.RUNNING else None,
                commit=False,
            )
        session.commit()
        yield database, boot, research.id
    finally:
        session.close()
        database.dispose()


def _session(database: Database):
    return database.session()


def test_enqueue_is_idempotent_per_active_phase(runtime) -> None:
    database, boot, research_id = runtime
    session = _session(database)
    try:
        job = enqueue_workflow_job(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            phase="initial",
            max_attempts=2,
        )
        session.commit()
        duplicate = enqueue_workflow_job(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            phase="initial",
            max_attempts=2,
        )
        assert duplicate.id == job.id
        assert job.status == WorkflowJobStatus.QUEUED
        assert job.attempts == 0

        page = list_workflow_jobs(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
        )
        assert page.total == 1
        assert page.items[0].id == job.id
        assert page.items[0].phase.value == "initial"
    finally:
        session.close()


def test_claim_heartbeat_finish_and_ownership(runtime) -> None:
    database, boot, research_id = runtime
    session = _session(database)
    try:
        enqueue_workflow_job(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            phase="initial",
            available_at=utcnow() - timedelta(seconds=1),
        )
        session.commit()
        job = claim_next_job(session, worker_id="worker-a", lease_seconds=10)
        assert job is not None
        assert job.status == WorkflowJobStatus.RUNNING
        assert job.attempts == 1
        assert job.worker_id == "worker-a"
        first_lease = job.lease_expires_at
        assert heartbeat_job(
            session,
            job_id=job.id,
            worker_id="worker-a",
            lease_seconds=60,
            now=utcnow() + timedelta(seconds=5),
        )
        session.refresh(job)
        assert job.lease_expires_at is not None and first_lease is not None
        assert ensure_utc(job.lease_expires_at) > ensure_utc(first_lease)
        assert not heartbeat_job(session, job_id=job.id, worker_id="worker-b", lease_seconds=60)
        assert not finish_job(
            session,
            job_id=job.id,
            worker_id="worker-b",
            status=WorkflowJobStatus.SUCCEEDED,
        )
        assert finish_job(
            session,
            job_id=job.id,
            worker_id="worker-a",
            status=WorkflowJobStatus.SUCCEEDED,
        )
        session.refresh(job)
        assert job.status == WorkflowJobStatus.SUCCEEDED
        assert job.completed_at is not None
        assert job.lease_expires_at is None
        assert not finish_job(
            session,
            job_id=job.id,
            worker_id="worker-a",
            status=WorkflowJobStatus.FAILED,
        )
    finally:
        session.close()


def test_lease_expiry_reclaims_and_requeues(runtime) -> None:
    database, boot, research_id = runtime
    session = _session(database)
    try:
        enqueue_workflow_job(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            phase="initial",
            max_attempts=3,
            available_at=utcnow() - timedelta(seconds=1),
        )
        session.commit()
        first = claim_next_job(
            session, worker_id="worker-a", lease_seconds=10, now=utcnow() - timedelta(seconds=1)
        )
        assert first is not None
        # A second worker cannot take a live lease.
        assert (
            claim_next_job(
                session,
                worker_id="worker-b",
                lease_seconds=10,
                now=utcnow() + timedelta(seconds=5),
            )
            is None
        )
        # After lease expiry the same row is reclaimed with an incremented attempt.
        reclaimed = claim_next_job(
            session,
            worker_id="worker-b",
            lease_seconds=10,
            now=utcnow() + timedelta(seconds=30),
        )
        assert reclaimed is not None
        assert reclaimed.id == first.id
        assert reclaimed.worker_id == "worker-b"
        assert reclaimed.attempts == 2
        assert requeue_job(session, job_id=reclaimed.id, worker_id="worker-b")
        session.refresh(reclaimed)
        assert reclaimed.status == WorkflowJobStatus.QUEUED
        assert reclaimed.worker_id is None
        assert reclaimed.attempts == 1
        replayed = claim_next_job(session, worker_id="worker-c", lease_seconds=10)
        assert replayed is not None and replayed.attempts == 2
    finally:
        session.close()


def test_exhausted_lease_fails_job_and_research(runtime) -> None:
    database, boot, research_id = runtime
    session = _session(database)
    try:
        enqueue_workflow_job(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            phase="initial",
            max_attempts=2,
            available_at=utcnow() - timedelta(seconds=1),
        )
        session.commit()
        first = claim_next_job(
            session, worker_id="worker-a", lease_seconds=10, now=utcnow() - timedelta(seconds=1)
        )
        assert first is not None
        second = claim_next_job(
            session,
            worker_id="worker-b",
            lease_seconds=10,
            now=utcnow() + timedelta(seconds=30),
        )
        assert second is not None
        assert second.attempts == 2
        assert reap_exhausted_jobs(session, now=utcnow() + timedelta(seconds=300)) == 1
        session.refresh(second)
        assert second.status == WorkflowJobStatus.FAILED
        assert second.last_error == "worker lease expired after maximum attempts"
        research = session.scalar(select(Research).where(Research.id == research_id))
        assert research is not None
        assert research.status == ResearchStatus.FAILED
        assert research.error_message == ("Workflow worker lease expired after maximum attempts.")
        # No further worker can claim the exhausted job.
        assert (
            claim_next_job(
                session,
                worker_id="worker-c",
                lease_seconds=10,
                now=utcnow() + timedelta(seconds=600),
            )
            is None
        )
    finally:
        session.close()
