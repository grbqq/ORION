"""FastAPI application factory for ORION.

Business routes are versioned under ``/api/v1``. Health/readiness probes are also
exposed at ``/health`` and ``/ready`` for infrastructure compatibility.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import make_url
from starlette.middleware.trustedhost import TrustedHostMiddleware

from orion_api import __version__
from orion_api.errors import install_exception_handlers
from orion_api.middleware import ObservabilityMiddleware
from orion_api.routes import health as health_routes
from orion_core.config import Settings, get_settings
from orion_core.logging import configure_logging, get_logger
from orion_infrastructure.database.session import create_database
from orion_infrastructure.observability.metrics import MetricsRegistry

logger = get_logger("orion_api")


def _ensure_local_directories(settings: Settings) -> None:
    """Create the storage root and (for SQLite) the database parent directory."""

    settings.storage_root.mkdir(parents=True, exist_ok=True)
    url = make_url(settings.database_url)
    if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
        database_path = Path(url.database).expanduser()
        database_path.parent.mkdir(parents=True, exist_ok=True)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an ORION API application.

    Passing explicit settings makes tests and embedded use independent of process-wide
    environment configuration.
    """

    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(resolved)
        _ensure_local_directories(resolved)
        database = create_database(resolved)
        app.state.database = database
        if database.check_connection():
            logger.info("application_started", extra={"event": "application_started"})
        else:
            logger.warning(
                "application_started_without_database",
                extra={"event": "application_started_without_database"},
            )
        try:
            yield
        finally:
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
