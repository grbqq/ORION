"""Engine and session management.

PostgreSQL is the production target. SQLite is supported for fast tests and local
development; foreign-key enforcement is enabled for every SQLite connection.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from orion_core.config import Settings
from orion_core.logging import get_logger

logger = get_logger(__name__)


class Database:
    """Owns an engine and session factory for the process."""

    def __init__(
        self,
        url: str,
        *,
        echo: bool = False,
        connect_args: dict[str, Any] | None = None,
    ) -> None:
        parsed = make_url(url)
        kwargs: dict[str, Any] = {"echo": echo, "future": True}
        is_sqlite = parsed.get_backend_name() == "sqlite"
        if is_sqlite:
            args: dict[str, Any] = {"check_same_thread": False}
            if connect_args:
                args.update(connect_args)
            kwargs["connect_args"] = args
            if parsed.database in (None, "", ":memory:"):
                kwargs["poolclass"] = StaticPool
        else:
            kwargs["pool_pre_ping"] = True
            if connect_args:
                kwargs["connect_args"] = connect_args
        self.engine: Engine = create_engine(url, **kwargs)
        if is_sqlite:
            event.listen(self.engine, "connect", _enable_sqlite_foreign_keys)
        self.session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )

    @property
    def safe_url(self) -> str:
        """URL with password hidden, suitable for logs (never includes credentials)."""

        return self.engine.url.render_as_string(hide_password=True)

    def session(self) -> Session:
        return self.session_factory()

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        """Transactional unit-of-work scope: commit on success, rollback on error."""

        session = self.session()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def check_connection(self) -> bool:
        """Return True when the database accepts a trivial query."""

        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError as exc:
            logger.warning(
                "database_connection_check_failed",
                extra={
                    "event": "database_connection_check_failed",
                    "error_code": type(exc).__name__,
                },
            )
            return False

    def dispose(self) -> None:
        self.engine.dispose()


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def create_database(settings: Settings, *, echo: bool = False) -> Database:
    return Database(settings.database_url, echo=echo)
