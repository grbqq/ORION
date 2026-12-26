"""Pure reference metric calculations.

Metrics are computed only when their required inputs exist. Functions never fabricate
missing values. Agreement is not correctness, and classification metrics are only
meaningful against the recorded ground-truth labels for the held-out or out-of-fold
predictions. Confidence intervals, when present, are deterministic and recorded in
metric details alongside the point estimate.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from statistics import NormalDist
from typing import Any

import numpy as np

BOOTSTRAP_SEED = 0
DEFAULT_BOOTSTRAP_RESAMPLES = 500
DEFAULT_CONFIDENCE_LEVEL = 0.95
_CLASSIFICATION_METRIC_NAMES = ("accuracy", "precision_macro", "recall_macro", "f1_macro")
_BOOTSTRAP_CHUNK_SIZE = 100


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


def wilson_interval(
    successes: int, total: int, *, confidence_level: float = DEFAULT_CONFIDENCE_LEVEL
) -> dict[str, Any]:
    """Wilson score interval for a proportion (deterministic, no resampling)."""

    if total <= 0:
        raise ValueError("total must be positive")
    if successes < 0 or successes > total:
        raise ValueError("successes must be between 0 and total")
    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be between 0 and 1")
    z = NormalDist().inv_cdf(1.0 - (1.0 - confidence_level) / 2.0)
    proportion = successes / total
    denominator = 1.0 + z * z / total
    centre = (proportion + z * z / (2.0 * total)) / denominator
    margin = (
        z
        * math.sqrt(proportion * (1.0 - proportion) / total + z * z / (4.0 * total * total))
        / denominator
    )
    # Exact endpoints avoid platform-dependent floating dust for 0/n and n/n.
    lower = 0.0 if successes == 0 else max(0.0, centre - margin)
    upper = 1.0 if successes == total else min(1.0, centre + margin)
    return {
        "method": "wilson_score",
        "confidence_level": float(confidence_level),
        "lower": float(lower),
        "upper": float(upper),
    }


def _percentile_confidence_interval(
    draws: np.ndarray,
    *,
    confidence_level: float,
    resamples: int,
    seed: int,
) -> dict[str, Any] | None:
    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be between 0 and 1")
    values = np.asarray(draws, dtype=float)
    if values.size == 0:
        return None
    alpha = (1.0 - confidence_level) / 2.0
    return {
        "method": "percentile_bootstrap",
        "resamples": int(resamples),
        "available_resamples": int(values.size),
        "confidence_level": float(confidence_level),
        "seed": int(seed),
        "lower": float(np.quantile(values, alpha)),
        "upper": float(np.quantile(values, 1.0 - alpha)),
    }


def _choice_counts(labels: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    return counts


def _pairwise_agreement_value(labels: list[str]) -> tuple[float, int, int] | None:
    count = len(labels)
    if count < 2:
        return None
    counts = _choice_counts(labels)
    same = sum(value * (value - 1) // 2 for value in counts.values())
    total = count * (count - 1) // 2
    return same / total, same, total


def _modal_share(labels: list[str]) -> tuple[float, int, int, dict[str, int]] | None:
    if not labels:
        return None
    counts = _choice_counts(labels)
    modal_count = max(counts.values())
    return modal_count / len(labels), modal_count, len(labels), counts


def _unique_mode(counts: dict[str, int]) -> str | None:
    if not counts:
        return None
    top = max(counts.values())
    modes = [label for label, value in counts.items() if value == top]
    return modes[0] if len(modes) == 1 else None


def _descriptive_metrics(samples: list[dict[str, Any]]) -> dict[str, MetricValue]:
    metrics: dict[str, MetricValue] = {}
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


def _bootstrap_stability_details(
    valid_labels: list[str],
    *,
    bootstrap_resamples: int,
    confidence_level: float,
    bootstrap_seed: int,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if len(valid_labels) < 2 or bootstrap_resamples <= 0:
        return None, None
    rng = np.random.default_rng(bootstrap_seed)
    pairwise_draws: list[float] = []
    modal_draws: list[float] = []
    count = len(valid_labels)
    for _ in range(bootstrap_resamples):
        indices = rng.integers(0, count, size=count)
        drawn = [valid_labels[int(index)] for index in indices]
        pairwise = _pairwise_agreement_value(drawn)
        if pairwise is not None:
            pairwise_draws.append(pairwise[0])
        modal = _modal_share(drawn)
        if modal is not None:
            modal_draws.append(modal[0])
    pairwise_ci = _percentile_confidence_interval(
        np.asarray(pairwise_draws, dtype=float),
        confidence_level=confidence_level,
        resamples=bootstrap_resamples,
        seed=bootstrap_seed,
    )
    modal_ci = _percentile_confidence_interval(
        np.asarray(modal_draws, dtype=float),
        confidence_level=confidence_level,
        resamples=bootstrap_resamples,
        seed=bootstrap_seed,
    )
    return pairwise_ci, modal_ci


def stability_metrics(
    samples: list[dict[str, Any]],
    *,
    bootstrap_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    bootstrap_seed: int = BOOTSTRAP_SEED,
) -> dict[str, MetricValue]:
    """Compute stability metrics from recorded per-sample outcomes.

    Provider/transport failures should fail the whole run; invalid model outputs are
    recorded as invalid samples and reduce valid_response_rate. Confidence intervals
    are added to details only when they are defined.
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
        details={
            "invalid_samples": attempted - valid_count,
            "confidence_interval": wilson_interval(
                valid_count, attempted, confidence_level=confidence_level
            ),
        },
    )
    if not valid:
        return metrics

    labels = [str(sample["choice"]) for sample in valid]
    counts = _choice_counts(labels)
    modal_count = max(counts.values())
    pairwise_ci, modal_ci = _bootstrap_stability_details(
        labels,
        bootstrap_resamples=bootstrap_resamples,
        confidence_level=confidence_level,
        bootstrap_seed=bootstrap_seed,
    )
    modal_details: dict[str, Any] = {"counts": counts}
    if modal_ci is not None:
        modal_details["confidence_interval"] = modal_ci
    metrics["modal_choice_share"] = MetricValue(
        name="modal_choice_share",
        value=modal_count / valid_count,
        numerator=float(modal_count),
        denominator=float(valid_count),
        sample_size=valid_count,
        details=modal_details,
    )
    if valid_count >= 2:
        same = 0
        total_pairs = 0
        for i in range(valid_count):
            for j in range(i + 1, valid_count):
                total_pairs += 1
                if labels[i] == labels[j]:
                    same += 1
        pairwise_details: dict[str, Any] = {"pairs": total_pairs}
        if pairwise_ci is not None:
            pairwise_details["confidence_interval"] = pairwise_ci
        metrics["pairwise_agreement"] = MetricValue(
            name="pairwise_agreement",
            value=same / total_pairs,
            numerator=float(same),
            denominator=float(total_pairs),
            sample_size=valid_count,
            details=pairwise_details,
        )

    metrics.update(_descriptive_metrics(samples))
    return metrics


