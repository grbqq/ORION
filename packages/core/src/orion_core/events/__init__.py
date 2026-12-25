"""Domain event names shared across ORION modules.

Event payloads are persisted as append-only ResearchEvent rows. The persistence helper
lives in ``orion_infrastructure.database.events``; the names are part of the domain
vocabulary.
"""

EVENT_RESEARCH_CREATED = "research_created"
EVENT_RESEARCH_STATUS_CHANGED = "research_status_changed"
EVENT_WORKFLOW_STARTED = "workflow_started"
EVENT_WORKFLOW_AWAITING_APPROVAL = "workflow_awaiting_approval"
EVENT_WORKFLOW_STAGE_STARTED = "workflow_stage_started"
EVENT_WORKFLOW_STAGE_COMPLETED = "workflow_stage_completed"
EVENT_WORKFLOW_STAGE_FAILED = "workflow_stage_failed"
EVENT_SOURCES_SEARCHED = "sources_searched"
EVENT_SOURCES_SEARCH_FAILED = "sources_search_failed"
EVENT_CLAIM_CREATED = "claim_created"
EVENT_CITATION_ADDED = "citation_added"
EVENT_HYPOTHESIS_CREATED = "hypothesis_created"
EVENT_HYPOTHESIS_STATUS_CHANGED = "hypothesis_status_changed"
EVENT_EXPERIMENT_PROPOSED = "experiment_proposed"
EVENT_EXPERIMENT_APPROVED = "experiment_approved"
EVENT_EXPERIMENT_REJECTED = "experiment_rejected"
EVENT_EXPERIMENT_RUN_STARTED = "experiment_run_started"
EVENT_EXPERIMENT_RUN_COMPLETED = "experiment_run_completed"
EVENT_EXPERIMENT_RUN_FAILED = "experiment_run_failed"
EVENT_AUDIT_COMPLETED = "audit_completed"
EVENT_REPORT_GENERATED = "report_generated"
EVENT_WORKFLOW_PAUSE_REQUESTED = "workflow_pause_requested"
EVENT_WORKFLOW_CANCEL_REQUESTED = "workflow_cancel_requested"
EVENT_WORKFLOW_PAUSED = "workflow_paused"
EVENT_WORKFLOW_CANCELLED = "workflow_cancelled"
EVENT_WORKFLOW_COMPLETED = "workflow_completed"
EVENT_WORKFLOW_FAILED = "workflow_failed"

__all__ = [
    "EVENT_AUDIT_COMPLETED",
    "EVENT_CITATION_ADDED",
    "EVENT_CLAIM_CREATED",
    "EVENT_EXPERIMENT_APPROVED",
    "EVENT_EXPERIMENT_PROPOSED",
    "EVENT_EXPERIMENT_REJECTED",
    "EVENT_EXPERIMENT_RUN_COMPLETED",
    "EVENT_EXPERIMENT_RUN_FAILED",
    "EVENT_EXPERIMENT_RUN_STARTED",
    "EVENT_HYPOTHESIS_CREATED",
    "EVENT_HYPOTHESIS_STATUS_CHANGED",
    "EVENT_REPORT_GENERATED",
    "EVENT_RESEARCH_CREATED",
    "EVENT_RESEARCH_STATUS_CHANGED",
    "EVENT_SOURCES_SEARCHED",
    "EVENT_SOURCES_SEARCH_FAILED",
    "EVENT_WORKFLOW_AWAITING_APPROVAL",
    "EVENT_WORKFLOW_CANCELLED",
    "EVENT_WORKFLOW_CANCEL_REQUESTED",
    "EVENT_WORKFLOW_COMPLETED",
    "EVENT_WORKFLOW_FAILED",
    "EVENT_WORKFLOW_PAUSED",
    "EVENT_WORKFLOW_PAUSE_REQUESTED",
    "EVENT_WORKFLOW_STAGE_COMPLETED",
    "EVENT_WORKFLOW_STAGE_FAILED",
    "EVENT_WORKFLOW_STAGE_STARTED",
    "EVENT_WORKFLOW_STARTED",
]
