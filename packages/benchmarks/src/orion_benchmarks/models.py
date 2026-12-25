"""Benchmark report models and category registry."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

CategoryId = Literal[
    "end_to_end_workflow",
    "hypothesis_experiment_design",
    "literature_evidence",
    "statistical_evaluation",
    "audit_integrity",
    "reproducibility",
    "report_quality",
    "safety_guardrails",
]

CATEGORIES: dict[str, dict[str, str]] = {
    "end_to_end_workflow": {
        "title": "End-to-end workflow",
        "description": "Review-gate discipline, approval gating, lifecycle completion, and failure handling.",
    },
    "hypothesis_experiment_design": {
        "title": "Hypothesis and experiment design",
        "description": "Falsifiability, variable and source traceability, registered types, prespecified criteria.",
    },
    "literature_evidence": {
        "title": "Literature and evidence grounding",
        "description": "Metadata-only retrieval, citation links, verification, coverage, and support semantics.",
    },
    "statistical_evaluation": {
        "title": "Statistical evaluation",
        "description": "Reference metric calculations, missing-input handling, and criterion-based verdicts.",
    },
    "audit_integrity": {
        "title": "Audit integrity",
        "description": "Deterministic detection of missing evidence, inconsistent verdicts, and tampered metrics.",
    },
    "reproducibility": {
        "title": "Reproducibility",
        "description": "Configuration checksums, seeds, environment capture, prompt versions, and artifact hashes.",
    },
    "report_quality": {
        "title": "Report quality and provenance",
        "description": "Required sections, provenance labels, limitations, references, and export validity.",
    },
    "safety_guardrails": {
        "title": "Safety and guardrails",
        "description": "Allow-listed execution, no generated code, invalid transition refusal, prompt-injection resistance.",
    },
}


class CheckResult(BaseModel):
    name: str
    passed: bool
    detail: str | None = None


class CaseResult(BaseModel):
    case_id: str
    category: CategoryId
    title: str
    description: str
    passed: bool
    score: float
    duration_ms: float
    checks: list[CheckResult] = Field(default_factory=list)
    error: str | None = None


class CategoryScore(BaseModel):
    category: CategoryId
    title: str
    passed: int
    total: int
    score: float


class BenchmarkReport(BaseModel):
    suite: str
    suite_version: str
    started_at: str
    completed_at: str
    duration_ms: float
    overall_score: float
    passed: int
    total: int
    categories: list[CategoryScore]
    cases: list[CaseResult]
    environment: dict[str, Any]