def _classification_bootstrap_draws(
    true_codes: np.ndarray,
    pred_codes: np.ndarray,
    correct: np.ndarray,
    n_labels: int,
    resamples: int,
    rng: np.random.Generator,
) -> dict[str, np.ndarray]:
    """Deterministic row-resampling bootstrap for classification metrics."""

    count = len(true_codes)
    draws = {name: np.empty(resamples, dtype=float) for name in _CLASSIFICATION_METRIC_NAMES}
    for start in range(0, resamples, _BOOTSTRAP_CHUNK_SIZE):
        size = min(_BOOTSTRAP_CHUNK_SIZE, resamples - start)
        indices = rng.integers(0, count, size=(size, count))
        weights = np.empty((size, count), dtype=float)
        for row in range(size):
            weights[row] = np.bincount(indices[row], minlength=count)
        accuracy = (weights @ correct) / count
        precision_sum = np.zeros(size, dtype=float)
        recall_sum = np.zeros(size, dtype=float)
        f1_sum = np.zeros(size, dtype=float)
        for label_code in range(n_labels):
            true_label = true_codes == label_code
            pred_label = pred_codes == label_code
            tp = weights @ (true_label & pred_label).astype(float)
            fp = weights @ ((~true_label) & pred_label).astype(float)
            fn = weights @ (true_label & (~pred_label)).astype(float)
            precision = np.divide(tp, tp + fp, out=np.zeros_like(tp), where=(tp + fp) > 0)
            recall = np.divide(tp, tp + fn, out=np.zeros_like(tp), where=(tp + fn) > 0)
            f1 = np.divide(
                2.0 * precision * recall,
                precision + recall,
                out=np.zeros_like(precision),
                where=(precision + recall) > 0,
            )
            precision_sum += precision
            recall_sum += recall
            f1_sum += f1
        draws["accuracy"][start : start + size] = accuracy
        draws["precision_macro"][start : start + size] = precision_sum / n_labels
        draws["recall_macro"][start : start + size] = recall_sum / n_labels
        draws["f1_macro"][start : start + size] = f1_sum / n_labels
    return draws


