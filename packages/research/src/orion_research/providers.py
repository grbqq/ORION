"""Resolve and construct the workspace's default model provider."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from orion_core.config import Settings
from orion_infrastructure.database.models import ProviderConfiguration
from orion_providers import (
    MockProvider,
    ModelProvider,
    ProviderConfig,
    ProviderConfigurationError,
    ProviderDefaults,
    build_provider,
)
from orion_research.demo import demo_responder


def provider_config_from_record(record: ProviderConfiguration) -> ProviderConfig:
    try:
        defaults = ProviderDefaults.model_validate(record.parameters or {})
        return ProviderConfig(
            provider=record.provider,
            model=record.model,
            base_url=record.base_url,
            defaults=defaults,
        )
    except ValueError as exc:
        raise ProviderConfigurationError("The stored provider configuration is invalid.") from exc


def build_workspace_provider(
    session: Session, workspace_id: uuid.UUID, settings: Settings
) -> ModelProvider:
    record = session.scalar(
        select(ProviderConfiguration).where(
            ProviderConfiguration.workspace_id == workspace_id,
            ProviderConfiguration.is_default.is_(True),
        )
    )
    if record is None:
        raise ProviderConfigurationError(
            "No default provider configuration exists for this workspace."
        )
    config = provider_config_from_record(record)
    if config.provider == "mock":
        return MockProvider(model_id=config.model, responder=demo_responder)
    if not settings.allow_paid_provider_calls:
        raise ProviderConfigurationError(
            "Paid model-provider calls are disabled. Set ORION_ALLOW_PAID_PROVIDER_CALLS=true "
            "only after reviewing provider pricing and run limits."
        )
    return build_provider(config, settings)
