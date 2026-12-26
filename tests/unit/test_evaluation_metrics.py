from __future__ import annotations

import pytest

from orion_core.errors import DomainValidationError
from orion_evaluation.definitions import BUILTIN_DEFINITIONS, DEFINITIONS_BY_NAME
from orion_evaluation.metrics import (
    classification_metrics,
    compare_metric,
    condition_metrics,
    cross_validation_metrics,
    evaluate_criteria,
    stability_metrics,
    wilson_interval,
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


def test_wilson_interval_reference_and_bounds() -> None:
    interval = wilson_interval(3, 4)
    assert interval["method"] == "wilson_score"
    assert 0.0 <= interval["lower"] <= 0.75 <= interval["upper"] <= 1.0
    assert wilson_interval(0, 5)["lower"] == 0.0
    assert wilson_interval(5, 5)["upper"] == 1.0
    with pytest.raises(ValueError):
        wilson_interval(1, 0)
    with pytest.raises(ValueError):
        wilson_interval(2, 1)


def test_stability_metrics_confidence_intervals_are_deterministic() -> None:
    samples = [
        {"valid": True, "choice": "A"},
        {"valid": True, "choice": "A"},
        {"valid": True, "choice": "A"},
        {"valid": True, "choice": "B"},
        {"valid": False, "choice": None},
    ]
    first = stability_metrics(samples, bootstrap_resamples=100)
    second = stability_metrics(samples, bootstrap_resamples=100)
    valid_interval = first["valid_response_rate"].details["confidence_interval"]
    assert valid_interval["method"] == "wilson_score"
    assert 0.0 <= valid_interval["lower"] <= first["valid_response_rate"].value
    assert first["valid_response_rate"].value <= valid_interval["upper"] <= 1.0
    assert (
        first["pairwise_agreement"].details["confidence_interval"]["method"]
        == "percentile_bootstrap"
    )
    assert (
        first["modal_choice_share"].details["confidence_interval"]["method"]
        == "percentile_bootstrap"
    )
    assert first["pairwise_agreement"].details == second["pairwise_agreement"].details
    # Omitting the bootstrap leaves the point estimates and their plain details intact.
    without = stability_metrics(samples, bootstrap_resamples=0)
    assert without["pairwise_agreement"].value == first["pairwise_agreement"].value
    assert "confidence_interval" not in without["pairwise_agreement"].details


def test_classification_metrics_confidence_interval_details() -> None:
    y_true = ["A", "B", "A", "B", "A", "B", "A", "B"]
    y_pred = ["A", "A", "A", "B", "A", "B", "B", "B"]
    first = classification_metrics(y_true, y_pred, bootstrap_resamples=100)
    second = classification_metrics(y_true, y_pred, bootstrap_resamples=100)
    assert first["accuracy"].value == pytest.approx(0.75)
    for name in ("accuracy", "precision_macro", "recall_macro", "f1_macro"):
        interval = first[name].details["confidence_interval"]
        assert interval["method"] == "percentile_bootstrap"
        assert interval["resamples"] == 100
        assert 0.0 <= interval["lower"] <= interval["upper"] <= 1.0
    assert first["accuracy"].details == second["accuracy"].details


def test_classification_metrics_labels_parameter_fixes_macro_universe() -> None:
    metrics = classification_metrics(["A", "B"], ["A", "A"], labels=["A", "B", "C"])
    labels = metrics["precision_macro"].details["labels"]
    assert set(labels) == {"A", "B", "C"}
    assert labels["C"]["support"] == 0.0
    assert metrics["accuracy"].value == pytest.approx(0.5)


def test_cross_validation_metrics_manual_reference() -> None:
    y_true = ["A", "B", "A", "B"]
    oof_predictions = [
        {"seed": 42, "y_pred": ["A", "B", "A", "A"]},
        {"seed": 43, "y_pred": ["A", "A", "B", "B"]},
    ]
    fold_metrics = [
        {"seed": 42, "fold": 0, "n_test": 2, "metrics": {"accuracy": 0.5}},
        {"seed": 42, "fold": 1, "n_test": 2, "metrics": {"accuracy": 1.0}},
        {"seed": 43, "fold": 0, "n_test": 2, "metrics": {"accuracy": 0.5}},
        {"seed": 43, "fold": 1, "n_test": 2, "metrics": {"accuracy": 0.5}},
    ]
    metrics = cross_validation_metrics(
        y_true,
        oof_predictions,
        fold_metrics,
        bootstrap_resamples=100,
        confidence_level=0.9,
        bootstrap_seed=0,
    )
    accuracy = metrics["accuracy"]
    assert accuracy.value == pytest.approx(0.625)
    assert accuracy.numerator == 5.0
    assert accuracy.denominator == 8.0
    assert accuracy.sample_size == 8
    assert [item["value"] for item in accuracy.details["per_seed"]] == pytest.approx([0.75, 0.5])
    assert accuracy.details["n_seeds"] == 2
    assert accuracy.details["n_unique_rows"] == 4
    assert accuracy.details["n_oof_predictions"] == 8
    assert len(accuracy.details["per_fold"]) == 4
    assert accuracy.details["per_fold"][0] == {
        "seed": 42,
        "fold": 0,
        "n_test": 2,
        "value": 0.5,
    }
    assert accuracy.details["fold_summary"]["mean"] == pytest.approx(0.625)
    assert accuracy.details["fold_summary"]["min"] == pytest.approx(0.5)
    assert accuracy.details["confidence_interval"]["resamples"] == 100
    assert accuracy.details["confidence_interval"]["confidence_level"] == 0.9
    assert (
        accuracy.details["confidence_interval"]["lower"]
        <= accuracy.details["confidence_interval"]["upper"]
    )
    # Mean across seeds of the other metrics at the same hand-checked predictions.
    assert metrics["precision_macro"].value == pytest.approx((5 / 6 + 0.5) / 2)
    assert metrics["recall_macro"].value == pytest.approx((0.75 + 0.5) / 2)
    assert metrics["f1_macro"].value == pytest.approx(((0.8 + 2 / 3) / 2 + 0.5) / 2)
    assert set(metrics) == {"accuracy", "precision_macro", "recall_macro", "f1_macro"}

    repeated = cross_validation_metrics(
        y_true,
        oof_predictions,
        fold_metrics,
        bootstrap_resamples=100,
        confidence_level=0.9,
        bootstrap_seed=0,
    )
    assert accuracy.details == repeated["accuracy"].details


def test_cross_validation_metrics_omits_missing_fold_details_without_imputing() -> None:
    metrics = cross_validation_metrics(
        ["A", "B", "A", "B"],
        [{"seed": 42, "y_pred": ["A", "B", "A", "A"]}],
        None,
        bootstrap_resamples=100,
    )
    accuracy = metrics["accuracy"]
    assert accuracy.value == pytest.approx(0.75)
    assert "per_fold" not in accuracy.details
    assert "fold_summary" not in accuracy.details
    assert accuracy.details["per_seed"] == [{"seed": 42, "value": 0.75}]


def test_cross_validation_metrics_validation() -> None:
    with pytest.raises(ValueError):
        cross_validation_metrics([], [])
    with pytest.raises(ValueError):
        cross_validation_metrics(["A"], [])
    with pytest.raises(ValueError):
        cross_validation_metrics(["A", "B"], [{"seed": 1, "y_pred": ["A"]}])
    with pytest.raises(ValueError):
        cross_validation_metrics(
            ["A", "B"],
            [
                {"seed": 1, "y_pred": ["A", "B"]},
                {"seed": 1, "y_pred": ["A", "B"]},
            ],
        )
    with pytest.raises(ValueError, match="labels absent from ground truth"):
        cross_validation_metrics(["A", "B"], [{"seed": 1, "y_pred": ["A", "Z"]}])


def test_condition_metrics_manual_reference() -> None:
    samples = [
        {"condition_index": 0, "valid": True, "choice": "A", "latency_ms": 10.0, "total_tokens": 5},
        {"condition_index": 0, "valid": True, "choice": "A", "latency_ms": 10.0, "total_tokens": 5},
        {"condition_index": 0, "valid": True, "choice": "A", "latency_ms": 10.0, "total_tokens": 5},
        {"condition_index": 1, "valid": True, "choice": "A", "latency_ms": 10.0, "total_tokens": 5},
        {"condition_index": 1, "valid": True, "choice": "B", "latency_ms": 10.0, "total_tokens": 5},
        {"condition_index": 1, "valid": True, "choice": "B", "latency_ms": 10.0, "total_tokens": 5},
        {
            "condition_index": 1,
            "valid": False,
            "choice": None,
            "latency_ms": 10.0,
            "total_tokens": 5,
        },
    ]
    metrics = condition_metrics(samples, bootstrap_resamples=100)
    assert metrics["valid_response_rate"].value == pytest.approx(6 / 7)
    # Within: condition 0 == 1.0, condition 1 == 1/3 (A,B,B).
    assert metrics["within_condition_agreement"].value == pytest.approx((1.0 + 1 / 3) / 2)
    # Between: condition 0 has A x3; condition 1 has A x1 and B x2 -> 3/9.
    assert metrics["between_condition_agreement"].value == pytest.approx(1 / 3)
    # Modes: condition 0 -> A, condition 1 -> B; one of two conditions matches the other.
    assert metrics["condition_majority_consensus"].value == pytest.approx(0.5)
    assert len(metrics["within_condition_agreement"].details["per_condition"]) == 2
    assert metrics["between_condition_agreement"].details["pairs_evaluated"] == 1
    modes = metrics["condition_majority_consensus"].details["condition_modes"]
    assert [item["modal_choice"] for item in modes] == ["A", "B"]
    assert metrics["mean_latency_ms"].value == pytest.approx(10.0)
    assert metrics["total_tokens"].value == pytest.approx(35.0)
    for name in (
        "valid_response_rate",
        "within_condition_agreement",
        "between_condition_agreement",
        "condition_majority_consensus",
    ):
        assert (
            metrics[name].details["confidence_interval"]["lower"]
            <= metrics[name].details["confidence_interval"]["upper"]
        )
    repeated = condition_metrics(samples, bootstrap_resamples=100)
    assert (
        metrics["condition_majority_consensus"].details
        == repeated["condition_majority_consensus"].details
    )


def test_condition_metrics_omit_metrics_without_required_samples() -> None:
    metrics = condition_metrics(
        [
            {"condition_index": 0, "valid": True, "choice": "A"},
            {"condition_index": 1, "valid": True, "choice": "B"},
        ],
        bootstrap_resamples=100,
    )
    assert "within_condition_agreement" not in metrics
    assert metrics["between_condition_agreement"].value == pytest.approx(0.0)
    assert metrics["condition_majority_consensus"].value == pytest.approx(0.5)

    no_valid = condition_metrics(
        [
            {"condition_index": 0, "valid": False, "choice": None},
            {"condition_index": 1, "valid": False, "choice": None},
        ]
    )
    assert set(no_valid) == {"valid_response_rate"}
    assert no_valid["valid_response_rate"].value == 0.0


def test_condition_metrics_exclude_tied_condition_votes() -> None:
    metrics = condition_metrics(
        [
            {"condition_index": 0, "valid": True, "choice": "A"},
            {"condition_index": 0, "valid": True, "choice": "B"},
            {"condition_index": 1, "valid": True, "choice": "A"},
            {"condition_index": 1, "valid": True, "choice": "A"},
        ],
        bootstrap_resamples=100,
    )
    assert metrics["within_condition_agreement"].value == pytest.approx(0.5)
    consensus = metrics["condition_majority_consensus"]
    assert consensus.value == pytest.approx(1.0)
    assert consensus.details["tied_conditions"] == [0]
    assert consensus.details["unique_majority_conditions"] == 1


def test_metric_definitions_are_versioned_with_latest_mapping() -> None:
    by_key = {(item.name, item.version): item for item in BUILTIN_DEFINITIONS}
    assert ("accuracy", 1) in by_key
    assert ("accuracy", 2) in by_key
    assert DEFINITIONS_BY_NAME["accuracy"].version == 2
    assert DEFINITIONS_BY_NAME["valid_response_rate"].version == 2
    for name, spec in DEFINITIONS_BY_NAME.items():
        versions = [item.version for item in BUILTIN_DEFINITIONS if item.name == name]
        assert spec.version == max(versions)
    for name in (
        "within_condition_agreement",
        "between_condition_agreement",
        "condition_majority_consensus",
    ):
        assert DEFINITIONS_BY_NAME[name].version == 1
        assert DEFINITIONS_BY_NAME[name].higher_is_better is True


def test_compute_metrics_dispatches_new_experiment_types() -> None:
    cv = compute_metrics(
        "dataset_classification_cv",
        {
            "y_true": ["A", "B", "A", "B"],
            "oof_predictions": [{"seed": 42, "y_pred": ["A", "B", "A", "A"]}],
            "fold_metrics": [],
            "bootstrap_resamples": 50,
            "confidence_level": 0.9,
            "bootstrap_seed": 0,
        },
    )
    assert cv["accuracy"].value == pytest.approx(0.75)
    assert cv["accuracy"].details["confidence_interval"]["resamples"] == 50

    conditions = compute_metrics(
        "llm_condition_replication",
        {
            "samples": [
                {"condition_index": 0, "valid": True, "choice": "A"},
                {"condition_index": 0, "valid": True, "choice": "A"},
                {"condition_index": 1, "valid": True, "choice": "A"},
                {"condition_index": 1, "valid": True, "choice": "B"},
            ]
        },
    )
    assert conditions["valid_response_rate"].value == pytest.approx(1.0)
    assert conditions["within_condition_agreement"].value == pytest.approx(0.5)

    with pytest.raises(DomainValidationError):
        compute_metrics("llm_condition_replication", {"samples": "bad"})
    with pytest.raises(DomainValidationError):
        compute_metrics("dataset_classification_cv", {"y_true": ["A"], "oof_predictions": []})
    with pytest.raises(DomainValidationError):
        compute_metrics(
            "dataset_classification_cv",
            {"y_true": ["A", "B"], "oof_predictions": [{"seed": 1, "y_pred": ["A"]}]},
        )