def classification_metrics(
    y_true: list[Any],
    y_pred: list[Any],
    *,
    labels: Sequence[Any] | None = None,
    bootstrap_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    bootstrap_seed: int = BOOTSTRAP_SEED,
) -> dict[str, MetricValue]:
    """Compute held-out classification metrics against recorded ground truth.

    ``labels`` fixes the label universe used for macro averaging (for example the
    global classes of a cross-validation run). When omitted, observed ``y_true``
    labels are used. Bootstrap confidence intervals are added to ``details``.
    """

    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have the same length")
    if not y_true:
        return {}
    true = np.asarray([str(value) for value in y_true], dtype=object)
    pred = np.asarray([str(value) for value in y_pred], dtype=object)
    n = len(true)
    correct = int(np.sum(true == pred))
    accuracy = correct / n
    if labels is None:
        label_list = sorted({str(value) for value in true.tolist()})
    else:
        label_list = sorted({str(value) for value in labels})
        if not label_list:
            raise ValueError("labels must not be empty when provided")
    supports = {label: int(np.sum(true == label)) for label in label_list}
    per_label: dict[str, dict[str, float]] = {}
    precision_values: list[float] = []
    recall_values: list[float] = []
    f1_values: list[float] = []
    for label in label_list:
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
    if bootstrap_resamples > 0:
        code_of = {label: index for index, label in enumerate(label_list)}
        true_codes = np.asarray([code_of.get(str(value), -1) for value in true.tolist()], dtype=int)
        pred_codes = np.asarray([code_of.get(str(value), -1) for value in pred.tolist()], dtype=int)
        correct_vector = (true == pred).astype(float)
        draws = _classification_bootstrap_draws(
            true_codes,
            pred_codes,
            correct_vector,
            len(label_list),
            bootstrap_resamples,
            np.random.default_rng(bootstrap_seed),
        )
        for name, values in draws.items():
            interval = _percentile_confidence_interval(
                values,
                confidence_level=confidence_level,
                resamples=bootstrap_resamples,
                seed=bootstrap_seed,
            )
            if interval is not None:
                metrics[name].details["confidence_interval"] = interval
    return metrics


