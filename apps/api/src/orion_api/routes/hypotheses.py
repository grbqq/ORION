"""Hypothesis creation and read routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import SessionDep
from orion_core.schemas import Page
from orion_hypotheses import service as hypothesis_service
from orion_hypotheses.schemas import HypothesisCreate, HypothesisRead

router = APIRouter(tags=["hypotheses"])


@router.post(
    "/research/{research_id}/hypotheses",
    response_model=HypothesisRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a testable hypothesis",
)
def create_hypothesis(
    research_id: uuid.UUID,
    payload: HypothesisCreate,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> HypothesisRead:
    return hypothesis_service.create_hypothesis(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        data=payload,
        origin="user",
        created_by_id=principal.user_id,
        actor="user",
    )


@router.get(
    "/research/{research_id}/hypotheses",
    response_model=Page[HypothesisRead],
    summary="List hypotheses for a research investigation",
)
def list_hypotheses(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[HypothesisRead]:
    return hypothesis_service.list_hypotheses(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/hypotheses/{hypothesis_id}",
    response_model=HypothesisRead,
    summary="Get a hypothesis with variables and supporting sources",
)
def get_hypothesis(
    hypothesis_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> HypothesisRead:
    return hypothesis_service.get_hypothesis(
        session, workspace_id=principal.workspace_id, hypothesis_id=hypothesis_id
    )
