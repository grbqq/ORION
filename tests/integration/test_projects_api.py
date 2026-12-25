from __future__ import annotations

import uuid
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select

from orion_core.domain.enums import ResearchStatus
from orion_infrastructure.database.models import Research
from orion_research.auth import BootstrapResult
from orion_research.research import transition_research_status


def _create_project(client: TestClient, headers: dict[str, str], title: str = "Project") -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": title, "description": "A research project."},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_research(
    client: TestClient, headers: dict[str, str], project_id: str, question: str | None = None
) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/research",
        headers=headers,
        json={
            "question": question or "Does repeated sampling change a model's answer?",
            "objectives": ["Measure answer stability"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_get_and_update_project(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    project = _create_project(client, auth_headers, "Evidence-grounded research")
    project_id = project["id"]
    assert project["title"] == "Evidence-grounded research"
    assert project["status"] == "DRAFT"
    assert project["research_count"] == 0
    assert "workspace_id" not in project
    assert bootstrap.api_key not in str(project)

    fetched = client.get(f"/api/v1/projects/{project_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == project_id

    updated = client.patch(
        f"/api/v1/projects/{project_id}",
        headers=auth_headers,
        json={"title": "Updated title", "description": None},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated title"
    assert updated.json()["description"] is None
    assert updated.json()["status"] == "DRAFT"


def test_project_status_transitions_are_validated(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    project = _create_project(client, auth_headers)
    project_id = project["id"]

    activated = client.patch(
        f"/api/v1/projects/{project_id}", headers=auth_headers, json={"status": "ACTIVE"}
    )
    assert activated.status_code == 200
    assert activated.json()["status"] == "ACTIVE"

    invalid = client.patch(
        f"/api/v1/projects/{project_id}", headers=auth_headers, json={"status": "DRAFT"}
    )
    assert invalid.status_code == 409
    error = invalid.json()["error"]
    assert error["code"] == "invalid_state_transition"
    assert error["details"]["entity"] == "project"

    completed = client.patch(
        f"/api/v1/projects/{project_id}", headers=auth_headers, json={"status": "COMPLETED"}
    )
    assert completed.status_code == 200
    archived = client.patch(
        f"/api/v1/projects/{project_id}", headers=auth_headers, json={"status": "ARCHIVED"}
    )
    assert archived.status_code == 200
    # Archived projects are read-only.
    readonly = client.patch(
        f"/api/v1/projects/{project_id}", headers=auth_headers, json={"title": "Nope"}
    )
    assert readonly.status_code == 409
    assert readonly.json()["error"]["code"] == "project_archived"


def test_list_projects_pagination_and_filter(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    first = _create_project(client, auth_headers, "First")
    _create_project(client, auth_headers, "Second")
    _create_project(client, auth_headers, "Third")
    client.patch(f"/api/v1/projects/{first['id']}", headers=auth_headers, json={"status": "ACTIVE"})

    page_one = client.get("/api/v1/projects?limit=2&offset=0", headers=auth_headers)
    assert page_one.status_code == 200
    body = page_one.json()
    assert body["total"] == 3
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert len(body["items"]) == 2

    page_two = client.get("/api/v1/projects?limit=2&offset=2", headers=auth_headers)
    assert len(page_two.json()["items"]) == 1

    active = client.get("/api/v1/projects?status=ACTIVE", headers=auth_headers)
    assert active.status_code == 200
    assert active.json()["total"] == 1
    assert active.json()["items"][0]["id"] == first["id"]

    draft = client.get("/api/v1/projects?status=DRAFT", headers=auth_headers)
    assert draft.json()["total"] == 2


def test_delete_empty_project(client: TestClient, auth_headers: dict[str, str]) -> None:
    project = _create_project(client, auth_headers)
    deleted = client.delete(f"/api/v1/projects/{project['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert deleted.content == b""
    missing = client.get(f"/api/v1/projects/{project['id']}", headers=auth_headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_delete_project_with_research_is_refused(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    project = _create_project(client, auth_headers)
    research = _create_research(client, auth_headers, project["id"])
    response = client.delete(f"/api/v1/projects/{project['id']}", headers=auth_headers)
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "project_has_research"
    assert error["details"]["research_count"] == 1
    # History is preserved.
    still_there = client.get(f"/api/v1/research/{research['id']}", headers=auth_headers)
    assert still_there.status_code == 200


def test_archive_requires_terminal_research(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    project = _create_project(client, auth_headers)
    research = _create_research(client, auth_headers, project["id"])
    assert (
        client.get(f"/api/v1/projects/{project['id']}", headers=auth_headers).json()["status"]
        == "ACTIVE"
    )

    blocked = client.patch(
        f"/api/v1/projects/{project['id']}", headers=auth_headers, json={"status": "ARCHIVED"}
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "project_has_active_research"
    assert blocked.json()["error"]["details"]["active_research_count"] == 1

    session = client.app.state.database.session()
    try:
        record = session.scalar(select(Research).where(Research.id == uuid.UUID(research["id"])))
        assert record is not None
        transition_research_status(
            session, research=record, target=ResearchStatus.CANCELLED, actor="test"
        )
    finally:
        session.close()

    archived = client.patch(
        f"/api/v1/projects/{project['id']}", headers=auth_headers, json={"status": "ARCHIVED"}
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "ARCHIVED"
    blocked_new = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=auth_headers,
        json={"question": "Can we add research to an archived project?"},
    )
    assert blocked_new.status_code == 409
    assert blocked_new.json()["error"]["code"] == "project_not_editable"


def test_cross_workspace_project_access_is_denied(
    client: TestClient,
    auth_headers: dict[str, str],
    workspace_factory: Callable[..., BootstrapResult],
) -> None:
    other = workspace_factory(workspace_name="Other Workspace", email="other@example.test")
    other_headers = {"Authorization": f"Bearer {other.api_key}"}
    project = _create_project(client, auth_headers, "Private project")

    for method, path, payload in [
        ("GET", f"/api/v1/projects/{project['id']}", None),
        ("PATCH", f"/api/v1/projects/{project['id']}", {"title": "Hijacked"}),
        ("DELETE", f"/api/v1/projects/{project['id']}", None),
    ]:
        response = client.request(method, path, headers=other_headers, json=payload)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    listing = client.get("/api/v1/projects", headers=other_headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 0

    research = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=other_headers,
        json={"question": "A cross-workspace research question?"},
    )
    assert research.status_code == 404

    # The owning workspace is unaffected.
    owned = client.get(f"/api/v1/projects/{project['id']}", headers=auth_headers)
    assert owned.status_code == 200
    assert owned.json()["title"] == "Private project"


def test_project_validation_errors_use_envelope(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    blank = client.post("/api/v1/projects", headers=auth_headers, json={"title": "   "})
    assert blank.status_code == 422
    assert blank.json()["error"]["code"] == "validation_error"
    assert blank.json()["error"]["details"]["errors"]

    too_long = client.post("/api/v1/projects", headers=auth_headers, json={"title": "x" * 301})
    assert too_long.status_code == 422

    project = _create_project(client, auth_headers)
    empty_patch = client.patch(f"/api/v1/projects/{project['id']}", headers=auth_headers, json={})
    assert empty_patch.status_code == 422

    bad_limit = client.get("/api/v1/projects?limit=0", headers=auth_headers)
    assert bad_limit.status_code == 422
    bad_limit_high = client.get("/api/v1/projects?limit=101", headers=auth_headers)
    assert bad_limit_high.status_code == 422
    negative_offset = client.get("/api/v1/projects?offset=-1", headers=auth_headers)
    assert negative_offset.status_code == 422
    bad_status = client.get("/api/v1/projects?status=UNKNOWN", headers=auth_headers)
    assert bad_status.status_code == 422

    bad_uuid = client.get("/api/v1/projects/not-a-uuid", headers=auth_headers)
    assert bad_uuid.status_code == 422
    assert bad_uuid.json()["error"]["code"] == "validation_error"
    assert "traceback" not in bad_uuid.text.lower()
