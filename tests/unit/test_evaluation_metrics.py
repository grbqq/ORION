from __future__ import annotations

import pytest

from orion_core.errors import DomainValidationError
from orion_evaluation.metrics import (
    classification_metrics,
    compare_metric,
    evaluate_criteria,
    stability_metrics,
)
from orion_evaluation.service import compute_metrics


def test_stability_metrics_manual_reference() -> None:
    samples = [
        {"valid": True, "choice": "A", "latency_ms": 100.0, "total_tokens": 10},
        {"valid": True, "choice": "A", "latency_ms": 300.0, "total_tokens": 20},
        {"valid": True, "choice": "B", "latency_ms": 200.0, "total_tokens": 30},
        {"valid": False, "choice": None, "latency_ms": 400.0, "total_tokens": 40},
    ]
    metrics = stability_metrics(samples)
    assert metrics["valid_response_rate"].value == pytest.approx(0.75)
    assert metrics["valid_response_rate"].numerator == 3
    assert metrics["valid_response_rate"].denominator == 4
    # Unordered pairs: AA (same), AB, AB -> 1/3.
    assert metrics["pairwise_agreement"].value == pytest.approx(1 / 3)
    assert metrics["pairwise_agreement"].numerator == 1
    assert metrics["pairwise_agreement"].denominator == 3
    assert metrics["modal_choice_share"].value == pytest.approx(2 / 3)
    assert metrics["mean_latency_ms"].value == pytest.approx(250.0)
    assert metrics["total_tokens"].value == 100


def test_stability_metrics_omit_unavailable_values() -> None:
    assert stability_metrics([]) == {}
    only_invalid = stability_metrics([{"valid": False, "choice": None, "latency_ms": 5.0}])
    assert set(only_invalid) == {"valid_response_rate"}
    assert only_invalid["valid_response_rate"].value == 0
    one_valid = stability_metrics([{"valid": True, "choice": "A", "latency_ms": 1.0}])
    assert "pairwise_agreement" not in one_valid
    assert one_valid["modal_choice_share"].value == 1.0
    assert "total_tokens" not in one_valid


def test_classification_metrics_manual_reference() -> None:
    metrics = classification_metrics(["A", "B", "A", "B"], ["A", "A", "A", "B"])
    assert metrics["accuracy"].value == pytest.approx(0.75)
    assert metrics["accuracy"].numerator == 3
    assert metrics["accuracy"].denominator == 4
    assert metrics["precision_macro"].value == pytest.approx((2 / 3 + 1.0) / 2)
    assert metrics["recall_macro"].value == pytest.approx((1.0 + 0.5) / 2)
    assert metrics["f1_macro"].value == pytest.approx((4 / 5 + 2 / 3) / 2)
    assert metrics["precision_macro"].details["zero_division"] == 0
    assert metrics["precision_macro"].details["labels"]["A"]["support"] == 2.0


def test_classification_metrics_validation() -> None:
    assert classification_metrics([], []) == {}
    with pytest.raises(ValueError):
        classification_metrics(["A"], ["A", "B"])


def test_compare_metric_operators() -> None:
    assert compare_metric(0.8, ">=", 0.8)
    assert not compare_metric(0.7, ">", 0.7)
    assert compare_metric(0.5, "==", 0.5)
    assert compare_metric(0.4, "!=", 0.5)
    assert compare_metric(0.4, "<=", 0.5)
    assert compare_metric(0.4, "<", 0.5)
    with pytest.raises(ValueError):
        compare_metric(0.5, "~=", 0.5)


def test_evaluate_criteria_handles_missing_and_invalid() -> None:
    metrics = classification_metrics(["A", "B"], ["A", "B"])
    criteria = [
        {"metric": "accuracy", "operator": ">=", "threshold": 0.9},
        {"metric": "missing_metric", "operator": ">=", "threshold": 0.9},
        {"metric": "accuracy", "operator": "bad", "threshold": 0.9},
    ]
    results = evaluate_criteria(metrics, criteria)
    assert results[0]["passed"] is True
    assert results[0]["actual"] == 1.0
    assert results[1]["passed"] is None
    assert results[1]["reason"] == "metric_unavailable"
    assert results[2]["passed"] is None
    assert results[2]["reason"] == "invalid_operator"


def test_compute_metrics_dispatch() -> None:
    stability = compute_metrics(
        "llm_stability",
        {"samples": [{"valid": True, "choice": "A"}, {"valid": True, "choice": "A"}]},
    )
    assert stability["pairwise_agreement"].value == 1.0
    classification = compute_metrics(
        "dataset_classification", {"y_true": ["a", "b"], "y_pred": ["a", "a"]}
    )
    assert classification["accuracy"].value == 0.5
    with pytest.raises(DomainValidationError):
        compute_metrics("llm_stability", {"samples": "bad"})
    with pytest.raises(DomainValidationError):
        compute_metrics("unknown", {})
