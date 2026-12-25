from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from orion_core.config import Settings
from orion_core.errors import AuthenticationError
from orion_core.security import hash_api_key
from orion_infrastructure.database.models import (
    ApiKey,
    ProviderConfiguration,
    ResearchProject,
    User,
    Workspace,
)
from orion_research.auth import (
    BootstrapResult,
    authenticate_api_key,
    bootstrap_workspace,
    slugify_workspace,
)


def test_slugify_workspace() -> None:
    assert slugify_workspace("Default Workspace") == "default-workspace"
    assert slugify_workspace("  My  Research!! Project ") == "my-research-project"
    assert slugify_workspace("!!!") == "workspace"
    assert len(slugify_workspace("x" * 200)) <= 72


def test_bootstrap_persists_identity_and_hashed_key(
    client: TestClient, bootstrap: BootstrapResult
) -> None:
    workspace_id = uuid.UUID(bootstrap.workspace_id)
    user_id = uuid.UUID(bootstrap.user_id)
    key_id = uuid.UUID(bootstrap.api_key_id)
    config_id = uuid.UUID(bootstrap.provider_configuration_id)
    assert bootstrap.api_key.startswith("orion_")
    assert bootstrap.api_key_prefix == bootstrap.api_key[:14]

    with client.app.state.database.session_scope() as session:
        user = session.get(User, user_id)
        workspace = session.get(Workspace, workspace_id)
        key = session.get(ApiKey, key_id)
        config = session.get(ProviderConfiguration, config_id)
        assert user is not None and workspace is not None and key is not None
        assert config is not None
        assert workspace.owner_id == user.id
        assert key.workspace_id == workspace.id
        assert key.key_hash == hash_api_key(bootstrap.api_key)
        assert key.key_prefix == bootstrap.api_key_prefix
        assert key.revoked_at is None
        assert key.last_used_at is None
        assert key.key_hash != bootstrap.api_key
        # The plaintext key is not stored anywhere in the row.
        row_values = " ".join(str(value) for value in vars(key).values())
        assert bootstrap.api_key not in row_values
        assert config.workspace_id == workspace.id
        assert config.provider == "mock"
        assert config.model == "mock-orion-v1"
        assert config.is_default is True
        assert "api_key" not in str(config.parameters).lower()
        assert "secret" not in str(config.parameters).lower()


def test_bootstrap_reuses_identity_and_issues_new_key(
    client: TestClient, test_settings: Settings, bootstrap: BootstrapResult
) -> None:
    session = client.app.state.database.session()
    try:
        second = bootstrap_workspace(
            session,
            test_settings,
            workspace_name="Test Workspace",
            email="researcher@example.test",
            api_key_name="rotation",
        )
        assert second.workspace_id == bootstrap.workspace_id
        assert second.user_id == bootstrap.user_id
        assert second.api_key_id != bootstrap.api_key_id
        assert second.api_key != bootstrap.api_key
        assert second.provider_configuration_id == bootstrap.provider_configuration_id
        assert session.scalar(select(func.count(ApiKey.id))) == 2
        assert session.scalar(select(func.count(ResearchProject.id))) == 0
    finally:
        session.close()


def test_authenticate_api_key_returns_principal_and_updates_last_used(
    client: TestClient, bootstrap: BootstrapResult
) -> None:
    session = client.app.state.database.session()
    try:
        principal = authenticate_api_key(session, bootstrap.api_key)
        assert str(principal.workspace_id) == bootstrap.workspace_id
        assert str(principal.user_id) == bootstrap.user_id
        assert principal.workspace_name == "Test Workspace"
        assert principal.api_key_prefix == bootstrap.api_key_prefix
        key = session.get(ApiKey, uuid.UUID(bootstrap.api_key_id))
        assert key is not None
        assert key.last_used_at is not None
    finally:
        session.close()


def test_authenticate_rejects_bad_and_revoked_keys(
    client: TestClient, bootstrap: BootstrapResult
) -> None:
    session = client.app.state.database.session()
    try:
        with pytest.raises(AuthenticationError):
            authenticate_api_key(session, "orion_not-a-real-key")
        with pytest.raises(AuthenticationError):
            authenticate_api_key(session, "")
        key = session.get(ApiKey, uuid.UUID(bootstrap.api_key_id))
        assert key is not None
        from orion_core.time import utcnow

        key.revoked_at = utcnow()
        session.commit()
        with pytest.raises(AuthenticationError):
            authenticate_api_key(session, bootstrap.api_key)
    finally:
        session.close()


def test_protected_route_rejects_missing_and_invalid_credentials(
    client: TestClient, bootstrap: BootstrapResult
) -> None:
    missing = client.get("/api/v1/projects")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "authentication_required"
    assert missing.headers["WWW-Authenticate"] == "Bearer"
    assert missing.headers["X-Request-ID"] == missing.json()["error"]["request_id"]

    invalid = client.get("/api/v1/projects", headers={"Authorization": "Bearer orion_wrong-token"})
    assert invalid.status_code == 401
    assert invalid.json()["error"]["code"] == "authentication_required"
    assert "orion_wrong-token" not in invalid.text

    basic = client.get("/api/v1/projects", headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert basic.status_code == 401

    valid = client.get("/api/v1/projects", headers={"Authorization": f"Bearer {bootstrap.api_key}"})
    assert valid.status_code == 200
    assert valid.json()["total"] == 0


def test_bootstrap_rejects_unknown_provider(client: TestClient, test_settings: Settings) -> None:
    session = client.app.state.database.session()
    try:
        from orion_core.errors import DomainValidationError

        with pytest.raises(DomainValidationError):
            bootstrap_workspace(
                session,
                test_settings,
                email="bad-provider@example.test",
                provider="not-a-provider",
            )
    finally:
        session.close()
