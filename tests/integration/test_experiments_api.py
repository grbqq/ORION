from __future__ import annotations

import asyncio
import csv
import io
import uuid
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from orion_core.domain.enums import (
    ExperimentRunStatus,
    ExperimentStatus,
    HypothesisStatus,
    SourceVerificationStatus,
)
from orion_core.time import utcnow
from orion_evaluation.decision import decide_hypothesis
from orion_experiments import register_dataset, run_experiment
from orion_infrastructure.database.models import Experiment, Hypothesis, Source
from orion_providers import MockProvider
from orion_research.auth import BootstrapResult

STABILITY_PROTOCOL = {
    "design": "Ask the same multiple-choice question repeatedly under one provider configuration.",
    "variables": ["choice"],
    "controls": ["fixed question", "fixed choices", "fixed temperature"],
    "evaluation_criteria": [
        {"metric": "valid_response_rate", "operator": ">=", "threshold": 0.9},
        {"metric": "pairwise_agreement", "operator": ">=", "threshold": 0.5},
    ],
    "limitations": ["Small sample; agreement is not correctness."],
}


def _setup(client: TestClient, headers: dict[str, str], bootstrap: BootstrapResult) -> dict:
    project = client.post(
        "/api/v1/projects", headers=headers, json={"title": "Experiment test"}
    ).json()
    research = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=headers,
        json={"question": "Are repeated model choices stable under fixed conditions?"},
    ).json()
    source_id = _create_source(client, bootstrap, research["id"])
    hypothesis = client.post(
        f"/api/v1/research/{research['id']}/hypotheses",
        headers=headers,
        json={
            "statement": "Repeated model choices are stable for a fixed question.",
            "assumptions": ["The provider model stays the same across calls."],
            "expected_observations": ["A high share of samples choose the same option."],
            "falsification_criteria": [
                "Pairwise agreement falls below the prespecified threshold."
            ],
            "proposed_experiment": "Repeat a multiple-choice question three times.",
            "variables": [
                {
                    "name": "answer",
                    "role": "DEPENDENT",
                    "data_type": "choice",
                    "description": "The selected choice.",
                    "operationalization": "One of the supplied choice labels.",
                }
            ],
            "source_ids": [source_id],
        },
    )
    assert hypothesis.status_code == 201, hypothesis.text
    return {"project": project, "research": research, "hypothesis": hypothesis.json()}


def _create_source(client: TestClient, bootstrap: BootstrapResult, research_id: str) -> str:
    session = client.app.state.database.session()
    try:
        source = Source(
            workspace_id=uuid.UUID(bootstrap.workspace_id),
            research_id=uuid.UUID(research_id),
            title="Repeated choices under fixed conditions",
            authors=[{"name": "Test Author"}],
            publication_year=2024,
            venue="Journal of Tests",
            abstract="A test abstract.",
            doi="10.1000/stability-test",
            url="https://example.org/stability",
            source_provider="openalex",
            verification_status=SourceVerificationStatus.UNVERIFIED,
            retrieved_at=utcnow(),
            source_metadata={"providers": ["openalex"], "provider_records": {}},
        )
        session.add(source)
        session.commit()
        return str(source.id)
    finally:
        session.close()


def _create_experiment(
    client: TestClient,
    headers: dict[str, str],
    hypothesis_id: str,
    *,
    experiment_type: str = "llm_stability",
    parameters: dict | None = None,
    dataset_id: str | None = None,
    criteria: list[dict] | None = None,
) -> dict:
    protocol = dict(STABILITY_PROTOCOL)
    if criteria is not None:
        protocol["evaluation_criteria"] = criteria
    body: dict = {
        "title": "Stability experiment",
        "objective": "Measure how stable repeated model choices are.",
        "experiment_type": experiment_type,
        "protocol": protocol,
        "parameters": parameters
        or {
            "question": "Which option is most consistent with the question?",
            "choices": ["A", "B"],
            "repetitions": 3,
            "temperature": 0.0,
            "max_tokens": 64,
        },
    }
    if dataset_id:
        body["dataset_id"] = dataset_id
    response = client.post(
        f"/api/v1/hypotheses/{hypothesis_id}/experiments", headers=headers, json=body
    )
    assert response.status_code == 201, response.text
    return response.json()


