"""Contract tests for the literature client boundary."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from orion_core.config import Settings
from orion_literature import (
    CrossrefClient,
    LiteratureClient,
    LiteratureService,
    OpenAlexClient,
    build_literature_service,
)

LITERATURE_SRC = (
    Path(__file__).resolve().parents[2] / "packages" / "literature" / "src" / "orion_literature"
)

FORBIDDEN_IMPORTS = {
    "fastapi",
    "orion_research",
    "orion_api",
    "orion_agents",
    "orion_providers",
    "orion_experiments",
    "orion_auditor",
    "orion_reporting",
}


def test_literature_package_does_not_import_workflow_or_http_framework() -> None:
    violations: list[str] = []
    for path in sorted(LITERATURE_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                root = name.split(".")[0]
                if root in FORBIDDEN_IMPORTS:
                    violations.append(f"{path.name}: {name}")
    assert violations == []


def test_initial_clients_implement_the_literature_contract() -> None:
    for client in (OpenAlexClient(), CrossrefClient()):
        assert isinstance(client, LiteratureClient)
        assert client.provider_name in {"openalex", "crossref"}
        assert callable(client.search)
        assert callable(client.get_by_doi)
        assert callable(client.aclose)


@pytest.mark.asyncio
async def test_factory_builds_both_providers_and_closes() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        literature_contact_email="research@example.test",
        literature_timeout_seconds=15.0,
        literature_max_retries=1,
    )
    service = build_literature_service(settings)
    assert isinstance(service, LiteratureService)
    assert set(service.clients) == {"openalex", "crossref"}
    assert service.provider_order == ["openalex", "crossref"]
    assert isinstance(service.clients["openalex"], OpenAlexClient)
    assert isinstance(service.clients["crossref"], CrossrefClient)
    await service.aclose()
