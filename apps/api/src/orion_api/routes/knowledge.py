"""Knowledge graph routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import SessionDep
from orion_knowledge import KnowledgeGraphResponse, build_knowledge_graph

router = APIRouter(tags=["knowledge"])


@router.get(
    "/research/{research_id}/knowledge-graph",
    response_model=KnowledgeGraphResponse,
    summary="Get the research knowledge graph",
    description=(
        "Projects research questions, sources, claims, hypotheses, experiments, runs, "
        "datasets, and conclusions into nodes and edges. Graph metrics are computed with NetworkX."
    ),
)
def get_knowledge_graph(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> KnowledgeGraphResponse:
    return build_knowledge_graph(
        session, workspace_id=principal.workspace_id, research_id=research_id
    )
