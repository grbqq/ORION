"""Deterministic offline demo responder for the mock provider.

The responder only demonstrates ORION's workflow mechanics. Its outputs are labelled
as mock by the provider and must never be presented as real model or literature
results. It reads untrusted task inputs and produces schema-conforming drafts.
"""

from __future__ import annotations

import re
from typing import Any

from orion_core.errors import ProviderError
from orion_experiments.registry import LLM_EXPERIMENT_TYPES
from orion_providers import GenerationRequest


def _safe(value: Any, default: str = "") -> str:
    return " ".join(str(value if value is not None else default).split())


def _dicts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _planner(data: dict[str, Any]) -> dict[str, Any]:
    question = _safe(data.get("research_question"), "the research question")
    return {
        "plan_summary": (
            "Retrieve scholarly metadata, extract candidate claims with traceable source "
            "references, propose falsifiable hypotheses, and design only registered experiments."
        ),
        "search_queries": [question[:300] if len(question) >= 3 else "research question"],
        "planned_tasks": [
            "Search scholarly metadata providers.",
            "Extract candidate claims with citations.",
            "Generate falsifiable hypotheses.",
            "Design registered experiments for human review.",
        ],
        "scope_boundaries": [
            "No full-text retrieval or PDF download.",
            "No arbitrary generated code execution.",
            "Model outputs are not independent evidence.",
        ],
        "success_criteria": [
            "Every source and claim is traceable to an identifier.",
            "Every hypothesis has falsification criteria and variables.",
            "Every hypothesis verdict depends on prespecified criteria and completed runs.",
        ],
    }


def _literature_analyst(data: dict[str, Any]) -> dict[str, Any]:
    sources = _dicts(data.get("sources"))
    findings: list[dict[str, Any]] = []
    for source in sources[:3]:
        if not isinstance(source, dict):
            continue
        key = str(source.get("key", ""))
        title = _safe(source.get("title"), "Untitled source")
        abstract = _safe(source.get("abstract"))
        excerpt = None
        if abstract:
            excerpt = abstract[:320]
        statement = (
            f"The retrieved abstract for '{title[:180]}' reports content relevant to the "
            "research question; this is a candidate extraction requiring verification."
        )
        findings.append(
            {
                "statement": statement[:2000],
                "claim_type": "FINDING",
                "source_keys": [key],
                **({"evidence_excerpt": excerpt} if excerpt else {}),
                "uncertainty": (
                    "Metadata/abstract only; semantic support and full-text methods were not verified."
                ),
            }
        )
    return {
        "findings": findings,
        "overall_uncertainty": [
            "Only metadata and available abstracts were inspected.",
            "Candidate claims are model-generated and not independently verified.",
        ],
    }


def _hypotheses(data: dict[str, Any]) -> dict[str, Any]:
    draft_claims = _dicts(data.get("claims"))
    if not draft_claims:
        return {
            "hypotheses": [],
            "overall_rationale": "No candidate claims were available; no hypothesis was proposed.",
        }
    claim = draft_claims[0]
    source_keys = claim.get("source_keys") if isinstance(claim.get("source_keys"), list) else []
    statement = _safe(claim.get("statement"), "A candidate claim")
    hypothesis_statement = (
        "Under the registered test protocol, the candidate claim that "
        + statement
        + " can be compared against prespecified criteria."
    )
    return {
        "hypotheses": [
            {
                "statement": hypothesis_statement[:2000],
                "assumptions": [
                    "The recorded source metadata is accurate.",
                    "The registered experiment measures the declared outcome.",
                ],
                "expected_observations": [
                    "Prespecified metrics meet the declared thresholds under the registered protocol."
                ],
                "falsification_criteria": [
                    "At least one prespecified criterion fails or remains unavailable."
                ],
                "proposed_experiment": (
                    "Run a registered protocol under prespecified evaluation criteria and "
                    "compare the resulting metrics with the thresholds."
                ),
                "variables": [
                    {
                        "name": "outcome",
                        "role": "DEPENDENT",
                        "data_type": "metric",
                        "description": "The prespecified evaluation outcome.",
                        "operationalization": (
                            "Derived deterministically from the validated experiment run result."
                        ),
                    }
                ],
                "source_keys": source_keys[:5] if source_keys else ["S1"],
            }
        ],
        "overall_rationale": (
            "The hypothesis is an explicit, falsifiable restatement of a candidate claim; "
            "it does not assert the claim is true."
        ),
    }


def _experiment_design(data: dict[str, Any]) -> dict[str, Any]:
    hypotheses = _dicts(data.get("hypotheses"))
    usable = [item for item in hypotheses if item.get("key")]
    if not usable:
        return {
            "experiments": [],
            "rationale": "No hypotheses were available for experiment design.",
            "unsupported_hypotheses": [],
        }
    question = _safe(
        data.get("research_question"),
        "Is the candidate claim supported under controlled conditions?",
    )
    if len(question) < 10:
        question = question + " under controlled conditions"
    first = usable[0]
    return {
        "experiments": [
            {
                "hypothesis_key": str(first["key"]),
                "title": "Repeated-choice stability under fixed conditions",
                "objective": (
                    "Measure whether repeated choices for a fixed question are stable under a "
                    "registered mock protocol and prespecified criteria."
                ),
                "experiment_type": "llm_stability",
                "protocol": {
                    "design": (
                        "Ask one fixed multiple-choice question repeatedly with a fixed provider "
                        "configuration and compare responses with prespecified thresholds."
                    ),
                    "variables": ["choice"],
                    "controls": ["fixed question", "fixed choices", "fixed temperature"],
                    "evaluation_criteria": [
                        {
                            "metric": "valid_response_rate",
                            "operator": ">=",
                            "threshold": 0.9,
                            "description": "Most calls must return a valid choice.",
                        },
                        {
                            "metric": "pairwise_agreement",
                            "operator": ">=",
                            "threshold": 0.5,
                            "description": "A majority of sample pairs must agree.",
                        },
                    ],
                    "limitations": [
                        "Agreement is not correctness.",
                        "The offline demo provider returns deterministic choices and is not evidence about a real model.",
                    ],
                },
                "parameters": {
                    "question": question[:2000],
                    "choices": ["Yes", "No"],
                    "repetitions": 3,
                    "temperature": 0.0,
                    "max_tokens": 64,
                },
            }
        ],
        "rationale": (
            "A registered stability experiment can test the first hypothesis; remaining "
            "hypotheses require separate human-designed protocols."
        ),
        "unsupported_hypotheses": [str(item["key"]) for item in usable[1:] if item.get("key")],
    }


