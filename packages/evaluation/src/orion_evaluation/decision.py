"""Deterministic hypothesis decisions from prespecified criteria and completed runs.

A hypothesis is never marked supported from model prose. All criteria were fixed in the
experiment configuration before execution. Metrics are aggregated as the mean across
completed runs of each experiment. Any missing metric or incomplete experiment makes
the outcome inconclusive rather than a pass.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from orion_core.domain.enums import (
    EvaluationRunStatus,
    ExperimentRunStatus,
    ExperimentStatus,
    HypothesisStatus,
)
from orion_evaluation.metrics import compare_metric
from orion_infrastructure.database.models import (
    EvaluationRun,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
    Hypothesis,
    MetricDefinition,
    MetricResult,
)

_IGNORED_EXPERIMENT_STATUSES = {
    ExperimentStatus.PROPOSED,
    ExperimentStatus.REJECTED,
    ExperimentStatus.CANCELLED,
}
_CONSIDERED_EXPERIMENT_STATUSES = {
    ExperimentStatus.APPROVED,
    ExperimentStatus.RUNNING,
    ExperimentStatus.COMPLETED,
    ExperimentStatus.FAILED,
}


@dataclass(frozen=True, slots=True)
class CriterionDecision:
    metric: str
    operator: str
    threshold: float
    actual: float | None
    passed: bool | None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ExperimentDecision:
    experiment_id: str
    experiment_status: str
    outcome: str  # passed | not_supported | inconclusive
    criteria: list[CriterionDecision] = field(default_factory=list)
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class HypothesisDecision:
    hypothesis_id: str
    outcome: HypothesisStatus | None
    experiments: list[ExperimentDecision] = field(default_factory=list)
    rationale: str = ""


def _run_metrics(session: Session, workspace_id: uuid.UUID, run_id: uuid.UUID) -> dict[str, float]:
    evaluation = session.scalar(
        select(EvaluationRun)
        .where(
            EvaluationRun.workspace_id == workspace_id,
            EvaluationRun.experiment_run_id == run_id,
            EvaluationRun.status == EvaluationRunStatus.COMPLETED,
        )
        .order_by(EvaluationRun.started_at.desc())
    )
    if evaluation is None:
        return {}
    rows = session.execute(
        select(MetricDefinition.name, MetricResult.value)
        .join(MetricDefinition, MetricDefinition.id == MetricResult.metric_definition_id)
        .where(
            MetricResult.evaluation_run_id == evaluation.id,
            MetricResult.workspace_id == workspace_id,
        )
    ).all()
    return {str(name): float(value) for name, value in rows}


def _experiment_decision(
    session: Session, workspace_id: uuid.UUID, experiment: Experiment
) -> ExperimentDecision:
    configuration = session.scalar(
        select(ExperimentConfiguration)
        .where(
            ExperimentConfiguration.experiment_id == experiment.id,
            ExperimentConfiguration.workspace_id == workspace_id,
        )
        .order_by(ExperimentConfiguration.version.desc())
    )
    criteria = list(configuration.evaluation_criteria) if configuration is not None else []
    runs = list(
        session.scalars(
            select(ExperimentRun)
            .where(
                ExperimentRun.experiment_id == experiment.id,
                ExperimentRun.workspace_id == workspace_id,
                ExperimentRun.status == ExperimentRunStatus.COMPLETED,
            )
            .order_by(ExperimentRun.run_number.asc())
        )
    )
    if not criteria:
        return ExperimentDecision(
            experiment_id=str(experiment.id),
            experiment_status=experiment.status.value,
            outcome="inconclusive",
            reason="no_evaluation_criteria",
        )
    if not runs:
        return ExperimentDecision(
            experiment_id=str(experiment.id),
            experiment_status=experiment.status.value,
            outcome="inconclusive",
            reason="no_completed_runs",
        )
    metrics_by_run = {run.id: _run_metrics(session, workspace_id, run.id) for run in runs}
    criterion_results: list[CriterionDecision] = []
    for criterion in criteria:
        metric = str(criterion.get("metric", ""))
        operator = str(criterion.get("operator", ""))
        raw_threshold = criterion.get("threshold")
        if isinstance(raw_threshold, bool) or not isinstance(raw_threshold, (int, float)):
            criterion_results.append(
                CriterionDecision(metric, operator, 0.0, None, None, "invalid_threshold")
            )
            continue
        threshold = float(raw_threshold)
        raw_values = [metrics_by_run[run.id].get(metric) for run in runs]
        if not raw_values or any(value is None for value in raw_values):
            criterion_results.append(
                CriterionDecision(metric, operator, threshold, None, None, "metric_unavailable")
            )
            continue
        values = [float(value) for value in raw_values if value is not None]
        mean_value = sum(values) / len(values)
        try:
            passed = compare_metric(mean_value, operator, threshold)
        except ValueError:
            criterion_results.append(
                CriterionDecision(metric, operator, threshold, mean_value, None, "invalid_operator")
            )
            continue
        criterion_results.append(CriterionDecision(metric, operator, threshold, mean_value, passed))

    if any(item.passed is None for item in criterion_results):
        outcome = "inconclusive"
        reason = "criterion_unavailable"
    elif any(item.passed is False for item in criterion_results):
        outcome = "not_supported"
        reason = "criterion_failed"
    else:
        outcome = "passed"
        reason = None
    return ExperimentDecision(
        experiment_id=str(experiment.id),
        experiment_status=experiment.status.value,
        outcome=outcome,
        criteria=criterion_results,
        reason=reason,
    )


def decide_hypothesis(session: Session, hypothesis: Hypothesis) -> HypothesisDecision:
    experiments = list(
        session.scalars(
            select(Experiment)
            .where(
                Experiment.workspace_id == hypothesis.workspace_id,
                Experiment.hypothesis_id == hypothesis.id,
            )
            .order_by(Experiment.created_at.asc())
        )
    )
    considered = [
        experiment
        for experiment in experiments
        if experiment.status in _CONSIDERED_EXPERIMENT_STATUSES
    ]
    if not considered:
        return HypothesisDecision(
            hypothesis_id=str(hypothesis.id),
            outcome=None,
            experiments=[],
            rationale="No approved, running, failed, or completed experiments are available.",
        )
    decisions = [
        _experiment_decision(session, hypothesis.workspace_id, experiment)
        for experiment in considered
    ]
    has_completed = any(
        item.experiment_status == ExperimentStatus.COMPLETED.value for item in decisions
    )
    if any(item.outcome == "not_supported" for item in decisions):
        outcome: HypothesisStatus | None = HypothesisStatus.NOT_SUPPORTED
        rationale = "At least one prespecified criterion failed on the recorded runs."
    elif (
        any(
            item.outcome in {"inconclusive", "not_supported"}
            or item.experiment_status != "COMPLETED"
            for item in decisions
        )
        or not has_completed
    ):
        outcome = HypothesisStatus.INCONCLUSIVE
        rationale = "Evidence is incomplete or a required metric or run is unavailable."
    else:
        outcome = HypothesisStatus.SUPPORTED
        rationale = "All prespecified criteria were met on the completed runs."
    return HypothesisDecision(
        hypothesis_id=str(hypothesis.id),
        outcome=outcome,
        experiments=decisions,
        rationale=rationale,
    )
