"""Overview, workspace, and non-secret provider configuration routes."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import SessionDep, SettingsDep
from orion_core.domain.types import UTCDateTime
from orion_core.errors import DomainValidationError, NotFoundError
from orion_core.time import utcnow
from orion_infrastructure.database.models import (
    AuditFinding,
    AuditRecord,
    Experiment,
    Hypothesis,
    ProviderConfiguration,
    Report,
    Research,
    ResearchEvent,
    ResearchProject,
    Source,
    User,
    Workspace,
)
from orion_providers import ProviderConfig, ProviderDefaults

router = APIRouter(tags=["workspace"])


class ProviderRead(BaseModel):
    id: uuid.UUID
    name: str
    provider: str
    model: str
    base_url: str | None
    parameters: dict[str, Any]
    is_default: bool
    deepseek_key_configured: bool
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ProviderListResponse(BaseModel):
    items: list[ProviderRead]
    deepseek_key_configured: bool
    paid_provider_calls_allowed: bool


class ProviderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["mock", "deepseek"]
    model: str = Field(min_length=1, max_length=128)
    base_url: str | None = Field(default=None, max_length=500)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=32_768)
    timeout_seconds: float | None = Field(default=None, gt=0.0, le=600.0)
    max_retries: int | None = Field(default=None, ge=0, le=5)
    thinking: bool | None = None
    parameters: dict[str, Any] | None = None


class WorkspaceRead(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    owner_email: str | None
    api_key_name: str | None
    api_key_prefix: str | None
    research_count: int
    project_count: int
    created_at: UTCDateTime


class OverviewCounts(BaseModel):
    projects: int
    active_researches: int
    completed_researches: int
    running_experiments: int
    sources: int
    hypotheses: int
    experiments: int
    audits: int
    reports: int


class OverviewActivity(BaseModel):
    id: uuid.UUID
    research_id: uuid.UUID | None
    research_title: str | None
    event_type: str
    stage: str | None
    actor: str | None
    payload: dict[str, Any] | None
    created_at: UTCDateTime


class OverviewFinding(BaseModel):
    id: uuid.UUID
    audit_record_id: uuid.UUID | None
    research_id: uuid.UUID | None
    research_title: str | None
    check_id: str
    result: str
    severity: str
    message: str
    verification_method: str | None
    timestamp: UTCDateTime


class OverviewRead(BaseModel):
    counts: OverviewCounts
    research_status_counts: dict[str, int]
    recent_activity: list[OverviewActivity]
    recent_findings: list[OverviewFinding]


def _deepseek_configured(settings: Any) -> bool:
    secret = getattr(settings, "deepseek_api_key", None)
    if secret is None:
        return False
    value = secret.get_secret_value() if hasattr(secret, "get_secret_value") else str(secret)
    return bool(value and value.strip())


def _provider_read(record: ProviderConfiguration, settings: Any) -> ProviderRead:
    return ProviderRead(
        id=record.id,
        name=record.name,
        provider=record.provider,
        model=record.model,
        base_url=record.base_url,
        parameters=dict(record.parameters),
        is_default=record.is_default,
        deepseek_key_configured=_deepseek_configured(settings),
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _default_configuration(
    session: SessionDep, workspace_id: uuid.UUID
) -> ProviderConfiguration | None:
    return session.scalar(
        select(ProviderConfiguration).where(
            ProviderConfiguration.workspace_id == workspace_id,
            ProviderConfiguration.is_default.is_(True),
        )
    )


def _count(session: SessionDep, model: Any, workspace_id: uuid.UUID) -> int:
    return int(
        session.scalar(select(func.count(model.id)).where(model.workspace_id == workspace_id)) or 0
    )


@router.get(
    "/overview",
    response_model=OverviewRead,
    summary="Workspace dashboard overview",
)
def overview(
    principal: CurrentPrincipal,
    session: SessionDep,
) -> OverviewRead:
    workspace_id = principal.workspace_id
    active_research = int(
        session.scalar(
            select(func.count(Research.id)).where(
                Research.workspace_id == workspace_id,
                Research.status.in_(["PLANNED", "RUNNING", "REVIEWING", "PAUSED"]),
            )
        )
        or 0
    )
    completed_research = int(
        session.scalar(
            select(func.count(Research.id)).where(
                Research.workspace_id == workspace_id,
                Research.status == "COMPLETED",
            )
        )
        or 0
    )
    running_experiments = int(
        session.scalar(
            select(func.count(Experiment.id)).where(
                Experiment.workspace_id == workspace_id,
                Experiment.status == "RUNNING",
            )
        )
        or 0
    )
    status_rows = session.execute(
        select(Research.status, func.count(Research.id))
        .where(Research.workspace_id == workspace_id)
        .group_by(Research.status)
    ).all()
    research_status_counts = {str(status.value): int(count) for status, count in status_rows}
    event_rows = session.execute(
        select(ResearchEvent, Research.title)
        .join(Research, Research.id == ResearchEvent.research_id)
        .where(Research.workspace_id == workspace_id)
        .order_by(ResearchEvent.created_at.desc())
        .limit(12)
    ).all()
    recent_activity = [
        OverviewActivity(
            id=event.id,
            research_id=event.research_id,
            research_title=research_title,
            event_type=event.event_type,
            stage=event.stage,
            actor=event.actor,
            payload=dict(event.payload) if event.payload is not None else None,
            created_at=event.created_at,
        )
        for event, research_title in event_rows
    ]
    finding_rows = session.execute(
        select(AuditFinding, AuditRecord.research_id, Research.title)
        .join(AuditRecord, AuditRecord.id == AuditFinding.audit_record_id)
        .join(Research, Research.id == AuditRecord.research_id)
        .where(AuditRecord.workspace_id == workspace_id)
        .order_by(AuditFinding.timestamp.desc())
        .limit(10)
    ).all()
    recent_findings = [
        OverviewFinding(
            id=finding.id,
            audit_record_id=finding.audit_record_id,
            research_id=research_id,
            research_title=research_title,
            check_id=finding.check_id,
            result=finding.result.value,
            severity=finding.severity.value,
            message=finding.message,
            verification_method=finding.verification_method.value,
            timestamp=finding.timestamp,
        )
        for finding, research_id, research_title in finding_rows
    ]
    return OverviewRead(
        counts=OverviewCounts(
            projects=_count(session, ResearchProject, workspace_id),
            active_researches=active_research,
            completed_researches=completed_research,
            running_experiments=running_experiments,
            sources=_count(session, Source, workspace_id),
            hypotheses=_count(session, Hypothesis, workspace_id),
            experiments=_count(session, Experiment, workspace_id),
            audits=_count(session, AuditRecord, workspace_id),
            reports=_count(session, Report, workspace_id),
        ),
        research_status_counts=research_status_counts,
        recent_activity=recent_activity,
        recent_findings=recent_findings,
    )


@router.get("/workspace", response_model=WorkspaceRead, summary="Current workspace")
def get_workspace(principal: CurrentPrincipal, session: SessionDep) -> WorkspaceRead:
    workspace = session.get(Workspace, principal.workspace_id)
    if workspace is None:
        raise NotFoundError("Workspace not found.")
    owner = session.get(User, workspace.owner_id)
    return WorkspaceRead(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        owner_email=owner.email if owner is not None else None,
        api_key_name=principal.api_key_name,
        api_key_prefix=principal.api_key_prefix,
        project_count=_count(session, ResearchProject, workspace.id),
        research_count=_count(session, Research, workspace.id),
        created_at=workspace.created_at,
    )


@router.get(
    "/providers",
    response_model=ProviderListResponse,
    summary="List non-secret model provider configurations",
    description="Credentials are never returned; only a boolean explains whether a DeepSeek key is set in the environment.",
)
def list_providers(
    principal: CurrentPrincipal,
    session: SessionDep,
    settings: SettingsDep,
) -> ProviderListResponse:
    records = session.scalars(
        select(ProviderConfiguration)
        .where(ProviderConfiguration.workspace_id == principal.workspace_id)
        .order_by(ProviderConfiguration.is_default.desc(), ProviderConfiguration.name.asc())
    ).all()
    return ProviderListResponse(
        items=[_provider_read(record, settings) for record in records],
        deepseek_key_configured=_deepseek_configured(settings),
        paid_provider_calls_allowed=bool(getattr(settings, "allow_paid_provider_calls", False)),
    )


@router.put(
    "/providers/default",
    response_model=ProviderRead,
    summary="Update the workspace default provider (no credentials accepted)",
)
def update_default_provider(
    payload: ProviderUpdate,
    principal: CurrentPrincipal,
    session: SessionDep,
    settings: SettingsDep,
) -> ProviderRead:
    record = _default_configuration(session, principal.workspace_id)
    if record is None:
        record = ProviderConfiguration(
            workspace_id=principal.workspace_id,
            name="default",
            is_default=True,
            provider=payload.provider,
            model=payload.model,
            parameters={},
        )
        session.add(record)
        session.flush()
    updates: dict[str, Any] = dict(payload.parameters or {})
    for field in ("temperature", "max_tokens", "timeout_seconds", "max_retries", "thinking"):
        value = getattr(payload, field)
        if value is not None:
            updates[field] = value
    merged = {**dict(record.parameters or {}), **updates}
    try:
        defaults = ProviderDefaults.model_validate(merged)
        config = ProviderConfig(
            provider=payload.provider,
            model=payload.model,
            base_url=payload.base_url,
            defaults=defaults,
        )
    except ValidationError as exc:
        raise DomainValidationError(
            "Invalid provider configuration.", details={"errors": exc.error_count()}
        ) from exc
    others = session.scalars(
        select(ProviderConfiguration).where(
            ProviderConfiguration.workspace_id == principal.workspace_id,
            ProviderConfiguration.is_default.is_(True),
            ProviderConfiguration.id != record.id,
        )
    ).all()
    for other in others:
        other.is_default = False
    record.provider = config.provider
    record.model = config.model
    record.base_url = config.base_url
    record.parameters = config.defaults.model_dump(mode="json")
    record.is_default = True
    record.updated_at = utcnow()
    session.commit()
    session.refresh(record)
    return _provider_read(record, settings)
