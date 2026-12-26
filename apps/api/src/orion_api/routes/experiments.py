"""Experiment, run, metric, dataset, and artifact routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import select
from starlette.responses import FileResponse

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import (
    ArtifactStoreDep,
    ProviderFactoryDep,
    SessionDep,
)
from orion_core.errors import ArtifactError, NotFoundError
from orion_core.schemas import Page
from orion_evaluation.schemas import RunMetricsResponse
from orion_evaluation.service import get_run_metrics
from orion_experiments import service as experiment_service
from orion_experiments.registry import LLM_EXPERIMENT_TYPES
from orion_experiments.schemas import (
    DatasetRead,
    ExperimentCreate,
    ExperimentRead,
    ExperimentRejectRequest,
    ExperimentRunRead,
)
from orion_hypotheses.service import get_hypothesis_record
from orion_infrastructure.database.models import Artifact

router = APIRouter(tags=["experiments"])


@router.post(
    "/hypotheses/{hypothesis_id}/experiments",
    response_model=ExperimentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Propose an experiment for a hypothesis",
)
def create_experiment(
    hypothesis_id: uuid.UUID,
    payload: ExperimentCreate,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ExperimentRead:
    hypothesis = get_hypothesis_record(session, principal.workspace_id, hypothesis_id)
    return experiment_service.create_experiment(
        session,
        workspace_id=principal.workspace_id,
        research_id=hypothesis.research_id,
        hypothesis_id=hypothesis.id,
        data=payload,
        created_by_id=principal.user_id,
        actor="user",
    )


@router.get(
    "/hypotheses/{hypothesis_id}/experiments",
    response_model=Page[ExperimentRead],
    summary="List experiments for a hypothesis",
)
def list_hypothesis_experiments(
    hypothesis_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ExperimentRead]:
    return experiment_service.list_experiments(
        session,
        workspace_id=principal.workspace_id,
        hypothesis_id=hypothesis_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/research/{research_id}/experiments",
    response_model=Page[ExperimentRead],
    summary="List experiments for a research investigation",
)
def list_research_experiments(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ExperimentRead]:
    return experiment_service.list_experiments(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/experiments/{experiment_id}",
    response_model=ExperimentRead,
    summary="Get an experiment with its configuration snapshot",
)
def get_experiment(
    experiment_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ExperimentRead:
    return experiment_service.get_experiment(
        session, workspace_id=principal.workspace_id, experiment_id=experiment_id
    )


@router.post(
    "/experiments/{experiment_id}/approve",
    response_model=ExperimentRead,
    summary="Approve a proposed experiment (human review gate)",
)
def approve_experiment(
    experiment_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ExperimentRead:
    return experiment_service.approve_experiment(
        session,
        workspace_id=principal.workspace_id,
        experiment_id=experiment_id,
        user_id=principal.user_id,
        actor="user",
    )


@router.post(
    "/experiments/{experiment_id}/reject",
    response_model=ExperimentRead,
    summary="Reject a proposed experiment",
)
def reject_experiment(
    experiment_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    payload: ExperimentRejectRequest | None = None,
) -> ExperimentRead:
    return experiment_service.reject_experiment(
        session,
        workspace_id=principal.workspace_id,
        experiment_id=experiment_id,
        reason=payload.reason if payload is not None else None,
        actor="user",
    )


@router.post(
    "/experiments/{experiment_id}/runs",
    response_model=ExperimentRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="Execute an approved experiment",
    description=(
        "Runs an approved experiment through its registered implementation. A completed "
        "run records metrics, reproducibility metadata, and artifacts. A failed run is "
        "returned with status FAILED and a safe error; it never fabricates results."
    ),
)
async def run_experiment(
    experiment_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    store: ArtifactStoreDep,
    provider_factory: ProviderFactoryDep,
) -> ExperimentRunRead:
    experiment = experiment_service.get_experiment(
        session, workspace_id=principal.workspace_id, experiment_id=experiment_id
    )
    provider = None
    if experiment.experiment_type in LLM_EXPERIMENT_TYPES and experiment.status.value == "APPROVED":
        provider = provider_factory(session, principal.workspace_id)
    try:
        return await experiment_service.run_experiment(
            session,
            workspace_id=principal.workspace_id,
            experiment_id=experiment_id,
            provider=provider,
            store=store,
            actor="user",
        )
    finally:
        if provider is not None:
            await provider.aclose()


@router.get(
    "/experiments/{experiment_id}/runs",
    response_model=Page[ExperimentRunRead],
    summary="List runs for an experiment",
)
def list_runs(
    experiment_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ExperimentRunRead]:
    return experiment_service.list_runs(
        session,
        workspace_id=principal.workspace_id,
        experiment_id=experiment_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/runs/{run_id}",
    response_model=ExperimentRunRead,
    summary="Get an experiment run with artifacts",
)
def get_run(
    run_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ExperimentRunRead:
    return experiment_service.get_run(session, workspace_id=principal.workspace_id, run_id=run_id)


@router.get(
    "/runs/{run_id}/metrics",
    response_model=RunMetricsResponse,
    summary="Get calculated metrics for a run",
)
def run_metrics(
    run_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> RunMetricsResponse:
    return get_run_metrics(session, workspace_id=principal.workspace_id, run_id=run_id)


@router.get(
    "/datasets",
    response_model=Page[DatasetRead],
    summary="List registered datasets in the workspace",
)
def list_datasets(
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[DatasetRead]:
    return experiment_service.list_datasets(
        session, workspace_id=principal.workspace_id, limit=limit, offset=offset
    )


@router.get(
    "/artifacts/{artifact_id}",
    summary="Download a workspace artifact",
)
def download_artifact(
    artifact_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    store: ArtifactStoreDep,
) -> FileResponse:
    artifact = session.scalar(
        select(Artifact).where(
            Artifact.id == artifact_id,
            Artifact.workspace_id == principal.workspace_id,
        )
    )
    if artifact is None:
        raise NotFoundError("Artifact not found.")
    try:
        path = store.resolve(artifact.storage_path)
    except ArtifactError as exc:
        raise NotFoundError("Artifact file not found.") from exc
    if not path.is_file():
        raise NotFoundError("Artifact file not found.")
    return FileResponse(
        path=path,
        media_type=artifact.content_type or "application/octet-stream",
        filename=artifact.filename,
    )
