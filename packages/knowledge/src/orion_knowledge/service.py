"""Project persisted research records into a NetworkX-backed graph view."""

from __future__ import annotations

import uuid

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from orion_core.errors import NotFoundError
from orion_infrastructure.database.models import (
    Citation,
    Claim,
    Dataset,
    EvidenceRecord,
    Experiment,
    ExperimentRun,
    Hypothesis,
    HypothesisSource,
    Research,
    ResearchQuestion,
    Source,
)
from orion_knowledge.schemas import (
    GraphEdge,
    GraphNode,
    GraphSummary,
    KnowledgeGraphResponse,
)


def _short(value: str, limit: int = 110) -> str:
    text = " ".join(value.split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def build_knowledge_graph(
    session: Session, *, workspace_id: uuid.UUID, research_id: uuid.UUID
) -> KnowledgeGraphResponse:
    research = session.scalar(
        select(Research).where(Research.id == research_id, Research.workspace_id == workspace_id)
    )
    if research is None:
        raise NotFoundError("Research not found.")
    question = session.scalar(
        select(ResearchQuestion).where(
            ResearchQuestion.research_id == research_id,
            ResearchQuestion.workspace_id == workspace_id,
            ResearchQuestion.is_primary.is_(True),
        )
    )
    sources = list(
        session.scalars(
            select(Source).where(
                Source.workspace_id == workspace_id, Source.research_id == research_id
            )
        )
    )
    claims = list(
        session.scalars(
            select(Claim).where(
                Claim.workspace_id == workspace_id, Claim.research_id == research_id
            )
        )
    )
    citations = list(
        session.scalars(
            select(Citation)
            .join(Claim, Claim.id == Citation.claim_id)
            .where(Claim.workspace_id == workspace_id, Claim.research_id == research_id)
        )
    )
    hypotheses = list(
        session.scalars(
            select(Hypothesis).where(
                Hypothesis.workspace_id == workspace_id, Hypothesis.research_id == research_id
            )
        )
    )
    experiments = list(
        session.scalars(
            select(Experiment).where(
                Experiment.workspace_id == workspace_id, Experiment.research_id == research_id
            )
        )
    )
    runs = list(
        session.scalars(
            select(ExperimentRun).where(
                ExperimentRun.workspace_id == workspace_id, ExperimentRun.research_id == research_id
            )
        )
    )
    dataset_ids = {experiment.dataset_id for experiment in experiments if experiment.dataset_id}
    datasets = (
        list(
            session.scalars(
                select(Dataset).where(
                    Dataset.workspace_id == workspace_id, Dataset.id.in_(dataset_ids)
                )
            )
        )
        if dataset_ids
        else []
    )
    evidence = list(
        session.scalars(
            select(EvidenceRecord)
            .join(Claim, Claim.id == EvidenceRecord.claim_id)
            .where(Claim.workspace_id == workspace_id, Claim.research_id == research_id)
        )
    )

    nodes: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []
    graph = nx.DiGraph()

    def add_node(node: GraphNode) -> None:
        nodes[node.id] = node
        graph.add_node(node.id)

    def add_edge(source: str, target: str, edge_type: str) -> None:
        if source in nodes and target in nodes:
            edges.append(GraphEdge(source=source, target=target, type=edge_type))
            graph.add_edge(source, target)

    question_id = f"question:{question.id}" if question is not None else f"question:{research.id}"
    add_node(
        GraphNode(
            id=question_id,
            type="RESEARCH_QUESTION",
            label=_short(question.question if question else research.title),
            status=research.status.value,
            metadata={"object_id": str(question.id) if question else str(research.id)},
        )
    )
    for source in sources:
        sid = f"source:{source.id}"
        add_node(
            GraphNode(
                id=sid,
                type="SOURCE",
                label=_short(source.title),
                status=source.verification_status.value,
                metadata={
                    "object_id": str(source.id),
                    "doi": source.doi,
                    "publication_year": source.publication_year,
                    "verification_status": source.verification_status.value,
                },
            )
        )
        add_edge(question_id, sid, "HAS_SOURCE")
    for claim in claims:
        cid = f"claim:{claim.id}"
        add_node(
            GraphNode(
                id=cid,
                type="CLAIM",
                label=_short(claim.statement),
                status=claim.support_status.value,
                metadata={
                    "object_id": str(claim.id),
                    "origin": claim.origin.value,
                    "claim_type": claim.claim_type.value,
                },
            )
        )
        add_edge(question_id, cid, "HAS_CLAIM")
        if claim.hypothesis_id:
            add_edge(cid, f"hypothesis:{claim.hypothesis_id}", "RELATES_TO_HYPOTHESIS")
    for citation in citations:
        add_edge(f"claim:{citation.claim_id}", f"source:{citation.source_id}", "CITES")
    for hypothesis in hypotheses:
        hid = f"hypothesis:{hypothesis.id}"
        add_node(
            GraphNode(
                id=hid,
                type="HYPOTHESIS",
                label=_short(hypothesis.statement),
                status=hypothesis.status.value,
                metadata={"object_id": str(hypothesis.id), "origin": hypothesis.origin},
            )
        )
        add_edge(question_id, hid, "HAS_HYPOTHESIS")
    for link in (
        session.scalars(
            select(HypothesisSource).where(
                HypothesisSource.workspace_id == workspace_id,
                HypothesisSource.hypothesis_id.in_([hypothesis.id for hypothesis in hypotheses]),
            )
        )
        if hypotheses
        else []
    ):
        add_edge(
            f"hypothesis:{link.hypothesis_id}", f"source:{link.source_id}", "SUPPORTED_BY_SOURCE"
        )
    for experiment in experiments:
        eid = f"experiment:{experiment.id}"
        add_node(
            GraphNode(
                id=eid,
                type="EXPERIMENT",
                label=_short(experiment.title),
                status=experiment.status.value,
                metadata={
                    "object_id": str(experiment.id),
                    "experiment_type": experiment.experiment_type,
                },
            )
        )
        add_edge(f"hypothesis:{experiment.hypothesis_id}", eid, "TESTED_BY")
        if experiment.dataset_id:
            add_edge(f"dataset:{experiment.dataset_id}", eid, "USED_BY")
    for dataset in datasets:
        did = f"dataset:{dataset.id}"
        add_node(
            GraphNode(
                id=did,
                type="DATASET",
                label=_short(f"{dataset.name} v{dataset.version}"),
                status="SYNTHETIC" if dataset.is_synthetic else None,
                metadata={
                    "object_id": str(dataset.id),
                    "checksum": dataset.checksum,
                    "is_synthetic": dataset.is_synthetic,
                },
            )
        )
    for run in runs:
        rid = f"result:{run.id}"
        add_node(
            GraphNode(
                id=rid,
                type="RESULT",
                label=f"Run {run.run_number}: {run.status.value}",
                status=run.status.value,
                metadata={
                    "object_id": str(run.id),
                    "experiment_id": str(run.experiment_id),
                    "provider": run.provider,
                    "model_id": run.model_id,
                    "seed": run.seed,
                },
            )
        )
        add_edge(f"experiment:{run.experiment_id}", rid, "HAS_RUN")
    for claim in claims:
        if claim.origin.value != "EXPERIMENT_OBSERVATION":
            continue
        conclusion_id = f"conclusion:{claim.id}"
        add_node(
            GraphNode(
                id=conclusion_id,
                type="CONCLUSION",
                label=_short(claim.statement),
                status=claim.support_status.value,
                metadata={"object_id": str(claim.id), "origin": claim.origin.value},
            )
        )
        if claim.hypothesis_id:
            add_edge(f"hypothesis:{claim.hypothesis_id}", conclusion_id, "CONCLUDED_AS")
        for item in evidence:
            if item.claim_id == claim.id and item.experiment_run_id is not None:
                add_edge(f"result:{item.experiment_run_id}", conclusion_id, "EVIDENCES")

    node_type_counts: dict[str, int] = {}
    for node in nodes.values():
        node_type_counts[node.type] = node_type_counts.get(node.type, 0) + 1
    if graph.number_of_nodes():
        components = nx.number_weakly_connected_components(graph)
        centrality = nx.degree_centrality(graph)
        central = [
            {
                "id": key,
                "type": nodes[key].type,
                "label": nodes[key].label,
                "degree_centrality": round(value, 4),
            }
            for key, value in sorted(centrality.items(), key=lambda item: item[1], reverse=True)[:5]
        ]
    else:
        components = 0
        central = []
    return KnowledgeGraphResponse(
        research_id=str(research_id),
        nodes=list(nodes.values()),
        edges=edges,
        summary=GraphSummary(
            node_count=len(nodes),
            edge_count=len(edges),
            node_type_counts=dict(sorted(node_type_counts.items())),
            weakly_connected_components=components,
            central_nodes=central,
        ),
    )