def _research_analyst(data: dict[str, Any]) -> dict[str, Any]:
    outcomes = _dicts(data.get("hypothesis_outcomes"))
    summary_parts = []
    for item in outcomes[:5]:
        if isinstance(item, dict):
            summary_parts.append(
                f"{_safe(item.get('key'), 'H?')}: {_safe(item.get('outcome'), 'not evaluated')}"
            )
    summary = (
        "The recorded hypothesis outcomes are "
        + ("; ".join(summary_parts) if summary_parts else "not available")
        + ". Analysis is limited to the registered protocols and prespecified criteria; it does "
        "not establish broader scientific claims."
    )
    return {
        "analysis_summary": summary[:8000],
        "limitations": [
            "Only registered experiment types were executed.",
            "The audit and evaluation are deterministic; model review is advisory.",
        ],
        "follow_up_questions": [
            "Would an independent replication with a larger sample reach the same outcome?"
        ],
    }


def _evidence_verifier(data: dict[str, Any]) -> dict[str, Any]:
    citations = _dicts(data.get("citations"))
    assessments = []
    for citation in citations:
        assessments.append(
            {
                "source_key": str(citation.get("source_key", "")),
                "verdict": "INCONCLUSIVE",
                "confidence": 0.5,
                "rationale": (
                    "The offline demo verifier does not perform semantic support assessment; "
                    "this advisory proposal is inconclusive."
                ),
                "excerpt": None,
            }
        )
    return {
        "assessments": assessments,
        "summary": (
            "Offline demo verifier: all source-level support proposals are inconclusive and "
            "require human judgment or a real model."
        ),
    }


def _auditor(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "summary": (
            "No advisory concern was raised by the offline demo reviewer. Deterministic checks "
            "remain the primary audit mechanism."
        ),
        "findings": [],
    }


def _report_writer(data: dict[str, Any]) -> dict[str, Any]:
    question = _safe(data.get("research_question"), "the research question")
    audit_status = _safe(data.get("audit_status"), "not available")
    outcomes = _dicts(data.get("hypothesis_outcomes"))
    outcome_text = (
        "; ".join(
            f"{_safe(item.get('key'))}: {_safe(item.get('outcome'))}"
            for item in outcomes
            if isinstance(item, dict)
        )
        or "no hypothesis outcomes"
    )
    return {
        "abstract": (
            f"This report summarizes a controlled ORION investigation of {question[:400]}. "
            f"Recorded hypothesis outcomes: {outcome_text}. The latest audit status is {audit_status}. "
            "This narrative is model-generated under the offline demo provider and does not add "
            "independent evidence; all quantitative claims are in the recorded results and limitations."
        )[:3000],
        "executive_summary": [
            f"The investigation asked: {question[:300]}",
            f"Hypothesis outcomes recorded: {outcome_text}.",
            "Model-generated narrative is advisory; deterministic metrics and the audit are the primary record.",
            f"Latest audit status: {audit_status}.",
        ],
        "conclusion": (
            "The recorded evidence supports only the specific prespecified outcomes listed above, "
            "and only within the stated limitations. Independent replication and human review remain necessary."
        ),
        "limitations": [
            "Offline demo provider output is not evidence about a real model.",
            "Only registered experiment types and recorded criteria were used.",
        ],
    }


def demo_responder(request: GenerationRequest) -> dict[str, Any]:
    metadata = request.metadata
    if metadata.get("experiment_type") in LLM_EXPERIMENT_TYPES:
        content = request.messages[-1].content if request.messages else ""
        match = re.search(r"Choices \(choose exactly one\):\s*(.+)", content, flags=re.DOTALL)
        choices = [item.strip() for item in match.group(1).split("|")] if match else []
        choices = [item for item in choices if item]
        if not choices:
            raise ProviderError(
                "The offline demo could not determine the choices.", code="demo_invalid_request"
            )
        return {"choice": choices[0]}

    role = str(metadata.get("agent_role", ""))
    data = metadata.get("agent_input")
    if not isinstance(data, dict):
        data = {}
    if role == "PLANNER":
        return _planner(data)
    if role == "LITERATURE_ANALYST":
        return _literature_analyst(data)
    if role == "HYPOTHESIS_GENERATOR":
        return _hypotheses(data)
    if role == "EXPERIMENT_DESIGNER":
        return _experiment_design(data)
    if role == "RESEARCH_ANALYST":
        return _research_analyst(data)
    if role == "AUDITOR":
        return _auditor(data)
    if role == "EVIDENCE_VERIFIER":
        return _evidence_verifier(data)
    if role == "REPORT_WRITER":
        return _report_writer(data)
    raise ProviderError(
        "The offline demo does not support this request.", code="demo_unsupported_request"
    )
