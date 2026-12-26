"""Server-sent event stream for live research progress.

The transport is Server-Sent Events over an ordinary authenticated GET request. Since
browser ``EventSource`` cannot attach an Authorization header, the web client consumes
the stream with an authenticated ``fetch`` and parses the SSE frames itself.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from orion_core.domain.enums import ResearchStatus
from orion_core.errors import NotFoundError
from orion_core.time import isoformat_utc
from orion_infrastructure.database.models import Research, ResearchEvent

# Importing ResearchEventRead would be circular with schemas? schemas imports nothing from
# this module; we shape the event payload directly to keep the transport lean.

_TERMINAL_STATUSES = {
    ResearchStatus.COMPLETED,
    ResearchStatus.FAILED,
    ResearchStatus.CANCELLED,
}


def _event_payload(event: ResearchEvent) -> dict[str, object]:
    return {
        "id": str(event.id),
        "research_id": str(event.research_id),
        "event_type": event.event_type,
        "stage": event.stage,
        "actor": event.actor,
        "payload": event.payload,
        "created_at": isoformat_utc(event.created_at),
    }


def _sse_frame(event: ResearchEvent) -> str:
    data = json.dumps(_event_payload(event), ensure_ascii=False, separators=(",", ":"))
    return f"id: {event.id}\nevent: research_event\ndata: {data}\n\n"


def _after_filter(cursor: tuple[datetime, uuid.UUID]) -> Any:
    created_at, event_id = cursor
    return or_(
        ResearchEvent.created_at > created_at,
        and_(ResearchEvent.created_at == created_at, ResearchEvent.id > event_id),
    )


def validate_event_cursor(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    after_event_id: uuid.UUID | None,
) -> None:
    """Reject a cursor that does not belong to the research before the stream starts."""

    if after_event_id is None:
        return
    event_id = session.scalar(
        select(ResearchEvent.id).where(
            ResearchEvent.id == after_event_id,
            ResearchEvent.research_id == research_id,
            ResearchEvent.workspace_id == workspace_id,
        )
    )
    if event_id is None:
        raise NotFoundError("The event cursor does not belong to this research.")


async def research_event_stream(
    session_factory: Callable[[], Session],
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    after_event_id: uuid.UUID | None = None,
    poll_seconds: float = 0.5,
    heartbeat_seconds: float = 15.0,
) -> AsyncIterator[str]:
    """Yield SSE frames for research events after ``after_event_id``.

    With no cursor, the stream starts at the current tail so the client can load the
    historical timeline through the REST endpoint and receive only new events. A cursor
    that does not belong to this research is rejected. The stream ends when the research
    reaches a terminal lifecycle state and all available events have been flushed.
    """

    if poll_seconds <= 0 or heartbeat_seconds <= 0:
        raise ValueError("poll and heartbeat intervals must be positive")
    session = session_factory()
    try:
        research = session.scalar(
            select(Research).where(
                Research.id == research_id, Research.workspace_id == workspace_id
            )
        )
        if research is None:
            raise NotFoundError("Research not found.")
        cursor: tuple[datetime, uuid.UUID] | None = None
        if after_event_id is not None:
            event = session.scalar(
                select(ResearchEvent).where(
                    ResearchEvent.id == after_event_id,
                    ResearchEvent.research_id == research_id,
                    ResearchEvent.workspace_id == workspace_id,
                )
            )
            if event is None:
                raise NotFoundError("The event cursor does not belong to this research.")
            cursor = (event.created_at, event.id)
        else:
            latest = session.scalar(
                select(ResearchEvent)
                .where(
                    ResearchEvent.research_id == research_id,
                    ResearchEvent.workspace_id == workspace_id,
                )
                .order_by(ResearchEvent.created_at.desc(), ResearchEvent.id.desc())
                .limit(1)
            )
            if latest is not None:
                cursor = (latest.created_at, latest.id)
    finally:
        session.close()

    yield "retry: 3000\n\n"
    last_keepalive = time.monotonic()
    while True:
        session = session_factory()
        try:
            query = (
                select(ResearchEvent)
                .where(
                    ResearchEvent.research_id == research_id,
                    ResearchEvent.workspace_id == workspace_id,
                )
                .order_by(ResearchEvent.created_at.asc(), ResearchEvent.id.asc())
                .limit(200)
            )
            if cursor is not None:
                query = query.where(_after_filter(cursor))
            events = list(session.scalars(query))
            research = session.scalar(
                select(Research).where(
                    Research.id == research_id, Research.workspace_id == workspace_id
                )
            )
            terminal = research is not None and research.status in _TERMINAL_STATUSES
        finally:
            session.close()

        frames = [_sse_frame(event) for event in events]
        if events:
            last = events[-1]
            cursor = (last.created_at, last.id)
        for frame in frames:
            yield frame
        if terminal and not events:
            return
        now = time.monotonic()
        if now - last_keepalive >= heartbeat_seconds:
            yield ": keepalive\n\n"
            last_keepalive = now
        await asyncio.sleep(poll_seconds)
