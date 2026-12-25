"""Append-only research event helpers and event-name re-exports."""

from __future__ import annotations

from orion_core.events import (
    EVENT_CITATION_ADDED,
    EVENT_CLAIM_CREATED,
    EVENT_RESEARCH_CREATED,
    EVENT_RESEARCH_STATUS_CHANGED,
    EVENT_SOURCES_SEARCH_FAILED,
    EVENT_SOURCES_SEARCHED,
    EVENT_WORKFLOW_STAGE_COMPLETED,
    EVENT_WORKFLOW_STAGE_FAILED,
    EVENT_WORKFLOW_STAGE_STARTED,
)
from orion_infrastructure.database.events import record_research_event

__all__ = [
    "EVENT_CITATION_ADDED",
    "EVENT_CLAIM_CREATED",
    "EVENT_RESEARCH_CREATED",
    "EVENT_RESEARCH_STATUS_CHANGED",
    "EVENT_SOURCES_SEARCHED",
    "EVENT_SOURCES_SEARCH_FAILED",
    "EVENT_WORKFLOW_STAGE_COMPLETED",
    "EVENT_WORKFLOW_STAGE_FAILED",
    "EVENT_WORKFLOW_STAGE_STARTED",
    "record_research_event",
]
