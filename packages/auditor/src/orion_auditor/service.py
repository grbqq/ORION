"""Deterministic research audit with optional metadata verification and advisory review."""

from __future__ import annotations

import uuid
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orion_auditor.schemas import AuditRecordRead
from orion_core.domain.enums import (
    AuditResult,
    AuditSeverity,
    AuditStatus,
    CitationVerificationStatus,
    EvaluationRunStatus,
    EvaluationScope,
    ExperimentRunStatus,
    ExperimentStatus,
    HypothesisStatus,
    MetricSubjectType,
    SourceVerificationStatus,
    VerificationMethod,
)
from orion_core.errors import DomainValidationError, NotFoundError
from orion_core.events import EVENT_AUDIT_COMPLETED
from orion_core.schemas import Page
from orion_core.time import utcnow
from orion_evaluation.decision import decide_hypothesis
from orion_evaluation.service import compute_metrics, ensure_metric_definitions
from orion_experiments.registry import LLM_EXPERIMENT_TYPES
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import (
    AuditFinding,
    AuditRecord,
    Citation,
    Claim,
    Dataset,
    EvaluationRun,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
    Hypothesis,
    HypothesisVariable,
    MetricDefinition,
    MetricResult,
    Report,
    ReportSection,
    Research,
    Source,
)
from orion_literature.errors import LiteratureProviderError
from orion_literature.models import SourceMetadata
from orion_literature.normalization import clean_text
from orion_literature.service import LiteratureService
from orion_storage import LocalArtifactStore

_CHECKS = [
    ("SRC-001", "Source metadata completeness"),
    ("SRC-002", "Source metadata verification status"),
    ("CIT-001", "Citation-reference integrity"),
    ("CIT-002", "Citation verification status"),
    ("EVI-001", "Evidence coverage of evidence-requiring claims"),
    ("EVI-002", "Claim support remains unverified"),
    ("HYP-001", "Hypothesis completeness"),
    ("HYP-002", "Hypothesis verdict consistency with criteria"),
    ("EXP-001", "Experiment configuration snapshots"),
    ("EXP-002", "Completed-run reproducibility metadata"),
    ("STAT-001", "Stored metric consistency"),
    ("DAT-001", "Dataset checksum integrity"),
    ("LIM-001", "Report limitations disclosure"),
]


def _get_research(session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID) -> Research:
    research = session.scalar(
        select(Research).where(Research.id == research_id, Research.workspace_id == workspace_id)
    )
    if research is None:
        raise NotFoundError("Research not found.")
    return research


def _title_similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, clean_text(left).casefold(), clean_text(right).casefold()).ratio()


def _metadata_matches(source: Source, found: SourceMetadata) -> bool:
    if _title_similarity(source.title, found.title) < 0.85:
        return False
    return not (
        source.publication_year is not None
        and found.publication_year is not None
        and abs(source.publication_year - found.publication_year) > 1
    )


async def verify_sources_metadata(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    literature_service: LiteratureService,
) -> dict[str, int]:
    sources = list(
        session.scalars(
            select(Source).where(
                Source.workspace_id == workspace_id,
                Source.research_id == research_id,
            )
        )
    )
    summary = {
        "verified": 0,
        "invalid": 0,
        "unverified": 0,
        "skipped_no_doi": 0,
        "provider_errors": 0,
    }
    now = utcnow()
    for source in sources:
        if not source.doi:
            summary["skipped_no_doi"] += 1
            continue
        found: SourceMetadata | None = None
        provider_errors = 0
        for client in literature_service.clients.values():
            try:
                candidate = await client.get_by_doi(source.doi)
            except LiteratureProviderError:
                provider_errors += 1
                continue
            if candidate is not None:
                found = candidate
                if _metadata_matches(source, candidate):
                    break
        if found is not None and _metadata_matches(source, found):
            source.verification_status = SourceVerificationStatus.METADATA_VERIFIED
            source.verified_at = now
            summary["verified"] += 1
            citations = session.scalars(
                select(Citation).where(
                    Citation.workspace_id == workspace_id,
                    Citation.source_id == source.id,
                )
            ).all()
            for citation in citations:
                citation.verification_status = CitationVerificationStatus.METADATA_VERIFIED
                citation.verification_method = VerificationMethod.METADATA_LOOKUP
                citation.verified_at = now
        elif found is not None or provider_errors == 0:
            source.verification_status = SourceVerificationStatus.INVALID
            source.verified_at = now
            summary["invalid"] += 1
            citations = session.scalars(
                select(Citation).where(
                    Citation.workspace_id == workspace_id,
                    Citation.source_id == source.id,
                )
            ).all()
            for citation in citations:
                citation.verification_status = CitationVerificationStatus.INVALID
                citation.verification_method = VerificationMethod.METADATA_LOOKUP
                citation.verified_at = now
        else:
            summary["unverified"] += 1
            summary["provider_errors"] += provider_errors
    return summary


