"""Capture non-sensitive execution environment metadata for reproducibility records.

No environment variable values are captured. Only runtime versions and an optional Git
commit identifier are recorded.
"""

from __future__ import annotations

import importlib.metadata
import os
import platform
import re
import sys
from pathlib import Path
from typing import Any

from orion_core import __version__

_COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")
_VERSION_PACKAGES = ("orion-core", "sqlalchemy", "numpy", "pandas", "scikit-learn")


def _read_git_commit_from_disk(root: Path) -> str | None:
    """Read HEAD without spawning a subprocess; supports loose refs and packed-refs."""

    git_dir = root / ".git"
    if not git_dir.is_dir():
        return None
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if _COMMIT_RE.match(head):
        return head
    if not head.startswith("ref: "):
        return None
    ref = head.removeprefix("ref: ").strip()
    if not ref.startswith("refs/") or ".." in ref:
        return None
    direct = git_dir / ref
    if direct.is_file():
        try:
            candidate = direct.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        return candidate if _COMMIT_RE.match(candidate) else None
    packed = git_dir / "packed-refs"
    if packed.is_file():
        try:
            for line in packed.read_text(encoding="utf-8").splitlines():
                if line.startswith("#") or not line.strip():
                    continue
                parts = line.split()
                if len(parts) == 2 and parts[1] == ref and _COMMIT_RE.match(parts[0]):
                    return parts[0]
        except OSError:
            return None
    return None


def detect_git_commit() -> str | None:
    """Return the Git commit from ``ORION_GIT_COMMIT`` or the local repository."""

    configured = os.environ.get("ORION_GIT_COMMIT", "").strip()
    if _COMMIT_RE.match(configured):
        return configured
    repo_root = Path(__file__).resolve().parents[4]
    commit = _read_git_commit_from_disk(repo_root)
    if commit and _COMMIT_RE.match(commit):
        return commit
    return None


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def collect_environment() -> dict[str, Any]:
    """Collect a bounded, non-sensitive environment snapshot."""

    versions = {
        package: version
        for package in _VERSION_PACKAGES
        if (version := _package_version(package)) is not None
    }
    return {
        "orion_version": __version__,
        "git_commit": detect_git_commit(),
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "system": sys.platform,
        "packages": versions,
    }
