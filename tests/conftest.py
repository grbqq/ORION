"""Shared pytest fixtures.

SQLite is used for fast local tests. The same tests can run against PostgreSQL by
setting ORION_TEST_DATABASE_URL (see tests/integration) and are run that way in CI.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from orion_api.main import create_app
from orion_core.config import Settings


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
        log_level="WARNING",
        log_json=True,
        allowed_origins=["http://localhost:5173"],
        allowed_hosts=["testserver", "localhost", "127.0.0.1"],
        docs_enabled=True,
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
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