def cross_validation_metrics(
    y_true: list[Any],
    oof_predictions: list[dict[str, Any]],
    fold_metrics: list[dict[str, Any]] | None = None,
    *,
    bootstrap_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    bootstrap_seed: int = BOOTSTRAP_SEED,
) -> dict[str, MetricValue]:
    """Aggregate repeated stratified k-fold out-of-fold predictions.

    Each metric value is the mean across seeds of the pooled out-of-fold metric.
    Per-seed values, per-fold values, and a bootstrap interval for the seed mean are
    recorded in details. Missing or malformed fold details are omitted, never imputed.
    """

    if not y_true:
        raise ValueError("y_true must not be empty")
    if not oof_predictions:
        raise ValueError("oof_predictions must not be empty")
    if bootstrap_resamples < 0:
        raise ValueError("bootstrap_resamples must not be negative")
    y_true_labels = [str(value) for value in y_true]
    label_list = sorted(set(y_true_labels))
    seeds: list[int] = []
    predictions: list[list[str]] = []
    for entry in oof_predictions:
        if not isinstance(entry, dict):
            raise ValueError("each out-of-fold prediction entry must be an object")
        seed = entry.get("seed")
        y_pred = entry.get("y_pred")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError("each out-of-fold prediction entry needs an integer seed")
        if not isinstance(y_pred, list) or len(y_pred) != len(y_true_labels):
            raise ValueError("each out-of-fold prediction list must match the ground-truth length")
        seeds.append(seed)
        predictions.append([str(value) for value in y_pred])
    if len(set(seeds)) != len(seeds):
        raise ValueError("out-of-fold prediction seeds must be unique")
    known_labels = set(y_true_labels)
    for y_pred in predictions:
        unknown = sorted(set(y_pred) - known_labels)
        if unknown:
            raise ValueError(
                "out-of-fold predictions contain labels absent from ground truth: "
                + ", ".join(unknown[:5])
            )

    n = len(y_true_labels)
    n_seeds = len(predictions)
    per_seed_metrics = [
        classification_metrics(y_true_labels, y_pred, labels=label_list, bootstrap_resamples=0)
        for y_pred in predictions
    ]

    bootstrapped: dict[str, np.ndarray] | None = None
    if bootstrap_resamples > 0:
        code_of = {label: index for index, label in enumerate(label_list)}
        true_codes = np.asarray([code_of[value] for value in y_true_labels], dtype=int)
        accumulated = {
            name: np.zeros(bootstrap_resamples, dtype=float)
            for name in _CLASSIFICATION_METRIC_NAMES
        }
        rng = np.random.default_rng(bootstrap_seed)
        for y_pred in predictions:
            pred_codes = np.asarray([code_of[value] for value in y_pred], dtype=int)
            correct_vector = np.asarray(
                [
                    1.0 if truth == prediction else 0.0
                    for truth, prediction in zip(y_true_labels, y_pred, strict=True)
                ],
                dtype=float,
            )
            draws = _classification_bootstrap_draws(
                true_codes,
                pred_codes,
                correct_vector,
                len(label_list),
                bootstrap_resamples,
                rng,
            )
            for name in _CLASSIFICATION_METRIC_NAMES:
                accumulated[name] += draws[name]
        bootstrapped = {name: values / n_seeds for name, values in accumulated.items()}

    folds_by_metric: dict[str, list[dict[str, Any]]] = {
        name: [] for name in _CLASSIFICATION_METRIC_NAMES
    }
    if isinstance(fold_metrics, list):
        for entry in fold_metrics:
            if not isinstance(entry, dict):
                continue
            seed = entry.get("seed")
            fold = entry.get("fold")
            values = entry.get("metrics")
            if (
                isinstance(seed, bool)
                or not isinstance(seed, int)
                or isinstance(fold, bool)
                or not isinstance(fold, int)
                or not isinstance(values, dict)
            ):
                continue
            n_test = entry.get("n_test")
            for name in _CLASSIFICATION_METRIC_NAMES:
                value = values.get(name)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                fold_entry: dict[str, Any] = {
                    "seed": seed,
                    "fold": fold,
                    "n_test": n_test
                    if isinstance(n_test, int) and not isinstance(n_test, bool)
                    else None,
                    "value": float(value),
                }
                folds_by_metric[name].append(fold_entry)

    metrics: dict[str, MetricValue] = {}
    for name in _CLASSIFICATION_METRIC_NAMES:
        values = [float(metric[name].value) for metric in per_seed_metrics]
        mean_value = sum(values) / len(values)
        details: dict[str, Any] = {
            "method": "repeated_stratified_k_fold",
            "n_seeds": n_seeds,
            "n_unique_rows": n,
            "n_oof_predictions": n * n_seeds,
            "per_seed": [
                {"seed": seed, "value": float(metric[name].value)}
                for seed, metric in zip(seeds, per_seed_metrics, strict=True)
            ],
        }
        folds = folds_by_metric[name]
        if folds:
            fold_values = [float(item["value"]) for item in folds]
            details["per_fold"] = folds
            details["fold_summary"] = {
                "mean": float(np.mean(fold_values)),
                "std": float(np.std(fold_values)),
                "min": float(np.min(fold_values)),
                "max": float(np.max(fold_values)),
            }
        if bootstrapped is not None:
            interval = _percentile_confidence_interval(
                bootstrapped[name],
                confidence_level=confidence_level,
                resamples=bootstrap_resamples,
                seed=bootstrap_seed,
            )
            if interval is not None:
                details["confidence_interval"] = interval
        if name == "accuracy":
            numerator = sum(float(metric[name].numerator or 0.0) for metric in per_seed_metrics)
            denominator = sum(float(metric[name].denominator or 0.0) for metric in per_seed_metrics)
            metrics[name] = MetricValue(
                name=name,
                value=mean_value,
                numerator=numerator,
                denominator=denominator,
                sample_size=n * n_seeds,
                details=details,
            )
        else:
            metrics[name] = MetricValue(
                name=name,
                value=mean_value,
                sample_size=n * n_seeds,
                details=details,
            )
    return metrics


