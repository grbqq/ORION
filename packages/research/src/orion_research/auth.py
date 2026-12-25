"""Workspace bootstrap and API-key authentication.

API keys are stored as SHA-256 hashes. The plaintext is returned exactly once from
``bootstrap_workspace`` and is never persisted or logged.
"""

from __future__ import annotations

import re
import secrets
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from orion_core.config import Settings
from orion_core.errors import AuthenticationError, DomainValidationError
from orion_core.security import generate_api_key, hash_api_key
from orion_core.time import ensure_utc, utcnow
from orion_infrastructure.database.models import ApiKey, ProviderConfiguration, User, Workspace

_LAST_USED_REFRESH = timedelta(minutes=5)
_SLUG_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True, slots=True)
class Principal:
    """Authenticated identity and its single workspace boundary."""

    workspace_id: uuid.UUID
    workspace_name: str
    user_id: uuid.UUID
    api_key_id: uuid.UUID
    api_key_name: str
    api_key_prefix: str


@dataclass(frozen=True, slots=True)
class BootstrapResult:
    workspace_id: str
    workspace_name: str
    user_id: str
    email: str
    api_key_id: str
    api_key_name: str
    api_key_prefix: str
    api_key: str  # plaintext, shown once; never persisted
    provider_configuration_id: str
    provider: str
    model: str


def slugify_workspace(name: str) -> str:
    normalised = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = _SLUG_RE.sub("-", normalised.lower()).strip("-")
    slug = slug[:72].strip("-")
    return slug or "workspace"


def _default_model_for(provider: str, settings: Settings) -> str:
    if provider == "deepseek":
        return settings.deepseek_default_model
    if provider == "mock":
        return "mock-orion-v1"
    raise DomainValidationError("provider must be 'deepseek' or 'mock'.")


def _ensure_provider_configuration(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    settings: Settings,
    provider: str,
) -> ProviderConfiguration:
    existing = session.scalar(
        select(ProviderConfiguration).where(
            ProviderConfiguration.workspace_id == workspace_id,
            ProviderConfiguration.name == "default",
        )
    )
    if existing is not None:
        return existing
    has_default = session.scalar(
        select(ProviderConfiguration.id).where(
            ProviderConfiguration.workspace_id == workspace_id,
            ProviderConfiguration.is_default.is_(True),
        )
    )
    configuration = ProviderConfiguration(
        workspace_id=workspace_id,
        name="default",
        provider=provider,
        model=_default_model_for(provider, settings),
        base_url=settings.deepseek_base_url if provider == "deepseek" else None,
        parameters={
            "temperature": 0.0,
            "max_tokens": 2048,
            "timeout_seconds": settings.provider_timeout_seconds,
            "max_retries": settings.provider_max_retries,
            "thinking": False,
        },
        is_default=has_default is None,
    )
    session.add(configuration)
    session.flush()
    return configuration


def bootstrap_workspace(
    session: Session,
    settings: Settings,
    *,
    workspace_name: str = "Default Workspace",
    email: str = "local@orion.invalid",
    display_name: str = "Local Researcher",
    api_key_name: str = "local",
    provider: str | None = None,
) -> BootstrapResult:
    """Create (or reuse) the local user/workspace and issue a new API key.

    Repeated calls with the same email/workspace reuse the records and issue another
    API key (useful for rotation). The plaintext key is only present in the result.
    """

    name = workspace_name.strip()
    if not name:
        raise DomainValidationError("workspace_name must not be blank.")
    if len(name) > 160:
        raise DomainValidationError("workspace_name must be at most 160 characters.")
    email_normalised = email.strip().lower()
    if "@" not in email_normalised or len(email_normalised) > 320:
        raise DomainValidationError("email must be a valid-looking address.")
    display = display_name.strip()
    if not display:
        raise DomainValidationError("display_name must not be blank.")
    key_name = api_key_name.strip()
    if not key_name:
        raise DomainValidationError("api_key_name must not be blank.")
    selected_provider = (provider or settings.default_provider).strip().lower()
    _default_model_for(selected_provider, settings)

    user = session.scalar(select(User).where(User.email == email_normalised))
    if user is None:
        user = User(email=email_normalised, display_name=display)
        session.add(user)
        session.flush()

    slug = slugify_workspace(name)
    workspace = session.scalar(select(Workspace).where(Workspace.slug == slug))
    if workspace is not None and workspace.owner_id != user.id:
        slug = f"{slug}-{secrets.token_hex(3)}"
        workspace = None
    if workspace is None:
        workspace = Workspace(name=name, slug=slug, owner_id=user.id)
        session.add(workspace)
        session.flush()

    configuration = _ensure_provider_configuration(
        session,
        workspace_id=workspace.id,
        settings=settings,
        provider=selected_provider,
    )

    material = generate_api_key()
    api_key = ApiKey(
        workspace_id=workspace.id,
        name=key_name,
        key_prefix=material.prefix,
        key_hash=material.key_hash,
    )
    session.add(api_key)
    session.flush()
    result = BootstrapResult(
        workspace_id=str(workspace.id),
        workspace_name=workspace.name,
        user_id=str(user.id),
        email=user.email,
        api_key_id=str(api_key.id),
        api_key_name=api_key.name,
        api_key_prefix=api_key.key_prefix,
        api_key=material.plaintext,
        provider_configuration_id=str(configuration.id),
        provider=configuration.provider,
        model=configuration.model,
    )
    session.commit()
    return result


def authenticate_api_key(session: Session, plaintext: str) -> Principal:
    """Resolve a bearer token to a workspace principal, or raise AuthenticationError."""

    if not plaintext or not plaintext.strip():
        raise AuthenticationError("A valid API key is required.")
    key_hash = hash_api_key(plaintext.strip())
    row = session.execute(
        select(ApiKey, Workspace)
        .join(Workspace, Workspace.id == ApiKey.workspace_id)
        .where(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
    ).first()
    if row is None:
        raise AuthenticationError("The API key is invalid or has been revoked.")
    api_key, workspace = row
    now = utcnow()
    last_used = ensure_utc(api_key.last_used_at) if api_key.last_used_at is not None else None
    if last_used is None or last_used <= now - _LAST_USED_REFRESH:
        session.execute(update(ApiKey).where(ApiKey.id == api_key.id).values(last_used_at=now))
        session.commit()
        api_key.last_used_at = now
    return Principal(
        workspace_id=workspace.id,
        workspace_name=workspace.name,
        user_id=workspace.owner_id,
        api_key_id=api_key.id,
        api_key_name=api_key.name,
        api_key_prefix=api_key.key_prefix,
    )
