"""Health and readiness probes."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from orion_api.dependencies import get_app_settings, get_database
from orion_api.errors import not_ready
from orion_core import __version__
from orion_core.config import Settings
from orion_core.time import isoformat_utc, utcnow
from orion_infrastructure.database.session import Database

router = APIRouter(tags=["operations"])


@router.get(
    "/health",
    summary="Liveness probe",
    description="Returns process liveness and version information. Does not touch the database.",
)
def health(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, Any]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": __version__,
        "environment": settings.environment,
        "timestamp": isoformat_utc(utcnow()),
    }


@router.get(
    "/ready",
    summary="Readiness probe",
    description="Checks the database connection. Returns 503 when the database is unreachable.",
)
def ready(
    request: Request,
    database: Annotated[Database, Depends(get_database)],
) -> dict[str, Any]:
    if not database.check_connection():
        raise not_ready()
    return {
        "status": "ready",
        "service": request.app.state.settings.app_name,
        "database": "ok",
        "timestamp": isoformat_utc(utcnow()),
    }
