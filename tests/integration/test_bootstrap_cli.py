"""CLI bootstrap integration tests (no network, no real credentials)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orion_api.bootstrap import main
from orion_api.main import create_app
from orion_core.config import get_settings, reset_settings_cache
from orion_infrastructure.database import models as _models  # noqa: F401
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.session import Database


def _cleanup_logging() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_orion_handler", False):
            root.removeHandler(handler)


def _env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, database_url: str) -> None:
    monkeypatch.setenv("ORION_ENVIRONMENT", "test")
    monkeypatch.setenv("ORION_DATABASE_URL", database_url)
    monkeypatch.setenv("ORION_STORAGE_ROOT", str(tmp_path / "data"))
    monkeypatch.setenv("ORION_DEFAULT_PROVIDER", "mock")
    monkeypatch.setenv("ORION_LOG_LEVEL", "WARNING")
    reset_settings_cache()


def test_bootstrap_cli_prints_a_usable_key_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database_url = f"sqlite:///{tmp_path / 'cli.db'}"
    setup = Database(database_url)
    try:
        Base.metadata.create_all(setup.engine)
    finally:
        setup.dispose()
    _env(monkeypatch, tmp_path, database_url)
    try:
        code = main(
            [
                "--workspace-name",
                "CLI Workspace",
                "--email",
                "cli@example.test",
                "--display-name",
                "CLI Researcher",
                "--api-key-name",
                "cli-key",
            ]
        )
        captured = capsys.readouterr()
        assert code == 0
        assert "ORION bootstrap complete." in captured.out
        assert "CLI Workspace" in captured.out
        token = next(
            line.strip() for line in captured.out.splitlines() if line.strip().startswith("orion_")
        )
        # The token is printed once and never logged to stderr.
        assert token not in captured.err
        assert captured.out.count(token) == 1

        settings = get_settings()
        app = create_app(settings)
        with TestClient(app) as client:
            response = client.get("/api/v1/projects", headers={"Authorization": f"Bearer {token}"})
            assert response.status_code == 200
            assert response.json()["total"] == 0
    finally:
        _cleanup_logging()
        reset_settings_cache()


def test_bootstrap_cli_requires_migrated_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database_url = f"sqlite:///{tmp_path / 'empty.db'}"
    _env(monkeypatch, tmp_path, database_url)
    try:
        code = main(["--email", "empty@example.test"])
        captured = capsys.readouterr()
        assert code == 2
        assert "alembic upgrade head" in captured.err
        assert "orion_" not in captured.out
    finally:
        _cleanup_logging()
        reset_settings_cache()
