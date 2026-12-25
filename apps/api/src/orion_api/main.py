"""FastAPI application factory for ORION.

Business routes are versioned under ``/api/v1``. Health/readiness probes are also
exposed at ``/health`` and ``/ready`` for infrastructure compatibility.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from orion_api import __version__
from orion_api.errors import install_exception_handlers
from orion_api.middleware import ObservabilityMiddleware
from orion_api.routes import audits as audit_routes
from orion_api.routes import evidence_verification as evidence_routes
from orion_api.routes import experiments as experiment_routes
from orion_api.routes import health as health_routes
from orion_api.routes import hypotheses as hypothesis_routes
from orion_api.routes import knowledge as knowledge_routes
from orion_api.routes import literature as literature_routes
from orion_api.routes import meta as meta_routes
from orion_api.routes import projects as project_routes
from orion_api.routes import reports as report_routes
from orion_api.routes import research as research_routes
from orion_api.startup import ensure_local_directories
from orion_core.config import Settings, get_settings
from orion_core.logging import configure_logging, get_logger
from orion_infrastructure.database.session import create_database
from orion_infrastructure.observability.metrics import MetricsRegistry
from orion_literature.factory import build_literature_service
from orion_research.providers import build_workspace_provider
from orion_research.worker import WorkflowWorker
from orion_storage import LocalArtifactStore

logger = get_logger("orion_api")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an ORION API application.

    Passing explicit settings makes tests and embedded use independent of process-wide
    environment configuration.
    """

    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(resolved)
        ensure_local_directories(resolved)
        database = create_database(resolved)
        app.state.database = database
        literature_service = build_literature_service(resolved)
        app.state.literature_service = literature_service
        app.state.store = LocalArtifactStore(resolved.storage_root)
        app.state.provider_factory = lambda session, workspace_id: build_workspace_provider(
            session, workspace_id, resolved
        )
        worker = WorkflowWorker(
            database.session,
            provider_factory=lambda session, workspace_id: app.state.provider_factory(
                session, workspace_id
            ),
            literature_service=lambda: app.state.literature_service,
            store=app.state.store,
            poll_seconds=resolved.workflow_worker_poll_seconds,
            lease_seconds=resolved.workflow_job_lease_seconds,
        )
        app.state.workflow_worker = worker
        worker_task: asyncio.Task[None] | None = None
        if database.check_connection():
            logger.info("application_started", extra={"event": "application_started"})
            if resolved.workflow_inline_worker:
                worker_task = asyncio.create_task(
                    worker.run_forever(), name="orion-workflow-worker"
                )
                app.state.workflow_worker_task = worker_task
        else:
            logger.warning(
                "application_started_without_database",
                extra={"event": "application_started_without_database"},
            )
        try:
            yield
        finally:
            if worker_task is not None:
                worker_task.cancel()
                with suppress(asyncio.CancelledError):
                    await worker_task
            await literature_service.aclose()
            database.dispose()
            logger.info("application_stopped", extra={"event": "application_stopped"})

    docs_enabled = resolved.docs_enabled
    app = FastAPI(
        title="ORION API",
        description=(
            "Autonomous Research & Discovery Engine. Research projects, evidence, "
            "hypotheses, controlled experiments, evaluation, independent audit, and reports."
        ),
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.state.settings = resolved
    app.state.metrics = MetricsRegistry()
    install_exception_handlers(app)

    prefix = resolved.api_v1_prefix.rstrip("/")
    app.include_router(health_routes.router, prefix=prefix)
    # Operational aliases outside the versioned namespace; excluded from OpenAPI.
    app.include_router(health_routes.router, include_in_schema=False)
    app.include_router(project_routes.router, prefix=prefix)
    app.include_router(research_routes.router, prefix=prefix)
    app.include_router(literature_routes.router, prefix=prefix)
    app.include_router(hypothesis_routes.router, prefix=prefix)
    app.include_router(experiment_routes.router, prefix=prefix)
    app.include_router(evidence_routes.router, prefix=prefix)
    app.include_router(audit_routes.router, prefix=prefix)
    app.include_router(report_routes.router, prefix=prefix)
    app.include_router(knowledge_routes.router, prefix=prefix)
    app.include_router(meta_routes.router, prefix=prefix)

    app.add_middleware(
        ObservabilityMiddleware,
        api_prefix=prefix,
        metrics=app.state.metrics,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=resolved.allowed_hosts)
    if resolved.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=resolved.allowed_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
            expose_headers=["X-Request-ID"],
        )
    return app


app = create_app()

# Keep the root logger quiet until the lifespan configures ORION's handler. Library
# modules use module-level loggers and are unaffected by this setting.
logging.getLogger("orion_api").setLevel(logging.NOTSET)
