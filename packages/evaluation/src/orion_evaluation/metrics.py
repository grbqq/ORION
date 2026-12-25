"""Pure reference metric calculations.

Metrics are computed only when their required inputs exist. Functions never fabricate
missing values. Agreement is not correctness, and classification metrics are only
meaningful against the recorded ground-truth labels for the held-out split.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass(frozen=True, slots=True)
class MetricValue:
    name: str
    value: float
    numerator: float | None = None
    denominator: float | None = None
    sample_size: int | None = None
    details: dict[str, Any] = field(default_factory=dict)


def _valid_samples(samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        sample
        for sample in samples
        if isinstance(sample, dict)
        and sample.get("valid") is True
        and isinstance(sample.get("choice"), str)
        and str(sample["choice"]).strip() != ""
    ]


def stability_metrics(samples: list[dict[str, Any]]) -> dict[str, MetricValue]:
    """Compute stability metrics from recorded per-sample outcomes.

    Provider/transport failures should fail the whole run; invalid model outputs are
    recorded as invalid samples and reduce valid_response_rate.
    """

    attempted = len(samples)
    valid = _valid_samples(samples)
    metrics: dict[str, MetricValue] = {}
    if attempted == 0:
        return metrics

    valid_count = len(valid)
    metrics["valid_response_rate"] = MetricValue(
        name="valid_response_rate",
        value=valid_count / attempted,
        numerator=float(valid_count),
        denominator=float(attempted),
        sample_size=attempted,
        details={"invalid_samples": attempted - valid_count},
    )
    if not valid:
        return metrics

    labels = [str(sample["choice"]) for sample in valid]
    counts: dict[str, int] = {}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    modal_count = max(counts.values())
    metrics["modal_choice_share"] = MetricValue(
        name="modal_choice_share",
        value=modal_count / valid_count,
        numerator=float(modal_count),
        denominator=float(valid_count),
        sample_size=valid_count,
        details={"counts": counts},
    )
    if valid_count >= 2:
        same = 0
        total_pairs = 0
        for i in range(valid_count):
            for j in range(i + 1, valid_count):
                total_pairs += 1
                if labels[i] == labels[j]:
                    same += 1
        metrics["pairwise_agreement"] = MetricValue(
            name="pairwise_agreement",
            value=same / total_pairs,
            numerator=float(same),
            denominator=float(total_pairs),
            sample_size=valid_count,
            details={"pairs": total_pairs},
        )

    latencies = [
        float(sample["latency_ms"])
        for sample in samples
        if isinstance(sample, dict)
        and isinstance(sample.get("latency_ms"), (int, float))
        and not isinstance(sample.get("latency_ms"), bool)
        and sample["latency_ms"] >= 0
    ]
    if latencies:
        metrics["mean_latency_ms"] = MetricValue(
            name="mean_latency_ms",
            value=float(sum(latencies) / len(latencies)),
            sample_size=len(latencies),
            details={"unit": "milliseconds", "includes_invalid_attempts": True},
        )
    token_counts = [
        int(sample["total_tokens"])
        for sample in samples
        if isinstance(sample, dict)
        and isinstance(sample.get("total_tokens"), int)
        and not isinstance(sample.get("total_tokens"), bool)
        and sample["total_tokens"] >= 0
    ]
    if token_counts:
        metrics["total_tokens"] = MetricValue(
            name="total_tokens",
            value=float(sum(token_counts)),
            sample_size=len(token_counts),
            details={"samples_with_usage": len(token_counts)},
        )
    return metrics


def classification_metrics(y_true: list[Any], y_pred: list[Any]) -> dict[str, MetricValue]:
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have the same length")
    if not y_true:
        return {}
    true = np.asarray(y_true, dtype=object)
    pred = np.asarray(y_pred, dtype=object)
    n = len(true)
    correct = int(np.sum(true == pred))
    accuracy = correct / n
    labels = sorted({str(value) for value in true.tolist()})
    supports = {str(label): int(np.sum(true == label)) for label in labels}
    per_label: dict[str, dict[str, float]] = {}
    precision_values: list[float] = []
    recall_values: list[float] = []
    f1_values: list[float] = []
    for label in labels:
        true_label = np.asarray([str(value) == label for value in true], dtype=bool)
        pred_label = np.asarray([str(value) == label for value in pred], dtype=bool)
        tp = int(np.sum(true_label & pred_label))
        fp = int(np.sum((~true_label) & pred_label))
        fn = int(np.sum(true_label & (~pred_label)))
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        precision_values.append(precision)
        recall_values.append(recall)
        f1_values.append(f1)
        per_label[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": float(supports[label]),
            "tp": float(tp),
            "fp": float(fp),
            "fn": float(fn),
        }

    def macro(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    metrics = {
        "accuracy": MetricValue(
            name="accuracy",
            value=accuracy,
            numerator=float(correct),
            denominator=float(n),
            sample_size=n,
            details={"correct": correct, "test_samples": n},
        ),
        "precision_macro": MetricValue(
            name="precision_macro",
            value=macro(precision_values),
            sample_size=n,
            details={"labels": per_label, "averaging": "macro", "zero_division": 0},
        ),
        "recall_macro": MetricValue(
            name="recall_macro",
            value=macro(recall_values),
            sample_size=n,
            details={"labels": per_label, "averaging": "macro", "zero_division": 0},
        ),
        "f1_macro": MetricValue(
            name="f1_macro",
            value=macro(f1_values),
            sample_size=n,
            details={"labels": per_label, "averaging": "macro", "zero_division": 0},
        ),
    }
    return metrics


_OPERATORS = {
    ">=": lambda actual, threshold: actual >= threshold,
    "<=": lambda actual, threshold: actual <= threshold,
    ">": lambda actual, threshold: actual > threshold,
    "<": lambda actual, threshold: actual < threshold,
    "==": lambda actual, threshold: actual == threshold,
    "!=": lambda actual, threshold: actual != threshold,
}


def compare_metric(actual: float, operator: str, threshold: float) -> bool:
    comparator = _OPERATORS.get(operator)
    if comparator is None:
        raise ValueError(f"Unsupported comparison operator: {operator}")
    return bool(comparator(actual, threshold))


def evaluate_criteria(
    metrics: dict[str, MetricValue], criteria: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for criterion in criteria:
        metric_name = str(criterion.get("metric", ""))
        operator = str(criterion.get("operator", ""))
        threshold = criterion.get("threshold")
        actual_metric = metrics.get(metric_name)
        if actual_metric is None or not isinstance(threshold, (int, float)):
            results.append(
                {
                    "metric": metric_name,
                    "operator": operator,
                    "threshold": threshold,
                    "actual": None,
                    "passed": None,
                    "reason": "metric_unavailable",
                }
            )
            continue
        try:
            passed = compare_metric(float(actual_metric.value), operator, float(threshold))
        except ValueError:
            results.append(
                {
                    "metric": metric_name,
                    "operator": operator,
                    "threshold": threshold,
                    "actual": float(actual_metric.value),
                    "passed": None,
                    "reason": "invalid_operator",
                }
            )
            continue
        results.append(
            {
                "metric": metric_name,
                "operator": operator,
                "threshold": float(threshold),
                "actual": float(actual_metric.value),
                "passed": passed,
                "reason": None,
            }
        )
    return results
