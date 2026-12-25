from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

from orion_core.domain.enums import ResearchStatus
from orion_infrastructure.database.models import Research
from orion_research.auth import BootstrapResult
from orion_research.research import transition_research_status


def _create_project(client: TestClient, headers: dict[str, str], title: str = "Project") -> dict:
    response = client.post("/api/v1/projects", headers=headers, json={"title": title})
    assert response.status_code == 201, response.text
    return response.json()


def _create_research(
    client: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    title: str | None = None,
    question: str = "Does repeated sampling change a model's answer?",
    objectives: list[str] | None = None,
) -> dict:
    payload: dict = {
        "question": question,
        "objectives": objectives if objectives is not None else ["Measure answer stability"],
    }
    if title is not None:
        payload["title"] = title
    response = client.post(f"/api/v1/projects/{project_id}/research", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_create_research_sets_initial_state_event_and_activates_project(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    project = _create_project(client, auth_headers)
    research = _create_research(
        client,
        auth_headers,
        project["id"],
        title="Sampling stability",
        question="Does repeated sampling change a model's answer?",
        objectives=["Measure answer stability", "Compare with a fixed seed"],
    )
    research_id = research["id"]
    assert research["title"] == "Sampling stability"
    assert research["status"] == "DRAFT"
    assert research["stage"] == "CREATED"
    assert research["question"] == "Does repeated sampling change a model's answer?"
    assert research["objectives"] == ["Measure answer stability", "Compare with a fixed seed"]
    assert research["pause_requested"] is False
    assert research["cancel_requested"] is False
    assert research["provider_configuration_id"] == bootstrap.provider_configuration_id
    assert datetime.fromisoformat(research["created_at"]).tzinfo is not None

    project_after = client.get(f"/api/v1/projects/{project['id']}", headers=auth_headers)
    assert project_after.json()["status"] == "ACTIVE"
    assert project_after.json()["research_count"] == 1

    events = client.get(f"/api/v1/research/{research_id}/events", headers=auth_headers)
    assert events.status_code == 200
    payload = events.json()
    assert payload["total"] == 1
    event = payload["items"][0]
    assert event["event_type"] == "research_created"
    assert event["actor"] == "user"
    assert event["stage"] == "CREATED"
    assert event["payload"]["question"] == "Does repeated sampling change a model's answer?"

    tasks = client.get(f"/api/v1/research/{research_id}/tasks", headers=auth_headers)
    assert tasks.status_code == 200
    assert tasks.json()["total"] == 0
    assert tasks.json()["items"] == []


def test_research_title_is_derived_and_truncated(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    project = _create_project(client, auth_headers)
    question = "Why " + "x" * 500 + "?"
    derived = _create_research(client, auth_headers, project["id"], question=question)
    assert derived["title"].endswith("...")
    assert len(derived["title"]) <= 300
    assert derived["title"].startswith("Why ")


def test_list_research_and_pagination(client: TestClient, auth_headers: dict[str, str]) -> None:
    project = _create_project(client, auth_headers)
    first = _create_research(client, auth_headers, project["id"], title="One")
    _create_research(client, auth_headers, project["id"], title="Two")
    _create_research(client, auth_headers, project["id"], title="Three")

    page = client.get(
        f"/api/v1/projects/{project['id']}/research?limit=2&offset=0", headers=auth_headers
    )
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["limit"] == 2

    second_page = client.get(
        f"/api/v1/projects/{project['id']}/research?limit=2&offset=2", headers=auth_headers
    )
    assert len(second_page.json()["items"]) == 1

    single = client.get(f"/api/v1/research/{first['id']}", headers=auth_headers)
    assert single.status_code == 200
    assert single.json()["id"] == first["id"]


def test_research_cannot_be_created_in_archived_or_completed_project(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    archived_project = _create_project(client, auth_headers, "Archived")
    client.patch(
        f"/api/v1/projects/{archived_project['id']}",
        headers=auth_headers,
        json={"status": "ARCHIVED"},
    )
    archived = client.post(
        f"/api/v1/projects/{archived_project['id']}/research",
        headers=auth_headers,
        json={"question": "Can research be added to an archived project?"},
    )
    assert archived.status_code == 409
    assert archived.json()["error"]["code"] == "project_not_editable"

    completed_project = _create_project(client, auth_headers, "Completed")
    activated = client.patch(
        f"/api/v1/projects/{completed_project['id']}",
        headers=auth_headers,
        json={"status": "ACTIVE"},
    )
    assert activated.status_code == 200
    completed_patch = client.patch(
        f"/api/v1/projects/{completed_project['id']}",
        headers=auth_headers,
        json={"status": "COMPLETED"},
    )
    assert completed_patch.status_code == 200
    completed = client.post(
        f"/api/v1/projects/{completed_project['id']}/research",
        headers=auth_headers,
        json={"question": "Can research be added to a completed project?"},
    )
    assert completed.status_code == 409
    assert completed.json()["error"]["code"] == "project_not_editable"


def test_research_validation_errors(client: TestClient, auth_headers: dict[str, str]) -> None:
    project = _create_project(client, auth_headers)
    short_question = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=auth_headers,
        json={"question": "Hi?"},
    )
    assert short_question.status_code == 422

    blank_question = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=auth_headers,
        json={"question": "      "},
    )
    assert blank_question.status_code == 422

    blank_objective = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=auth_headers,
        json={"question": "Is this a valid research question?", "objectives": ["  "]},
    )
    assert blank_objective.status_code == 422

    too_many_objectives = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=auth_headers,
        json={
            "question": "Is this a valid research question?",
            "objectives": [f"objective {index}" for index in range(21)],
        },
    )
    assert too_many_objectives.status_code == 422

    blank_title = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=auth_headers,
        json={"question": "Is this a valid research question?", "title": "   "},
    )
    assert blank_title.status_code == 422

    bad_length = client.get(
        f"/api/v1/projects/{project['id']}/research?limit=0", headers=auth_headers
    )
    assert bad_length.status_code == 422