def _within_condition_agreement(
    groups: dict[int, list[str]],
) -> tuple[float, list[dict[str, Any]]] | None:
    entries: list[dict[str, Any]] = []
    for condition_index in sorted(groups):
        labels = groups[condition_index]
        pairwise = _pairwise_agreement_value(labels)
        if pairwise is None:
            continue
        value, same, total = pairwise
        entries.append(
            {
                "condition_index": condition_index,
                "value": float(value),
                "same_choice_pairs": same,
                "pairs": total,
                "valid_samples": len(labels),
            }
        )
    if not entries:
        return None
    mean_value = sum(float(entry["value"]) for entry in entries) / len(entries)
    return mean_value, entries


def _between_condition_agreement(
    groups: dict[int, list[str]],
) -> tuple[float, list[dict[str, Any]]] | None:
    condition_indices = [index for index in sorted(groups) if groups[index]]
    entries: list[dict[str, Any]] = []
    for first_position, first in enumerate(condition_indices):
        first_counts = _choice_counts(groups[first])
        for second in condition_indices[first_position + 1 :]:
            second_counts = _choice_counts(groups[second])
            same = sum(
                first_counts.get(label, 0) * second_counts.get(label, 0)
                for label in set(first_counts) | set(second_counts)
            )
            total = len(groups[first]) * len(groups[second])
            entries.append(
                {
                    "condition_indices": [first, second],
                    "value": float(same / total),
                    "same_choice_pairs": same,
                    "pairs": total,
                }
            )
    if not entries:
        return None
    mean_value = sum(float(entry["value"]) for entry in entries) / len(entries)
    return mean_value, entries


def _condition_majority_consensus(
    groups: dict[int, list[str]],
) -> tuple[float, dict[str, Any]] | None:
    mode_entries: list[dict[str, Any]] = []
    tied: list[int] = []
    empty: list[int] = []
    for condition_index in sorted(groups):
        labels = groups[condition_index]
        if not labels:
            empty.append(condition_index)
            continue
        counts = _choice_counts(labels)
        modal_choice = _unique_mode(counts)
        if modal_choice is None:
            tied.append(condition_index)
        mode_entries.append(
            {
                "condition_index": condition_index,
                "valid_samples": len(labels),
                "counts": counts,
                "modal_choice": modal_choice,
            }
        )
    unique_entries = [entry for entry in mode_entries if entry["modal_choice"] is not None]
    if not unique_entries:
        return None
    mode_counts: dict[str, int] = {}
    for entry in unique_entries:
        key = str(entry["modal_choice"])
        mode_counts[key] = mode_counts.get(key, 0) + 1
    value = max(mode_counts.values()) / len(unique_entries)
    return value, {
        "condition_modes": mode_entries,
        "unique_majority_conditions": len(unique_entries),
        "tied_conditions": tied,
        "conditions_with_no_valid_samples": empty,
        "modal_choice_condition_counts": mode_counts,
    }


def _bootstrap_condition_draws(
    groups: dict[int, list[str]], *, resamples: int, seed: int
) -> dict[str, list[float]]:
    draws: dict[str, list[float]] = {
        "within_condition_agreement": [],
        "between_condition_agreement": [],
        "condition_majority_consensus": [],
    }
    rng = np.random.default_rng(seed)
    for _ in range(resamples):
        resampled: dict[int, list[str]] = {}
        for condition_index in sorted(groups):
            labels = groups[condition_index]
            if not labels:
                resampled[condition_index] = []
                continue
            indices = rng.integers(0, len(labels), size=len(labels))
            resampled[condition_index] = [labels[int(index)] for index in indices]
        within = _within_condition_agreement(resampled)
        if within is not None:
            draws["within_condition_agreement"].append(within[0])
        between = _between_condition_agreement(resampled)
        if between is not None:
            draws["between_condition_agreement"].append(between[0])
        consensus = _condition_majority_consensus(resampled)
        if consensus is not None:
            draws["condition_majority_consensus"].append(consensus[0])
    return draws


