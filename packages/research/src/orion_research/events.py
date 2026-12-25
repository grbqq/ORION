"""Append-only research event helpers."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from orion_core.domain.enums import ResearchStage
from orion_core.events import (
    EVENT_RESEARCH_CREATED,
    EVENT_RESEARCH_STATUS_CHANGED,
    EVENT_WORKFLOW_STAGE_COMPLETED,
    EVENT_WORKFLOW_STAGE_FAILED,
    EVENT_WORKFLOW_STAGE_STARTED,
)
from orion_infrastructure.database.models import ResearchEvent

__all__ = [
    "EVENT_RESEARCH_CREATED",
    "EVENT_RESEARCH_STATUS_CHANGED",
    "EVENT_WORKFLOW_STAGE_COMPLETED",
    "EVENT_WORKFLOW_STAGE_FAILED",
    "EVENT_WORKFLOW_STAGE_STARTED",
    "record_research_event",
]


def record_research_event(
    session: Session,
    *,
    research_id: uuid.UUID,
    workspace_id: uuid.UUID,
    event_type: str,
    stage: ResearchStage | str | None = None,
    actor: str = "system",
    payload: dict[str, Any] | None = None,
) -> ResearchEvent:
    """Add an event to the current transaction; the caller owns the commit."""

    stage_value: str | None = stage.value if isinstance(stage, ResearchStage) else stage
    event = ResearchEvent(
        workspace_id=workspace_id,
        research_id=research_id,
        event_type=event_type,
        stage=stage_value,
        actor=actor,
        payload=payload or {},
    )
    session.add(event)
    return event
