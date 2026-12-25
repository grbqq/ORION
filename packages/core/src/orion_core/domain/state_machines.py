"""Explicit state-transition rules.

These functions are pure and are the single authority for allowed status changes.
Services must call them before changing persisted status; invalid transitions raise
``StateTransitionError``.
"""

from __future__ import annotations

from collections.abc import Collection

from orion_core.domain.enums import (
    ExperimentRunStatus,
    ExperimentStatus,
    HypothesisStatus,
    ProjectStatus,
    ResearchStatus,
)
from orion_core.errors import StateTransitionError

_PROJECT_TRANSITIONS: dict[ProjectStatus, frozenset[ProjectStatus]] = {
    ProjectStatus.DRAFT: frozenset({ProjectStatus.ACTIVE, ProjectStatus.ARCHIVED}),
    ProjectStatus.ACTIVE: frozenset({ProjectStatus.COMPLETED, ProjectStatus.ARCHIVED}),
    ProjectStatus.COMPLETED: frozenset({ProjectStatus.ARCHIVED}),
    ProjectStatus.ARCHIVED: frozenset(),
}

_RESEARCH_TRANSITIONS: dict[ResearchStatus, frozenset[ResearchStatus]] = {
    ResearchStatus.DRAFT: frozenset({ResearchStatus.PLANNED, ResearchStatus.CANCELLED}),
    ResearchStatus.PLANNED: frozenset(
        {ResearchStatus.RUNNING, ResearchStatus.FAILED, ResearchStatus.CANCELLED}
    ),
    ResearchStatus.RUNNING: frozenset(
        {
            ResearchStatus.PAUSED,
            ResearchStatus.REVIEWING,
            ResearchStatus.COMPLETED,
            ResearchStatus.FAILED,
            ResearchStatus.CANCELLED,
        }
    ),
    ResearchStatus.PAUSED: frozenset(
        {ResearchStatus.RUNNING, ResearchStatus.FAILED, ResearchStatus.CANCELLED}
    ),
    ResearchStatus.REVIEWING: frozenset(
        {ResearchStatus.RUNNING, ResearchStatus.FAILED, ResearchStatus.CANCELLED}
    ),
    ResearchStatus.FAILED: frozenset({ResearchStatus.PLANNED, ResearchStatus.CANCELLED}),
    ResearchStatus.COMPLETED: frozenset(),
    ResearchStatus.CANCELLED: frozenset(),
}

_HYPOTHESIS_TRANSITIONS: dict[HypothesisStatus, frozenset[HypothesisStatus]] = {
    HypothesisStatus.PROPOSED: frozenset(
        {HypothesisStatus.REVIEWED, HypothesisStatus.READY_FOR_TESTING, HypothesisStatus.REJECTED}
    ),
    HypothesisStatus.REVIEWED: frozenset(
        {HypothesisStatus.READY_FOR_TESTING, HypothesisStatus.REJECTED}
    ),
    HypothesisStatus.READY_FOR_TESTING: frozenset(
        {HypothesisStatus.TESTING, HypothesisStatus.REJECTED}
    ),
    HypothesisStatus.TESTING: frozenset(
        {
            HypothesisStatus.SUPPORTED,
            HypothesisStatus.NOT_SUPPORTED,
            HypothesisStatus.INCONCLUSIVE,
        }
    ),
    HypothesisStatus.SUPPORTED: frozenset(),
    HypothesisStatus.NOT_SUPPORTED: frozenset(),
    HypothesisStatus.INCONCLUSIVE: frozenset(),
    HypothesisStatus.REJECTED: frozenset(),
}

