"""Live research event stream (SSE) semantics."""

from __future__ import annotations

import asyncio
import json
import uuid

import pytest
from sqlalchemy import select

from orion_core.config import Settings
from orion_core.domain.enums import ResearchStage, ResearchStatus
from orion_core.errors import NotFoundError
from orion_core.events import EVENT_WORKFLOW_STAGE_STARTED
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import ResearchEvent
from orion_infrastructure.database.session import Database
from orion_research import research as research_service
from orion_research.auth import bootstrap_workspace
from orion_research.projects import create_project
from orion_research.schemas import ProjectCreate, ResearchCreate
from orion_research.streaming import research_event_stream


@pytest.fixture
def stream_db(test_settings: Settings):
    setup = Database(test_settings.database_url)
    try:
        Base.metadata.create_all(setup.engine)
    finally:
        setup.dispose()
    database = Database(test_settings.database_url)
    session = database.session()
    try:
        boot = bootstrap_workspace(
            session,
            test_settings,
            workspace_name="Stream Test",
            email="stream@example.test",
            api_key_name="stream",
            provider="mock",
        )
        project = create_project(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            data=ProjectCreate(title="Stream project"),
        )
        research = research_service.create_research(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            project_id=project.id,
            data=ResearchCreate(question="Does the live stream deliver new research events?"),
        )
        yield database, boot, research.id
    finally:
        session.close()
        database.dispose()


async def _next_event(gen) -> dict:
    while True:
        frame = await asyncio.wait_for(anext(gen), timeout=3)
        if frame.startswith("id: "):
            data = [line[6:] for line in frame.splitlines() if line.startswith("data: ")]
            assert data
            return json.loads(data[0])


def _event_payload(data: dict) -> dict:
    return data["payload"]


def test_stream_replays_events_after_cursor(stream_db) -> None:
    database, boot, research_id = stream_db
    session = database.session()
    try:
        workspace_id = uuid.UUID(boot.workspace_id)
        for index in range(3):
            record_research_event(
                session,
                research_id=research_id,
                workspace_id=workspace_id,
                event_type=EVENT_WORKFLOW_STAGE_STARTED,
                stage=ResearchStage.PLANNING,
                actor="test",
                payload={"index": index},
            )
        session.commit()
        events = list(
            session.scalars(
                select(ResearchEvent)
                .where(ResearchEvent.research_id == research_id)
                .order_by(ResearchEvent.created_at.asc(), ResearchEvent.id.asc())
            )
        )
        assert len(events) >= 4
        cursor = events[0].id
        expected = events[1:4]
        assert all(event.id != cursor for event in expected)
    finally:
        session.close()

    async def consume() -> list[dict]:
        gen = research_event_stream(
            database.session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            after_event_id=cursor,
            poll_seconds=0.01,
            heartbeat_seconds=60,
        )
        try:
            return [await _next_event(gen) for _ in expected]
        finally:
            await gen.aclose()

    delivered = asyncio.run(consume())
    assert [item["id"] for item in delivered] == [str(event.id) for event in expected]
    assert [item["payload"]["index"] for item in delivered] == [0, 1, 2]


def test_stream_without_cursor_starts_at_tail(stream_db) -> None:
    database, boot, research_id = stream_db
    session = database.session()
    try:
        before = session.scalar(
            select(ResearchEvent.id).where(ResearchEvent.research_id == research_id).limit(1)
        )
        assert before is not None
        record_research_event(
            session,
            research_id=research_id,
            workspace_id=uuid.UUID(boot.workspace_id),
            event_type=EVENT_WORKFLOW_STAGE_STARTED,
            stage=ResearchStage.PLANNING,
            actor="test",
            payload={"tail_test": True},
        )
        session.commit()
    finally:
        session.close()

    async def consume() -> dict:
        gen = research_event_stream(
            database.session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            after_event_id=None,
            poll_seconds=0.01,
            heartbeat_seconds=60,
        )
        try:
            first = await asyncio.wait_for(anext(gen), timeout=3)
            assert first.startswith("retry:")
            session2 = database.session()
            try:
                record_research_event(
                    session2,
                    research_id=research_id,
                    workspace_id=uuid.UUID(boot.workspace_id),
                    event_type=EVENT_WORKFLOW_STAGE_STARTED,
                    stage=ResearchStage.PLANNING,
                    actor="test",
                    payload={"tail_test": "new"},
                )
                session2.commit()
            finally:
                session2.close()
            return await _next_event(gen)
        finally:
            await gen.aclose()

    delivered = asyncio.run(consume())
    assert delivered["payload"]["tail_test"] == "new"


