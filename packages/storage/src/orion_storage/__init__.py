"""Content-addressed local filesystem storage for ORION artifacts and datasets."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from orion_core.errors import ArtifactError

_EXTENSION_RE = re.compile(r"^\.[A-Za-z0-9]{1,8}$")


@dataclass(frozen=True, slots=True)
class StoredFile:
    storage_path: str
    sha256: str
    size_bytes: int


class LocalArtifactStore:
    """Write-once, content-addressed files under a confined root.

    Files are stored at ``objects/<first two hex>/<sha256><suffix>``. The relative
    storage path is what application records persist; absolute paths are never
    returned by the API. Writes are atomic and never overwrite different bytes.
    """

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._objects = self.root / "objects"
        self._objects.mkdir(parents=True, exist_ok=True)

    def _safe_suffix(self, suffix: str) -> str:
        candidate = suffix.strip().lower()
        return candidate if _EXTENSION_RE.match(candidate) else ""

    def write_bytes(self, data: bytes, *, suffix: str = "") -> StoredFile:
        if not isinstance(data, (bytes, bytearray)):
            raise ArtifactError("Artifact data must be bytes.")
        payload = bytes(data)
        digest = hashlib.sha256(payload).hexdigest()
        extension = self._safe_suffix(suffix)
        relative = f"objects/{digest[:2]}/{digest}{extension}"
        destination = self.resolve(relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            if destination.stat().st_size == len(payload) and self._sha256(destination) == digest:
                return StoredFile(relative, digest, len(payload))
            raise ArtifactError("An existing artifact has different content for the same digest.")
        fd, temporary_name = tempfile.mkstemp(prefix=".tmp-", dir=destination.parent)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, destination)
        except OSError as exc:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)
            raise ArtifactError("Could not write the artifact.") from exc
        return StoredFile(relative, digest, len(payload))

    def write_text(self, text: str, *, suffix: str = ".txt", encoding: str = "utf-8") -> StoredFile:
        return self.write_bytes(text.encode(encoding), suffix=suffix)

    def resolve(self, storage_path: str) -> Path:
        if not storage_path or len(storage_path) > 500:
            raise ArtifactError("Invalid artifact path.")
        candidate = Path(storage_path)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ArtifactError("Artifact path must be relative and confined.")
        resolved = (self.root / candidate).resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ArtifactError("Artifact path escapes the storage root.") from exc
        return resolved

    def read_bytes(self, storage_path: str, *, max_bytes: int | None = None) -> bytes:
        path = self.resolve(storage_path)
        if not path.is_file():
            raise ArtifactError("Artifact file not found.")
        if path.is_symlink():
            raise ArtifactError("Artifact symlinks are not allowed.")
        if max_bytes is not None and path.stat().st_size > max_bytes:
            raise ArtifactError("Artifact exceeds the allowed size.")
        try:
            return path.read_bytes()
        except OSError as exc:
            raise ArtifactError("Could not read the artifact.") from exc

    def verify_checksum(self, storage_path: str, expected_sha256: str) -> bytes:
        data = self.read_bytes(storage_path)
        if hashlib.sha256(data).hexdigest() != expected_sha256:
            raise ArtifactError("Artifact checksum verification failed.")
        return data

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def unique_suffix(self) -> str:
        # Utility for callers that need a bounded, non-sensitive temp label.
        return uuid.uuid4().hex[:8]


__all__ = ["LocalArtifactStore", "StoredFile"]
