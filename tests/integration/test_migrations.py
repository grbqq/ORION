"""Migration verification against SQLite and (when available) real PostgreSQL."""

from __future__ import annotations

import os
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text, update
from sqlalchemy.exc import IntegrityError

from orion_core.config import Settings
from orion_infrastructure.database import models as _models  # noqa: F401
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models import ResearchQuestion
from orion_infrastructure.database.session import Database
from orion_research.auth import bootstrap_workspace
from orion_research.projects import create_project
from orion_research.research import create_research, get_primary_question
from orion_research.schemas import ProjectCreate, ResearchCreate

ROOT = Path(__file__).resolve().parents[2]


def _config(url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "infrastructure" / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    return config


def _settings(url: str, tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        database_url=url,
        storage_root=tmp_path / "data",
        default_provider="mock",
        log_level="WARNING",
        log_json=True,
    )


def _assert_schema_and_constraints(url: str, tmp_path: Path, *, postgres: bool) -> None:
    engine = create_engine(url)
    try:
        tables = set(inspect(engine).get_table_names())
        expected = set(Base.metadata.tables)
        assert expected <= tables
        assert "alembic_version" in tables

        agent_checks = " ".join(
            str(item.get("sqltext", ""))
            for item in inspect(engine).get_check_constraints("agent_runs")
        )
        assert "EVIDENCE_VERIFIER" in agent_checks
        prompt_role_checks = " ".join(
            str(item.get("sqltext", ""))
            for item in inspect(engine).get_check_constraints("prompt_templates")
        )
        assert "EVIDENCE_VERIFIER" in prompt_role_checks
        assert "workflow_jobs" in tables
        if postgres:
            dataset_columns = {
                column["name"]: column for column in inspect(engine).get_columns("datasets")
            }
            assert "JSONB" in str(dataset_columns["column_names"]["type"]).upper()
            research_columns = {
                column["name"]: column for column in inspect(engine).get_columns("researches")
            }
            assert "VARCHAR" in str(research_columns["status"]["type"]).upper()
            check_constraints = inspect(engine).get_check_constraints("researches")
            assert any("DRAFT" in str(item.get("sqltext", "")) for item in check_constraints)
        else:
            with engine.connect() as connection:
                ddl = connection.execute(
                    text("SELECT sql FROM sqlite_master WHERE type='table' AND name='researches'")
                ).scalar_one()
                assert "status IN" in ddl
    finally:
        engine.dispose()

    settings = _settings(url, tmp_path)
    database = Database(url)
    session = database.session()
    try:
        boot = bootstrap_workspace(
            session,
            settings,
            workspace_name="Migration Test",
            email="migration@example.test",
        )
        project = create_project(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            data=ProjectCreate(title="Migration project"),
        )
        research = create_research(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            project_id=project.id,
            data=ResearchCreate(question="Does the migrated schema enforce integrity?"),
        )
        assert project.id is not None
        # A second primary question must be rejected by the partial unique index.
        duplicate = ResearchQuestion(
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research.id,
            question="A duplicate primary question?",
            objectives=[],
            is_primary=True,
        )
        session.add(duplicate)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        # A database CHECK constraint rejects a blank question, independently of app
        # validation, on both SQLite and PostgreSQL.
        question = get_primary_question(session, uuid.UUID(boot.workspace_id), research.id)
        with pytest.raises(IntegrityError):
            session.execute(
                update(ResearchQuestion)
                .where(ResearchQuestion.id == question.id)
                .values(question="   ")
            )
            session.commit()
        session.rollback()

        if postgres:
            # Enum check constraints reject an unknown status even through raw SQL.
            with pytest.raises(IntegrityError):
                session.execute(
                    text("UPDATE researches SET status = 'BOGUS' WHERE id = :id"),
                    {"id": str(research.id)},
                )
                session.commit()
            session.rollback()
    finally:
        session.close()
        database.dispose()


@pytest.mark.integration
def test_sqlite_migration_upgrade_and_downgrade(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    config = _config(url)
    command.upgrade(config, "head")
    command.check(config)
    _assert_schema_and_constraints(url, tmp_path, postgres=False)
    command.downgrade(config, "base")
    engine = create_engine(url)
    try:
        remaining = set(inspect(engine).get_table_names())
        assert not (remaining & set(Base.metadata.tables))
    finally:
        engine.dispose()


@pytest.fixture(scope="module")
def postgres_url() -> Iterator[str]:
    configured = os.environ.get("ORION_TEST_DATABASE_URL", "").strip()
    if configured:
        yield configured
        return
    try:
        import pgserver
    except ImportError:  # pragma: no cover - depends on optional dev tooling
        pytest.skip("PostgreSQL URL not configured and pgserver is not installed")
    data_dir = tempfile.mkdtemp(prefix="orion-pg-migration-")
    server = pgserver.get_server(data_dir, cleanup_mode="stop")
    try:
        server.psql("CREATE DATABASE orion_migration_test")
        base_uri = server.get_uri()
        host = parse_qs(urlparse(base_uri).query).get("host", [""])[0]
        yield f"postgresql+psycopg://postgres:@/orion_migration_test?host={host}"
    finally:
        server.cleanup()


@pytest.mark.integration
@pytest.mark.postgres
def test_postgresql_migration_upgrade_and_downgrade(postgres_url: str, tmp_path: Path) -> None:
    config = _config(postgres_url)
    command.upgrade(config, "head")
    command.check(config)
    _assert_schema_and_constraints(postgres_url, tmp_path, postgres=True)
    command.downgrade(config, "base")
    engine = create_engine(postgres_url)
    try:
        remaining = set(inspect(engine).get_table_names())
        assert not (remaining & set(Base.metadata.tables))
    finally:
        engine.dispose()