def condition_metrics(
    samples: list[dict[str, Any]],
    *,
    bootstrap_resamples: int = DEFAULT_BOOTSTRAP_RESAMPLES,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    bootstrap_seed: int = BOOTSTRAP_SEED,
) -> dict[str, MetricValue]:
    """Metrics for within-run replication across prompt/temperature conditions.

    Missing choices or condition identifiers are not imputed; conditions without
    enough valid samples are omitted from the metric they cannot support.
    """

    attempted = len(samples)
    if attempted == 0:
        return {}

    condition_ids: set[int] = set()
    attempted_by_condition: dict[int, int] = {}
    valid_by_condition: dict[int, list[str]] = {}
    valid_count = 0
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        raw_condition = sample.get("condition_index")
        condition_index: int | None = None
        if isinstance(raw_condition, int) and not isinstance(raw_condition, bool):
            condition_index = int(raw_condition)
            condition_ids.add(condition_index)
            attempted_by_condition[condition_index] = (
                attempted_by_condition.get(condition_index, 0) + 1
            )
            valid_by_condition.setdefault(condition_index, [])
        if (
            condition_index is not None
            and sample.get("valid") is True
            and isinstance(sample.get("choice"), str)
            and str(sample["choice"]).strip() != ""
        ):
            valid_by_condition[condition_index].append(str(sample["choice"]))
            valid_count += 1

    ordered_indices = sorted(condition_ids)
    groups = {index: valid_by_condition.get(index, []) for index in ordered_indices}
    metrics: dict[str, MetricValue] = {
        "valid_response_rate": MetricValue(
            name="valid_response_rate",
            value=valid_count / attempted,
            numerator=float(valid_count),
            denominator=float(attempted),
            sample_size=attempted,
            details={
                "invalid_samples": attempted - valid_count,
                "conditions": [
                    {
                        "condition_index": index,
                        "attempted": attempted_by_condition.get(index, 0),
                        "valid": len(groups[index]),
                    }
                    for index in ordered_indices
                ],
                "confidence_interval": wilson_interval(
                    valid_count, attempted, confidence_level=confidence_level
                ),
            },
        )
    }

    draws: dict[str, list[float]] | None = None
    if bootstrap_resamples > 0:
        draws = _bootstrap_condition_draws(
            groups, resamples=bootstrap_resamples, seed=bootstrap_seed
        )

    within = _within_condition_agreement(groups)
    if within is not None:
        value, entries = within
        details: dict[str, Any] = {
            "per_condition": entries,
            "conditions_evaluated": len(entries),
            "conditions_with_insufficient_valid_samples": [
                index for index in ordered_indices if len(groups[index]) < 2
            ],
        }
        if draws is not None:
            interval = _percentile_confidence_interval(
                np.asarray(draws["within_condition_agreement"], dtype=float),
                confidence_level=confidence_level,
                resamples=bootstrap_resamples,
                seed=bootstrap_seed,
            )
            if interval is not None:
                details["confidence_interval"] = interval
        metrics["within_condition_agreement"] = MetricValue(
            name="within_condition_agreement",
            value=float(value),
            sample_size=valid_count,
            details=details,
        )

    between = _between_condition_agreement(groups)
    if between is not None:
        value, entries = between
        details = {
            "per_condition_pair": entries,
            "pairs_evaluated": len(entries),
        }
        if draws is not None:
            interval = _percentile_confidence_interval(
                np.asarray(draws["between_condition_agreement"], dtype=float),
                confidence_level=confidence_level,
                resamples=bootstrap_resamples,
                seed=bootstrap_seed,
            )
            if interval is not None:
                details["confidence_interval"] = interval
        metrics["between_condition_agreement"] = MetricValue(
            name="between_condition_agreement",
            value=float(value),
            sample_size=valid_count,
            details=details,
        )

    consensus = _condition_majority_consensus(groups)
    if consensus is not None:
        value, consensus_details = consensus
        details = dict(consensus_details)
        if draws is not None:
            interval = _percentile_confidence_interval(
                np.asarray(draws["condition_majority_consensus"], dtype=float),
                confidence_level=confidence_level,
                resamples=bootstrap_resamples,
                seed=bootstrap_seed,
            )
            if interval is not None:
                details["confidence_interval"] = interval
        metrics["condition_majority_consensus"] = MetricValue(
            name="condition_majority_consensus",
            value=float(value),
            sample_size=valid_count,
            details=details,
        )

    metrics.update(_descriptive_metrics(samples))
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
