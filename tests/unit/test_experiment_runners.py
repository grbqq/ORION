from __future__ import annotations

import asyncio
import csv
import io
import uuid
from pathlib import Path

import pytest

from orion_core.errors import ProviderError
from orion_evaluation.service import compute_metrics
from orion_experiments import (
    ExperimentExecutionError,
    RunContext,
    execute_experiment_runner,
    validate_parameters,
)
from orion_infrastructure.database.models import Dataset
from orion_providers import MockProvider
from orion_storage import LocalArtifactStore

CLASSIFICATION_METRICS = ("accuracy", "precision_macro", "recall_macro", "f1_macro")


def _classification_csv(*, rows: int = 60) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["x1", "x2", "label"])
    for index in range(rows):
        label = index % 3
        x1 = label + ((index * 7) % 13) / 13.0
        x2 = ((index * 11) % 17) / 17.0
        writer.writerow([round(x1, 4), round(x2, 4), label])
    return buffer.getvalue().encode("utf-8")


def _dataset(store: LocalArtifactStore, csv_bytes: bytes) -> Dataset:
    stored = store.write_bytes(csv_bytes, suffix=".csv")
    return Dataset(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        name="Synthetic cross-validation fixture",
        version="1.0.0",
        format="csv",
        storage_path=stored.storage_path,
        checksum=stored.sha256,
        size_bytes=stored.size_bytes,
        column_names=["x1", "x2", "label"],
        is_synthetic=True,
    )


def _context(
    experiment_type: str,
    parameters: dict,
    *,
    store: LocalArtifactStore,
    dataset: Dataset | None = None,
    provider: MockProvider | None = None,
) -> RunContext:
    return RunContext(
        experiment_id="experiment-1",
        research_id="research-1",
        workspace_id="workspace-1",
        experiment_type=experiment_type,
        parameters=validate_parameters(experiment_type, parameters),
        dataset=dataset,
        run_number=1,
        provider=provider,
        store=store,
    )


def _condition_parameters(**overrides: object) -> dict:
    parameters: dict[str, object] = {
        "question": "Which option is most consistent across the listed framings?",
        "choices": ["A", "B"],
        "prompt_variants": ["Answer directly and concisely.", "Think step by step, then answer."],
        "repetitions": 3,
        "max_tokens": 64,
    }
    parameters.update(overrides)
    return parameters


