"""Knowledge graph DTOs."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class GraphNode(BaseModel):
    id: str
    type: str
    label: str
    status: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    source: str
    target: str
    type: str


class GraphSummary(BaseModel):
    node_count: int
    edge_count: int
    node_type_counts: dict[str, int]
    weakly_connected_components: int
    central_nodes: list[dict[str, Any]]


class KnowledgeGraphResponse(BaseModel):
    research_id: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    summary: GraphSummary
