from __future__ import annotations

from itertools import pairwise

import pytest

from orion_core.domain.enums import (
    ExperimentRunStatus,
    ExperimentStatus,
    HypothesisStatus,
    ProjectStatus,
    ResearchStatus,
)
from orion_core.domain.state_machines import (
    allowed_project_transitions,
    allowed_research_transitions,
    validate_experiment_run_transition,
    validate_experiment_transition,
    validate_hypothesis_transition,
    validate_project_transition,
    validate_research_transition,
)
from orion_core.errors import StateTransitionError


def test_research_happy_path_transitions() -> None:
    path = [
        ResearchStatus.DRAFT,
        ResearchStatus.PLANNED,
        ResearchStatus.RUNNING,
        ResearchStatus.REVIEWING,
        ResearchStatus.RUNNING,
        ResearchStatus.COMPLETED,
    ]
    for current, target in pairwise(path):
        validate_research_transition(current, target)


def test_research_pause_resume_and_cancel() -> None:
    validate_research_transition(ResearchStatus.RUNNING, ResearchStatus.PAUSED)
    validate_research_transition(ResearchStatus.PAUSED, ResearchStatus.RUNNING)
    validate_research_transition(ResearchStatus.PAUSED, ResearchStatus.CANCELLED)
    validate_research_transition(ResearchStatus.REVIEWING, ResearchStatus.CANCELLED)


def test_research_failed_can_be_retried_through_planning() -> None:
    validate_research_transition(ResearchStatus.FAILED, ResearchStatus.PLANNED)
    validate_research_transition(ResearchStatus.PLANNED, ResearchStatus.RUNNING)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ResearchStatus.DRAFT, ResearchStatus.RUNNING),
        (ResearchStatus.DRAFT, ResearchStatus.COMPLETED),
        (ResearchStatus.PLANNED, ResearchStatus.COMPLETED),
        (ResearchStatus.COMPLETED, ResearchStatus.RUNNING),
        (ResearchStatus.CANCELLED, ResearchStatus.DRAFT),
        (ResearchStatus.PAUSED, ResearchStatus.REVIEWING),
    ],
)
def test_research_invalid_transitions_are_rejected(
    current: ResearchStatus, target: ResearchStatus
) -> None:
    with pytest.raises(StateTransitionError) as exc_info:
        validate_research_transition(current, target)
    error = exc_info.value
    assert error.code == "invalid_state_transition"
    assert error.status_code == 409
    assert error.details["entity"] == "research"
    assert error.details["current"] == current.value
    assert error.details["target"] == target.value


def test_terminal_research_states_have_no_outgoing_transitions() -> None:
    assert allowed_research_transitions(ResearchStatus.COMPLETED) == frozenset()
    assert allowed_research_transitions(ResearchStatus.CANCELLED) == frozenset()


def test_project_lifecycle() -> None:
    validate_project_transition(ProjectStatus.DRAFT, ProjectStatus.ACTIVE)
    validate_project_transition(ProjectStatus.ACTIVE, ProjectStatus.COMPLETED)
    validate_project_transition(ProjectStatus.COMPLETED, ProjectStatus.ARCHIVED)
    validate_project_transition(ProjectStatus.DRAFT, ProjectStatus.ARCHIVED)
    assert allowed_project_transitions(ProjectStatus.ARCHIVED) == frozenset()
    with pytest.raises(StateTransitionError):
        validate_project_transition(ProjectStatus.ARCHIVED, ProjectStatus.ACTIVE)
    with pytest.raises(StateTransitionError):
        validate_project_transition(ProjectStatus.COMPLETED, ProjectStatus.DRAFT)


def test_hypothesis_lifecycle() -> None:
    path = [
        HypothesisStatus.PROPOSED,
        HypothesisStatus.REVIEWED,
        HypothesisStatus.READY_FOR_TESTING,
        HypothesisStatus.TESTING,
        HypothesisStatus.SUPPORTED,
    ]
    for current, target in pairwise(path):
        validate_hypothesis_transition(current, target)
    for outcome in (
        HypothesisStatus.SUPPORTED,
        HypothesisStatus.NOT_SUPPORTED,
        HypothesisStatus.INCONCLUSIVE,
    ):
        validate_hypothesis_transition(HypothesisStatus.TESTING, outcome)
        with pytest.raises(StateTransitionError):
            validate_hypothesis_transition(outcome, HypothesisStatus.TESTING)


def test_hypothesis_cannot_jump_from_proposed_to_supported() -> None:
    with pytest.raises(StateTransitionError):
        validate_hypothesis_transition(HypothesisStatus.PROPOSED, HypothesisStatus.SUPPORTED)


def test_experiment_lifecycle_and_retry() -> None:
    validate_experiment_transition(ExperimentStatus.PROPOSED, ExperimentStatus.APPROVED)
    validate_experiment_transition(ExperimentStatus.APPROVED, ExperimentStatus.RUNNING)
    validate_experiment_transition(ExperimentStatus.RUNNING, ExperimentStatus.COMPLETED)
    validate_experiment_transition(ExperimentStatus.RUNNING, ExperimentStatus.FAILED)
    validate_experiment_transition(ExperimentStatus.FAILED, ExperimentStatus.APPROVED)
    with pytest.raises(StateTransitionError):
        validate_experiment_transition(ExperimentStatus.PROPOSED, ExperimentStatus.RUNNING)
    with pytest.raises(StateTransitionError):
        validate_experiment_transition(ExperimentStatus.COMPLETED, ExperimentStatus.APPROVED)
    with pytest.raises(StateTransitionError):
        validate_experiment_transition(ExperimentStatus.REJECTED, ExperimentStatus.APPROVED)


def test_experiment_run_lifecycle() -> None:
    validate_experiment_run_transition(ExperimentRunStatus.QUEUED, ExperimentRunStatus.RUNNING)
    validate_experiment_run_transition(ExperimentRunStatus.RUNNING, ExperimentRunStatus.COMPLETED)
    validate_experiment_run_transition(ExperimentRunStatus.RUNNING, ExperimentRunStatus.FAILED)
    for terminal in (
        ExperimentRunStatus.COMPLETED,
        ExperimentRunStatus.FAILED,
        ExperimentRunStatus.CANCELLED,
    ):
        with pytest.raises(StateTransitionError):
            validate_experiment_run_transition(terminal, ExperimentRunStatus.RUNNING)
