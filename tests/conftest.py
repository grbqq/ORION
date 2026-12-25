"""Shared pytest fixtures.

SQLite is used for fast local tests. The same tests can run against PostgreSQL by
setting ORION_TEST_DATABASE_URL (see tests/integration) and are run that way in CI.
"""

from __future__ import annotations

import itertools
import logging
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from orion_api.main import create_app
from orion_core.config import Settings
from orion_infrastructure.database import models as _models  # noqa: F401 - register tables
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.session import Database
from orion_research.auth import BootstrapResult, bootstrap_workspace


def _remove_orion_handlers() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_orion_handler", False):
            root.removeHandler(handler)


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'orion-test.db'}",
        storage_root=tmp_path / "data",
        default_provider="mock",
        workflow_inline_worker=True,
        workflow_worker_poll_seconds=0.05,
        workflow_job_lease_seconds=30,
        log_level="WARNING",
        log_json=True,
        allowed_origins=["http://localhost:5173"],
        allowed_hosts=["testserver", "localhost", "127.0.0.1"],
        docs_enabled=True,
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    # Fast test schema creation from ORM metadata. Alembic migrations are exercised
    # separately in tests/integration/test_migrations.py.
    setup = Database(test_settings.database_url)
    try:
        Base.metadata.create_all(setup.engine)
    finally:
        setup.dispose()
    return create_app(test_settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    root = logging.getLogger()
    previous_level = root.level
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        _remove_orion_handlers()
        root.setLevel(previous_level)


@pytest.fixture
def workspace_factory(
    client: TestClient, test_settings: Settings
) -> Callable[..., BootstrapResult]:
    counter = itertools.count(1)

    def _make_workspace(
        *,
        workspace_name: str | None = None,
        email: str | None = None,
        display_name: str = "Test Researcher",
        provider: str | None = None,
    ) -> BootstrapResult:
        number = next(counter)
        session = client.app.state.database.session()
        try:
            return bootstrap_workspace(
                session,
                test_settings,
                workspace_name=workspace_name or f"Test Workspace {number}",
                email=email or f"researcher{number}@example.test",
                display_name=display_name,
                api_key_name=f"pytest-{number}",
                provider=provider,
            )
        finally:
            session.close()

    return _make_workspace


@pytest.fixture
def bootstrap(workspace_factory: Callable[..., BootstrapResult]) -> BootstrapResult:
    return workspace_factory(workspace_name="Test Workspace", email="researcher@example.test")


@pytest.fixture
def auth_headers(bootstrap: BootstrapResult) -> dict[str, str]:
    return {"Authorization": f"Bearer {bootstrap.api_key}"}
