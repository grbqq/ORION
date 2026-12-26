"""ORION evaluation: metrics, deterministic decisions, and benchmarks."""

from orion_evaluation.decision import (
    ExperimentDecision,
    HypothesisDecision,
    decide_hypothesis,
)
from orion_evaluation.definitions import BUILTIN_DEFINITIONS, DEFINITIONS_BY_NAME
from orion_evaluation.metrics import (
    MetricValue,
    classification_metrics,
    condition_metrics,
    cross_validation_metrics,
    stability_metrics,
)
from orion_evaluation.schemas import MetricResultRead, RunMetricsResponse
from orion_evaluation.service import (
    compute_metrics,
    ensure_metric_definitions,
    evaluate_run,
    get_run_metrics,
)

__all__ = [
    "BUILTIN_DEFINITIONS",
    "DEFINITIONS_BY_NAME",
    "ExperimentDecision",
    "HypothesisDecision",
    "MetricResultRead",
    "MetricValue",
    "RunMetricsResponse",
    "classification_metrics",
    "compute_metrics",
    "condition_metrics",
    "cross_validation_metrics",
    "decide_hypothesis",
    "ensure_metric_definitions",
    "evaluate_run",
    "get_run_metrics",
    "stability_metrics",
]
