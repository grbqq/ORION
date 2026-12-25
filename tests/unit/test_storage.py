from __future__ import annotations

from pathlib import Path

import pytest

from orion_core.errors import ArtifactError
from orion_storage import LocalArtifactStore


def test_write_read_and_checksum(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    stored = store.write_bytes(b"hello world", suffix=".txt")
    assert stored.sha256
    assert stored.size_bytes == 11
    assert stored.storage_path.startswith("objects/")
    assert store.read_bytes(stored.storage_path) == b"hello world"
    assert store.verify_checksum(stored.storage_path, stored.sha256) == b"hello world"


def test_content_addressing_is_idempotent(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    first = store.write_text("same content", suffix=".md")
    second = store.write_text("same content", suffix=".md")
    assert first.storage_path == second.storage_path
    assert first.sha256 == second.sha256
    assert len(list(store.root.rglob("*.md"))) == 1


def test_existing_different_bytes_are_not_overwritten(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    stored = store.write_bytes(b"original")
    path = store.resolve(stored.storage_path)
    path.write_bytes(b"tampered")
    with pytest.raises(ArtifactError):
        store.write_bytes(b"original")


def test_path_traversal_is_rejected(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    for bad in ("../secret.txt", "/etc/passwd", "objects/../../secret.txt", ""):
        with pytest.raises(ArtifactError):
            store.resolve(bad)
    with pytest.raises(ArtifactError):
        store.read_bytes("../secret.txt")


def test_symlink_escape_is_rejected(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = store.root / "escape.txt"
    link.symlink_to(outside)
    with pytest.raises(ArtifactError):
        store.read_bytes("escape.txt")


def test_size_limit_and_missing_file(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    stored = store.write_bytes(b"x" * 100)
    with pytest.raises(ArtifactError):
        store.read_bytes(stored.storage_path, max_bytes=10)
    with pytest.raises(ArtifactError):
        store.read_bytes("objects/does-not-exist")


def test_only_short_extensions_are_kept(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    stored = store.write_bytes(b"x", suffix=".this-is-way-too-long")
    assert stored.storage_path.endswith(stored.sha256)
    assert ".." not in stored.storage_path


def test_write_bytes_requires_bytes(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    with pytest.raises(ArtifactError):
        store.write_bytes("text")  # type: ignore[arg-type]
