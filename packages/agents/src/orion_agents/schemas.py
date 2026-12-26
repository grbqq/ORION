"""Validated structured outputs for ORION's logical agent roles.

These models are the contract between a provider response and persisted research
objects. Models may only reference keys supplied by the orchestrator; the
orchestrator resolves and validates those keys before creating database rows.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from orion_core.domain.enums import (
    AuditSeverity,
    ClaimType,
    VariableRole,
)

CriterionMetric = Literal[
    "valid_response_rate",
    "pairwise_agreement",
    "modal_choice_share",
    "within_condition_agreement",
    "between_condition_agreement",
    "condition_majority_consensus",
    "accuracy",
    "precision_macro",
    "recall_macro",
    "f1_macro",
]
CriterionOperator = Literal[">=", "<=", ">", "<", "==", "!="]
ExperimentTypeName = Literal[
    "llm_stability",
    "llm_condition_replication",
    "dataset_classification",
    "dataset_classification_cv",
]

_SOURCE_KEY_PATTERN = r"^S\d+$"
_HYPOTHESIS_KEY_PATTERN = r"^H\d+$"
_DATASET_KEY_PATTERN = r"^D\d+$"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _non_blank(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be blank")
    return stripped


class PlannerOutput(_StrictModel):
    plan_summary: str = Field(min_length=10, max_length=4_000)
    search_queries: list[str] = Field(min_length=1, max_length=3)
    planned_tasks: list[str] = Field(min_length=1, max_length=8)
    scope_boundaries: list[str] = Field(default_factory=list, max_length=10)
    success_criteria: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("search_queries", "planned_tasks", "scope_boundaries", "success_criteria")
    @classmethod
    def _clean_list(cls, values: list[str]) -> list[str]:
        cleaned = []
        for item in values:
            stripped = item.strip()
            if stripped:
                cleaned.append(stripped[:500])
        return cleaned

    @field_validator("search_queries")
    @classmethod
    def _queries_not_empty(cls, values: list[str]) -> list[str]:
        if not values:
            raise ValueError("at least one non-blank search query is required")
        return values


class LiteratureFinding(_StrictModel):
    statement: str = Field(min_length=10, max_length=2_000)
    claim_type: ClaimType = ClaimType.FINDING
    source_keys: list[str] = Field(min_length=1, max_length=5)
    evidence_excerpt: str | None = Field(default=None, max_length=2_000)
    uncertainty: str | None = Field(default=None, max_length=1_000)

    @field_validator("source_keys")
    @classmethod
    def _validate_source_keys(cls, values: list[str]) -> list[str]:
        import re

        cleaned: list[str] = []
        for value in values:
            if not re.fullmatch(_SOURCE_KEY_PATTERN, value.strip()):
                raise ValueError("source_keys must use keys like S1, S2")
            if value.strip() not in cleaned:
                cleaned.append(value.strip())
        if not cleaned:
            raise ValueError("at least one source key is required")
        return cleaned


class LiteratureAnalystOutput(_StrictModel):
    findings: list[LiteratureFinding] = Field(default_factory=list, max_length=8)
    overall_uncertainty: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("overall_uncertainty")
    @classmethod
    def _clean_uncertainty(cls, values: list[str]) -> list[str]:
        return [item.strip()[:1_000] for item in values if item.strip()]


class HypothesisVariableDraft(_StrictModel):
    name: str = Field(min_length=1, max_length=160)
    role: VariableRole
    data_type: str = Field(min_length=1, max_length=60)
    description: str = Field(min_length=1, max_length=1_000)
    operationalization: str = Field(min_length=1, max_length=1_000)


class HypothesisDraft(_StrictModel):
    statement: str = Field(min_length=20, max_length=2_000)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    expected_observations: list[str] = Field(min_length=1, max_length=10)
    falsification_criteria: list[str] = Field(min_length=1, max_length=10)
    proposed_experiment: str = Field(min_length=10, max_length=2_000)
    variables: list[HypothesisVariableDraft] = Field(min_length=1, max_length=10)
    source_keys: list[str] = Field(min_length=1, max_length=5)

    @field_validator("source_keys")
    @classmethod
    def _validate_keys(cls, values: list[str]) -> list[str]:
        import re

        cleaned: list[str] = []
        for value in values:
            candidate = value.strip()
            if not re.fullmatch(_SOURCE_KEY_PATTERN, candidate):
                raise ValueError("source_keys must use keys like S1, S2")
            if candidate not in cleaned:
                cleaned.append(candidate)
        if not cleaned:
            raise ValueError("at least one source key is required")
        return cleaned


class HypothesesOutput(_StrictModel):
    hypotheses: list[HypothesisDraft] = Field(default_factory=list, max_length=3)
    overall_rationale: str = Field(min_length=1, max_length=2_000)


class EvaluationCriterion(_StrictModel):
    metric: CriterionMetric
    operator: CriterionOperator
    threshold: float = Field(ge=0.0, le=1.0)
    description: str | None = Field(default=None, max_length=300)


class ExperimentProtocol(_StrictModel):
    design: str = Field(min_length=10, max_length=4_000)
    variables: list[str] = Field(min_length=1, max_length=10)
    controls: list[str] = Field(default_factory=list, max_length=10)
    evaluation_criteria: list[EvaluationCriterion] = Field(min_length=1, max_length=6)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class ExperimentProposal(_StrictModel):
    hypothesis_key: str = Field(pattern=_HYPOTHESIS_KEY_PATTERN)
    title: str = Field(min_length=3, max_length=300)
    objective: str = Field(min_length=10, max_length=2_000)
    experiment_type: ExperimentTypeName
    protocol: ExperimentProtocol
    parameters: dict[str, Any]
    dataset_key: str | None = Field(default=None, pattern=_DATASET_KEY_PATTERN)


class ExperimentDesignOutput(_StrictModel):
    experiments: list[ExperimentProposal] = Field(default_factory=list, max_length=4)
    rationale: str = Field(min_length=1, max_length=2_000)
    unsupported_hypotheses: list[str] = Field(default_factory=list, max_length=10)


class ResearchAnalystOutput(_StrictModel):
    analysis_summary: str = Field(min_length=20, max_length=8_000)
    limitations: list[str] = Field(default_factory=list, max_length=10)
    follow_up_questions: list[str] = Field(default_factory=list, max_length=5)


class AuditReviewFinding(_StrictModel):
    concern: str = Field(min_length=10, max_length=1_000)
    severity: AuditSeverity = AuditSeverity.LOW
    rationale: str = Field(min_length=10, max_length=2_000)


class AuditorReviewOutput(_StrictModel):
    summary: str = Field(min_length=1, max_length=2_000)
    findings: list[AuditReviewFinding] = Field(default_factory=list, max_length=10)


class ReportWriterOutput(_StrictModel):
    abstract: str = Field(min_length=50, max_length=3_000)
    executive_summary: list[str] = Field(min_length=1, max_length=8)
    conclusion: str = Field(min_length=20, max_length=2_000)
    limitations: list[str] = Field(default_factory=list, max_length=10)


__all__ = [
    "AuditReviewFinding",
    "AuditorReviewOutput",
    "EvaluationCriterion",
    "ExperimentDesignOutput",
    "ExperimentProposal",
    "ExperimentProtocol",
    "HypothesesOutput",
    "HypothesisDraft",
    "HypothesisVariableDraft",
    "LiteratureAnalystOutput",
    "LiteratureFinding",
    "PlannerOutput",
    "ReportWriterOutput",
    "ResearchAnalystOutput",
]
