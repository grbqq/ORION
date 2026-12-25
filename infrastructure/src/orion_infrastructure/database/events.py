"""Persistence helper for append-only research events.

Shared by application modules that must record events without depending on the
workflow package.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from orion_core.domain.enums import ResearchStage
from orion_infrastructure.database.models import ResearchEvent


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