def _finding(
    *,
    check_id: str,
    result: AuditResult,
    message: str,
    evidence: dict[str, Any],
    method: VerificationMethod = VerificationMethod.DETERMINISTIC,
    severity: AuditSeverity | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    severity_map = {
        AuditResult.PASS: AuditSeverity.INFO,
        AuditResult.FAIL: AuditSeverity.HIGH,
        AuditResult.WARNING: AuditSeverity.MEDIUM,
        AuditResult.INFO: AuditSeverity.INFO,
    }
    descriptions = dict(_CHECKS)
    return {
        "check_id": check_id,
        "check_description": description or descriptions.get(check_id, check_id),
        "result": result,
        "severity": severity or severity_map[result],
        "evidence": evidence,
        "verification_method": method,
        "message": message,
    }


def _run_checks(
    session: Session,
    *,
    research: Research,
    store: LocalArtifactStore,
    source_verification_summary: dict[str, int] | None,
) -> list[dict[str, Any]]:
    workspace_id = research.workspace_id
    research_id = research.id
    findings: list[dict[str, Any]] = []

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
                Hypothesis.workspace_id == workspace_id,
                Hypothesis.research_id == research_id,
            )
        )
    )
    experiments = list(
        session.scalars(
            select(Experiment).where(
                Experiment.workspace_id == workspace_id,
                Experiment.research_id == research_id,
            )
        )
    )
    completed_runs = list(
        session.scalars(
            select(ExperimentRun).where(
                ExperimentRun.workspace_id == workspace_id,
                ExperimentRun.research_id == research_id,
                ExperimentRun.status == ExperimentRunStatus.COMPLETED,
            )
        )
    )
    reports = list(
        session.scalars(
            select(Report).where(
                Report.workspace_id == workspace_id,
                Report.research_id == research_id,
            )
        )
    )

    # SRC-001 metadata completeness / identifiers
    identifierless = [
        str(source.id)
        for source in sources
        if not (source.doi or source.openalex_id or source.crossref_id or source.url)
    ]
    if not sources:
        findings.append(
            _finding(
                check_id="SRC-001",
                result=AuditResult.INFO,
                message="No sources were collected for this research.",
                evidence={"source_count": 0},
            )
        )
    elif identifierless:
        findings.append(
            _finding(
                check_id="SRC-001",
                result=AuditResult.WARNING,
                message="Some sources have no persistent identifier or URL.",
                evidence={
                    "source_count": len(sources),
                    "unidentifiable_source_ids": identifierless[:20],
                },
            )
        )
    else:
        findings.append(
            _finding(
                check_id="SRC-001",
                result=AuditResult.PASS,
                message="All stored sources have at least one identifier or URL.",
                evidence={"source_count": len(sources)},
            )
        )

    unverified_sources = [
        str(source.id)
        for source in sources
        if source.verification_status != SourceVerificationStatus.METADATA_VERIFIED
    ]
    invalid_sources = [
        str(source.id)
        for source in sources
        if source.verification_status == SourceVerificationStatus.INVALID
    ]
    if invalid_sources:
        findings.append(
            _finding(
                check_id="SRC-002",
                result=AuditResult.FAIL,
                message="One or more source metadata records failed verification.",
                evidence={"invalid_source_ids": invalid_sources[:20]},
            )
        )
    elif unverified_sources:
        findings.append(
            _finding(
                check_id="SRC-002",
                result=AuditResult.WARNING,
                message="One or more sources remain unverified against external metadata.",
                evidence={
                    "unverified_source_count": len(unverified_sources),
                    "source_count": len(sources),
                    "verification": source_verification_summary or "not performed",
                },
            )
        )
    elif sources:
        findings.append(
            _finding(
                check_id="SRC-002",
                result=AuditResult.PASS,
                message="All stored sources have verified metadata status.",
                evidence={"source_count": len(sources)},
            )
        )
    else:
        findings.append(
            _finding(
                check_id="SRC-002",
                result=AuditResult.INFO,
                message="No sources to verify.",
                evidence={},
            )
        )

    # CIT-001 citation integrity
    source_by_id = {source.id: source for source in sources}
    claim_by_id = {claim.id: claim for claim in claims}
    bad_citations = []
    for citation in citations:
        source = source_by_id.get(citation.source_id)
        claim = claim_by_id.get(citation.claim_id)
        if source is None or claim is None or source.research_id != claim.research_id:
            bad_citations.append(str(citation.id))
    if bad_citations:
        findings.append(
            _finding(
                check_id="CIT-001",
                result=AuditResult.FAIL,
                message="Citation-reference integrity violations were found.",
                evidence={"citation_ids": bad_citations[:20]},
            )
        )
    else:
        findings.append(
            _finding(
                check_id="CIT-001",
                result=AuditResult.PASS,
                message="All citations reference sources and claims in the same research.",
                evidence={"citation_count": len(citations)},
            )
        )

    # CIT-002 citation verification
    unverified_citations = [
        citation
        for citation in citations
        if citation.verification_status != CitationVerificationStatus.METADATA_VERIFIED
    ]
    if not citations:
        findings.append(
            _finding(
                check_id="CIT-002",
                result=AuditResult.INFO,
                message="No citations exist.",
                evidence={},
            )
        )
    elif unverified_citations:
        findings.append(
            _finding(
                check_id="CIT-002",
                result=AuditResult.WARNING,
                message="Some citations are not verified against source metadata.",
                evidence={
                    "unverified_citation_count": len(unverified_citations),
                    "citation_count": len(citations),
                },
            )
        )
    else:
        findings.append(
            _finding(
                check_id="CIT-002",
                result=AuditResult.PASS,
                message="All citations are metadata-verified.",
                evidence={"citation_count": len(citations)},
            )
        )

    # EVI-001 evidence coverage
    requiring = [claim for claim in claims if claim.evidence_required]
    with_any_citation = {citation.claim_id for citation in citations}
    missing = [str(claim.id) for claim in requiring if claim.id not in with_any_citation]
    if not requiring:
        findings.append(
            _finding(
                check_id="EVI-001",
                result=AuditResult.INFO,
                message="No claims require bibliographic evidence.",
                evidence={"evidence_requiring_claims": 0},
            )
        )
    elif missing:
        findings.append(
            _finding(
                check_id="EVI-001",
                result=AuditResult.FAIL,
                message="Evidence-requiring claims have no citation.",
                evidence={
                    "evidence_requiring_claims": len(requiring),
                    "claims_without_citation": missing[:20],
                    "missing_count": len(missing),
                },
            )
        )
    else:
        findings.append(
            _finding(
                check_id="EVI-001",
                result=AuditResult.PASS,
                message="Every evidence-requiring claim has at least one citation.",
                evidence={"evidence_requiring_claims": len(requiring)},
            )
        )

    # EVI-002 claim support status
    linked_only = [
        str(claim.id)
        for claim in requiring
        if claim.support_status.value in {"UNVERIFIED", "EVIDENCE_LINKED"}
    ]
    if not requiring:
        findings.append(
            _finding(
                check_id="EVI-002",
                result=AuditResult.INFO,
                message="No claims require support assessment.",
                evidence={},
            )
        )
    elif linked_only:
        findings.append(
            _finding(
                check_id="EVI-002",
                result=AuditResult.WARNING,
                message=(
                    "Citation links exist, but semantic claim support has not been verified; "
                    "human review remains necessary for these claims."
                ),
                evidence={
                    "claims_without_verified_support": linked_only[:20],
                    "count": len(linked_only),
                },
            )
        )
    else:
        findings.append(
            _finding(
                check_id="EVI-002",
                result=AuditResult.PASS,
                message="Claims requiring support have recorded outcomes beyond simple links.",
                evidence={"evidence_requiring_claims": len(requiring)},
            )
        )

    # HYP-001 completeness
    variable_counts: dict[uuid.UUID, int] = {
        row[0]: int(row[1])
        for row in session.execute(
            select(HypothesisVariable.hypothesis_id, func.count(HypothesisVariable.id))
            .where(HypothesisVariable.workspace_id == workspace_id)
            .group_by(HypothesisVariable.hypothesis_id)
        ).all()
    }
    incomplete = [
        str(hypothesis.id)
        for hypothesis in hypotheses
        if not hypothesis.falsification_criteria
        or int(variable_counts.get(hypothesis.id, 0)) < 1
        or not hypothesis.expected_observations
    ]
    if not hypotheses:
        findings.append(
            _finding(
                check_id="HYP-001",
                result=AuditResult.INFO,
                message="No hypotheses were recorded.",
                evidence={},
            )
        )
    elif incomplete:
        findings.append(
            _finding(
                check_id="HYP-001",
                result=AuditResult.FAIL,
                message="Some hypotheses lack falsification criteria, observations, or variables.",
                evidence={"incomplete_hypothesis_ids": incomplete[:20]},
            )
        )
    else:
        findings.append(
            _finding(
                check_id="HYP-001",
                result=AuditResult.PASS,
                message="All hypotheses include falsification criteria, expected observations, and variables.",
                evidence={"hypothesis_count": len(hypotheses)},
            )
        )

    # HYP-002 verdict consistency
    terminal = {
        HypothesisStatus.SUPPORTED,
        HypothesisStatus.NOT_SUPPORTED,
        HypothesisStatus.INCONCLUSIVE,
    }
    verdict_issues: list[str] = []
    for hypothesis in hypotheses:
        if hypothesis.status not in terminal:
            continue
        decision = decide_hypothesis(session, hypothesis)
        if decision.outcome != hypothesis.status:
            verdict_issues.append(
                f"{hypothesis.id}: status={hypothesis.status.value}, "
                f"criteria_outcome={decision.outcome.value if decision.outcome else 'none'}"
            )
    if not hypotheses:
        findings.append(
            _finding(
                check_id="HYP-002",
                result=AuditResult.INFO,
                message="No hypothesis verdicts to check.",
                evidence={},
            )
        )
    elif verdict_issues:
        findings.append(
            _finding(
                check_id="HYP-002",
                result=AuditResult.FAIL,
                message="A hypothesis verdict is inconsistent with prespecified criteria and runs.",
                evidence={"issues": verdict_issues},
            )
        )
    else:
        findings.append(
            _finding(
                check_id="HYP-002",
                result=AuditResult.PASS,
                message="Hypothesis verdicts are consistent with prespecified criteria and completed runs.",
                evidence={"checked_hypotheses": len(hypotheses)},
            )
        )

    # EXP-001 configuration snapshots
    config_experiment_ids = set(
        session.scalars(
            select(ExperimentConfiguration.experiment_id).where(
                ExperimentConfiguration.workspace_id == workspace_id
            )
        )
    )
    missing_configs = [
        str(experiment.id)
        for experiment in experiments
        if experiment.status
        in {
            ExperimentStatus.APPROVED,
            ExperimentStatus.RUNNING,
            ExperimentStatus.COMPLETED,
            ExperimentStatus.FAILED,
        }
        and experiment.id not in config_experiment_ids
    ]
    if not experiments:
        findings.append(
            _finding(
                check_id="EXP-001",
                result=AuditResult.INFO,
                message="No experiments were recorded.",
                evidence={},
            )
        )
    elif missing_configs:
        findings.append(
            _finding(
                check_id="EXP-001",
                result=AuditResult.FAIL,
                message="Approved or executed experiments lack a configuration snapshot.",
                evidence={"experiment_ids": missing_configs},
            )
        )
    else:
        findings.append(
            _finding(
                check_id="EXP-001",
                result=AuditResult.PASS,
                message="All approved or executed experiments have configuration snapshots.",
                evidence={"experiment_count": len(experiments)},
            )
        )

    # EXP-002 reproducibility metadata
    experiment_by_id = {experiment.id: experiment for experiment in experiments}
    incomplete_runs = []
    for run in completed_runs:
        experiment = experiment_by_id.get(run.experiment_id)
        missing_fields = []
        if not run.app_version:
            missing_fields.append("app_version")
        if not run.environment:
            missing_fields.append("environment")
        if run.started_at is None or run.completed_at is None:
            missing_fields.append("timestamps")
        if run.result is None:
            missing_fields.append("result")
        if experiment is not None and experiment.experiment_type in LLM_EXPERIMENT_TYPES:
            if not run.provider or not run.model_id:
                missing_fields.append("provider/model")
            if not run.prompt_template_versions:
                missing_fields.append("prompt_template_versions")
        if missing_fields:
            incomplete_runs.append({"run_id": str(run.id), "missing": missing_fields})
    if not completed_runs:
        findings.append(
            _finding(
                check_id="EXP-002",
                result=AuditResult.INFO,
                message="No completed experiment runs to inspect.",
                evidence={},
            )
        )
    elif incomplete_runs:
        findings.append(
            _finding(
                check_id="EXP-002",
                result=AuditResult.FAIL,
                message="Some completed runs lack required reproducibility metadata.",
                evidence={"runs": incomplete_runs[:20]},
            )
        )
    else:
        findings.append(
            _finding(
                check_id="EXP-002",
                result=AuditResult.PASS,
                message="Completed runs include provider/model, prompt versions, timestamps, environment, and results.",
                evidence={"completed_runs": len(completed_runs)},
            )
        )

    # STAT-001 stored metric consistency
    eval_runs = list(
        session.scalars(
            select(EvaluationRun)
            .where(
                EvaluationRun.workspace_id == workspace_id,
                EvaluationRun.research_id == research_id,
                EvaluationRun.scope == EvaluationScope.RUN,
                EvaluationRun.status == EvaluationRunStatus.COMPLETED,
            )
            .order_by(EvaluationRun.started_at.desc())
        )
    )
    latest_eval_by_run: dict[uuid.UUID, EvaluationRun] = {}
    for evaluation in eval_runs:
        if evaluation.experiment_run_id is not None:
            latest_eval_by_run.setdefault(evaluation.experiment_run_id, evaluation)
    metric_rows: list[tuple[MetricResult, MetricDefinition]] = []
    if latest_eval_by_run:
        metric_rows = [
            (row[0], row[1])
            for row in session.execute(
                select(MetricResult, MetricDefinition)
                .join(MetricDefinition, MetricDefinition.id == MetricResult.metric_definition_id)
                .where(
                    MetricResult.evaluation_run_id.in_(
                        [evaluation.id for evaluation in latest_eval_by_run.values()]
                    )
                )
            ).all()
        ]
    stored_by_run: dict[uuid.UUID, dict[str, float]] = {}
    for result, definition in metric_rows:
        stored_by_run.setdefault(result.evaluation_run_id, {})[definition.name] = float(
            result.value
        )
    stat_mismatches = []
    for run in completed_runs:
        experiment = experiment_by_id.get(run.experiment_id)
        if experiment is None or not isinstance(run.result, dict):
            stat_mismatches.append({"run_id": str(run.id), "reason": "missing_result"})
            continue
        run_evaluation = latest_eval_by_run.get(run.id)
        if run_evaluation is None:
            stat_mismatches.append({"run_id": str(run.id), "reason": "no_evaluation"})
            continue
        stored = stored_by_run.get(run_evaluation.id, {})
        try:
            recomputed = compute_metrics(experiment.experiment_type, run.result)
        except Exception:
            stat_mismatches.append({"run_id": str(run.id), "reason": "recomputation_failed"})
            continue
        for name, value in recomputed.items():
            if name not in stored:
                stat_mismatches.append({"run_id": str(run.id), "metric": name, "reason": "missing"})
            elif abs(stored[name] - float(value.value)) > 1e-6:
                stat_mismatches.append(
                    {"run_id": str(run.id), "metric": name, "reason": "value_mismatch"}
                )
    if not completed_runs:
        findings.append(
            _finding(
                check_id="STAT-001",
                result=AuditResult.INFO,
                message="No completed runs to recompute metrics for.",
                evidence={},
            )
        )
    elif stat_mismatches:
        findings.append(
            _finding(
                check_id="STAT-001",
                result=AuditResult.FAIL,
                message="Stored metrics do not match recomputation from raw run results.",
                evidence={"issues": stat_mismatches[:20]},
            )
        )
    else:
        findings.append(
            _finding(
                check_id="STAT-001",
                result=AuditResult.PASS,
                message="Stored run metrics match deterministic recomputation.",
                evidence={"completed_runs": len(completed_runs)},
            )
        )

    # DAT-001 dataset checksums
    dataset_ids = {experiment.dataset_id for experiment in experiments if experiment.dataset_id}
    dataset_issues = []
    for dataset_id in dataset_ids:
        dataset = session.get(Dataset, dataset_id)
        if dataset is None or dataset.workspace_id != workspace_id:
            dataset_issues.append({"dataset_id": str(dataset_id), "reason": "missing"})
            continue
        try:
            store.verify_checksum(dataset.storage_path, dataset.checksum)
        except Exception:
            dataset_issues.append({"dataset_id": str(dataset.id), "reason": "checksum_mismatch"})
    if not dataset_ids:
        findings.append(
            _finding(
                check_id="DAT-001",
                result=AuditResult.INFO,
                message="No datasets are attached to experiments.",
                evidence={},
            )
        )
    elif dataset_issues:
        findings.append(
            _finding(
                check_id="DAT-001",
                result=AuditResult.FAIL,
                message="One or more dataset files fail checksum verification.",
                evidence={"issues": dataset_issues},
            )
        )
    else:
        findings.append(
            _finding(
                check_id="DAT-001",
                result=AuditResult.PASS,
                message="All datasets used by experiments match their recorded SHA-256 checksums.",
                evidence={"datasets_checked": len(dataset_ids)},
            )
        )

    # LIM-001 limitations disclosure in reports
    if not reports:
        findings.append(
            _finding(
                check_id="LIM-001",
                result=AuditResult.INFO,
                message="No report exists yet; limitations disclosure could not be checked.",
                evidence={},
            )
        )
    else:
        latest_report = max(reports, key=lambda report: report.version)
        limitation_sections = session.scalars(
            select(ReportSection).where(
                ReportSection.report_id == latest_report.id,
                ReportSection.key == "limitations",
            )
        ).all()
        if not limitation_sections or not any(
            section.content_markdown.strip() for section in limitation_sections
        ):
            findings.append(
                _finding(
                    check_id="LIM-001",
                    result=AuditResult.WARNING,
                    message="The latest report has no non-empty limitations section.",
                    evidence={"report_id": str(latest_report.id)},
                )
            )
        else:
            findings.append(
                _finding(
                    check_id="LIM-001",
                    result=AuditResult.PASS,
                    message="The latest report includes a non-empty limitations section.",
                    evidence={"report_id": str(latest_report.id)},
                )
            )

    return findings


