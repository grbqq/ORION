"""ORION agent runtime and structured role contracts."""

from orion_agents.evidence import (
    EVIDENCE_VERIFIER_PROMPT,
    EvidenceAssessmentDraft,
    EvidenceVerificationOutput,
)
from orion_agents.prompts import PROMPT_BY_ROLE, PromptDefinition
from orion_agents.runtime import AgentLimits, AgentResult, AgentRuntime
from orion_agents.schemas import (
    AuditorReviewOutput,
    ExperimentDesignOutput,
    HypothesesOutput,
    LiteratureAnalystOutput,
    PlannerOutput,
    ReportWriterOutput,
    ResearchAnalystOutput,
)

__all__ = [
    "EVIDENCE_VERIFIER_PROMPT",
    "PROMPT_BY_ROLE",
    "AgentLimits",
    "AgentResult",
    "AgentRuntime",
    "AuditorReviewOutput",
    "EvidenceAssessmentDraft",
    "EvidenceVerificationOutput",
    "ExperimentDesignOutput",
    "HypothesesOutput",
    "LiteratureAnalystOutput",
    "PlannerOutput",
    "PromptDefinition",
    "ReportWriterOutput",
    "ResearchAnalystOutput",
]
