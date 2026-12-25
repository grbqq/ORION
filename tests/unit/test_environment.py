from __future__ import annotations

import re

import pytest

from orion_infrastructure.execution.environment import collect_environment, detect_git_commit


def test_environment_snapshot_is_safe_and_complete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-never-record-this")
    monkeypatch.setenv("ORION_GIT_COMMIT", "abcdef123456")
    snapshot = collect_environment()
    assert snapshot["orion_version"]
    assert snapshot["git_commit"] == "abcdef123456"
    assert snapshot["python_version"].startswith("3.")
    assert snapshot["platform"]
    assert snapshot["packages"]["orion-core"]
    assert "sk-never-record-this" not in str(snapshot)
    assert "DEEPSEEK_API_KEY" not in str(snapshot)


def test_invalid_git_commit_env_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORION_GIT_COMMIT", "not a commit; rm -rf /")
    commit = detect_git_commit()
    assert commit is None or re.fullmatch(r"[0-9a-f]{7,40}", commit)
