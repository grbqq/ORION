"""FastAPI dependencies for settings, database, and (later) authentication."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from orion_core.config import Settings
from orion_infrastructure.database.session import Database
from orion_literature.service import LiteratureService
from orion_providers import ModelProvider
from orion_storage import LocalArtifactStore


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_database(request: Request) -> Database:
    database: Database = request.app.state.database
    return database


def get_literature_service(request: Request) -> LiteratureService:
    service: LiteratureService = request.app.state.literature_service
    return service


def get_artifact_store(request: Request) -> LocalArtifactStore:
    store: LocalArtifactStore = request.app.state.store
    return store


def get_provider_factory(
    request: Request,
) -> Callable[[Session, uuid.UUID], ModelProvider]:
    factory: Callable[[Session, uuid.UUID], ModelProvider] = request.app.state.provider_factory
    return factory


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
ArtifactStoreDep = Annotated[LocalArtifactStore, Depends(get_artifact_store)]
ProviderFactoryDep = Annotated[
    Callable[[Session, uuid.UUID], ModelProvider], Depends(get_provider_factory)
]
LiteratureServiceDep = Annotated[LiteratureService, Depends(get_literature_service)]
