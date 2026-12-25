"""Domain event names shared across ORION modules.

Event payloads are persisted as append-only ResearchEvent rows. The persistence helper
lives in ``orion_research.events``; the names are part of the domain vocabulary.
"""

EVENT_RESEARCH_CREATED = "research_created"
EVENT_RESEARCH_STATUS_CHANGED = "research_status_changed"
EVENT_WORKFLOW_STAGE_STARTED = "workflow_stage_started"
EVENT_WORKFLOW_STAGE_COMPLETED = "workflow_stage_completed"
EVENT_WORKFLOW_STAGE_FAILED = "workflow_stage_failed"

__all__ = [
    "EVENT_RESEARCH_CREATED",
    "EVENT_RESEARCH_STATUS_CHANGED",
    "EVENT_WORKFLOW_STAGE_COMPLETED",
    "EVENT_WORKFLOW_STAGE_FAILED",
    "EVENT_WORKFLOW_STAGE_STARTED",
]
