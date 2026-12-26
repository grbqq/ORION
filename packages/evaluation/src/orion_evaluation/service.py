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
from orion_evaluation.definitions import BUILTIN_DEFINITIONS, DEFINITIONS_BY_NAME
from orion_evaluation.metrics import (
    BOOTSTRAP_SEED,
    DEFAULT_BOOTSTRAP_RESAMPLES,
    DEFAULT_CONFIDENCE_LEVEL,
    MetricValue,
    classification_metrics,
    condition_metrics,
    cross_validation_metrics,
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
        (definition.name, definition.version): definition
        for definition in session.scalars(select(MetricDefinition))
    }
    for spec in BUILTIN_DEFINITIONS:
        key = (spec.name, spec.version)
        if key in existing:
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
        existing[key] = definition
    session.flush()
    return {name: existing[(name, spec.version)] for name, spec in DEFINITIONS_BY_NAME.items()}


def compute_metrics(experiment_type: str, result: dict[str, Any]) -> dict[str, MetricValue]:
    if experiment_type == "llm_stability":
        samples = result.get("samples")
        if not isinstance(samples, list):
            raise DomainValidationError("The run result contains no stability samples.")
        return stability_metrics(samples)
    if experiment_type == "llm_condition_replication":
        samples = result.get("samples")
        if not isinstance(samples, list):
            raise DomainValidationError("The run result contains no condition-replication samples.")
        return condition_metrics(samples)
    if experiment_type == "dataset_classification":
        y_true = result.get("y_true")
        y_pred = result.get("y_pred")
        if not isinstance(y_true, list) or not isinstance(y_pred, list):
            raise DomainValidationError("The run result contains no predictions.")
        return classification_metrics(y_true, y_pred)
    if experiment_type == "dataset_classification_cv":
        y_true = result.get("y_true")
        oof_predictions = result.get("oof_predictions")
        if not isinstance(y_true, list) or not y_true:
            raise DomainValidationError("The run result contains no cross-validation ground truth.")
        if not isinstance(oof_predictions, list) or not oof_predictions:
            raise DomainValidationError("The run result contains no out-of-fold predictions.")
        fold_metrics = result.get("fold_metrics")
        raw_resamples = result.get("bootstrap_resamples")
        raw_confidence = result.get("confidence_level")
        raw_seed = result.get("bootstrap_seed")
        bootstrap_resamples = (
            raw_resamples
            if isinstance(raw_resamples, int)
            and not isinstance(raw_resamples, bool)
            and raw_resamples > 0
            else DEFAULT_BOOTSTRAP_RESAMPLES
        )
        confidence_level = (
            float(raw_confidence)
            if isinstance(raw_confidence, (int, float))
            and not isinstance(raw_confidence, bool)
            and 0.0 < float(raw_confidence) < 1.0
            else DEFAULT_CONFIDENCE_LEVEL
        )
        bootstrap_seed = (
            raw_seed
            if isinstance(raw_seed, int) and not isinstance(raw_seed, bool) and raw_seed >= 0
            else BOOTSTRAP_SEED
        )
        try:
            return cross_validation_metrics(
                y_true,
                oof_predictions,
                fold_metrics if isinstance(fold_metrics, list) else None,
                bootstrap_resamples=bootstrap_resamples,
                confidence_level=confidence_level,
                bootstrap_seed=bootstrap_seed,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise DomainValidationError(
                "The run result contains invalid cross-validation predictions."
            ) from exc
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