def test_stream_rejects_foreign_cursor(stream_db) -> None:
    database, boot, research_id = stream_db
    session = database.session()
    try:
        foreign = record_research_event(
            session,
            research_id=research_id,
            workspace_id=uuid.UUID(boot.workspace_id),
            event_type=EVENT_WORKFLOW_STAGE_STARTED,
            stage=ResearchStage.PLANNING,
            actor="test",
            payload={"foreign": "event"},
        )
        # Make it foreign by changing research_id in a second research.
        other = research_service.create_research(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            project_id=research_service.get_research_record(
                session, uuid.UUID(boot.workspace_id), research_id
            ).project_id,
            data=ResearchCreate(question="Another research for cursor validation?"),
        )
        foreign.research_id = other.id
        session.commit()
        foreign_id = foreign.id
    finally:
        session.close()

    async def consume() -> None:
        gen = research_event_stream(
            database.session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            after_event_id=foreign_id,
            poll_seconds=0.01,
            heartbeat_seconds=60,
        )
        try:
            await anext(gen)
        finally:
            await gen.aclose()

    with pytest.raises(NotFoundError):
        asyncio.run(consume())


def test_stream_ends_after_terminal_state(stream_db) -> None:
    database, boot, research_id = stream_db
    session = database.session()
    try:
        record = research_service.get_research_record(
            session, uuid.UUID(boot.workspace_id), research_id
        )
        for target in (ResearchStatus.PLANNED, ResearchStatus.RUNNING, ResearchStatus.COMPLETED):
            research_service.transition_research_status(
                session,
                research=record,
                target=target,
                actor="test",
                stage=ResearchStage.COMPLETED if target == ResearchStatus.COMPLETED else None,
                commit=False,
            )
        session.commit()
    finally:
        session.close()

    async def consume() -> None:
        gen = research_event_stream(
            database.session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research_id,
            after_event_id=None,
            poll_seconds=0.01,
            heartbeat_seconds=60,
        )
        try:
            first = await anext(gen)
            assert first.startswith("retry:")
            with pytest.raises(StopAsyncIteration):
                await anext(gen)
        finally:
            await gen.aclose()

    asyncio.run(consume())


def test_stream_route_rejects_foreign_cursor_before_opening(
    client,
    auth_headers: dict[str, str],
    bootstrap,
) -> None:
    import uuid as uuid_module

    project = client.post(
        "/api/v1/projects", headers=auth_headers, json={"title": "Stream route cursor"}
    ).json()
    research = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=auth_headers,
        json={"question": "Can a foreign cursor be rejected before the SSE response opens?"},
    ).json()
    other = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=auth_headers,
        json={"question": "This second research owns the foreign event."},
    ).json()
    from orion_infrastructure.database.events import record_research_event

    session = client.app.state.database.session()
    try:
        foreign = record_research_event(
            session,
            research_id=uuid_module.UUID(other["id"]),
            workspace_id=uuid_module.UUID(bootstrap.workspace_id),
            event_type=EVENT_WORKFLOW_STAGE_STARTED,
            stage=ResearchStage.PLANNING,
            actor="test",
            payload={"foreign": "event"},
        )
        session.commit()
        foreign_id = foreign.id
    finally:
        session.close()
    response = client.get(
        f"/api/v1/research/{research['id']}/events/stream?after={foreign_id}",
        headers=auth_headers,
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
