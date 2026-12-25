"""Filesystem preparation for local operation and tests."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.engine import make_url

from orion_core.config import Settings


def ensure_local_directories(settings: Settings) -> None:
    """Create the storage root and, for SQLite, the database parent directory."""

    settings.storage_root.mkdir(parents=True, exist_ok=True)
    url = make_url(settings.database_url)
    if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
        database_path = Path(url.database).expanduser()
        database_path.parent.mkdir(parents=True, exist_ok=True)