def test_research_not_found_and_cross_workspace_isolation(
    client: TestClient,
    auth_headers: dict[str, str],
    workspace_factory: Callable[..., BootstrapResult],
) -> None:
    other = workspace_factory(workspace_name="Other Workspace", email="other@example.test")
    other_headers = {"Authorization": f"Bearer {other.api_key}"}
    project = _create_project(client, auth_headers, "Private")
    research = _create_research(client, auth_headers, project["id"])

    for path in [
        f"/api/v1/research/{research['id']}",
        f"/api/v1/research/{research['id']}/tasks",
        f"/api/v1/research/{research['id']}/events",
        f"/api/v1/projects/{project['id']}/research",
    ]:
        response = client.get(path, headers=other_headers)
        assert response.status_code == 404, path

    missing = client.get(f"/api/v1/research/{uuid.uuid4()}", headers=auth_headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_research_status_transitions_are_recorded(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    project = _create_project(client, auth_headers)
    research = _create_research(client, auth_headers, project["id"])
    session = client.app.state.database.session()
    try:
        record = session.scalar(select(Research).where(Research.id == uuid.UUID(research["id"])))
        assert record is not None
        transition_research_status(
            session, research=record, target=ResearchStatus.PLANNED, actor="agent"
        )
        assert record.started_at is None
        transition_research_status(
            session, research=record, target=ResearchStatus.RUNNING, actor="agent"
        )
        assert record.started_at is not None
        assert record.status == ResearchStatus.RUNNING
    finally:
        session.close()

    fetched = client.get(f"/api/v1/research/{research['id']}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "RUNNING"
    assert fetched.json()["started_at"] is not None

    events = client.get(f"/api/v1/research/{research['id']}/events", headers=auth_headers)
    event_types = [item["event_type"] for item in events.json()["items"]]
    assert event_types.count("research_status_changed") == 2
    transition_event = events.json()["items"][-1]
    assert transition_event["payload"]["previous_status"] == "PLANNED"
    assert transition_event["payload"]["new_status"] == "RUNNING"
    assert transition_event["actor"] == "agent"
