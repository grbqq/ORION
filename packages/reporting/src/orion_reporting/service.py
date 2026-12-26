"""Structured report generation and Markdown/HTML/JSON/PDF exports."""

from __future__ import annotations

import html
import io
import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import markdown as markdown_lib
import nh3
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orion_auditor.service import latest_audit
from orion_core.domain.enums import (
    ContentOrigin,
    EvaluationRunStatus,
    EvaluationScope,
    ExperimentRunStatus,
    ReportStatus,
    ResearchStage,
)
from orion_core.errors import DomainValidationError, NotFoundError
from orion_core.events import EVENT_REPORT_GENERATED
from orion_core.schemas import Page
from orion_core.time import isoformat_utc, utcnow
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import (
    AuditFinding,
    AuditRecord,
    Citation,
    Claim,
    ClaimSupportAssessment,
    EvaluationRun,
    EvidenceRecord,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
    Hypothesis,
    HypothesisSource,
    MetricDefinition,
    MetricResult,
    Report,
    ReportSection,
    Research,
    ResearchQuestion,
    Source,
)
from orion_infrastructure.execution.environment import collect_environment
from orion_reporting.schemas import ReportDetail, ReportRead, ReportSectionRead

_FONT_PATH = Path(__file__).parent / "fonts" / "DejaVuSans.ttf"
_FONT_NAME = "ORIONDejaVu"


def _txt(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=False)


def _safe_line(value: Any) -> str:
    return " ".join(str(value if value is not None else "").split())


def _origin_text(origin: ContentOrigin) -> str:
    return origin.value.replace("_", " ").title()


def _ref_key(source_id: uuid.UUID) -> str:
    return f"source:{source_id}"


