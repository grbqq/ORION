"""FastAPI dependencies for settings, database, and (later) authentication."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from orion_core.config import Settings
from orion_infrastructure.database.session import Database
from orion_literature.service import LiteratureService


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_database(request: Request) -> Database:
    database: Database = request.app.state.database
    return database


def get_literature_service(request: Request) -> LiteratureService:
    service: LiteratureService = request.app.state.literature_service
    return service


def get_session(request: Request) -> Iterator[Session]:
    """Yield a request-scoped session.

    Services own commit/rollback boundaries. This dependency only closes the session
    so that read-only requests and failed operations do not commit implicitly.
    """

    database = get_database(request)
    session = database.session()
    try:
        yield session
    finally:
        session.close()


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DatabaseDep = Annotated[Database, Depends(get_database)]
SessionDep = Annotated[Session, Depends(get_session)]
