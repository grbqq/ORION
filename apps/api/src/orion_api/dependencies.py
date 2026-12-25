"""FastAPI dependencies for settings, database, and (later) authentication."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from orion_core.config import Settings
from orion_infrastructure.database.session import Database


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_database(request: Request) -> Database:
    database: Database = request.app.state.database
    return database


def get_session(request: Request) -> Iterator[Session]:
    """Yield a request-scoped session.

    Routes that write must commit explicitly through their service. The dependency
    closes the session; it does not commit implicitly, which keeps transaction
    boundaries visible.
    """

    database = get_database(request)
    session = database.session()
    try:
        yield session
    finally:
        session.close()