def _format_metric(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _authors_text(source: Source) -> str:
    names: list[str] = []
    for item in source.authors or []:
        if isinstance(item, dict) and item.get("name"):
            names.append(str(item["name"]))
    if not names:
        return "Unknown author(s)"
    if len(names) > 5:
        return ", ".join(names[:5]) + ", et al."
    return ", ".join(names)


def _report_read(session: Session, report: Report) -> ReportRead:
    section_count = int(
        session.scalar(
            select(func.count(ReportSection.id)).where(ReportSection.report_id == report.id)
        )
        or 0
    )
    return ReportRead(
        id=report.id,
        research_id=report.research_id,
        title=report.title,
        version=report.version,
        status=report.status,
        audit_record_id=report.audit_record_id,
        generated_at=report.generated_at,
        created_at=report.created_at,
        section_count=section_count,
    )


def _report_detail(session: Session, report: Report) -> ReportDetail:
    sections = session.scalars(
        select(ReportSection)
        .where(ReportSection.report_id == report.id)
        .order_by(ReportSection.order_index.asc())
    ).all()
    base = _report_read(session, report)
    return ReportDetail(
        **base.model_dump(),
        sections=[
            ReportSectionRead(
                id=section.id,
                order_index=section.order_index,
                key=section.key,
                title=section.title,
                content_markdown=section.content_markdown,
                content_origin=section.content_origin,
                evidence_refs=list(section.evidence_refs),
                created_at=section.created_at,
            )
            for section in sections
        ],
    )


def _get_research(session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID) -> Research:
    research = session.scalar(
        select(Research).where(Research.id == research_id, Research.workspace_id == workspace_id)
    )
    if research is None:
        raise NotFoundError("Research not found.")
    return research


@dataclass(frozen=True, slots=True)
class _Context:
    research: Research
    project_title: str
    question: ResearchQuestion
    sources: list[Source]
    claims: list[Claim]
    citations: list[Citation]
    evidence: list[EvidenceRecord]
    support_assessments: list[ClaimSupportAssessment]
    hypotheses: list[Hypothesis]
    experiments: list[Experiment]
    configurations: dict[uuid.UUID, ExperimentConfiguration]
    runs: list[ExperimentRun]
    run_metrics: dict[uuid.UUID, list[tuple[MetricDefinition, MetricResult]]]
    audit: AuditRecord | None
    audit_findings: list[AuditFinding]
    reference_numbers: dict[uuid.UUID, int]


def _load_context(session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID) -> _Context:
    research = _get_research(session, workspace_id, research_id)
    from orion_infrastructure.database.models import ResearchProject

    project = session.get(ResearchProject, research.project_id)
    question = session.scalar(
        select(ResearchQuestion).where(
            ResearchQuestion.research_id == research_id,
            ResearchQuestion.workspace_id == workspace_id,
            ResearchQuestion.is_primary.is_(True),
        )
    )
    if question is None:
        raise NotFoundError("Research question not found.")
    sources = list(
        session.scalars(
            select(Source)
            .where(Source.workspace_id == workspace_id, Source.research_id == research_id)
            .order_by(Source.created_at.asc(), Source.title.asc())
        )
    )
    claims = list(
        session.scalars(
            select(Claim)
            .where(Claim.workspace_id == workspace_id, Claim.research_id == research_id)
            .order_by(Claim.created_at.asc())
        )
    )
    citations = list(
        session.scalars(
            select(Citation)
            .join(Claim, Claim.id == Citation.claim_id)
            .where(Claim.workspace_id == workspace_id, Claim.research_id == research_id)
            .order_by(Citation.created_at.asc())
        )
    )
    evidence = list(
        session.scalars(
            select(EvidenceRecord)
            .join(Claim, Claim.id == EvidenceRecord.claim_id)
            .where(Claim.workspace_id == workspace_id, Claim.research_id == research_id)
            .order_by(EvidenceRecord.created_at.asc())
        )
    )
    support_assessments = list(
        session.scalars(
            select(ClaimSupportAssessment)
            .where(
                ClaimSupportAssessment.workspace_id == workspace_id,
                ClaimSupportAssessment.research_id == research_id,
                ClaimSupportAssessment.review_status != "SUPERSEDED",
            )
            .order_by(ClaimSupportAssessment.created_at.asc())
        )
    )
    hypotheses = list(
        session.scalars(
            select(Hypothesis)
            .where(Hypothesis.workspace_id == workspace_id, Hypothesis.research_id == research_id)
            .order_by(Hypothesis.created_at.asc())
        )
    )
    experiments = list(
        session.scalars(
            select(Experiment)
            .where(Experiment.workspace_id == workspace_id, Experiment.research_id == research_id)
            .order_by(Experiment.created_at.asc())
        )
    )
    configurations: dict[uuid.UUID, ExperimentConfiguration] = {}
    for experiment in experiments:
        config = session.scalar(
            select(ExperimentConfiguration)
            .where(
                ExperimentConfiguration.experiment_id == experiment.id,
                ExperimentConfiguration.workspace_id == workspace_id,
            )
            .order_by(ExperimentConfiguration.version.desc())
        )
        if config is not None:
            configurations[experiment.id] = config
    runs = list(
        session.scalars(
            select(ExperimentRun)
            .where(
                ExperimentRun.workspace_id == workspace_id,
                ExperimentRun.research_id == research_id,
            )
            .order_by(ExperimentRun.run_number.asc())
        )
    )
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
    run_metrics: dict[uuid.UUID, list[tuple[MetricDefinition, MetricResult]]] = {}
    if latest_eval_by_run:
        rows = session.execute(
            select(MetricResult, MetricDefinition)
            .join(MetricDefinition, MetricDefinition.id == MetricResult.metric_definition_id)
            .where(
                MetricResult.evaluation_run_id.in_(
                    [item.id for item in latest_eval_by_run.values()]
                )
            )
            .order_by(MetricDefinition.name.asc())
        ).all()
        eval_to_run = {evaluation.id: run_id for run_id, evaluation in latest_eval_by_run.items()}
        for result, definition in rows:
            run_id = eval_to_run.get(result.evaluation_run_id)
            if run_id is not None:
                run_metrics.setdefault(run_id, []).append((definition, result))
    audit = latest_audit(session, workspace_id=workspace_id, research_id=research_id)
    audit_findings = (
        list(
            session.scalars(
                select(AuditFinding)
                .where(AuditFinding.audit_record_id == audit.id)
                .order_by(AuditFinding.check_id.asc())
            )
        )
        if audit is not None
        else []
    )
    reference_numbers = {source.id: index + 1 for index, source in enumerate(sources)}
    return _Context(
        research=research,
        project_title=project.title if project is not None else "Untitled project",
        question=question,
        sources=sources,
        claims=claims,
        citations=citations,
        evidence=evidence,
        support_assessments=support_assessments,
        hypotheses=hypotheses,
        experiments=experiments,
        configurations=configurations,
        runs=runs,
        run_metrics=run_metrics,
        audit=audit,
        audit_findings=audit_findings,
        reference_numbers=reference_numbers,
    )


def _hypothesis_summary(context: _Context) -> str:
    if not context.hypotheses:
        return "No hypotheses were recorded."
    parts = [f"{hypothesis.status.value}" for hypothesis in context.hypotheses]
    return ", ".join(parts)


def _build_sections(
    context: _Context,
    narrative: dict[str, Any] | None,
    hypothesis_source_ids: dict[uuid.UUID, list[uuid.UUID]],
) -> list[dict[str, Any]]:
    research = context.research
    sources = context.sources
    claims = context.claims
    citations_by_claim: dict[uuid.UUID, list[uuid.UUID]] = {}
    for citation in context.citations:
        citations_by_claim.setdefault(citation.claim_id, []).append(citation.source_id)

    sections: list[dict[str, Any]] = []
    narrative_data: dict[str, Any] = narrative if isinstance(narrative, dict) else {}
    use_narrative = bool(narrative_data)

    if use_narrative and narrative_data.get("abstract"):
        abstract = _safe_line(narrative_data["abstract"])
        abstract_origin = ContentOrigin.MODEL_GENERATED
    else:
        outcomes = _hypothesis_summary(context)
        completed_runs = len(
            [run for run in context.runs if run.status == ExperimentRunStatus.COMPLETED]
        )
        abstract = (
            f"This report documents an ORION research investigation of the question "
            f"'{_safe_line(context.question.question)}'. It records {len(sources)} source(s), {len(context.hypotheses)} "
            f"hypothesis/hypotheses, {len(context.experiments)} experiment(s), "
            f"{completed_runs} completed run(s), and "
            f"{'an audit' if context.audit is not None else 'no audit'}. "
            f"Hypothesis status: {outcomes}. This report is an account of the recorded process and "
            "does not claim more than the recorded evidence supports."
        )
        abstract_origin = ContentOrigin.SYSTEM_GENERATED
    sections.append(
        {
            "key": "abstract",
            "title": "Abstract",
            "content_markdown": abstract,
            "content_origin": abstract_origin,
            "evidence_refs": [],
        }
    )

    if use_narrative and narrative_data.get("executive_summary"):
        bullets = "\n".join(f"- {_safe_line(item)}" for item in narrative_data["executive_summary"])
        exec_origin = ContentOrigin.MODEL_GENERATED
    else:
        bullet_items = [
            f"Research question: {context.question.question}",
            f"Project: {context.project_title}",
            f"Sources recorded: {len(sources)}; claims recorded: {len(claims)}",
            f"Hypotheses: {len(context.hypotheses)} ({_hypothesis_summary(context)})",
            f"Experiments: {len(context.experiments)}; completed runs: "
            f"{len([run for run in context.runs if run.status == ExperimentRunStatus.COMPLETED])}",
            f"Latest audit: {context.audit.status.value if context.audit else 'none'}",
            "Limitations and unverified claim support are stated in the Limitations and Evidence Assessment sections.",
        ]
        bullets = "\n".join(f"- {_safe_line(item)}" for item in bullet_items)
        exec_origin = ContentOrigin.SYSTEM_GENERATED
    sections.append(
        {
            "key": "executive_summary",
            "title": "Executive Summary",
            "content_markdown": bullets,
            "content_origin": exec_origin,
            "evidence_refs": [],
        }
    )

    question_lines = [f"**Research question:** {_safe_line(context.question.question)}", ""]
    if context.question.objectives:
        question_lines.append("**Objectives:**")
        question_lines.extend(f"- {_safe_line(item)}" for item in context.question.objectives)
    else:
        question_lines.append("No objectives were recorded.")
    question_lines.extend(
        [
            "",
            f"**Recorded status:** {research.status.value} (stage {research.stage.value})",
            f"**Project:** {context.project_title}",
        ]
    )
    sections.append(
        {
            "key": "research_question",
            "title": "Research Question",
            "content_markdown": "\n".join(question_lines),
            "content_origin": ContentOrigin.SYSTEM_GENERATED,
            "evidence_refs": [],
        }
    )

    methodology = (
        "ORION follows a recorded workflow: planning, literature metadata discovery and analysis, "
        "hypothesis generation, controlled experiment design and human approval, registered experiment "
        "execution, deterministic evaluation, an audit, and reporting. Scholarly metadata was retrieved "
        "from external providers; only metadata and available abstracts were used, not full texts. "
        "Experiment types are limited to explicitly registered implementations; no model-generated code "
        "was executed. Hypothesis outcomes are derived only from prespecified criteria applied to completed "
        "runs; model review, when present, is advisory. The audit combines deterministic checks with "
        "optional model review, whose findings are labelled separately."
    )
    sections.append(
        {
            "key": "methodology",
            "title": "Methodology",
            "content_markdown": methodology,
            "content_origin": ContentOrigin.SYSTEM_GENERATED,
            "evidence_refs": [],
        }
    )

    literature_lines: list[str] = []
    if not sources:
        literature_lines.append("No external sources were recorded for this research.")
    else:
        literature_lines.append(
            f"{len(sources)} source metadata record(s) were retrieved. The claims below are "
            "model-extracted candidates unless marked otherwise; citation links indicate a recorded "
            "relationship, not verified semantic support. Metadata verification is reported in the "
            "Evidence Assessment section."
        )
        literature_lines.append("")
        for claim in claims:
            refs = [
                context.reference_numbers[source_id]
                for source_id in citations_by_claim.get(claim.id, [])
                if source_id in context.reference_numbers
            ]
            ref_text = ", ".join(f"[{number}]" for number in refs) if refs else "no citation"
            literature_lines.append(
                f"- **{claim.claim_type.value}** ({claim.origin.value}; support: {claim.support_status.value}): "
                f"{_safe_line(claim.statement)} ({ref_text})"
            )
        if not claims:
            literature_lines.append("No claims were extracted from the retrieved sources.")
        unverified = [
            source for source in sources if source.verification_status.value != "METADATA_VERIFIED"
        ]
        if unverified:
            literature_lines.append("")
            literature_lines.append(
                f"{len(unverified)} of {len(sources)} source metadata record(s) are not metadata-verified."
            )
    sections.append(
        {
            "key": "literature_review",
            "title": "Literature Review",
            "content_markdown": "\n".join(literature_lines),
            "content_origin": ContentOrigin.MIXED,
            "evidence_refs": [{"type": "source", "id": str(source.id)} for source in sources],
        }
    )

    hypothesis_lines: list[str] = []
    if not context.hypotheses:
        hypothesis_lines.append("No hypotheses were recorded.")
    else:
        for hypothesis in context.hypotheses:
            hypothesis_lines.append(f"### Hypothesis — {hypothesis.status.value}")
            hypothesis_lines.append(_safe_line(hypothesis.statement))
            hypothesis_lines.append("")
            if hypothesis.falsification_criteria:
                hypothesis_lines.append("**Falsification criteria:**")
                hypothesis_lines.extend(
                    f"- {_safe_line(item)}" for item in hypothesis.falsification_criteria
                )
            if hypothesis.expected_observations:
                hypothesis_lines.append("**Expected observations:**")
                hypothesis_lines.extend(
                    f"- {_safe_line(item)}" for item in hypothesis.expected_observations
                )
            source_links = [
                source_id
                for source_id in hypothesis_source_ids.get(hypothesis.id, [])
                if source_id in context.reference_numbers
            ]
            if source_links:
                hypothesis_lines.append(
                    "**Supporting source references:** "
                    + ", ".join(
                        f"[{context.reference_numbers[source_id]}]" for source_id in source_links
                    )
                )
            hypothesis_lines.append("")
    sections.append(
        {
            "key": "hypotheses",
            "title": "Hypotheses",
            "content_markdown": "\n".join(hypothesis_lines).strip()
            or "No hypotheses were recorded.",
            "content_origin": ContentOrigin.SYSTEM_GENERATED,
            "evidence_refs": [
                {"type": "hypothesis", "id": str(hypothesis.id)}
                for hypothesis in context.hypotheses
            ],
        }
    )

    design_lines: list[str] = []
    if not context.experiments:
        design_lines.append("No experiments were designed or approved for this research.")
    for experiment in context.experiments:
        config = context.configurations.get(experiment.id)
        design_lines.append(f"### {experiment.title} ({experiment.experiment_type})")
        design_lines.append(f"- Status: {experiment.status.value}")
        design_lines.append(f"- Objective: {_safe_line(experiment.objective)}")
        design_lines.append(
            f"- Protocol design: {_safe_line(experiment.protocol.get('design', ''))}"
        )
        design_lines.append(f"- Hypothesis ID: {experiment.hypothesis_id}")
        if experiment.approved_at:
            design_lines.append(f"- Approved at: {isoformat_utc(experiment.approved_at)}")
        if experiment.rejection_reason:
            design_lines.append(f"- Rejection reason: {_safe_line(experiment.rejection_reason)}")
        if config is not None:
            design_lines.append(
                f"- Configuration: version {config.version}, checksum {config.checksum}"
            )
            for criterion in config.evaluation_criteria:
                design_lines.append(
                    f"- Prespecified criterion: {criterion.get('metric')} {criterion.get('operator')} "
                    f"{criterion.get('threshold')}"
                )
        if experiment.dataset_id:
            design_lines.append(f"- Dataset ID: {experiment.dataset_id}")
        design_lines.append("")
    sections.append(
        {
            "key": "experiment_design",
            "title": "Experiment Design",
            "content_markdown": "\n".join(design_lines).strip()
            or "No experiments were designed or approved for this research.",
            "content_origin": ContentOrigin.SYSTEM_GENERATED,
            "evidence_refs": [
                {"type": "experiment", "id": str(experiment.id)}
                for experiment in context.experiments
            ],
        }
    )

    result_lines: list[str] = []
    if not context.runs:
        result_lines.append(
            "No experiment runs were executed; no experimental results are reported."
        )
    for run in context.runs:
        run_experiment = next(
            (item for item in context.experiments if item.id == run.experiment_id), None
        )
        experiment_type = (
            run_experiment.experiment_type if run_experiment is not None else "unknown"
        )
        result_lines.append(
            f"### Run {run.run_number} — {run_experiment.title if run_experiment else run.experiment_id}"
        )
        result_lines.append(f"- Status: {run.status.value}")
        if run.provider and run.model_id:
            result_lines.append(f"- Provider/model: {run.provider} / {run.model_id}")
        if run.seed is not None:
            result_lines.append(f"- Seed (recorded): {run.seed}")
        if run.error:
            result_lines.append(f"- Error: {_safe_line(run.error)}")
        if run.status == ExperimentRunStatus.COMPLETED and isinstance(run.result, dict):
            if experiment_type == "llm_stability":
                result_lines.append(
                    f"- Valid samples: {run.result.get('valid')} / {run.result.get('attempted')}; "
                    f"repetitions: {run.result.get('repetitions')}"
                )
            elif experiment_type == "llm_condition_replication":
                result_lines.append(
                    f"- Valid samples: {run.result.get('valid')} / {run.result.get('attempted')}; "
                    f"conditions: {run.result.get('condition_count')}; "
                    f"repetitions per condition: {run.result.get('repetitions')}; "
                    f"temperatures: {run.result.get('temperatures')}"
                )
            elif experiment_type == "dataset_classification":
                result_lines.append(
                    f"- Dataset: {_safe_line(run.result.get('dataset_name'))} "
                    f"v{_safe_line(run.result.get('dataset_version'))}; "
                    f"test samples: {run.result.get('n_test')}; train samples: {run.result.get('n_train')}; "
                    f"rows dropped: {run.result.get('rows_dropped', 0)}"
                )
            elif experiment_type == "dataset_classification_cv":
                result_lines.append(
                    f"- Dataset: {_safe_line(run.result.get('dataset_name'))} "
                    f"v{_safe_line(run.result.get('dataset_version'))}; "
                    f"seeds: {run.result.get('seeds')}; folds: {run.result.get('n_splits')}; "
                    f"out-of-fold predictions: {run.result.get('n_oof_predictions')}; "
                    f"rows dropped: {run.result.get('rows_dropped', 0)}"
                )
        result_lines.append("")
    sections.append(
        {
            "key": "experiment_results",
            "title": "Experiment Results",
            "content_markdown": "\n".join(result_lines).strip(),
            "content_origin": ContentOrigin.EXPERIMENT_OBSERVED,
            "evidence_refs": [
                {"type": "experiment_run", "id": str(run.id)} for run in context.runs
            ],
        }
    )

    stats_lines: list[str] = []
    if not context.run_metrics:
        stats_lines.append(
            "No metrics were calculated. Metrics require completed runs with valid inputs; missing "
            "inputs are not imputed or replaced with zero."
        )
    for run in context.runs:
        metrics = context.run_metrics.get(run.id, [])
        if not metrics:
            continue
        run_experiment = next(
            (item for item in context.experiments if item.id == run.experiment_id), None
        )
        stats_lines.append(
            f"### Run {run.run_number} — {run_experiment.title if run_experiment else run.experiment_id}"
        )
        for definition, result in metrics:
            details = (
                f" (numerator {result.numerator:g}, denominator {result.denominator:g})"
                if result.numerator is not None and result.denominator is not None
                else ""
            )
            stats_lines.append(
                f"- **{definition.name}** = {_format_metric(result.value)} {definition.unit}{details}"
            )
            stats_lines.append(f"  - Definition: {_safe_line(definition.description)}")
            stats_lines.append(f"  - Limitations: {_safe_line(definition.limitations)}")
        stats_lines.append("")
    if context.audit is not None:
        summary = context.audit.summary
        coverage = summary.get("evidence_coverage") if isinstance(summary, dict) else None
        if isinstance(coverage, dict):
            stats_lines.append(
                f"- **evidence_coverage** = {_format_metric(float(coverage['value']))} "
                f"(numerator {coverage['numerator']}, denominator {coverage['denominator']}) — "
                "claims with a qualifying metadata-verified citation over evidence-requiring claims."
            )
        completion = (
            summary.get("experiment_completion_rate") if isinstance(summary, dict) else None
        )
        if isinstance(completion, dict) and completion.get("value") is not None:
            stats_lines.append(
                f"- **experiment_completion_rate** = {_format_metric(float(completion['value']))} "
                f"(numerator {completion['numerator']}, denominator {completion['denominator']})"
            )
    sections.append(
        {
            "key": "statistical_analysis",
            "title": "Statistical Analysis",
            "content_markdown": "\n".join(stats_lines).strip(),
            "content_origin": ContentOrigin.STATISTICAL_RESULT,
            "evidence_refs": [
                {"type": "experiment_run", "id": str(run.id)} for run in context.runs
            ],
        }
    )

    coverage_value = None
    if context.audit is not None and isinstance(context.audit.summary, dict):
        coverage = context.audit.summary.get("evidence_coverage")
        if isinstance(coverage, dict):
            coverage_value = coverage
    evidence_lines = [
        f"- Sources recorded: {len(sources)}",
        f"- Sources metadata-verified: {len([s for s in sources if s.verification_status.value == 'METADATA_VERIFIED'])}",
        f"- Citations recorded: {len(context.citations)}; metadata-verified: "
        f"{len([c for c in context.citations if c.verification_status.value == 'METADATA_VERIFIED'])}",
        f"- Claims requiring evidence: {len([c for c in claims if c.evidence_required])}",
    ]
    if coverage_value is not None:
        evidence_lines.append(
            f"- Evidence coverage: {_format_metric(float(coverage_value['value']))} "
            f"({coverage_value['numerator']}/{coverage_value['denominator']})"
        )
    else:
        evidence_lines.append(
            "- Evidence coverage: not calculated (no evidence-requiring claims or no audit)."
        )
    if context.support_assessments:
        status_counts: dict[str, int] = {}
        verdict_counts: dict[str, int] = {}
        for assessment in context.support_assessments:
            status_counts[assessment.review_status.value] = (
                status_counts.get(assessment.review_status.value, 0) + 1
            )
            verdict_counts[assessment.verdict.value] = (
                verdict_counts.get(assessment.verdict.value, 0) + 1
            )
        evidence_lines.append(
            f"- Semantic support assessments: {len(context.support_assessments)} active "
            f"(review status: {status_counts}; verdicts: {verdict_counts})"
        )
        evidence_lines.append(
            "- Model-generated support assessments are advisory until accepted by a human; "
            "accepting an assessment does not rewrite the claim's support_status."
        )
    else:
        evidence_lines.append(
            "- Semantic support assessments: none recorded; source-level support has not "
            "been evaluated by the evidence verifier."
        )
    evidence_lines.append(
        "- Automated verification checks metadata existence and record integrity. It does not "
        "by itself establish that a source semantically supports a claim; claims labelled "
        "EVIDENCE_LINKED remain unverified and may require human review."
    )
    sections.append(
        {
            "key": "evidence_assessment",
            "title": "Evidence Assessment",
            "content_markdown": "\n".join(evidence_lines),
            "content_origin": ContentOrigin.MIXED,
            "evidence_refs": [{"type": "claim", "id": str(claim.id)} for claim in claims],
        }
    )

    if context.audit is None:
        audit_lines = ["No audit record exists for this research at the time of report generation."]
    else:
        audit_lines = [
            f"**Audit status:** {context.audit.status.value}",
            f"**Audit type:** {context.audit.audit_type}",
            f"**Model-assisted advisory included:** {'yes' if context.audit.model_assisted else 'no'}",
            f"**Completed at:** {isoformat_utc(context.audit.completed_at) if context.audit.completed_at else 'not recorded'}",
            "",
        ]
        if context.audit_findings:
            for finding in context.audit_findings:
                audit_lines.append(
                    f"- `{finding.check_id}` **{finding.result.value}** ({finding.severity.value}; "
                    f"{finding.verification_method.value}): {_safe_line(finding.message)}"
                )
        else:
            audit_lines.append("No findings were recorded by the audit.")
    sections.append(
        {
            "key": "audit_findings",
            "title": "Audit Findings",
            "content_markdown": "\n".join(audit_lines),
            "content_origin": ContentOrigin.MIXED,
            "evidence_refs": (
                [{"type": "audit", "id": str(context.audit.id)}]
                if context.audit is not None
                else []
            ),
        }
    )

    limitation_lines = [
        "- External scholarly sources are represented by metadata and, where available, abstracts. "
        "No full-text verification is implied, and an abstract cannot establish the full paper's conclusions.",
        "- Automated checks verify metadata existence/integrity and deterministic calculations; "
        "semantic claim support is not automatically established. Claims marked EVIDENCE_LINKED may require human review.",
        "- Source-level support assessments produced by a model remain PROPOSED until a human "
        "accepts or rejects them; accepted assessments are separate records and do not rewrite "
        "claim.support_status or replace experiment outcomes.",
        "- External model providers may be nondeterministic even with fixed parameters. Requested seeds "
        "were recorded where applicable; the current DeepSeek API does not expose a seed parameter.",
        "- Registered experiment types, small samples, synthetic or small datasets, and single "
        "train/test splits limit generalisability. Agreement is not correctness, and held-out test "
        "accuracy is not a broad claim about deployment.",
        "- Model-review findings, when present, are advisory only and do not constitute independent "
        "scientific verification.",
    ]
    if not context.experiments:
        limitation_lines.append(
            "- No experiments were proposed or executed, so hypotheses could not be tested experimentally."
        )
    if any(run.provider == "mock" for run in context.runs):
        limitation_lines.append(
            "- One or more experiment runs used the offline mock provider; their outcomes do not "
            "describe the behaviour of a real model."
        )
    if use_narrative:
        limitation_lines.append(
            "- Parts of the Abstract, Executive Summary, Limitations, and Conclusion include "
            "model-generated text, which is labelled and may contain errors."
        )
    if use_narrative and narrative_data.get("limitations"):
        limitation_lines.append("")
        limitation_lines.append(
            "**Model-stated limitations (model-generated, not independently verified):**"
        )
        limitation_lines.extend(f"- {_safe_line(item)}" for item in narrative_data["limitations"])
    sections.append(
        {
            "key": "limitations",
            "title": "Limitations",
            "content_markdown": "\n".join(limitation_lines),
            "content_origin": ContentOrigin.MIXED
            if use_narrative
            else ContentOrigin.SYSTEM_GENERATED,
            "evidence_refs": [],
        }
    )

    if use_narrative and narrative_data.get("conclusion"):
        conclusion = _safe_line(narrative_data["conclusion"])
        conclusion_origin = ContentOrigin.MODEL_GENERATED
    else:
        conclusion = (
            "The recorded hypothesis outcomes are: "
            + (
                "; ".join(
                    f"{_safe_line(hypothesis.statement)} — {hypothesis.status.value}"
                    for hypothesis in context.hypotheses
                )
                if context.hypotheses
                else "no hypotheses were recorded"
            )
            + ". The latest audit status is "
            + (context.audit.status.value if context.audit is not None else "not available")
            + ". These conclusions are bounded by the stated limitations and by the evidence recorded "
            "in this report."
        )
        conclusion_origin = ContentOrigin.SYSTEM_GENERATED
    sections.append(
        {
            "key": "conclusion",
            "title": "Conclusion",
            "content_markdown": conclusion,
            "content_origin": conclusion_origin,
            "evidence_refs": [],
        }
    )

    reference_lines: list[str] = []
    if not sources:
        reference_lines.append("No references were recorded.")
    for source in sources:
        number = context.reference_numbers[source.id]
        identifier = source.doi or source.openalex_id or source.crossref_id or "no identifier"
        link = source.url or (f"https://doi.org/{source.doi}" if source.doi else "")
        reference_lines.append(
            f"[{number}] {_safe_line(_authors_text(source))} ({source.publication_year or 'n.d.'}). "
            f"{_safe_line(source.title)}. {_safe_line(source.venue or 'Unknown venue')}. "
            f"{_safe_line(identifier)}. {_safe_line(link)}. "
            f"[Metadata retrieved {isoformat_utc(source.retrieved_at)}; verification: {source.verification_status.value}]"
        )
    sections.append(
        {
            "key": "references",
            "title": "References",
            "content_markdown": "\n".join(reference_lines),
            "content_origin": ContentOrigin.SOURCE_BASED,
            "evidence_refs": [{"type": "source", "id": str(source.id)} for source in sources],
        }
    )

    env = collect_environment()
    repro_lines = [
        f"- ORION version: {env.get('orion_version')}; git commit: {env.get('git_commit') or 'unknown'}",
        f"- Python/platform: {env.get('python_version')} / {env.get('platform')}",
        f"- Report generated: {isoformat_utc(utcnow())}",
        f"- Research status at generation: {research.status.value}; stage: {research.stage.value}",
    ]
    provider_config = None
    if context.runs:
        provider_config = context.runs[0].provider
    for run in context.runs:
        repro_lines.append(
            f"- Run {run.run_number} ({run.id}): provider={run.provider or 'n/a'}, model={run.model_id or 'n/a'}, "
            f"seed={run.seed}, config={run.configuration_id}, app={run.app_version}, git={run.git_commit or 'unknown'}, "
            f"started={isoformat_utc(run.started_at) if run.started_at else 'n/a'}, "
            f"completed={isoformat_utc(run.completed_at) if run.completed_at else 'n/a'}"
        )
        if run.prompt_template_versions:
            repro_lines.append(
                f"  - Prompt template versions: {json.dumps(run.prompt_template_versions, sort_keys=True)}"
            )
    if context.experiments:
        for experiment in context.experiments:
            config = context.configurations.get(experiment.id)
            if config is not None:
                repro_lines.append(
                    f"- Experiment {experiment.id}: configuration version {config.version}, checksum {config.checksum}"
                )
    for run in context.runs:
        if run.result and isinstance(run.result, dict) and run.result.get("dataset_checksum"):
            repro_lines.append(
                f"- Run {run.run_number} dataset checksum: {run.result.get('dataset_checksum')}"
            )
    if provider_config:
        repro_lines.append(f"- Model provider used in runs: {provider_config}")
    repro_lines.append(
        "- No provider credentials are included in this report. Reproducibility records do not "
        "guarantee deterministic outcomes for external model providers."
    )
    sections.append(
        {
            "key": "reproducibility_information",
            "title": "Reproducibility Information",
            "content_markdown": "\n".join(repro_lines),
            "content_origin": ContentOrigin.SYSTEM_GENERATED,
            "evidence_refs": [],
        }
    )
    return sections


def generate_report(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    narrative: dict[str, Any] | None = None,
    actor: str = "system",
    commit: bool = True,
) -> ReportDetail:
    context = _load_context(session, workspace_id, research_id)
    hypothesis_source_ids: dict[uuid.UUID, list[uuid.UUID]] = {}
    for hypothesis in context.hypotheses:
        hypothesis_source_ids[hypothesis.id] = list(
            session.scalars(
                select(HypothesisSource.source_id).where(
                    HypothesisSource.workspace_id == workspace_id,
                    HypothesisSource.hypothesis_id == hypothesis.id,
                )
            )
        )
    latest_version = int(
        session.scalar(
            select(func.coalesce(func.max(Report.version), 0)).where(
                Report.research_id == research_id,
                Report.workspace_id == workspace_id,
            )
        )
        or 0
    )
    report = Report(
        workspace_id=workspace_id,
        research_id=research_id,
        title=context.research.title,
        version=latest_version + 1,
        status=ReportStatus.FINAL if context.audit is not None else ReportStatus.DRAFT,
        audit_record_id=context.audit.id if context.audit is not None else None,
        generated_at=utcnow(),
    )
    session.add(report)
    session.flush()
    sections = _build_sections(context, narrative, hypothesis_source_ids)
    for order, section in enumerate(sections):
        session.add(
            ReportSection(
                report_id=report.id,
                order_index=order,
                key=section["key"],
                title=section["title"],
                content_markdown=section["content_markdown"],
                content_origin=section["content_origin"],
                evidence_refs=section["evidence_refs"],
            )
        )
    record_research_event(
        session,
        research_id=research_id,
        workspace_id=workspace_id,
        event_type=EVENT_REPORT_GENERATED,
        stage=ResearchStage.REPORTING,
        actor=actor,
        payload={
            "report_id": str(report.id),
            "version": report.version,
            "status": report.status.value,
        },
    )
    session.flush()
    if commit:
        session.commit()
        session.refresh(report)
        return _report_detail(session, report)
    return _report_detail(session, report)


def get_report(session: Session, *, workspace_id: uuid.UUID, report_id: uuid.UUID) -> ReportDetail:
    report = session.scalar(
        select(Report).where(Report.id == report_id, Report.workspace_id == workspace_id)
    )
    if report is None:
        raise NotFoundError("Report not found.")
    return _report_detail(session, report)


def list_reports(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> Page[ReportRead]:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")
    _get_research(session, workspace_id, research_id)
    filters: list[Any] = [
        Report.workspace_id == workspace_id,
        Report.research_id == research_id,
    ]
    total = int(session.scalar(select(func.count(Report.id)).where(*filters)) or 0)
    rows = session.scalars(
        select(Report).where(*filters).order_by(Report.version.desc()).limit(limit).offset(offset)
    ).all()
    return Page(
        items=[_report_read(session, report) for report in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def _register_pdf_font() -> str:
    try:
        if _FONT_PATH.is_file():
            if _FONT_NAME not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(_FONT_NAME, str(_FONT_PATH)))
            return _FONT_NAME
    except Exception:
        pass
    return "Helvetica"


def _pdf_bytes(detail: ReportDetail) -> bytes:
    font = _register_pdf_font()
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=detail.title,
        author="ORION",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "OrionTitle", parent=styles["Title"], fontName=font, fontSize=18, leading=22, spaceAfter=10
    )
    heading_style = ParagraphStyle(
        "OrionHeading",
        parent=styles["Heading2"],
        fontName=font,
        fontSize=12.5,
        leading=16,
        spaceBefore=12,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "OrionBody", parent=styles["BodyText"], fontName=font, fontSize=9, leading=13, spaceAfter=4
    )
    meta_style = ParagraphStyle(
        "OrionMeta", parent=body_style, textColor="#555555", fontSize=8.5, leading=11
    )
    story: list[Any] = [
        Paragraph(xml_escape(detail.title), title_style),
        Paragraph(
            xml_escape(
                f"ORION research report — version {detail.version} — status {detail.status.value} — "
                f"generated {isoformat_utc(detail.generated_at) if detail.generated_at else 'n/a'}"
            ),
            meta_style,
        ),
        Spacer(1, 8),
    ]
    for section in detail.sections:
        story.append(
            Paragraph(
                xml_escape(f"{section.title} [{_origin_text(section.content_origin)}]"),
                heading_style,
            )
        )
        converted = markdown_lib.markdown(section.content_markdown)
        sanitized = nh3.clean(converted, url_schemes={"http", "https", "mailto"})
        plain = html.unescape(re.sub(r"<[^>]+>", "", sanitized))
        for line in plain.splitlines():
            stripped = line.strip()
            if not stripped:
                story.append(Spacer(1, 3))
                continue
            if stripped.startswith("- "):
                stripped = f"• {stripped[2:]}"
            story.append(Paragraph(xml_escape(stripped), body_style))
        story.append(Spacer(1, 5))
    document.build(story)
    return buffer.getvalue()


def _markdown_export(detail: ReportDetail) -> bytes:
    lines = [
        f"# {detail.title}",
        "",
        f"_ORION research report — version {detail.version} — status {detail.status.value}_",
        "",
        "> Provenance labels: content origins are recorded per section. Model-generated text is "
        "not independently verified; source-based text retains bibliographic provenance; "
        "experiment observations and statistical results are distinguished from prose.",
        "",
    ]
    for section in detail.sections:
        lines.extend(
            [
                f"## {section.title}",
                "",
                f"*Provenance: {_origin_text(section.content_origin)}*",
                "",
                section.content_markdown,
                "",
            ]
        )
    return "\n".join(lines).encode("utf-8")


def _html_export(detail: ReportDetail) -> bytes:
    bodies: list[str] = []
    for section in detail.sections:
        converted = markdown_lib.markdown(
            section.content_markdown, extensions=["tables", "fenced_code"]
        )
        sanitized = nh3.clean(converted, url_schemes={"http", "https", "mailto"})
        bodies.append(
            f'<section class="report-section"><h2>{html.escape(section.title)}</h2>'
            f'<p class="origin origin-{html.escape(section.content_origin.value.lower())}">'
            f"Provenance: {html.escape(_origin_text(section.content_origin))}</p>"
            f"{sanitized}</section>"
        )
    document = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(detail.title)}</title>
<style>
  :root {{ color-scheme: light; }}
  body {{ font-family: Georgia, 'Times New Roman', serif; max-width: 820px; margin: 2.5rem auto; padding: 0 1.2rem; color: #1c2430; line-height: 1.55; }}
  h1 {{ font-size: 2rem; line-height: 1.2; margin-bottom: .25rem; }}
  h2 {{ font-size: 1.25rem; margin-top: 2rem; border-top: 1px solid #d9dee5; padding-top: 1rem; }}
  .meta {{ color: #5a6675; font-size: .9rem; }}
  .origin {{ display: inline-block; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .72rem; letter-spacing: .04em; text-transform: uppercase; background: #f1f4f7; border: 1px solid #d9dee5; border-radius: 999px; padding: .15rem .55rem; color: #354255; }}
  code, pre {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .88em; }}
  pre {{ background: #f6f8fa; padding: .8rem; overflow-x: auto; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ border: 1px solid #d9dee5; padding: .35rem .5rem; text-align: left; }}
  blockquote {{ margin-left: 0; padding-left: 1rem; border-left: 3px solid #d9dee5; color: #465365; }}
</style>
</head>
<body>
<h1>{html.escape(detail.title)}</h1>
<p class="meta">ORION research report — version {detail.version} — status {html.escape(detail.status.value)} — generated {html.escape(isoformat_utc(detail.generated_at) if detail.generated_at else "n/a")}</p>
{"".join(bodies)}
</body>
</html>
"""
    return document.encode("utf-8")


def export_report(
    session: Session, *, workspace_id: uuid.UUID, report_id: uuid.UUID, format: str
) -> tuple[str, str, bytes]:
    detail = get_report(session, workspace_id=workspace_id, report_id=report_id)
    normalized = format.strip().lower()
    if normalized in {"md", "markdown"}:
        return (
            f"orion-report-v{detail.version}.md",
            "text/markdown; charset=utf-8",
            _markdown_export(detail),
        )
    if normalized == "html":
        return (
            f"orion-report-v{detail.version}.html",
            "text/html; charset=utf-8",
            _html_export(detail),
        )
    if normalized == "json":
        payload = detail.model_dump(mode="json")
        return (
            f"orion-report-v{detail.version}.json",
            "application/json",
            json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        )
    if normalized == "pdf":
        return f"orion-report-v{detail.version}.pdf", "application/pdf", _pdf_bytes(detail)
    raise DomainValidationError("format must be one of markdown, html, json, or pdf.")
