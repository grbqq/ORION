from __future__ import annotations

import time
import uuid

import pytest
from fastapi.testclient import TestClient

from orion_core.domain.enums import (
    ClaimSupportStatus,
    ResearchStage,
    ResearchStatus,
    SourceVerificationStatus,
)
from orion_infrastructure.database.models import Source
from orion_literature.cache import SearchCache
from orion_literature.clients.base import LiteratureClient
from orion_literature.models import Author, SearchPage, SourceMetadata
from orion_literature.service import LiteratureService
from orion_research import research as research_service
from orion_research.auth import BootstrapResult
from orion_research.workflow import build_orchestrator


class WorkflowLiteratureClient(LiteratureClient):
    provider_name = "openalex"

    def __init__(self, sources: list[SourceMetadata]) -> None:
        self._sources = sources

    async def search(
        self,
        query: str,
        limit: int,
        *,
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> SearchPage:
        return SearchPage(
            provider=self.provider_name,
            sources=[source.model_copy(deep=True) for source in self._sources[:limit]],
            total_available=len(self._sources),
        )

    async def get_by_doi(self, doi: str) -> SourceMetadata | None:
        for source in self._sources:
            if source.doi and source.doi.lower() == doi.lower():
                return source.model_copy(deep=True)
        return None

    async def aclose(self) -> None:
        return None


def _fake_sources() -> list[SourceMetadata]:
    return [
        SourceMetadata(
            provider="openalex",
            title="Repeated-Choice Stability in Language Models",
            doi="10.1000/workflow-stability",
            authors=[Author(name="Ada Lovelace")],
            publication_year=2024,
            venue="Journal of Workflow Tests",
            abstract=(
                "Repeated-choice stability can be measured by asking one fixed multiple-choice "
                "question several times under a controlled provider configuration."
            ),
            openalex_id="W-WORKFLOW-1",
            url="https://example.org/workflow-stability",
            source_metadata={"source": "openalex"},
        )
    ]


def _install_literature(client: TestClient) -> None:
    client.app.state.literature_service = LiteratureService(
        {
            "openalex": WorkflowLiteratureClient(_fake_sources()),
            "crossref": WorkflowLiteratureClient([]),
        },
        cache=SearchCache(ttl_seconds=60.0),
    )


def _create_research(client: TestClient, headers: dict[str, str]) -> dict:
    project = client.post("/api/v1/projects", headers=headers, json={"title": "Workflow test"})
    assert project.status_code == 201, project.text
    research = client.post(
        f"/api/v1/projects/{project.json()['id']}/research",
        headers=headers,
        json={
            "question": "Are repeated model choices stable under fixed conditions?",
            "objectives": ["Measure repeated-choice stability."],
        },
    )
    assert research.status_code == 201, research.text
    return research.json()


def _wait(client: TestClient, headers: dict[str, str], research_id: str, target: set[str]) -> dict:
    for _ in range(200):
        current = client.get(f"/api/v1/research/{research_id}", headers=headers).json()
        if current["status"] in target:
            return current
        time.sleep(0.02)
    events = client.get(
        f"/api/v1/research/{research_id}/events", headers=headers, params={"limit": 100}
    ).json()
    raise AssertionError(f"Research did not reach {target}: {current}; events={events}")


def test_full_workflow_review_gate_execution_audit_and_report(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    _install_literature(client)
    research = _create_research(client, auth_headers)
    research_id = research["id"]

    started = client.post(f"/api/v1/research/{research_id}/start", headers=auth_headers)
    assert started.status_code == 202, started.text
    awaiting = _wait(client, auth_headers, research_id, {ResearchStatus.REVIEWING.value, "FAILED"})
    if awaiting["status"] == "FAILED":
        events = client.get(
            f"/api/v1/research/{research_id}/events", headers=auth_headers, params={"limit": 100}
        ).json()
        raise AssertionError(f"Workflow failed: {awaiting}; events={events}")
    assert awaiting["status"] == "REVIEWING"
    assert awaiting["stage"] == ResearchStage.AWAITING_APPROVAL.value
    assert awaiting["analysis_summary"] is None
    assert awaiting["error_message"] is None

    tasks = client.get(f"/api/v1/research/{research_id}/tasks", headers=auth_headers).json()
    by_key = {item["task_key"]: item for item in tasks["items"]}
    for key in (
        "planning",
        "literature_search",
        "literature_analysis",
        "hypotheses",
        "experiment_design",
    ):
        assert by_key[key]["status"] == "COMPLETED", (key, by_key[key])
    assert by_key["experiment_execution"]["status"] == "PENDING"
    assert by_key["experiment_design"]["result"]["awaiting_human_approval"] is True
    jobs = client.get(f"/api/v1/research/{research_id}/jobs", headers=auth_headers).json()
    assert jobs["total"] == 1
    assert jobs["items"][0]["phase"] == "initial"
    assert jobs["items"][0]["status"] == "SUCCEEDED"
    assert jobs["items"][0]["attempts"] == 1

    sources = client.get(f"/api/v1/research/{research_id}/sources", headers=auth_headers).json()
    assert sources["total"] == 1
    claims = client.get(f"/api/v1/research/{research_id}/claims", headers=auth_headers).json()
    assert claims["total"] >= 1
    assert claims["items"][0]["origin"] == "MODEL_GENERATED"
    assert claims["items"][0]["support_status"] in {"EVIDENCE_LINKED", "UNVERIFIED"}
    assessments = client.get(
        f"/api/v1/claims/{claims['items'][0]['id']}/support-assessments",
        headers=auth_headers,
    )
    assert assessments.status_code == 200
    assert assessments.json()["total"] >= 1
    assert assessments.json()["items"][0]["review_status"] == "PROPOSED"
    assert assessments.json()["items"][0]["verification_method"] == "MODEL_REVIEW"
    # Source existence alone does not mark a claim as supported.
    assert claims["items"][0]["support_status"] != ClaimSupportStatus.SUPPORTED_BY_EXPERIMENT.value

    hypotheses = client.get(
        f"/api/v1/research/{research_id}/hypotheses", headers=auth_headers
    ).json()
    assert hypotheses["total"] == 1
    hypothesis = hypotheses["items"][0]
    assert hypothesis["status"] == "REVIEWED"
    assert hypothesis["origin"] == "agent"
    assert hypothesis["variables"]

    experiments = client.get(
        f"/api/v1/research/{research_id}/experiments", headers=auth_headers
    ).json()
    assert experiments["total"] == 1
    experiment = experiments["items"][0]
    assert experiment["status"] == "PROPOSED"
    assert experiment["protocol"]["evaluation_criteria"]
    assert experiment["configuration"]["checksum"]

    # Pending experiments block continuation.
    blocked = client.post(f"/api/v1/research/{research_id}/continue", headers=auth_headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "pending_experiment_review"

    approved = client.post(f"/api/v1/experiments/{experiment['id']}/approve", headers=auth_headers)
    assert approved.status_code == 200, approved.text
    hypothesis_after_approval = client.get(
        f"/api/v1/hypotheses/{hypothesis['id']}", headers=auth_headers
    ).json()
    assert hypothesis_after_approval["status"] == "READY_FOR_TESTING"

    # Pause is rejected at the human review gate; cancel is allowed.
    paused = client.post(f"/api/v1/research/{research_id}/pause", headers=auth_headers)
    assert paused.status_code == 409

    # Run the remaining workflow with the deterministic offline demo provider.
    continued = client.post(f"/api/v1/research/{research_id}/continue", headers=auth_headers)
    assert continued.status_code == 202, continued.text
    completed = _wait(client, auth_headers, research_id, {"COMPLETED", "FAILED"})
    if completed["status"] == "FAILED":
        events = client.get(
            f"/api/v1/research/{research_id}/events", headers=auth_headers, params={"limit": 100}
        ).json()
        raise AssertionError(f"Workflow failed: {completed}; events={events}")
    assert completed["status"] == "COMPLETED"
    assert completed["stage"] == "COMPLETED"
    assert completed["analysis_summary"]
    assert completed["error_message"] is None
    jobs = client.get(f"/api/v1/research/{research_id}/jobs", headers=auth_headers).json()
    assert jobs["total"] == 2
    assert {item["phase"] for item in jobs["items"]} == {"initial", "continue"}
    assert all(item["status"] == "SUCCEEDED" for item in jobs["items"])

    hypothesis_final = client.get(
        f"/api/v1/hypotheses/{hypothesis['id']}", headers=auth_headers
    ).json()
    assert hypothesis_final["status"] == "SUPPORTED"
    experiments_final = client.get(
        f"/api/v1/research/{research_id}/experiments", headers=auth_headers
    ).json()["items"]
    assert experiments_final[0]["status"] == "COMPLETED"
    runs = client.get(f"/api/v1/experiments/{experiment['id']}/runs", headers=auth_headers).json()
    assert runs["total"] == 1
    run = runs["items"][0]
    assert run["status"] == "COMPLETED"
    assert run["provider"] == "mock"
    assert len(run["result"]["samples"]) == 3
    metrics = client.get(f"/api/v1/runs/{run['id']}/metrics", headers=auth_headers).json()
    assert metrics["computed"] is True
    assert {item["name"] for item in metrics["items"]} >= {
        "valid_response_rate",
        "pairwise_agreement",
        "modal_choice_share",
    }

    audit_list = client.get(f"/api/v1/research/{research_id}/audits", headers=auth_headers).json()
    assert audit_list["total"] == 1
    audit = audit_list["items"][0]
    assert audit["status"] != "FAILED", audit
    assert audit["audit_type"] == "deterministic"
    findings = {item["check_id"]: item for item in audit["findings"]}
    assert findings["SRC-002"]["result"] == "PASS"
    assert findings["CIT-002"]["result"] == "PASS"
    assert findings["HYP-002"]["result"] == "PASS"
    assert findings["STAT-001"]["result"] == "PASS"
    assert findings["EVI-002"]["result"] == "WARNING"
    coverage = audit["summary"]["evidence_coverage"]
    assert coverage["numerator"] == 1
    assert coverage["denominator"] == 1
    assert coverage["value"] == 1.0
    hypothesis_claims = client.get(
        f"/api/v1/research/{research_id}/claims", headers=auth_headers
    ).json()["items"]
    conclusions = [item for item in hypothesis_claims if item["claim_type"] == "CONCLUSION"]
    assert conclusions and conclusions[0]["support_status"] == "SUPPORTED_BY_EXPERIMENT"
    assert conclusions[0]["evidence_required"] is False

    reports = client.get(f"/api/v1/research/{research_id}/reports", headers=auth_headers).json()
    assert reports["total"] == 1
    report_summary = reports["items"][0]
    assert report_summary["status"] == "FINAL"
    assert report_summary["version"] == 1
    assert report_summary["audit_record_id"] == audit["id"]
    assert report_summary["section_count"] >= 14
    report = client.get(f"/api/v1/reports/{report_summary['id']}", headers=auth_headers).json()
    section_by_key = {section["key"]: section for section in report["sections"]}
    for required in (
        "abstract",
        "executive_summary",
        "research_question",
        "methodology",
        "literature_review",
        "hypotheses",
        "experiment_design",
        "experiment_results",
        "statistical_analysis",
        "evidence_assessment",
        "limitations",
        "conclusion",
        "references",
        "reproducibility_information",
    ):
        assert required in section_by_key
    assert section_by_key["abstract"]["content_origin"] == "MODEL_GENERATED"
    assert section_by_key["experiment_results"]["content_origin"] == "EXPERIMENT_OBSERVED"
    assert section_by_key["statistical_analysis"]["content_origin"] == "STATISTICAL_RESULT"
    assert section_by_key["references"]["content_origin"] == "SOURCE_BASED"
    assert "Repeated-Choice Stability" in section_by_key["references"]["content_markdown"]
    assert "no full-text" in section_by_key["limitations"]["content_markdown"].lower()
    assert (
        "Semantic support assessments" in section_by_key["evidence_assessment"]["content_markdown"]
    )
    assert "advisory" in section_by_key["evidence_assessment"]["content_markdown"].lower()
    assert "mock provider" in section_by_key["limitations"]["content_markdown"].lower()
    assert section_by_key["statistical_analysis"]["content_markdown"].count("Limitations:") >= 3

    for fmt, expected in (
        ("markdown", b"Provenance:"),
        ("html", b"<html"),
        ("json", b'"sections"'),
        ("pdf", b"%PDF"),
    ):
        exported = client.get(
            f"/api/v1/reports/{report_summary['id']}/export",
            headers=auth_headers,
            params={"format": fmt},
        )
        assert exported.status_code == 200, (fmt, exported.text[:500])
        assert expected in exported.content[:1000] if fmt == "pdf" else expected in exported.content
        assert exported.headers["content-disposition"].startswith("attachment;")
    bad_format = client.get(
        f"/api/v1/reports/{report_summary['id']}/export",
        headers=auth_headers,
        params={"format": "docx"},
    )
    assert bad_format.status_code == 422

    graph = client.get(
        f"/api/v1/research/{research_id}/knowledge-graph", headers=auth_headers
    ).json()
    types = {node["type"] for node in graph["nodes"]}
    assert {
        "RESEARCH_QUESTION",
        "SOURCE",
        "CLAIM",
        "HYPOTHESIS",
        "EXPERIMENT",
        "RESULT",
        "CONCLUSION",
    } <= types
    assert graph["summary"]["node_count"] == len(graph["nodes"])
    assert graph["summary"]["edge_count"] == len(graph["edges"])
    assert graph["summary"]["weakly_connected_components"] >= 1
    assert graph["summary"]["central_nodes"]

    # Manual deterministic audit and report generation after the workflow.
    manual_audit = client.post(f"/api/v1/research/{research_id}/audit", headers=auth_headers)
    assert manual_audit.status_code == 201, manual_audit.text
    assert manual_audit.json()["audit_type"] == "deterministic"
    manual_report = client.post(f"/api/v1/research/{research_id}/reports", headers=auth_headers)
    assert manual_report.status_code == 201, manual_report.text
    assert manual_report.json()["version"] == 2
    assert manual_report.json()["sections"]

    overview = client.get("/api/v1/overview", headers=auth_headers)
    assert overview.status_code == 200
    overview_body = overview.json()
    assert overview_body["counts"]["projects"] == 1
    assert overview_body["counts"]["active_researches"] == 0
    assert overview_body["counts"]["completed_researches"] == 1
    assert overview_body["counts"]["experiments"] == 1
    assert overview_body["counts"]["sources"] == 1
    assert overview_body["counts"]["reports"] == 2
    assert overview_body["research_status_counts"]["COMPLETED"] == 1
    assert overview_body["recent_activity"]
    assert overview_body["recent_findings"]
    workspace = client.get("/api/v1/workspace", headers=auth_headers)
    assert workspace.status_code == 200
    assert workspace.json()["id"] == bootstrap.workspace_id
    assert workspace.json()["research_count"] == 1
    assert workspace.json()["api_key_prefix"].startswith("orion_")

    # Cross-research source browser.
    workspace_sources = client.get("/api/v1/sources", headers=auth_headers)
    assert workspace_sources.status_code == 200
    assert workspace_sources.json()["total"] == 1


def test_cancel_at_review_gate_and_unstartable_states(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    _install_literature(client)
    research = _create_research(client, auth_headers)
    research_id = research["id"]
    blocked = client.post(f"/api/v1/research/{research_id}/continue", headers=auth_headers)
    assert blocked.status_code == 409

    started = client.post(f"/api/v1/research/{research_id}/start", headers=auth_headers)
    assert started.status_code == 202
    _wait(client, auth_headers, research_id, {"REVIEWING", "FAILED"})
    cancelled = client.post(f"/api/v1/research/{research_id}/cancel", headers=auth_headers)
    assert cancelled.status_code == 202
    assert cancelled.json()["status"] == "CANCELLED"
    jobs = client.get(f"/api/v1/research/{research_id}/jobs", headers=auth_headers).json()
    assert jobs["total"] == 1
    again = client.post(f"/api/v1/research/{research_id}/cancel", headers=auth_headers)
    assert again.status_code == 409
    start_again = client.post(f"/api/v1/research/{research_id}/start", headers=auth_headers)
    assert start_again.status_code == 409


def test_provider_and_workspace_endpoints_never_expose_secrets(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    providers = client.get("/api/v1/providers", headers=auth_headers)
    assert providers.status_code == 200
    body = providers.json()
    assert body["items"] and body["items"][0]["provider"] == "mock"
    assert body["items"][0]["deepseek_key_configured"] is False
    assert body["deepseek_key_configured"] is False
    assert body["paid_provider_calls_allowed"] is False
    text = providers.text.lower()
    assert "api_key" not in text and "secret" not in text
    updated = client.put(
        "/api/v1/providers/default",
        headers=auth_headers,
        json={
            "provider": "mock",
            "model": "mock-orion-v1",
            "temperature": 0.1,
            "max_tokens": 1024,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["parameters"]["temperature"] == 0.1
    assert updated.json()["parameters"]["max_tokens"] == 1024
    assert updated.json()["parameters"]["thinking"] is False
    assert updated.json()["name"] == "default"
    # Reject unknown or unsafe configuration fields.
    bad = client.put(
        "/api/v1/providers/default",
        headers=auth_headers,
        json={"provider": "mock", "model": "mock-orion-v1", "parameters": {"api_key": "x"}},
    )
    assert bad.status_code == 422
    other = client.post(
        "/api/v1/workspace/nope",
        headers=auth_headers,
    )
    assert other.status_code == 404
    unauthenticated = client.get("/api/v1/overview")
    assert unauthenticated.status_code == 401


def test_age_of_source_record_is_not_reported_as_supported(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    _install_literature(client)
    research = _create_research(client, auth_headers)
    research_id = research["id"]
    client.post(f"/api/v1/research/{research_id}/start", headers=auth_headers)
    _wait(client, auth_headers, research_id, {"REVIEWING", "FAILED"})
    session = client.app.state.database.session()
    try:
        source = session.query(Source).filter(Source.research_id == uuid.UUID(research_id)).one()
        assert source.verification_status == SourceVerificationStatus.UNVERIFIED
    finally:
        session.close()
    # Source existence alone must not set claim support to a verified state.
    claims = client.get(f"/api/v1/research/{research_id}/claims", headers=auth_headers).json()
    for claim in claims["items"]:
        assert claim["support_status"] not in {
            ClaimSupportStatus.SUPPORTED_BY_EXPERIMENT.value,
            ClaimSupportStatus.REFUTED_BY_EXPERIMENT.value,
        }


@pytest.mark.asyncio
async def test_cooperative_pause_and_resume_preserves_the_workflow(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    _install_literature(client)
    research = _create_research(client, auth_headers)
    research_id = research["id"]
    session = client.app.state.database.session()
    try:
        record = research_service.get_research_record(
            session, uuid.UUID(bootstrap.workspace_id), uuid.UUID(research_id)
        )
        research_service.transition_research_status(
            session,
            research=record,
            target=ResearchStatus.PLANNED,
            actor="test",
            commit=False,
        )
        research_service.transition_research_status(
            session,
            research=record,
            target=ResearchStatus.RUNNING,
            actor="test",
            stage=ResearchStage.PLANNING,
            commit=False,
        )
        record.pause_requested = True
        session.commit()
        orchestrator = build_orchestrator(
            session,
            workspace_id=uuid.UUID(bootstrap.workspace_id),
            research_id=uuid.UUID(research_id),
            provider_factory=client.app.state.provider_factory,
            literature_service=client.app.state.literature_service,
            store=client.app.state.store,
        )
        await orchestrator.run("initial")
    finally:
        session.close()

    paused = client.get(f"/api/v1/research/{research_id}", headers=auth_headers).json()
    assert paused["status"] == "PAUSED"
    assert paused["stage"] == ResearchStage.PLANNING.value
    assert paused["pause_requested"] is False
    tasks = {
        item["task_key"]: item["status"]
        for item in client.get(
            f"/api/v1/research/{research_id}/tasks", headers=auth_headers
        ).json()["items"]
    }
    assert tasks["planning"] == "PENDING"
    no_sources = client.get(f"/api/v1/research/{research_id}/sources", headers=auth_headers).json()
    assert no_sources["total"] == 0

    resumed = client.post(f"/api/v1/research/{research_id}/resume", headers=auth_headers)
    assert resumed.status_code == 202, resumed.text
    review = _wait(client, auth_headers, research_id, {"REVIEWING", "FAILED"})
    if review["status"] == "FAILED":
        events = client.get(
            f"/api/v1/research/{research_id}/events", headers=auth_headers, params={"limit": 100}
        ).json()
        raise AssertionError(f"Resumed workflow failed: {review}; events={events}")
    assert review["status"] == "REVIEWING"
    # Completed work was not repeated and the review gate is reachable again.
    sources = client.get(f"/api/v1/research/{research_id}/sources", headers=auth_headers).json()
    assert sources["total"] == 1
    experiments = client.get(
        f"/api/v1/research/{research_id}/experiments", headers=auth_headers
    ).json()
    assert experiments["total"] == 1
    assert experiments["items"][0]["status"] == "PROPOSED"
    # Resume is not valid outside PAUSED.
    assert (
        client.post(f"/api/v1/research/{research_id}/resume", headers=auth_headers).status_code
        == 409
    )
