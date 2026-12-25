"""Contract tests for the provider boundary."""

from __future__ import annotations

import ast
from pathlib import Path

from orion_core.config import Settings
from orion_providers import (
    DeepSeekProvider,
    MockProvider,
    ModelProvider,
    ProviderConfig,
    ProviderDefaults,
    build_provider,
)

PROVIDERS_SRC = (
    Path(__file__).resolve().parents[2] / "packages" / "providers" / "src" / "orion_providers"
)

FORBIDDEN_IMPORTS = {
    "fastapi",
    "sqlalchemy",
    "alembic",
    "orion_infrastructure",
    "orion_research",
    "orion_agents",
    "orion_literature",
    "orion_experiments",
    "orion_evaluation",
    "orion_reporting",
}


def test_provider_package_is_isolated_from_application_layers() -> None:
    violations: list[str] = []
    for path in sorted(PROVIDERS_SRC.rglob("*.py")):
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


def test_both_initial_providers_implement_the_contract() -> None:
    settings = Settings(_env_file=None, environment="test")
    mock_provider = MockProvider()
    deepseek_provider = DeepSeekProvider(api_key="sk-contract-test")
    for provider in (mock_provider, deepseek_provider):
        assert isinstance(provider, ModelProvider)
        assert callable(provider.generate)
        assert callable(provider.generate_structured)
        assert callable(provider.aclose)
        assert isinstance(provider.model_id, str)
        assert provider.model_id
        assert isinstance(provider.provider_name, str)
        assert provider.supports_structured_output is True

    built_mock = build_provider(ProviderConfig(provider="mock", model="mock-orion-v1"), settings)
    assert isinstance(built_mock, MockProvider)
    built_deepseek = build_provider(
        ProviderConfig(
            provider="deepseek",
            model="deepseek-flash",
            base_url="https://api.deepseek.com",
            defaults=ProviderDefaults(thinking=False),
        ),
        Settings(
            _env_file=None,
            environment="test",
            deepseek_api_key="sk-contract-test",
        ),
    )
    assert isinstance(built_deepseek, DeepSeekProvider)
    assert built_deepseek.model_id == "deepseek-flash"


def test_provider_model_identifiers_are_distinct() -> None:
    assert MockProvider().provider_name == "mock"
    assert DeepSeekProvider(api_key="sk-contract-test").provider_name == "deepseek"
