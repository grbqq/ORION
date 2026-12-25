"""Evidence Verification 2.0: model proposals, quote checks, and human review."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from orion_auditor.evidence_verification import (
    list_support_assessments,
    review_support_assessment,
    verify_claim_support,
)
from orion_core.config import Settings
from orion_core.domain.enums import (
    AgentRole,
    ClaimOrigin,
    ClaimType,
    SourceVerificationStatus,
    SupportReviewStatus,
    SupportVerdict,
)
from orion_core.errors import ConflictError, DomainValidationError
from orion_core.time import utcnow
from orion_infrastructure.database.base import Base
from orion_infrastructure.database.models import (
    AgentRun,
    ClaimSupportAssessment,
    Source,
)
from orion_infrastructure.database.session import Database
from orion_literature.evidence import add_citation, create_claim
from orion_providers import MockProvider
from orion_research import research as research_service
from orion_research.auth import bootstrap_workspace
from orion_research.projects import create_project
from orion_research.schemas import ProjectCreate, ResearchCreate

ABSTRACT = (
    "Repeated-choice stability can be measured by asking one fixed multiple-choice "
    "question several times under a controlled provider configuration."
)


def _provider_output(*, verdict: str = "SUPPORTS", excerpt: str | None = None) -> dict:
    return {
        "assessments": [
            {
                "source_key": "S1",
                "verdict": verdict,
                "confidence": 0.8,
                "rationale": (
                    "The supplied abstract describes repeated fixed multiple-choice sampling, "
                    "which is the method asserted by the claim."
                ),
                "excerpt": excerpt
                if excerpt is not None
                else "asking one fixed multiple-choice question several times",
            }
        ],
        "summary": "One citation was assessed against its supplied abstract.",
    }


@pytest.fixture
def evidence_db(test_settings: Settings):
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
            workspace_name="Evidence Test",
            email="evidence@example.test",
            api_key_name="evidence",
            provider="mock",
        )
        project = create_project(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            data=ProjectCreate(title="Evidence tests"),
        )
        research = research_service.create_research(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            user_id=uuid.UUID(boot.user_id),
            project_id=project.id,
            data=ResearchCreate(question="Does the cited source support the candidate claim?"),
        )
        source = Source(
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research.id,
            title="Repeated-Choice Stability",
            authors=[{"name": "Ada Lovelace"}],
            publication_year=2024,
            venue="Journal of Tests",
            abstract=ABSTRACT,
            doi="10.1000/evidence-test",
            url="https://example.org/evidence",
            source_provider="openalex",
            verification_status=SourceVerificationStatus.UNVERIFIED,
            retrieved_at=utcnow(),
            source_metadata={"providers": ["openalex"]},
        )
        session.add(source)
        session.flush()
        claim = create_claim(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=research.id,
            statement=(
                "Repeated-choice stability is measured by asking one fixed multiple-choice "
                "question several times."
            ),
            claim_type=ClaimType.METHOD,
            evidence_required=True,
            actor="test",
            commit=False,
        )
        add_citation(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            claim_id=claim.id,
            source_id=source.id,
            locator="abstract",
            actor="test",
            commit=False,
        )
        session.commit()
        yield database, boot, research.id, source.id, claim.id
    finally:
        session.close()
        database.dispose()


def test_verify_claim_support_creates_advisory_assessment(evidence_db) -> None:
    import asyncio

    database, boot, _research_id, source_id, claim_id = evidence_db
    session = database.session()
    try:
        provider = MockProvider(responses=[_provider_output()])
        result = asyncio.run(
            verify_claim_support(
                session,
                workspace_id=uuid.UUID(boot.workspace_id),
                claim_id=claim_id,
                provider=provider,
                actor="test",
            )
        )
        assert result.claim_id == claim_id
        assert len(result.assessments) == 1
        assessment = result.assessments[0]
        assert assessment.verdict == SupportVerdict.SUPPORTS
        assert assessment.review_status == SupportReviewStatus.PROPOSED
        assert assessment.verification_method.value == "MODEL_REVIEW"
        assert assessment.provider == "mock"
        assert assessment.model_id == "mock-orion-v1"
        assert assessment.agent_run_id is not None
        assert assessment.excerpt == "asking one fixed multiple-choice question several times"
        assert assessment.excerpt_verified is True
        assert assessment.source_id == source_id
        run = session.scalar(select(AgentRun).where(AgentRun.id == assessment.agent_run_id))
        assert run is not None
        assert run.role == AgentRole.EVIDENCE_VERIFIER
    finally:
        session.close()


def test_review_accepts_and_does_not_rewrite_claim_support(evidence_db) -> None:
    import asyncio

    database, boot, _research_id, _source_id, claim_id = evidence_db
    session = database.session()
    try:
        result = asyncio.run(
            verify_claim_support(
                session,
                workspace_id=uuid.UUID(boot.workspace_id),
                claim_id=claim_id,
                provider=MockProvider(responses=[_provider_output()]),
            )
        )
        assessment = result.assessments[0]
        accepted = review_support_assessment(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            assessment_id=assessment.id,
            reviewer_id=uuid.UUID(boot.user_id),
            decision="ACCEPT",
            note="Method statement matches the abstract.",
        )
        assert accepted.review_status == SupportReviewStatus.ACCEPTED
        assert accepted.reviewer_id == uuid.UUID(boot.user_id)
        assert accepted.review_note == "Method statement matches the abstract."
        claim = session.scalar(
            select(
                __import__("orion_infrastructure.database.models", fromlist=["Claim"]).Claim
            ).where(
                __import__("orion_infrastructure.database.models", fromlist=["Claim"]).Claim.id
                == claim_id
            )
        )
        assert claim is not None
        assert claim.support_status.value == "EVIDENCE_LINKED"
        with pytest.raises(ConflictError):
            review_support_assessment(
                session,
                workspace_id=uuid.UUID(boot.workspace_id),
                assessment_id=assessment.id,
                reviewer_id=uuid.UUID(boot.user_id),
                decision="REJECT",
            )
        listed = list_support_assessments(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            claim_id=claim_id,
        )
        assert listed.total == 1
        assert listed.items[0].review_status == SupportReviewStatus.ACCEPTED
    finally:
        session.close()


def test_invalid_quote_is_not_persisted_and_missing_assessment_is_inconclusive(
    evidence_db,
) -> None:
    import asyncio

    database, boot, _research_id, _source_id, claim_id = evidence_db
    session = database.session()
    try:
        result = asyncio.run(
            verify_claim_support(
                session,
                workspace_id=uuid.UUID(boot.workspace_id),
                claim_id=claim_id,
                provider=MockProvider(
                    responses=[_provider_output(excerpt="A quote that the source never contained.")]
                ),
            )
        )
        assessment = result.assessments[0]
        assert assessment.excerpt is None
        assert assessment.excerpt_verified is False

        # A second run with no returned assessments must still cover the citation.
        second = asyncio.run(
            verify_claim_support(
                session,
                workspace_id=uuid.UUID(boot.workspace_id),
                claim_id=claim_id,
                provider=MockProvider(
                    responses=[
                        {
                            "assessments": [],
                            "summary": "The verifier returned no source assessments.",
                        }
                    ]
                ),
            )
        )
        assert second.assessments[0].verdict == SupportVerdict.INCONCLUSIVE
        assert second.assessments[0].confidence is None
        assert "did not return an assessment" in second.assessments[0].rationale
        # The previous PROPOSED batch is superseded, not deleted.
        current = list_support_assessments(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            claim_id=claim_id,
        )
        assert current.total == 1
        all_rows = list_support_assessments(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            claim_id=claim_id,
            include_superseded=True,
        )
        assert all_rows.total == 2
        assert any(row.review_status == SupportReviewStatus.SUPERSEDED for row in all_rows.items)
        assert session.scalar(select(ClaimSupportAssessment).limit(1)) is not None
    finally:
        session.close()


def test_unknown_source_key_is_rejected_without_creating_assessments(evidence_db) -> None:
    import asyncio

    database, boot, _research_id, _source_id, claim_id = evidence_db
    session = database.session()
    try:
        with pytest.raises(DomainValidationError):
            asyncio.run(
                verify_claim_support(
                    session,
                    workspace_id=uuid.UUID(boot.workspace_id),
                    claim_id=claim_id,
                    provider=MockProvider(
                        responses=[
                            {
                                "assessments": [
                                    {
                                        "source_key": "S9",
                                        "verdict": "SUPPORTS",
                                        "confidence": 0.5,
                                        "rationale": "This key was never supplied by the service.",
                                    }
                                ],
                                "summary": "An invalid source key was returned.",
                            }
                        ]
                    ),
                )
            )
        assert session.scalars(select(ClaimSupportAssessment)).all() == []
    finally:
        session.close()


def test_evidence_verification_api_and_cross_workspace(
    client: TestClient,
    auth_headers: dict[str, str],
    workspace_factory,
) -> None:
    session = client.app.state.database.session()
    try:
        boot = bootstrap_workspace(
            session,
            client.app.state.settings,
            workspace_name="API Evidence",
            email="api-evidence@example.test",
            api_key_name="api-evidence",
            provider="mock",
        )
    finally:
        session.close()
    headers = {"Authorization": f"Bearer {boot.api_key}"}
    project = client.post(
        "/api/v1/projects", headers=headers, json={"title": "Evidence API"}
    ).json()
    research = client.post(
        f"/api/v1/projects/{project['id']}/research",
        headers=headers,
        json={"question": "Does the live API expose evidence assessment?"},
    ).json()
    session = client.app.state.database.session()
    try:
        source = Source(
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=uuid.UUID(research["id"]),
            title="API Evidence Source",
            authors=[],
            publication_year=2024,
            venue="Journal",
            abstract=ABSTRACT,
            doi="10.1000/api-evidence",
            url="https://example.org/api-evidence",
            source_provider="openalex",
            verification_status=SourceVerificationStatus.UNVERIFIED,
            retrieved_at=utcnow(),
            source_metadata={},
        )
        session.add(source)
        session.flush()
        claim = create_claim(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            research_id=uuid.UUID(research["id"]),
            statement="Repeated-choice stability is measured by repeated fixed-choice sampling.",
            claim_type=ClaimType.METHOD,
            origin=ClaimOrigin.MODEL_GENERATED,
            evidence_required=True,
            commit=False,
        )
        add_citation(
            session,
            workspace_id=uuid.UUID(boot.workspace_id),
            claim_id=claim.id,
            source_id=source.id,
            commit=False,
        )
        session.commit()
        claim_id = claim.id
    finally:
        session.close()
    client.app.state.provider_factory = lambda session, workspace_id: MockProvider(
        responses=[_provider_output()]
    )
    created = client.post(f"/api/v1/claims/{claim_id}/evidence-verification", headers=headers)
    assert created.status_code == 201, created.text
    assessment = created.json()["assessments"][0]
    assert assessment["review_status"] == "PROPOSED"
    listed = client.get(f"/api/v1/claims/{claim_id}/support-assessments", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    reviewed = client.post(
        f"/api/v1/support-assessments/{assessment['id']}/review",
        headers=headers,
        json={"decision": "ACCEPT", "note": "Looks aligned with the abstract."},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["review_status"] == "ACCEPTED"

    other = workspace_factory(workspace_name="Other Evidence", email="other-evidence@example.test")
    other_headers = {"Authorization": f"Bearer {other.api_key}"}
    for path in (
        f"/api/v1/claims/{claim_id}/support-assessments",
        f"/api/v1/support-assessments/{assessment['id']}/review",
    ):
        method = client.post if path.endswith("/review") else client.get
        kwargs = {"json": {"decision": "ACCEPT"}} if path.endswith("/review") else {}
        cross = method(path, headers=other_headers, **kwargs)
        assert cross.status_code == 404
