"""Contract: ORION core must stay free of infrastructure and provider imports."""

from __future__ import annotations

import ast
from pathlib import Path

CORE_SRC = Path(__file__).resolve().parents[2] / "packages" / "core" / "src" / "orion_core"

FORBIDDEN_MODULES = {
    "fastapi",
    "starlette",
    "sqlalchemy",
    "alembic",
    "httpx",
    "networkx",
    "numpy",
    "pandas",
    "scipy",
    "sklearn",
    "subprocess",
    "pickle",
}


def _core_files() -> list[Path]:
    return sorted(CORE_SRC.rglob("*.py"))


def test_core_package_exists() -> None:
    assert CORE_SRC.is_dir()
    assert _core_files()


def test_core_imports_no_forbidden_modules() -> None:
    violations: list[str] = []
    for path in _core_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in FORBIDDEN_MODULES:
                        violations.append(f"{path.name}: import {alias.name}")
                    if root.startswith("orion_") and root != "orion_core":
                        violations.append(f"{path.name}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    continue
                root = (node.module or "").split(".")[0]
                if root in FORBIDDEN_MODULES:
                    violations.append(f"{path.name}: from {node.module}")
                if root.startswith("orion_") and root != "orion_core":
                    violations.append(f"{path.name}: from {node.module}")
    assert violations == []


def test_core_has_no_dynamic_code_execution() -> None:
    violations: list[str] = []
    for path in _core_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"eval", "exec", "compile", "__import__"}
            ):
                violations.append(f"{path.name}: {node.func.id}()")
    assert violations == []
