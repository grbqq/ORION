"""Evaluation persistence and run-metric retrieval."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from orion_core.domain.enums import (
    EvaluationRunStatus,
    EvaluationScope,
    ExperimentRunStatus,
    MetricSubjectType,
)
from orion_core.errors import DomainValidationError, NotFoundError
from orion_core.time import utcnow
from orion_evaluation.definitions import BUILTIN_DEFINITIONS
from orion_evaluation.metrics import (
    MetricValue,
    classification_metrics,
    stability_metrics,
)
from orion_evaluation.schemas import MetricResultRead, RunMetricsResponse
from orion_infrastructure.database.models import (
    EvaluationRun,
    ExperimentRun,
    MetricDefinition,
    MetricResult,
)


def ensure_metric_definitions(session: Session) -> dict[str, MetricDefinition]:
    existing = {
        definition.name: definition
        for definition in session.scalars(
            select(MetricDefinition).where(MetricDefinition.version == 1)
        )
    }
    for spec in BUILTIN_DEFINITIONS:
        if spec.name in existing:
            continue
        definition = MetricDefinition(
            name=spec.name,
            version=spec.version,
            description=spec.description,
            formula=spec.formula,
            unit=spec.unit,
            interpretation=spec.interpretation,
            limitations=spec.limitations,
            higher_is_better=spec.higher_is_better,
        )
        session.add(definition)
        existing[spec.name] = definition
    session.flush()
    return existing


def compute_metrics(experiment_type: str, result: dict[str, Any]) -> dict[str, MetricValue]:
    if experiment_type == "llm_stability":
        samples = result.get("samples")
        if not isinstance(samples, list):
            raise DomainValidationError("The run result contains no stability samples.")
        return stability_metrics(samples)
    if experiment_type == "dataset_classification":
        y_true = result.get("y_true")
        y_pred = result.get("y_pred")
        if not isinstance(y_true, list) or not isinstance(y_pred, list):
            raise DomainValidationError("The run result contains no predictions.")
        return classification_metrics(y_true, y_pred)
    raise DomainValidationError(f"No metric calculation is registered for '{experiment_type}'.")


def evaluate_run(
    session: Session,
    *,
    run: ExperimentRun,
    experiment_type: str,
    commit: bool = True,
) -> EvaluationRun:
    if run.status != ExperimentRunStatus.COMPLETED or not isinstance(run.result, dict):
        raise DomainValidationError("Metrics require a completed experiment run with a result.")
    existing = session.scalar(
        select(EvaluationRun)
        .where(
            EvaluationRun.workspace_id == run.workspace_id,
            EvaluationRun.experiment_run_id == run.id,
            EvaluationRun.scope == EvaluationScope.RUN,
            EvaluationRun.status == EvaluationRunStatus.COMPLETED,
        )
        .order_by(EvaluationRun.started_at.desc())
    )
    if existing is not None:
        return existing

    definitions = ensure_metric_definitions(session)
    evaluation = EvaluationRun(
        workspace_id=run.workspace_id,
        research_id=run.research_id,
        experiment_run_id=run.id,
        scope=EvaluationScope.RUN,
        status=EvaluationRunStatus.RUNNING,
        started_at=utcnow(),
    )
    session.add(evaluation)
    session.flush()
    try:
        metrics = compute_metrics(experiment_type, run.result)
    except Exception:
        evaluation.status = EvaluationRunStatus.FAILED
        evaluation.completed_at = utcnow()
        evaluation.error = "metric_computation_failed"
        if commit:
            session.commit()
        raise
    for name, metric in metrics.items():
        definition = definitions.get(name)
        if definition is None:
            raise DomainValidationError(f"Metric '{name}' has no registered definition.")
        session.add(
            MetricResult(
                workspace_id=run.workspace_id,
                evaluation_run_id=evaluation.id,
                metric_definition_id=definition.id,
                subject_type=MetricSubjectType.EXPERIMENT_RUN,
                subject_id=run.id,
                value=float(metric.value),
                numerator=metric.numerator,
                denominator=metric.denominator,
                sample_size=metric.sample_size,
                details=metric.details,
            )
        )
    evaluation.status = EvaluationRunStatus.COMPLETED
    evaluation.completed_at = utcnow()
    if commit:
        session.commit()
    else:
        session.flush()
    return evaluation


def _latest_completed_evaluation(
    session: Session, workspace_id: uuid.UUID, run_id: uuid.UUID
) -> EvaluationRun | None:
    return session.scalar(
        select(EvaluationRun)
        .where(
            EvaluationRun.workspace_id == workspace_id,
            EvaluationRun.experiment_run_id == run_id,
            EvaluationRun.scope == EvaluationScope.RUN,
            EvaluationRun.status == EvaluationRunStatus.COMPLETED,
        )
        .order_by(EvaluationRun.started_at.desc())
    )


def get_run_metrics(
    session: Session, *, workspace_id: uuid.UUID, run_id: uuid.UUID
) -> RunMetricsResponse:
    run = session.scalar(
        select(ExperimentRun).where(
            ExperimentRun.id == run_id, ExperimentRun.workspace_id == workspace_id
        )
    )
    if run is None:
        raise NotFoundError("Experiment run not found.")
    evaluation = _latest_completed_evaluation(session, workspace_id, run_id)
    if evaluation is None:
        return RunMetricsResponse(run_id=run.id, evaluation_run_id=None, computed=False, items=[])
    rows = session.execute(
        select(MetricResult, MetricDefinition)
        .join(MetricDefinition, MetricDefinition.id == MetricResult.metric_definition_id)
        .where(
            MetricResult.evaluation_run_id == evaluation.id,
            MetricResult.workspace_id == workspace_id,
        )
        .order_by(MetricDefinition.name.asc())
    ).all()
    items = [
        MetricResultRead(
            name=definition.name,
            version=definition.version,
            value=result.value,
            numerator=result.numerator,
            denominator=result.denominator,
            sample_size=result.sample_size,
            unit=definition.unit,
            higher_is_better=definition.higher_is_better,
            interpretation=definition.interpretation,
            limitations=definition.limitations,
            details=dict(result.details),
        )
        for result, definition in rows
    ]
    return RunMetricsResponse(
        run_id=run.id,
        evaluation_run_id=evaluation.id,
        computed=True,
        items=items,
    )