def _audit_read(session: Session, record: AuditRecord) -> AuditRecordRead:
    findings = session.scalars(
        select(AuditFinding)
        .where(AuditFinding.audit_record_id == record.id)
        .order_by(AuditFinding.check_id.asc(), AuditFinding.timestamp.asc())
    ).all()
    return AuditRecordRead(
        id=record.id,
        research_id=record.research_id,
        status=record.status,
        audit_type=record.audit_type,
        model_assisted=record.model_assisted,
        summary=dict(record.summary),
        started_at=record.started_at,
        completed_at=record.completed_at,
        created_at=record.created_at,
        findings=[
            {
                "id": finding.id,
                "check_id": finding.check_id,
                "check_description": finding.check_description,
                "result": finding.result,
                "severity": finding.severity,
                "evidence": dict(finding.evidence),
                "verification_method": finding.verification_method,
                "message": finding.message,
                "timestamp": finding.timestamp,
            }
            for finding in findings
        ],
    )


async def run_audit(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    store: LocalArtifactStore,
    literature_service: LiteratureService | None = None,
    model_findings: list[dict[str, Any]] | None = None,
    actor: str = "system",
    commit: bool = True,
) -> AuditRecordRead:
    research = _get_research(session, workspace_id, research_id)
    source_verification: dict[str, int] | None = None
    if literature_service is not None:
        source_verification = await verify_sources_metadata(
            session,
            workspace_id=workspace_id,
            research_id=research_id,
            literature_service=literature_service,
        )
        session.flush()

    # Evidence coverage is computed after any metadata verification.
    claims = list(
        session.scalars(
            select(Claim).where(
                Claim.workspace_id == workspace_id, Claim.research_id == research_id
            )
        )
    )
    requiring = [claim for claim in claims if claim.evidence_required]
    qualifying_claim_ids: set[uuid.UUID] = set()
    if requiring:
        rows = session.execute(
            select(Citation.claim_id, Source.verification_status)
            .join(Source, Source.id == Citation.source_id)
            .where(
                Citation.workspace_id == workspace_id,
                Citation.claim_id.in_([claim.id for claim in requiring]),
            )
        ).all()
        for claim_id, source_status in rows:
            if source_status == SourceVerificationStatus.METADATA_VERIFIED:
                qualifying_claim_ids.add(claim_id)
    coverage: dict[str, Any] | None = None
    if requiring:
        coverage = {
            "numerator": len(qualifying_claim_ids),
            "denominator": len(requiring),
            "value": len(qualifying_claim_ids) / len(requiring),
        }

    findings = _run_checks(
        session,
        research=research,
        store=store,
        source_verification_summary=source_verification,
    )

    # Advisory model findings, never treated as deterministic verification.
    advisory = list(model_findings or [])
    allowed_severities = {
        AuditSeverity.INFO,
        AuditSeverity.LOW,
        AuditSeverity.MEDIUM,
    }
    for index, item in enumerate(advisory[:10], start=1):
        raw_severity = str(item.get("severity", "LOW"))
        try:
            severity = AuditSeverity(raw_severity)
        except ValueError:
            severity = AuditSeverity.LOW
        if severity not in allowed_severities:
            severity = AuditSeverity.MEDIUM
        findings.append(
            _finding(
                check_id=f"MODEL-{index:03d}",
                result=AuditResult.WARNING,
                message=str(item.get("concern", "Model review concern"))[:1_000],
                evidence={"rationale": str(item.get("rationale", ""))[:2_000]},
                method=VerificationMethod.MODEL_REVIEW,
                severity=severity,
                description="Advisory model second opinion",
            )
        )

    model_assisted = bool(advisory)
    audit_type = "deterministic_with_model_advisory" if model_assisted else "deterministic"
    started_at = utcnow()
    failing = any(item["result"] == AuditResult.FAIL for item in findings)
    warning = any(item["result"] == AuditResult.WARNING for item in findings)
    status = (
        AuditStatus.FAILED
        if failing
        else AuditStatus.PASSED_WITH_WARNINGS
        if warning
        else AuditStatus.PASSED
    )
    record = AuditRecord(
        workspace_id=workspace_id,
        research_id=research_id,
        status=status,
        audit_type=audit_type,
        model_assisted=model_assisted,
        summary={},
        started_at=started_at,
        completed_at=utcnow(),
    )
    session.add(record)
    session.flush()

    for item in findings:
        session.add(
            AuditFinding(
                workspace_id=workspace_id,
                audit_record_id=record.id,
                check_id=item["check_id"],
                check_description=item["check_description"],
                result=item["result"],
                severity=item["severity"],
                evidence=item["evidence"],
                verification_method=item["verification_method"],
                message=item["message"],
                timestamp=utcnow(),
            )
        )

    # Research-level metrics (only when denominators exist).
    experiments = list(
        session.scalars(
            select(Experiment).where(
                Experiment.workspace_id == workspace_id,
                Experiment.research_id == research_id,
            )
        )
    )
    approved = [
        experiment
        for experiment in experiments
        if experiment.status
        not in {ExperimentStatus.PROPOSED, ExperimentStatus.REJECTED, ExperimentStatus.CANCELLED}
    ]
    completed_experiment_ids = set(
        session.scalars(
            select(ExperimentRun.experiment_id).where(
                ExperimentRun.workspace_id == workspace_id,
                ExperimentRun.research_id == research_id,
                ExperimentRun.status == ExperimentRunStatus.COMPLETED,
            )
        )
    )
    completion_rate = (
        len([experiment for experiment in approved if experiment.id in completed_experiment_ids])
        / len(approved)
        if approved
        else None
    )
    metrics_to_store: list[
        tuple[str, float, float | None, float | None, int | None, dict[str, Any]]
    ] = []
    if coverage is not None:
        metrics_to_store.append(
            (
                "evidence_coverage",
                coverage["value"],
                float(coverage["numerator"]),
                float(coverage["denominator"]),
                coverage["denominator"],
                {
                    "criterion": (
                        "Claim with at least one citation whose source and citation are "
                        "METADATA_VERIFIED"
                    ),
                    "numerator": coverage["numerator"],
                    "denominator": coverage["denominator"],
                },
            )
        )
    if completion_rate is not None:
        completed_count = len(
            [experiment for experiment in approved if experiment.id in completed_experiment_ids]
        )
        metrics_to_store.append(
            (
                "experiment_completion_rate",
                completion_rate,
                float(completed_count),
                float(len(approved)),
                len(approved),
                {"approved_experiments": len(approved), "with_completed_run": completed_count},
            )
        )
    if metrics_to_store:
        definitions = ensure_metric_definitions(session)
        evaluation = EvaluationRun(
            workspace_id=workspace_id,
            research_id=research_id,
            experiment_run_id=None,
            scope=EvaluationScope.RESEARCH,
            status=EvaluationRunStatus.COMPLETED,
            started_at=started_at,
            completed_at=utcnow(),
        )
        session.add(evaluation)
        session.flush()
        for name, value, numerator, denominator, sample_size, details in metrics_to_store:
            definition = definitions.get(name)
            if definition is None:
                continue
            session.add(
                MetricResult(
                    workspace_id=workspace_id,
                    evaluation_run_id=evaluation.id,
                    metric_definition_id=definition.id,
                    subject_type=MetricSubjectType.RESEARCH,
                    subject_id=research_id,
                    value=float(value),
                    numerator=numerator,
                    denominator=denominator,
                    sample_size=sample_size,
                    details=details,
                )
            )

    failure_count = sum(1 for item in findings if item["result"] == AuditResult.FAIL)
    warning_count = sum(1 for item in findings if item["result"] == AuditResult.WARNING)
    record.summary = {
        "checks": {
            "total": len(findings),
            "fail": failure_count,
            "warning": warning_count,
            "pass": sum(1 for item in findings if item["result"] == AuditResult.PASS),
            "info": sum(1 for item in findings if item["result"] == AuditResult.INFO),
        },
        "evidence_coverage": coverage,
        "experiment_completion_rate": {
            "numerator": len(
                [experiment for experiment in approved if experiment.id in completed_experiment_ids]
            ),
            "denominator": len(approved),
            "value": completion_rate,
        }
        if completion_rate is not None
        else None,
        "source_verification": source_verification,
        "model_assisted": model_assisted,
        "model_review_note": (
            "Model review findings are advisory only and do not constitute independent "
            "scientific verification."
        ),
        "audit_type": audit_type,
    }
    record.status = status
    record.completed_at = utcnow()
    session.flush()
    record_research_event(
        session,
        research_id=research_id,
        workspace_id=workspace_id,
        event_type=EVENT_AUDIT_COMPLETED,
        stage=None,
        actor=actor,
        payload={"audit_record_id": str(record.id), "status": status.value},
    )
    if commit:
        session.commit()
        session.refresh(record)
        return _audit_read(session, record)
    session.flush()
    return _audit_read(session, record)


def list_audits(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> Page[AuditRecordRead]:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")
    _get_research(session, workspace_id, research_id)
    total = int(
        session.scalar(
            select(func.count(AuditRecord.id)).where(
                AuditRecord.workspace_id == workspace_id,
                AuditRecord.research_id == research_id,
            )
        )
        or 0
    )
    records = session.scalars(
        select(AuditRecord)
        .where(
            AuditRecord.workspace_id == workspace_id,
            AuditRecord.research_id == research_id,
        )
        .order_by(AuditRecord.started_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=[_audit_read(session, record) for record in records],
        total=total,
        limit=limit,
        offset=offset,
    )


def latest_audit(
    session: Session, *, workspace_id: uuid.UUID, research_id: uuid.UUID
) -> AuditRecord | None:
    return session.scalar(
        select(AuditRecord)
        .where(
            AuditRecord.workspace_id == workspace_id,
            AuditRecord.research_id == research_id,
        )
        .order_by(AuditRecord.started_at.desc())
    )
