from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from orion_infrastructure.database.session import Database


def test_sqlite_session_scope_commits(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'commit.db'}")
    try:
        with database.engine.begin() as connection:
            connection.execute(text("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)"))
        with database.session_scope() as session:
            session.execute(text("INSERT INTO items (id, name) VALUES (1, 'alpha')"))
        with database.engine.connect() as connection:
            assert connection.execute(text("SELECT name FROM items")).scalar_one() == "alpha"
        assert database.check_connection() is True
    finally:
        database.dispose()


def test_sqlite_session_scope_rolls_back(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'rollback.db'}")
    try:
        with database.engine.begin() as connection:
            connection.execute(text("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)"))
        with pytest.raises(RuntimeError), database.session_scope() as session:
            session.execute(text("INSERT INTO items (id, name) VALUES (1, 'alpha')"))
            raise RuntimeError("force rollback")
        with database.engine.connect() as connection:
            count = connection.execute(text("SELECT COUNT(*) FROM items")).scalar_one()
        assert count == 0
    finally:
        database.dispose()


def test_sqlite_enforces_foreign_keys(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'fk.db'}")
    try:
        with database.engine.begin() as connection:
            connection.execute(text("CREATE TABLE parent (id INTEGER PRIMARY KEY)"))
            connection.execute(
                text(
                    "CREATE TABLE child (id INTEGER PRIMARY KEY, "
                    "parent_id INTEGER NOT NULL REFERENCES parent(id))"
                )
            )
        with database.engine.begin() as connection, pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO child (id, parent_id) VALUES (1, 999)"))
    finally:
        database.dispose()


def test_safe_url_hides_password() -> None:
    database = Database("postgresql+psycopg://orion:super-secret@localhost:5432/orion")
    try:
        assert "super-secret" not in database.safe_url
        assert "orion" in database.safe_url
    finally:
        database.dispose()


def test_check_connection_returns_false_for_unopenable_database(tmp_path: Path) -> None:
    # Point at a directory: SQLite cannot open a database inside a file.
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("x", encoding="utf-8")
    database = Database(f"sqlite:///{blocker}/orion.db")
    try:
        assert database.check_connection() is False
    finally:
        database.dispose()
