"""Hypothesis lifecycle services with provenance and state-machine enforcement."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orion_core.domain.enums import HypothesisStatus
from orion_core.domain.state_machines import validate_hypothesis_transition
from orion_core.errors import DomainValidationError, NotFoundError
from orion_core.events import EVENT_HYPOTHESIS_CREATED, EVENT_HYPOTHESIS_STATUS_CHANGED
from orion_core.schemas import Page
from orion_core.time import utcnow
from orion_hypotheses.schemas import (
    HypothesisCreate,
    HypothesisRead,
    HypothesisVariableRead,
    SourceRef,
)
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import (
    Experiment,
    Hypothesis,
    HypothesisSource,
    HypothesisVariable,
    Research,
    Source,
)


def _get_research(session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID) -> Research:
    research = session.scalar(
        select(Research).where(Research.id == research_id, Research.workspace_id == workspace_id)
    )
    if research is None:
        raise NotFoundError("Research not found.")
    return research


def get_hypothesis_record(
    session: Session, workspace_id: uuid.UUID, hypothesis_id: uuid.UUID
) -> Hypothesis:
    hypothesis = session.scalar(
        select(Hypothesis).where(
            Hypothesis.id == hypothesis_id,
            Hypothesis.workspace_id == workspace_id,
        )
    )
    if hypothesis is None:
        raise NotFoundError("Hypothesis not found.")
    return hypothesis


def _variables(
    session: Session, workspace_id: uuid.UUID, hypothesis_id: uuid.UUID
) -> list[HypothesisVariable]:
    return list(
        session.scalars(
            select(HypothesisVariable)
            .where(
                HypothesisVariable.workspace_id == workspace_id,
                HypothesisVariable.hypothesis_id == hypothesis_id,
            )
            .order_by(HypothesisVariable.created_at.asc(), HypothesisVariable.name.asc())
        )
    )


def _sources(session: Session, workspace_id: uuid.UUID, hypothesis_id: uuid.UUID) -> list[Source]:
    return list(
        session.scalars(
            select(Source)
            .join(HypothesisSource, HypothesisSource.source_id == Source.id)
            .where(
                HypothesisSource.workspace_id == workspace_id,
                HypothesisSource.hypothesis_id == hypothesis_id,
                Source.workspace_id == workspace_id,
            )
            .order_by(Source.created_at.asc())
        )
    )


def _experiment_count(session: Session, workspace_id: uuid.UUID, hypothesis_id: uuid.UUID) -> int:
    count = session.scalar(
        select(func.count(Experiment.id)).where(
            Experiment.workspace_id == workspace_id,
            Experiment.hypothesis_id == hypothesis_id,
        )
    )
    return int(count or 0)


def _to_read(session: Session, hypothesis: Hypothesis) -> HypothesisRead:
    variables = _variables(session, hypothesis.workspace_id, hypothesis.id)
    sources = _sources(session, hypothesis.workspace_id, hypothesis.id)
    return HypothesisRead(
        id=hypothesis.id,
        research_id=hypothesis.research_id,
        statement=hypothesis.statement,
        assumptions=list(hypothesis.assumptions),
        expected_observations=list(hypothesis.expected_observations),
        falsification_criteria=list(hypothesis.falsification_criteria),
        proposed_experiment=hypothesis.proposed_experiment,
        status=hypothesis.status,
        origin=hypothesis.origin,
        variables=[
            HypothesisVariableRead(
                id=item.id,
                name=item.name,
                role=item.role,
                data_type=item.data_type or "unknown",
                description=item.description,
                operationalization=item.operationalization,
            )
            for item in variables
        ],
        supporting_sources=[
            SourceRef(
                id=source.id,
                title=source.title,
                doi=source.doi,
                url=source.url,
                publication_year=source.publication_year,
                verification_status=source.verification_status,
            )
            for source in sources
        ],
        experiment_count=_experiment_count(session, hypothesis.workspace_id, hypothesis.id),
        created_at=hypothesis.created_at,
        updated_at=hypothesis.updated_at,
        reviewed_at=hypothesis.reviewed_at,
    )


def create_hypothesis(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    data: HypothesisCreate,
    origin: str = "user",
    created_by_id: uuid.UUID | None = None,
    actor: str = "user",
    commit: bool = True,
) -> HypothesisRead:
    _get_research(session, workspace_id, research_id)
    if origin not in {"agent", "user"}:
        raise DomainValidationError("Hypothesis origin must be 'agent' or 'user'.")
    source_ids = list(data.source_ids)
    sources = list(
        session.scalars(
            select(Source).where(
                Source.workspace_id == workspace_id,
                Source.research_id == research_id,
                Source.id.in_(source_ids),
            )
        )
    )
    if len(sources) != len(set(source_ids)):
        raise DomainValidationError(
            "All supporting sources must exist in the same research and workspace."
        )
    hypothesis = Hypothesis(
        workspace_id=workspace_id,
        research_id=research_id,
        statement=data.statement,
        assumptions=list(data.assumptions),
        expected_observations=list(data.expected_observations),
        falsification_criteria=list(data.falsification_criteria),
        proposed_experiment=data.proposed_experiment,
        status=HypothesisStatus.PROPOSED,
        origin=origin,
        created_by_id=created_by_id,
    )
    session.add(hypothesis)
    session.flush()
    for variable in data.variables:
        session.add(
            HypothesisVariable(
                workspace_id=workspace_id,
                hypothesis_id=hypothesis.id,
                name=variable.name,
                role=variable.role,
                data_type=variable.data_type,
                description=variable.description,
                operationalization=variable.operationalization,
            )
        )
    for source in sources:
        session.add(
            HypothesisSource(
                hypothesis_id=hypothesis.id,
                source_id=source.id,
                workspace_id=workspace_id,
                note=None,
            )
        )
    record_research_event(
        session,
        research_id=research_id,
        workspace_id=workspace_id,
        event_type=EVENT_HYPOTHESIS_CREATED,
        actor=actor,
        payload={
            "hypothesis_id": str(hypothesis.id),
            "origin": origin,
            "status": hypothesis.status.value,
        },
    )
    if commit:
        session.commit()
        session.refresh(hypothesis)
    return _to_read(session, hypothesis)


def list_hypotheses(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> Page[HypothesisRead]:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")
    _get_research(session, workspace_id, research_id)
    filters: list[Any] = [
        Hypothesis.workspace_id == workspace_id,
        Hypothesis.research_id == research_id,
    ]
    total = int(session.scalar(select(func.count(Hypothesis.id)).where(*filters)) or 0)
    rows = session.scalars(
        select(Hypothesis)
        .where(*filters)
        .order_by(Hypothesis.created_at.asc(), Hypothesis.id.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=[_to_read(session, item) for item in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_hypothesis(
    session: Session, *, workspace_id: uuid.UUID, hypothesis_id: uuid.UUID
) -> HypothesisRead:
    return _to_read(session, get_hypothesis_record(session, workspace_id, hypothesis_id))


def transition_hypothesis(
    session: Session,
    *,
    hypothesis: Hypothesis,
    target: HypothesisStatus,
    actor: str = "system",
    reason: str | None = None,
    commit: bool = True,
) -> Hypothesis:
    previous = hypothesis.status
    validate_hypothesis_transition(previous, target)
    hypothesis.status = target
    hypothesis.updated_at = utcnow()
    if target == HypothesisStatus.REVIEWED and hypothesis.reviewed_at is None:
        hypothesis.reviewed_at = utcnow()
    payload: dict[str, Any] = {
        "previous_status": previous.value,
        "new_status": target.value,
    }
    if reason:
        payload["reason"] = reason[:500]
    record_research_event(
        session,
        research_id=hypothesis.research_id,
        workspace_id=hypothesis.workspace_id,
        event_type=EVENT_HYPOTHESIS_STATUS_CHANGED,
        actor=actor,
        payload=payload,
    )
    if commit:
        session.commit()
    return hypothesis