def test_cv_runner_is_deterministic_and_records_oof_and_fold_metrics(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    dataset = _dataset(store, _classification_csv())
    parameters = {
        "target_column": "label",
        "feature_columns": ["x1", "x2"],
        "n_splits": 4,
        "seeds": [11, 29],
        "max_iter": 300,
        "max_rows": 500,
        "bootstrap_resamples": 100,
        "confidence_level": 0.9,
    }
    context = _context("dataset_classification_cv", parameters, store=store, dataset=dataset)
    first = asyncio.run(execute_experiment_runner("dataset_classification_cv", context))
    second = asyncio.run(execute_experiment_runner("dataset_classification_cv", context))

    assert first.result == second.result
    result = first.result
    assert first.seed == 11
    assert result["n_rows"] == 60
    assert len(result["y_true"]) == 60
    assert result["seeds"] == [11, 29]
    assert result["n_splits"] == 4
    assert result["bootstrap_seed"] == 0
    assert len(result["oof_predictions"]) == 2
    assert [entry["seed"] for entry in result["oof_predictions"]] == [11, 29]
    assert all(len(entry["y_pred"]) == 60 for entry in result["oof_predictions"])
    assert len(result["fold_metrics"]) == 8
    assert {entry["seed"] for entry in result["fold_metrics"]} == {11, 29}
    assert all(
        set(entry["metrics"]) == set(CLASSIFICATION_METRICS) for entry in result["fold_metrics"]
    )
    assert sum(entry["n_test"] for entry in result["fold_metrics"] if entry["seed"] == 11) == 60

    metrics = compute_metrics("dataset_classification_cv", result)
    assert set(metrics) == set(CLASSIFICATION_METRICS)
    for name in CLASSIFICATION_METRICS:
        metric = metrics[name]
        assert 0.0 <= metric.value <= 1.0
        assert metric.sample_size == 120
        details = metric.details
        assert details["n_seeds"] == 2
        assert details["n_unique_rows"] == 60
        assert details["n_oof_predictions"] == 120
        assert len(details["per_seed"]) == 2
        assert len(details["per_fold"]) == 8
        interval = details["confidence_interval"]
        assert interval["method"] == "percentile_bootstrap"
        assert interval["resamples"] == 100
        assert interval["confidence_level"] == 0.9
        assert 0.0 <= interval["lower"] <= interval["upper"] <= 1.0
        assert sum(item["value"] for item in details["per_seed"]) / 2 == pytest.approx(metric.value)
    # Accuracy numerator/denominator pool the equally sized per-seed out-of-fold rows.
    assert metrics["accuracy"].denominator == 120.0
    assert metrics["accuracy"].numerator == pytest.approx(metrics["accuracy"].value * 120)


def test_cv_runner_rejects_classes_smaller_than_n_splits(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["x1", "label"])
    for index in range(6):
        writer.writerow([float(index), index % 3])
    dataset = _dataset(store, buffer.getvalue().encode("utf-8"))
    context = _context(
        "dataset_classification_cv",
        {
            "target_column": "label",
            "feature_columns": ["x1"],
            "n_splits": 4,
            "seeds": [1, 2],
            "max_rows": 100,
        },
        store=store,
        dataset=dataset,
    )
    with pytest.raises(ExperimentExecutionError) as exc_info:
        asyncio.run(execute_experiment_runner("dataset_classification_cv", context))
    assert "n_splits=4" in exc_info.value.message


def test_cv_runner_requires_a_dataset(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    context = _context(
        "dataset_classification_cv",
        {"target_column": "label", "seeds": [1, 2]},
        store=store,
    )
    with pytest.raises(ExperimentExecutionError, match="requires a registered dataset"):
        asyncio.run(execute_experiment_runner("dataset_classification_cv", context))


def test_condition_replication_runner_replicates_and_scores_conditions(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    seen = []

    def responder(request):
        seen.append(request)
        condition_index = request.metadata.get("condition_index")
        repetition_index = request.metadata.get("repetition_index")
        if condition_index == 0:
            return {"choice": "A"}
        assert condition_index == 1
        return {"choice": "A" if repetition_index == 0 else "B"}

    provider = MockProvider(responder=responder)
    context = _context(
        "llm_condition_replication",
        _condition_parameters(),
        store=store,
        provider=provider,
    )
    output = asyncio.run(execute_experiment_runner("llm_condition_replication", context))
    result = output.result
    assert output.seed == 0
    assert result["condition_count"] == 2
    assert result["temperatures"] == [0.0]
    assert len(result["conditions"]) == 2
    assert result["attempted"] == 6
    assert result["valid"] == 6
    assert [sample["condition_index"] for sample in result["samples"]] == [0, 0, 0, 1, 1, 1]
    assert [sample["repetition_index"] for sample in result["samples"]] == [0, 1, 2, 0, 1, 2]
    assert [sample["requested_seed"] for sample in result["samples"]] == list(range(6))
    assert all(sample["temperature"] == 0.0 for sample in result["samples"])
    # The provider received the deterministic grid, seeds, and framing variants.
    assert [request.seed for request in seen] == list(range(6))
    assert [request.metadata["condition_index"] for request in seen] == [0, 0, 0, 1, 1, 1]
    assert all(request.temperature == 0.0 for request in seen)
    assert "Framing variant: Answer directly and concisely." in seen[0].messages[-1].content
    assert "Framing variant: Think step by step, then answer." in seen[3].messages[-1].content

    prompt_info = output.prompt_template_versions["llm_condition_replication"]
    assert prompt_info["version"] == 1
    assert len(prompt_info["content_hash"]) == 64

    metrics = compute_metrics("llm_condition_replication", result)
    assert metrics["valid_response_rate"].value == pytest.approx(1.0)
    # Condition 0: A,A,A (1.0). Condition 1: A,B,B (1/3). Mean = 2/3.
    assert metrics["within_condition_agreement"].value == pytest.approx(2 / 3)
    # Cross pairs: A x3 vs (A x1, B x2) -> 3/9.
    assert metrics["between_condition_agreement"].value == pytest.approx(1 / 3)
    # Condition modes A and B each occur once across two conditions.
    assert metrics["condition_majority_consensus"].value == pytest.approx(0.5)


def test_condition_replication_grid_uses_prompt_variants_and_temperatures(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    requests = []

    def responder(request):
        requests.append(request)
        return {"choice": "A" if request.temperature == 0.0 else "B"}

    context = _context(
        "llm_condition_replication",
        _condition_parameters(
            temperatures=[0.0, 0.5],
            repetitions=2,
        ),
        store=store,
        provider=MockProvider(responder=responder),
    )
    output = asyncio.run(execute_experiment_runner("llm_condition_replication", context))
    result = output.result
    assert result["condition_count"] == 4
    assert result["temperatures"] == [0.0, 0.5]
    assert [condition["temperature"] for condition in result["conditions"]] == [
        0.0,
        0.5,
        0.0,
        0.5,
    ]
    assert [condition["prompt_variant_index"] for condition in result["conditions"]] == [
        0,
        0,
        1,
        1,
    ]
    assert [request.temperature for request in requests] == [0.0, 0.0, 0.5, 0.5, 0.0, 0.0, 0.5, 0.5]
    assert result["attempted"] == 8
    metrics = compute_metrics("llm_condition_replication", result)
    assert metrics["valid_response_rate"].value == pytest.approx(1.0)
    assert metrics["within_condition_agreement"].value == pytest.approx(1.0)
    assert metrics["condition_majority_consensus"].value == pytest.approx(0.5)


def test_condition_replication_records_invalid_choices_without_repair(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    provider = MockProvider(
        responses=[
            {"choice": "A"},
            {"choice": "C"},
            {"choice": "A"},
            {"choice": "A"},
        ]
    )
    context = _context(
        "llm_condition_replication",
        _condition_parameters(repetitions=2),
        store=store,
        provider=provider,
    )
    result = asyncio.run(execute_experiment_runner("llm_condition_replication", context)).result
    assert result["attempted"] == 4
    assert result["valid"] == 3
    invalid = [sample for sample in result["samples"] if not sample["valid"]]
    assert len(invalid) == 1
    assert invalid[0]["error"] == "choice_not_in_choices"
    assert invalid[0]["choice"] is None
    metrics = compute_metrics("llm_condition_replication", result)
    assert metrics["valid_response_rate"].value == pytest.approx(0.75)
    # Condition 0 has only one valid sample, so it is omitted from within-condition agreement.
    assert "within_condition_agreement" in metrics
    assert metrics["within_condition_agreement"].value == pytest.approx(1.0)
    assert metrics["within_condition_agreement"].details["per_condition"] == [
        {"condition_index": 1, "value": 1.0, "same_choice_pairs": 1, "pairs": 1, "valid_samples": 2}
    ]
    assert metrics["between_condition_agreement"].value == pytest.approx(1.0)


def test_condition_replication_provider_failure_fails_the_run(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    provider = MockProvider(responses=[ProviderError("provider offline")])
    context = _context(
        "llm_condition_replication",
        _condition_parameters(repetitions=2),
        store=store,
        provider=provider,
    )
    with pytest.raises(ExperimentExecutionError) as exc_info:
        asyncio.run(execute_experiment_runner("llm_condition_replication", context))
    assert exc_info.value.details["provider_error_code"] == "provider_error"
    assert exc_info.value.details["condition_index"] == 0


def test_condition_replication_requires_a_provider(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path / "store")
    context = _context(
        "llm_condition_replication",
        _condition_parameters(),
        store=store,
    )
    with pytest.raises(ExperimentExecutionError, match="model provider"):
        asyncio.run(execute_experiment_runner("llm_condition_replication", context))