_EXPERIMENT_TRANSITIONS: dict[ExperimentStatus, frozenset[ExperimentStatus]] = {
    ExperimentStatus.PROPOSED: frozenset({ExperimentStatus.APPROVED, ExperimentStatus.REJECTED}),
    ExperimentStatus.APPROVED: frozenset({ExperimentStatus.RUNNING, ExperimentStatus.CANCELLED}),
    ExperimentStatus.RUNNING: frozenset(
        {
            ExperimentStatus.COMPLETED,
            ExperimentStatus.FAILED,
            ExperimentStatus.CANCELLED,
        }
    ),
    # A failed experiment may be retried after approval; results are new runs.
    ExperimentStatus.FAILED: frozenset({ExperimentStatus.APPROVED, ExperimentStatus.CANCELLED}),
    ExperimentStatus.COMPLETED: frozenset(),
    ExperimentStatus.REJECTED: frozenset(),
    ExperimentStatus.CANCELLED: frozenset(),
}

_EXPERIMENT_RUN_TRANSITIONS: dict[ExperimentRunStatus, frozenset[ExperimentRunStatus]] = {
    ExperimentRunStatus.QUEUED: frozenset(
        {ExperimentRunStatus.RUNNING, ExperimentRunStatus.CANCELLED}
    ),
    ExperimentRunStatus.RUNNING: frozenset(
        {
            ExperimentRunStatus.COMPLETED,
            ExperimentRunStatus.FAILED,
            ExperimentRunStatus.CANCELLED,
        }
    ),
    ExperimentRunStatus.COMPLETED: frozenset(),
    ExperimentRunStatus.FAILED: frozenset(),
    ExperimentRunStatus.CANCELLED: frozenset(),
}


def allowed_project_transitions(status: ProjectStatus) -> frozenset[ProjectStatus]:
    return _PROJECT_TRANSITIONS[status]


def allowed_research_transitions(status: ResearchStatus) -> frozenset[ResearchStatus]:
    return _RESEARCH_TRANSITIONS[status]


def allowed_hypothesis_transitions(status: HypothesisStatus) -> frozenset[HypothesisStatus]:
    return _HYPOTHESIS_TRANSITIONS[status]


def allowed_experiment_transitions(status: ExperimentStatus) -> frozenset[ExperimentStatus]:
    return _EXPERIMENT_TRANSITIONS[status]


def allowed_experiment_run_transitions(
    status: ExperimentRunStatus,
) -> frozenset[ExperimentRunStatus]:
    return _EXPERIMENT_RUN_TRANSITIONS[status]


def _validate(
    *,
    kind: str,
    current: str,
    target: str,
    allowed: Collection[str],
) -> None:
    if target not in allowed:
        raise StateTransitionError(
            f"Invalid {kind} transition from {current} to {target}.",
            details={"entity": kind, "current": current, "target": target},
        )


def validate_project_transition(current: ProjectStatus, target: ProjectStatus) -> None:
    _validate(
        kind="project",
        current=current.value,
        target=target.value,
        allowed={status.value for status in _PROJECT_TRANSITIONS[current]},
    )


def validate_research_transition(current: ResearchStatus, target: ResearchStatus) -> None:
    _validate(
        kind="research",
        current=current.value,
        target=target.value,
        allowed={status.value for status in _RESEARCH_TRANSITIONS[current]},
    )


def validate_hypothesis_transition(current: HypothesisStatus, target: HypothesisStatus) -> None:
    _validate(
        kind="hypothesis",
        current=current.value,
        target=target.value,
        allowed={status.value for status in _HYPOTHESIS_TRANSITIONS[current]},
    )


def validate_experiment_transition(current: ExperimentStatus, target: ExperimentStatus) -> None:
    _validate(
        kind="experiment",
        current=current.value,
        target=target.value,
        allowed={status.value for status in _EXPERIMENT_TRANSITIONS[current]},
    )


def validate_experiment_run_transition(
    current: ExperimentRunStatus, target: ExperimentRunStatus
) -> None:
    _validate(
        kind="experiment_run",
        current=current.value,
        target=target.value,
        allowed={status.value for status in _EXPERIMENT_RUN_TRANSITIONS[current]},
    )
