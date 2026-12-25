"""Durable workflow worker.

The worker claims persisted jobs, runs the orchestrator for the recorded phase, and
finalises the job based on the resulting research state. It is safe to run inside the
API process for local use or as a separate `orion-worker` process. PostgreSQL claims use
``FOR UPDATE SKIP LOCKED`` so concurrent workers can share the queue.
"""

from __future__ import annotations

import asyncio
import os
import socket
import uuid
from collections.abc import Callable

from sqlalchemy.orm import Session

from orion_core.domain.enums import ResearchStatus, WorkflowJobStatus, WorkflowPhase
from orion_core.logging import get_logger
from orion_core.security import redact_text
from orion_infrastructure.database.models import Research
from orion_literature.service import LiteratureService
from orion_providers import ModelProvider
from orion_research.jobs import (
    claim_next_job,
    finish_job,
    heartbeat_job,
    reap_exhausted_jobs,
    requeue_job,
)
from orion_research.workflow import build_orchestrator
from orion_storage import LocalArtifactStore

logger = get_logger("orion_worker")


def default_worker_id() -> str:
    return f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"[:128]


class WorkflowWorker:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        *,
        provider_factory: Callable[[Session, uuid.UUID], ModelProvider],
        literature_service: LiteratureService | Callable[[], LiteratureService],
        store: LocalArtifactStore,
        worker_id: str | None = None,
        poll_seconds: float = 0.5,
        lease_seconds: int = 300,
    ) -> None:
        if poll_seconds <= 0:
            raise ValueError("poll_seconds must be positive")
        if lease_seconds < 1:
            raise ValueError("lease_seconds must be positive")
        self.session_factory = session_factory
        self.provider_factory = provider_factory
        self.literature_service = literature_service
        self.store = store
        self.worker_id = worker_id or default_worker_id()
        if len(self.worker_id) > 128:
            raise ValueError("worker_id must be at most 128 characters")
        self.poll_seconds = poll_seconds
        self.lease_seconds = lease_seconds

    def _heartbeat(self, job_id: uuid.UUID) -> bool:
        session = self.session_factory()
        try:
            return heartbeat_job(
                session,
                job_id=job_id,
                worker_id=self.worker_id,
                lease_seconds=self.lease_seconds,
            )
        except Exception as exc:  # lease renewal must not crash the job loop
            session.rollback()
            logger.warning(
                "workflow_heartbeat_failed",
                extra={"job_id": str(job_id), "error": redact_text(str(exc))[:300]},
            )
            return False
        finally:
            session.close()

    async def _lease_loop(self, job_id: uuid.UUID) -> None:
        interval = max(0.05, self.lease_seconds / 3.0)
        while True:
            await asyncio.sleep(interval)
            if not self._heartbeat(job_id):
                logger.warning("workflow_lease_lost", extra={"job_id": str(job_id)})
                return

    def _finalise(
        self,
        *,
        job_id: uuid.UUID,
        workspace_id: uuid.UUID,
        research_id: uuid.UUID,
        phase: WorkflowPhase,
    ) -> None:
        session = self.session_factory()
        try:
            research = session.get(Research, research_id)
            if research is None or research.workspace_id != workspace_id:
                finish_job(
                    session,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    status=WorkflowJobStatus.FAILED,
                    error="workflow research disappeared",
                )
                return
            if research.status == ResearchStatus.FAILED:
                finish_job(
                    session,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    status=WorkflowJobStatus.FAILED,
                    error=research.error_message or "workflow failed",
                )
            elif research.status == ResearchStatus.CANCELLED:
                finish_job(
                    session,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    status=WorkflowJobStatus.CANCELLED,
                    error=None,
                )
            elif research.status in {
                ResearchStatus.REVIEWING,
                ResearchStatus.COMPLETED,
                ResearchStatus.PAUSED,
            }:
                finish_job(
                    session,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    status=WorkflowJobStatus.SUCCEEDED,
                )
            else:
                finish_job(
                    session,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    status=WorkflowJobStatus.FAILED,
                    error="workflow returned without a terminal research state",
                )
                logger.error(
                    "workflow_returned_unexpected_state",
                    extra={
                        "job_id": str(job_id),
                        "research_id": str(research_id),
                        "phase": phase.value,
                        "research_status": research.status.value,
                    },
                )
        finally:
            session.close()

    async def run_once(self) -> bool:
        """Claim and execute one job. Returns False when no work is available."""

        control = self.session_factory()
        try:
            reap_exhausted_jobs(control)
            job = claim_next_job(
                control,
                worker_id=self.worker_id,
                lease_seconds=self.lease_seconds,
            )
            if job is None:
                return False
            job_id = job.id
            workspace_id = job.workspace_id
            research_id = job.research_id
            phase = job.phase
        finally:
            control.close()

        lease_task = asyncio.create_task(self._lease_loop(job_id))
        session = self.session_factory()
        try:
            literature_service = (
                self.literature_service()
                if callable(self.literature_service)
                else self.literature_service
            )
            orchestrator = build_orchestrator(
                session,
                workspace_id=workspace_id,
                research_id=research_id,
                provider_factory=self.provider_factory,
                literature_service=literature_service,
                store=self.store,
            )
            await orchestrator.run(phase.value, heartbeat=lambda: self._heartbeat(job_id))
        except asyncio.CancelledError:
            release = self.session_factory()
            try:
                requeue_job(
                    release,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    error="worker stopped gracefully",
                )
            finally:
                release.close()
            raise
        except Exception:
            logger.exception(
                "workflow_worker_unexpected_error",
                extra={"job_id": str(job_id), "research_id": str(research_id)},
            )
            # The orchestrator normally records failures itself. A defensive path keeps
            # the queue from leaving a job permanently RUNNING on an unexpected escape.
            release = self.session_factory()
            try:
                finish_job(
                    release,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    status=WorkflowJobStatus.FAILED,
                    error="workflow worker unexpected error",
                )
            finally:
                release.close()
            raise
        finally:
            session.close()
            lease_task.cancel()
            try:
                await lease_task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        self._finalise(
            job_id=job_id,
            workspace_id=workspace_id,
            research_id=research_id,
            phase=phase,
        )
        return True

    async def run_forever(self, stop_event: asyncio.Event | None = None) -> None:
        """Poll the queue until cancelled or the optional stop event is set."""

        while stop_event is None or not stop_event.is_set():
            try:
                worked = await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("workflow_worker_loop_error")
                worked = False
            if not worked:
                await asyncio.sleep(self.poll_seconds)