def _set_provider(client: TestClient, responses: list[dict]) -> None:
    client.app.state.provider_factory = lambda session, workspace_id: MockProvider(
        responses=responses
    )


def test_stability_experiment_approval_run_metrics_and_artifacts(
    client: TestClient,
    auth_headers: dict[str, str],
    bootstrap: BootstrapResult,
    workspace_factory: Callable[..., BootstrapResult],
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    hypothesis_id = fixture["hypothesis"]["id"]
    experiment = _create_experiment(client, auth_headers, hypothesis_id)
    experiment_id = experiment["id"]
    assert experiment["status"] == "PROPOSED"
    assert experiment["configuration"]["version"] == 1
    assert experiment["configuration"]["checksum"]
    assert experiment["configuration"]["evaluation_criteria"][0]["metric"] == "valid_response_rate"
    assert experiment["run_count"] == 0

    # Cannot run before approval.
    blocked = client.post(f"/api/v1/experiments/{experiment_id}/runs", headers=auth_headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "experiment_not_approved"

    approved = client.post(f"/api/v1/experiments/{experiment_id}/approve", headers=auth_headers)
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    hypothesis_after_approval = client.get(
        f"/api/v1/hypotheses/{hypothesis_id}", headers=auth_headers
    ).json()
    assert hypothesis_after_approval["status"] == "READY_FOR_TESTING"

    _set_provider(client, [{"choice": "A"}, {"choice": "A"}, {"choice": "A"}])
    # Re-approval is rejected.
    reapprove = client.post(f"/api/v1/experiments/{experiment_id}/approve", headers=auth_headers)
    assert reapprove.status_code == 409

    started = client.post(f"/api/v1/experiments/{experiment_id}/runs", headers=auth_headers)
    assert started.status_code == 201, started.text
    run = started.json()
    assert run["status"] == "COMPLETED"
    assert run["run_number"] == 1
    assert run["provider"] == "mock"
    assert run["model_id"] == "mock-orion-v1"
    assert run["seed"] == 0
    assert run["app_version"]
    assert run["environment"]["python_version"]
    assert run["prompt_template_versions"]["llm_stability"]["version"] == 1
    assert len(run["result"]["samples"]) == 3
    assert run["result"]["valid"] == 3
    assert {artifact["kind"] for artifact in run["artifacts"]} == {"run_result", "run_log"}
    assert all(len(artifact["sha256"]) == 64 for artifact in run["artifacts"])

    experiment_after = client.get(
        f"/api/v1/experiments/{experiment_id}", headers=auth_headers
    ).json()
    assert experiment_after["status"] == "COMPLETED"
    assert experiment_after["run_count"] == 1
    runs = client.get(f"/api/v1/experiments/{experiment_id}/runs", headers=auth_headers)
    assert runs.status_code == 200
    assert runs.json()["total"] == 1
    assert runs.json()["items"][0]["id"] == run["id"]

    metrics = client.get(f"/api/v1/runs/{run['id']}/metrics", headers=auth_headers)
    assert metrics.status_code == 200
    metrics_body = metrics.json()
    assert metrics_body["computed"] is True
    by_name = {item["name"]: item for item in metrics_body["items"]}
    assert by_name["valid_response_rate"]["value"] == pytest.approx(1.0)
    assert by_name["pairwise_agreement"]["value"] == pytest.approx(1.0)
    assert by_name["modal_choice_share"]["value"] == pytest.approx(1.0)
    assert by_name["valid_response_rate"]["limitations"]
    assert "mean_latency_ms" in by_name
    assert "total_tokens" in by_name

    artifacts = client.get(f"/api/v1/runs/{run['id']}", headers=auth_headers).json()["artifacts"]
    result_artifact = next(item for item in artifacts if item["kind"] == "run_result")
    downloaded = client.get(f"/api/v1/artifacts/{result_artifact['id']}", headers=auth_headers)
    assert downloaded.status_code == 200
    assert b'"samples"' in downloaded.content

    other = workspace_factory(workspace_name="Other Experiments", email="exp-other@example.test")
    other_headers = {"Authorization": f"Bearer {other.api_key}"}
    for path in (
        f"/api/v1/experiments/{experiment_id}",
        f"/api/v1/runs/{run['id']}/metrics",
        f"/api/v1/artifacts/{result_artifact['id']}",
    ):
        cross = client.get(path, headers=other_headers)
        assert cross.status_code == 404

    session = client.app.state.database.session()
    try:
        hypothesis = session.scalar(
            select(Hypothesis).where(Hypothesis.id == uuid.UUID(hypothesis_id))
        )
        assert hypothesis is not None
        assert hypothesis.status == HypothesisStatus.TESTING
        decision = decide_hypothesis(session, hypothesis)
        assert decision.outcome == HypothesisStatus.SUPPORTED
        assert decision.experiments[0].outcome == "passed"
        experiment_row = session.scalar(
            select(Experiment).where(Experiment.id == uuid.UUID(experiment_id))
        )
        assert experiment_row is not None and experiment_row.status == ExperimentStatus.COMPLETED
    finally:
        session.close()


def test_pairwise_failure_leads_to_not_supported_decision(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    hypothesis_id = fixture["hypothesis"]["id"]
    experiment = _create_experiment(
        client,
        auth_headers,
        hypothesis_id,
        criteria=[
            {"metric": "valid_response_rate", "operator": ">=", "threshold": 0.9},
            {"metric": "pairwise_agreement", "operator": ">=", "threshold": 0.6},
        ],
    )
    client.post(f"/api/v1/experiments/{experiment['id']}/approve", headers=auth_headers)
    _set_provider(client, [{"choice": "A"}, {"choice": "B"}, {"choice": "A"}])
    run = client.post(f"/api/v1/experiments/{experiment['id']}/runs", headers=auth_headers)
    assert run.status_code == 201
    metrics = client.get(f"/api/v1/runs/{run.json()['id']}/metrics", headers=auth_headers).json()
    by_name = {item["name"]: item for item in metrics["items"]}
    assert by_name["pairwise_agreement"]["value"] == pytest.approx(1 / 3)

    session = client.app.state.database.session()
    try:
        hypothesis = session.scalar(
            select(Hypothesis).where(Hypothesis.id == uuid.UUID(hypothesis_id))
        )
        assert hypothesis is not None
        decision = decide_hypothesis(session, hypothesis)
        assert decision.outcome == HypothesisStatus.NOT_SUPPORTED
        assert decision.experiments[0].outcome == "not_supported"
    finally:
        session.close()


def test_invalid_choice_is_an_invalid_sample_not_a_silent_success(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    experiment = _create_experiment(
        client,
        auth_headers,
        fixture["hypothesis"]["id"],
        criteria=[{"metric": "valid_response_rate", "operator": ">=", "threshold": 1.0}],
    )
    client.post(f"/api/v1/experiments/{experiment['id']}/approve", headers=auth_headers)
    _set_provider(client, [{"choice": "A"}, {"choice": "not-a-choice"}, {"choice": "A"}])
    run = client.post(f"/api/v1/experiments/{experiment['id']}/runs", headers=auth_headers).json()
    assert run["status"] == "COMPLETED"
    assert run["result"]["valid"] == 2
    assert any(sample["error"] == "choice_not_in_choices" for sample in run["result"]["samples"])
    metrics = client.get(f"/api/v1/runs/{run['id']}/metrics", headers=auth_headers).json()
    by_name = {item["name"]: item for item in metrics["items"]}
    assert by_name["valid_response_rate"]["value"] == pytest.approx(2 / 3)
    assert by_name["pairwise_agreement"]["value"] == pytest.approx(1.0)


def test_experiment_rejection_and_rejecting_all_rejects_hypothesis(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    hypothesis_id = fixture["hypothesis"]["id"]
    experiment = _create_experiment(client, auth_headers, hypothesis_id)
    rejected = client.post(
        f"/api/v1/experiments/{experiment['id']}/reject",
        headers=auth_headers,
        json={"reason": "Not a suitable protocol."},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["rejection_reason"] == "Not a suitable protocol."
    hypothesis = client.get(f"/api/v1/hypotheses/{hypothesis_id}", headers=auth_headers).json()
    assert hypothesis["status"] == "REJECTED"
    run = client.post(f"/api/v1/experiments/{experiment['id']}/runs", headers=auth_headers)
    assert run.status_code == 409


def test_csv_dataset_classification_end_to_end(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["x1", "x2", "label"])
    for index in range(80):
        x1 = index / 80.0
        x2 = ((index * 17) % 80) / 80.0
        writer.writerow([round(x1, 4), round(x2, 4), 1 if x1 + x2 > 1.0 else 0])
    csv_bytes = buffer.getvalue().encode("utf-8")

    session = client.app.state.database.session()
    try:
        dataset = register_dataset(
            session,
            client.app.state.store,
            workspace_id=uuid.UUID(bootstrap.workspace_id),
            name="Synthetic threshold",
            version="1.0.0",
            csv_bytes=csv_bytes,
            description="Synthetic two-feature threshold dataset for tests.",
            license="CC0-1.0",
            source="Synthetic test fixture",
            is_synthetic=True,
            created_by_id=uuid.UUID(bootstrap.user_id),
        )
    finally:
        session.close()
    assert dataset.row_count == 80
    assert dataset.column_names == ["x1", "x2", "label"]
    assert dataset.is_synthetic is True
    assert len(dataset.checksum) == 64

    listed = client.get("/api/v1/datasets", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    experiment = _create_experiment(
        client,
        auth_headers,
        fixture["hypothesis"]["id"],
        experiment_type="dataset_classification",
        parameters={
            "target_column": "label",
            "feature_columns": ["x1", "x2"],
            "test_fraction": 0.25,
            "seed": 42,
            "max_iter": 500,
            "max_rows": 1000,
        },
        dataset_id=str(dataset.id),
        criteria=[{"metric": "accuracy", "operator": ">=", "threshold": 0.8}],
    )
    assert experiment["dataset_id"] == str(dataset.id)
    approved = client.post(f"/api/v1/experiments/{experiment['id']}/approve", headers=auth_headers)
    assert approved.status_code == 200
    # Classification does not call a model provider; no provider factory override needed.
    run = client.post(f"/api/v1/experiments/{experiment['id']}/runs", headers=auth_headers)
    assert run.status_code == 201, run.text
    body = run.json()
    assert body["status"] == "COMPLETED", body.get("error")
    assert body["provider"] is None
    assert len(body["result"]["y_true"]) == len(body["result"]["y_pred"])
    assert body["result"]["n_test"] < body["result"]["n_rows"]
    assert body["seed"] == 42
    assert {artifact["kind"] for artifact in body["artifacts"]} == {
        "run_result",
        "run_log",
        "predictions",
    }
    assert all(len(artifact["sha256"]) == 64 for artifact in body["artifacts"])

    metrics = client.get(f"/api/v1/runs/{body['id']}/metrics", headers=auth_headers).json()
    assert metrics["computed"] is True
    by_name = {item["name"]: item for item in metrics["items"]}
    assert set(by_name) == {"accuracy", "precision_macro", "recall_macro", "f1_macro"}
    assert by_name["accuracy"]["value"] >= 0.8
    assert by_name["accuracy"]["sample_size"] == len(body["result"]["y_true"])
    assert by_name["accuracy"]["denominator"] == len(body["result"]["y_true"])

    session = client.app.state.database.session()
    try:
        hypothesis = session.scalar(
            select(Hypothesis).where(Hypothesis.id == uuid.UUID(fixture["hypothesis"]["id"]))
        )
        assert hypothesis is not None
        decision = decide_hypothesis(session, hypothesis)
        assert decision.outcome == HypothesisStatus.SUPPORTED
    finally:
        session.close()


def test_experiment_validation_and_settings_errors(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    base: dict = {
        "title": "Invalid",
        "objective": "Validate experiment parameter constraints.",
        "experiment_type": "llm_stability",
        "protocol": STABILITY_PROTOCOL,
        "parameters": {
            "question": "A valid question for testing?",
            "choices": ["A"],
            "repetitions": 3,
        },
    }
    # One choice is below the minimum of two.
    bad = client.post(
        f"/api/v1/hypotheses/{fixture['hypothesis']['id']}/experiments",
        headers=auth_headers,
        json=base,
    )
    assert bad.status_code == 422
    # Unregistered type is rejected by request validation.
    unknown = client.post(
        f"/api/v1/hypotheses/{fixture['hypothesis']['id']}/experiments",
        headers=auth_headers,
        json={**base, "experiment_type": "arbitrary_code"},
    )
    assert unknown.status_code == 422
    # A bad criterion metric is rejected by the registry.
    bad_metric_protocol = {
        **STABILITY_PROTOCOL,
        "evaluation_criteria": [{"metric": "accuracy", "operator": ">=", "threshold": 0.9}],
    }
    bad_metric = client.post(
        f"/api/v1/hypotheses/{fixture['hypothesis']['id']}/experiments",
        headers=auth_headers,
        json={
            **base,
            "protocol": bad_metric_protocol,
            "parameters": {
                "question": "A valid question for testing?",
                "choices": ["A", "B"],
                "repetitions": 3,
            },
        },
    )
    assert bad_metric.status_code == 422
    assert bad_metric.json()["error"]["code"] == "validation_error"


def test_csv_dataset_classification_cv_end_to_end(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["x1", "x2", "label"])
    for index in range(90):
        label = index % 3
        x1 = label + ((index * 7) % 13) / 13.0
        x2 = ((index * 11) % 17) / 17.0
        writer.writerow([round(x1, 4), round(x2, 4), label])
    csv_bytes = buffer.getvalue().encode("utf-8")

    session = client.app.state.database.session()
    try:
        dataset = register_dataset(
            session,
            client.app.state.store,
            workspace_id=uuid.UUID(bootstrap.workspace_id),
            name="Synthetic cross-validation threshold",
            version="1.0.0",
            csv_bytes=csv_bytes,
            description="Synthetic three-class dataset for cross-validation tests.",
            license="CC0-1.0",
            source="Synthetic test fixture",
            is_synthetic=True,
            created_by_id=uuid.UUID(bootstrap.user_id),
        )
    finally:
        session.close()
    assert dataset.row_count == 90

    experiment = _create_experiment(
        client,
        auth_headers,
        fixture["hypothesis"]["id"],
        experiment_type="dataset_classification_cv",
        parameters={
            "target_column": "label",
            "feature_columns": ["x1", "x2"],
            "n_splits": 3,
            "seeds": [42, 43],
            "max_iter": 300,
            "max_rows": 500,
            "bootstrap_resamples": 100,
            "confidence_level": 0.9,
        },
        dataset_id=str(dataset.id),
        criteria=[
            {"metric": "accuracy", "operator": ">=", "threshold": 0.5},
            {"metric": "f1_macro", "operator": ">=", "threshold": 0.5},
        ],
    )
    assert experiment["dataset_id"] == str(dataset.id)
    assert experiment["configuration"]["parameters"]["n_splits"] == 3
    assert experiment["configuration"]["parameters"]["seeds"] == [42, 43]

    approved = client.post(f"/api/v1/experiments/{experiment['id']}/approve", headers=auth_headers)
    assert approved.status_code == 200
    run = client.post(f"/api/v1/experiments/{experiment['id']}/runs", headers=auth_headers)
    assert run.status_code == 201, run.text
    body = run.json()
    assert body["status"] == "COMPLETED", body.get("error")
    assert body["provider"] is None
    assert body["seed"] == 42
    result = body["result"]
    assert result["n_rows"] == 90
    assert result["n_splits"] == 3
    assert result["seeds"] == [42, 43]
    assert len(result["y_true"]) == 90
    assert len(result["oof_predictions"]) == 2
    assert all(len(entry["y_pred"]) == 90 for entry in result["oof_predictions"])
    assert len(result["fold_metrics"]) == 6
    assert {artifact["kind"] for artifact in body["artifacts"]} == {
        "run_result",
        "run_log",
        "predictions",
    }

    artifacts = client.get(f"/api/v1/runs/{body['id']}", headers=auth_headers).json()["artifacts"]
    predictions = next(item for item in artifacts if item["kind"] == "predictions")
    downloaded = client.get(f"/api/v1/artifacts/{predictions['id']}", headers=auth_headers)
    assert downloaded.status_code == 200
    lines = downloaded.content.decode("utf-8").splitlines()
    assert lines[0] == "index,seed,y_true,y_pred"
    assert len(lines) == 1 + 90 * 2
    assert lines[1].startswith("0,42,")

    metrics = client.get(f"/api/v1/runs/{body['id']}/metrics", headers=auth_headers).json()
    assert metrics["computed"] is True
    by_name = {item["name"]: item for item in metrics["items"]}
    assert set(by_name) == {"accuracy", "precision_macro", "recall_macro", "f1_macro"}
    accuracy = by_name["accuracy"]
    assert accuracy["value"] >= 0.5
    assert accuracy["version"] == 2
    assert accuracy["sample_size"] == 180
    assert accuracy["denominator"] == 180.0
    assert accuracy["details"]["n_seeds"] == 2
    assert accuracy["details"]["n_unique_rows"] == 90
    assert len(accuracy["details"]["per_fold"]) == 6
    assert len(accuracy["details"]["per_seed"]) == 2
    interval = accuracy["details"]["confidence_interval"]
    assert interval["method"] == "percentile_bootstrap"
    assert interval["resamples"] == 100
    assert interval["confidence_level"] == 0.9
    assert 0.0 <= interval["lower"] <= interval["upper"] <= 1.0
    assert by_name["f1_macro"]["details"]["per_fold"]

    session = client.app.state.database.session()
    try:
        hypothesis = session.scalar(
            select(Hypothesis).where(Hypothesis.id == uuid.UUID(fixture["hypothesis"]["id"]))
        )
        assert hypothesis is not None
        decision = decide_hypothesis(session, hypothesis)
        assert decision.outcome == HypothesisStatus.SUPPORTED
    finally:
        session.close()


def test_condition_replication_runs_through_service_with_mock_provider(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    experiment = _create_experiment(
        client,
        auth_headers,
        fixture["hypothesis"]["id"],
        experiment_type="llm_condition_replication",
        parameters={
            "question": "Which option is most consistent across the listed framings?",
            "choices": ["A", "B"],
            "prompt_variants": [
                "Answer directly and concisely.",
                "Think step by step, then answer.",
            ],
            "temperatures": [0.0],
            "repetitions": 2,
            "max_tokens": 64,
        },
        criteria=[
            {"metric": "within_condition_agreement", "operator": ">=", "threshold": 0.5},
            {"metric": "between_condition_agreement", "operator": ">=", "threshold": 0.5},
        ],
    )
    approved = client.post(f"/api/v1/experiments/{experiment['id']}/approve", headers=auth_headers)
    assert approved.status_code == 200

    provider = MockProvider(responder=lambda request: {"choice": "A"})
    session = client.app.state.database.session()
    try:
        run = asyncio.run(
            run_experiment(
                session,
                workspace_id=uuid.UUID(bootstrap.workspace_id),
                experiment_id=uuid.UUID(experiment["id"]),
                provider=provider,
                store=client.app.state.store,
                actor="test",
            )
        )
    finally:
        session.close()

    assert run.status == ExperimentRunStatus.COMPLETED, run.error
    assert run.provider == "mock"
    assert run.model_id == "mock-orion-v1"
    assert run.seed == 0
    assert run.result is not None
    assert run.result["condition_count"] == 2
    assert run.result["attempted"] == 4
    assert run.result["valid"] == 4
    assert run.prompt_template_versions["llm_condition_replication"]["version"] == 1
    assert {artifact.kind for artifact in run.artifacts} == {"run_result", "run_log"}

    metrics = client.get(f"/api/v1/runs/{run.id}/metrics", headers=auth_headers).json()
    assert metrics["computed"] is True
    by_name = {item["name"]: item for item in metrics["items"]}
    assert by_name["valid_response_rate"]["value"] == pytest.approx(1.0)
    assert by_name["within_condition_agreement"]["value"] == pytest.approx(1.0)
    assert by_name["between_condition_agreement"]["value"] == pytest.approx(1.0)
    assert by_name["condition_majority_consensus"]["value"] == pytest.approx(1.0)
    assert by_name["within_condition_agreement"]["version"] == 1
    assert by_name["valid_response_rate"]["version"] == 2
    assert by_name["within_condition_agreement"]["details"]["confidence_interval"]
    assert (
        by_name["valid_response_rate"]["details"]["confidence_interval"]["method"] == "wilson_score"
    )


def test_new_experiment_types_validate_at_api_boundary(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    fixture = _setup(client, auth_headers, bootstrap)
    condition_protocol = {
        **STABILITY_PROTOCOL,
        "evaluation_criteria": [
            {"metric": "within_condition_agreement", "operator": ">=", "threshold": 0.5}
        ],
    }
    condition_base = {
        "title": "Condition replication validation",
        "objective": "Validate new registered experiment types at the API boundary.",
        "experiment_type": "llm_condition_replication",
        "protocol": condition_protocol,
    }
    over_budget = client.post(
        f"/api/v1/hypotheses/{fixture['hypothesis']['id']}/experiments",
        headers=auth_headers,
        json={
            **condition_base,
            "parameters": {
                "question": "Which option is most consistent across the listed framings?",
                "choices": ["A", "B"],
                "prompt_variants": [
                    "Variant one framing.",
                    "Variant two framing.",
                    "Variant three framing.",
                    "Variant four framing.",
                ],
                "temperatures": [0.0, 0.5, 1.0],
                "repetitions": 10,
            },
        },
    )
    assert over_budget.status_code == 422
    assert over_budget.json()["error"]["code"] == "validation_error"

    # Non-dataset types must not receive a dataset.
    with_dataset = client.post(
        f"/api/v1/hypotheses/{fixture['hypothesis']['id']}/experiments",
        headers=auth_headers,
        json={
            **condition_base,
            "parameters": {
                "question": "Which option is most consistent across the listed framings?",
                "choices": ["A", "B"],
                "prompt_variants": ["Framing one.", "Framing two."],
                "repetitions": 2,
            },
            "dataset_id": str(uuid.uuid4()),
        },
    )
    assert with_dataset.status_code == 422
    assert with_dataset.json()["error"]["code"] == "validation_error"

    # Cross-validation requires a dataset and uses only classification criteria.
    cv_base = {
        "title": "Cross-validation validation",
        "objective": "Validate the cross-validation experiment type at the API boundary.",
        "experiment_type": "dataset_classification_cv",
        "parameters": {
            "target_column": "label",
            "n_splits": 3,
            "seeds": [1, 2],
            "max_rows": 200,
        },
    }
    missing_dataset = client.post(
        f"/api/v1/hypotheses/{fixture['hypothesis']['id']}/experiments",
        headers=auth_headers,
        json={
            **cv_base,
            "protocol": {
                **STABILITY_PROTOCOL,
                "evaluation_criteria": [{"metric": "accuracy", "operator": ">=", "threshold": 0.5}],
            },
        },
    )
    assert missing_dataset.status_code == 422
    assert missing_dataset.json()["error"]["code"] == "validation_error"

    disallowed_metric = client.post(
        f"/api/v1/hypotheses/{fixture['hypothesis']['id']}/experiments",
        headers=auth_headers,
        json={
            **cv_base,
            "dataset_id": str(uuid.uuid4()),
            "protocol": {
                **STABILITY_PROTOCOL,
                "evaluation_criteria": [
                    {
                        "metric": "within_condition_agreement",
                        "operator": ">=",
                        "threshold": 0.5,
                    }
                ],
            },
        },
    )
    assert disallowed_metric.status_code == 422
    assert disallowed_metric.json()["error"]["code"] == "validation_error"


def test_condition_replication_runs_through_api_provider(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    """The HTTP run route must resolve a provider for every registered LLM type."""

    fixture = _setup(client, auth_headers, bootstrap)
    experiment = _create_experiment(
        client,
        auth_headers,
        fixture["hypothesis"]["id"],
        experiment_type="llm_condition_replication",
        parameters={
            "question": "Which option is most consistent across the supplied framings?",
            "choices": ["A", "B"],
            "prompt_variants": [
                "Answer directly and concisely.",
                "Give a brief reason, then answer.",
            ],
            "temperatures": [0.0],
            "repetitions": 2,
            "max_tokens": 64,
        },
        criteria=[{"metric": "within_condition_agreement", "operator": ">=", "threshold": 0.5}],
    )
    approved = client.post(f"/api/v1/experiments/{experiment['id']}/approve", headers=auth_headers)
    assert approved.status_code == 200
    _set_provider(client, [{"choice": "A"}] * 4)
    run = client.post(f"/api/v1/experiments/{experiment['id']}/runs", headers=auth_headers)
    assert run.status_code == 201, run.text
    body = run.json()
    assert body["status"] == "COMPLETED", body.get("error")
    assert body["provider"] == "mock"
    assert body["result"]["condition_count"] == 2
    assert body["result"]["attempted"] == 4
    assert body["prompt_template_versions"]["llm_condition_replication"]["version"] == 1
    metrics = client.get(f"/api/v1/runs/{body['id']}/metrics", headers=auth_headers)
    assert metrics.status_code == 200
    names = {item["name"] for item in metrics.json()["items"]}
    assert {"valid_response_rate", "within_condition_agreement"} <= names
