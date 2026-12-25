from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from orion_agents import AgentLimits, AgentRuntime, PlannerOutput
from orion_core.domain.enums import AgentRole, AgentRunStatus
from orion_core.errors import (
    AgentLimitExceeded,
    ConfigurationError,
    ProviderError,
)
from orion_infrastructure.database.models import (
    AgentRun,
    ModelInvocation,
    PromptTemplate,
)
from orion_providers import MockProvider, ProviderStructuredOutputError
from orion_research.auth import BootstrapResult

VALID_PLAN = {
    "plan_summary": "Plan a bounded investigation using scholarly metadata.",
    "search_queries": ["reproducible evidence grounded research"],
    "planned_tasks": ["Collect sources", "Design a controlled experiment"],
    "scope_boundaries": ["Use only supplied sources"],
    "success_criteria": ["Traceable sources", "Prespecified criteria"],
}


def _research(client: TestClient, headers: dict[str, str]) -> str:
    project = client.post("/api/v1/projects", headers=headers, json={"title": "Agent test"}).json()
    research = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=headers,
        json={"question": "Can autonomous systems produce evidence-grounded research?"},
    ).json()
    return str(research["id"])


@pytest.mark.asyncio
async def test_runtime_persists_agent_run_invocation_and_prompt(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research_id = _research(client, auth_headers)
    session = client.app.state.database.session()
    try:
        runtime = AgentRuntime(MockProvider(responses=[VALID_PLAN]))
        result = await runtime.run(
            session,
            workspace_id=uuid.UUID(bootstrap.workspace_id),
            research_id=uuid.UUID(research_id),
            task_id=None,
            role=AgentRole.PLANNER,
            inputs={"question": "Can autonomous systems produce evidence-grounded research?"},
            output_schema=PlannerOutput,
            input_refs={"source_count": 0},
        )
        assert isinstance(result.data, PlannerOutput)
        assert result.data.search_queries == ["reproducible evidence grounded research"]
        assert result.model_calls == 1
        assert result.total_tokens is not None and result.total_tokens > 0
        assert result.retry_count == 0

        run = session.get(AgentRun, result.agent_run_id)
        assert run is not None
        assert run.status == AgentRunStatus.COMPLETED
        assert run.role == AgentRole.PLANNER
        assert run.provider == "mock"
        assert run.model_id == "mock-orion-v1"
        assert run.output == VALID_PLAN
        assert run.model_call_count == 1
        assert run.step_count == 1
        assert run.error is None
        assert run.prompt_template_id == result.prompt_template_id
        assert run.input_refs["input_hash"]
        assert run.input_refs["output_schema"] == "PlannerOutput"
        assert run.input_refs["source_count"] == 0

        template = session.get(PromptTemplate, result.prompt_template_id)
        assert template is not None
        assert template.name == "planner"
        assert template.version == 1
        assert template.content_hash and len(template.content_hash) == 64
        assert template.is_builtin is True

        invocations = session.scalars(
            select(ModelInvocation).where(ModelInvocation.agent_run_id == run.id)
        ).all()
        assert len(invocations) == 1
        assert invocations[0].status.value == "COMPLETED"
        assert invocations[0].total_tokens == run.total_tokens
        assert invocations[0].prompt_template_id == template.id
        assert invocations[0].seed == 0
        assert invocations[0].temperature == 0.0

        assert session.scalar(select(func.count(PromptTemplate.id))) == 1
    finally:
        session.close()


@pytest.mark.asyncio
async def test_runtime_repairs_one_invalid_structured_response(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research_id = _research(client, auth_headers)
    invalid = {
        "plan_summary": "too short",
        "search_queries": ["query"],
        "planned_tasks": ["task"],
    }
    session = client.app.state.database.session()
    try:
        runtime = AgentRuntime(
            MockProvider(responses=[invalid, VALID_PLAN]),
            default_limits=AgentLimits(max_model_calls=2),
        )
        result = await runtime.run(
            session,
            workspace_id=uuid.UUID(bootstrap.workspace_id),
            research_id=uuid.UUID(research_id),
            task_id=None,
            role=AgentRole.PLANNER,
            inputs={"question": "A question"},
            output_schema=PlannerOutput,
        )
        assert result.model_calls == 2
        run = session.get(AgentRun, result.agent_run_id)
        assert run is not None and run.status == AgentRunStatus.COMPLETED
        assert run.model_call_count == 2
        invocations = session.scalars(
            select(ModelInvocation)
            .where(ModelInvocation.agent_run_id == run.id)
            .order_by(ModelInvocation.created_at.asc())
        ).all()
        assert [item.status.value for item in invocations] == ["FAILED", "COMPLETED"]
        assert invocations[0].error
        assert run.output == VALID_PLAN
        assert run.total_tokens == sum(item.total_tokens or 0 for item in invocations)
    finally:
        session.close()


@pytest.mark.asyncio
async def test_runtime_fails_visibly_when_repair_budget_is_exhausted(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research_id = _research(client, auth_headers)
    invalid = {
        "plan_summary": "too short",
        "search_queries": ["query"],
        "planned_tasks": ["task"],
    }
    session = client.app.state.database.session()
    try:
        runtime = AgentRuntime(
            MockProvider(responses=[invalid, invalid]),
            default_limits=AgentLimits(max_model_calls=2),
        )
        with pytest.raises(ProviderStructuredOutputError):
            await runtime.run(
                session,
                workspace_id=uuid.UUID(bootstrap.workspace_id),
                research_id=uuid.UUID(research_id),
                task_id=None,
                role=AgentRole.PLANNER,
                inputs={"question": "A question"},
                output_schema=PlannerOutput,
            )
        run = session.scalar(select(AgentRun))
        assert run is not None
        assert run.status == AgentRunStatus.FAILED
        assert run.output is None
        assert run.model_call_count == 2
        assert run.error
        invocations = session.scalars(select(ModelInvocation)).all()
        assert len(invocations) == 2
        assert all(item.status.value == "FAILED" for item in invocations)
    finally:
        session.close()


@pytest.mark.asyncio
async def test_runtime_marks_provider_failure_without_retry(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research_id = _research(client, auth_headers)
    session = client.app.state.database.session()
    try:
        runtime = AgentRuntime(MockProvider(responses=[ProviderError("provider offline")]))
        with pytest.raises(ProviderError):
            await runtime.run(
                session,
                workspace_id=uuid.UUID(bootstrap.workspace_id),
                research_id=uuid.UUID(research_id),
                task_id=None,
                role=AgentRole.PLANNER,
                inputs={"question": "A question"},
                output_schema=PlannerOutput,
            )
        run = session.scalar(select(AgentRun))
        assert run is not None
        assert run.status == AgentRunStatus.FAILED
        assert run.error == "provider offline"
        assert run.model_call_count == 1
        invocation = session.scalar(select(ModelInvocation))
        assert invocation is not None and invocation.status.value == "FAILED"
    finally:
        session.close()


@pytest.mark.asyncio
async def test_runtime_enforces_token_budget(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research_id = _research(client, auth_headers)
    session = client.app.state.database.session()
    try:
        runtime = AgentRuntime(
            MockProvider(responses=[VALID_PLAN]),
            default_limits=AgentLimits(max_total_tokens=1),
        )
        with pytest.raises(AgentLimitExceeded):
            await runtime.run(
                session,
                workspace_id=uuid.UUID(bootstrap.workspace_id),
                research_id=uuid.UUID(research_id),
                task_id=None,
                role=AgentRole.PLANNER,
                inputs={"question": "A question"},
                output_schema=PlannerOutput,
            )
        run = session.scalar(select(AgentRun))
        assert run is not None
        assert run.status == AgentRunStatus.FAILED
        assert run.error == "agent_token_budget_exceeded"
        assert run.output is None
    finally:
        session.close()


@pytest.mark.asyncio
async def test_runtime_rejects_changed_prompt_without_version_bump(
    client: TestClient, auth_headers: dict[str, str], bootstrap: BootstrapResult
) -> None:
    research_id = _research(client, auth_headers)
    session = client.app.state.database.session()
    try:
        session.add(
            PromptTemplate(
                workspace_id=None,
                name="planner",
                version=1,
                role=AgentRole.PLANNER,
                content="tampered prompt",
                content_hash="0" * 64,
                is_builtin=True,
            )
        )
        session.commit()
        runtime = AgentRuntime(MockProvider(responses=[VALID_PLAN]))
        with pytest.raises(ConfigurationError):
            await runtime.run(
                session,
                workspace_id=uuid.UUID(bootstrap.workspace_id),
                research_id=uuid.UUID(research_id),
                task_id=None,
                role=AgentRole.PLANNER,
                inputs={"question": "A question"},
                output_schema=PlannerOutput,
            )
        assert session.scalar(select(func.count(AgentRun.id))) == 0
    finally:
        session.close()


def test_agent_limits_validation() -> None:
    with pytest.raises(ValueError):
        AgentLimits(max_model_calls=0)
    with pytest.raises(ValueError):
        AgentLimits(max_total_tokens=0)
    with pytest.raises(ValueError):
        AgentLimits(wall_clock_seconds=0)
    with pytest.raises(ValueError):
        AgentLimits(max_tokens=0)
    assert AgentLimits().max_model_calls == 2
