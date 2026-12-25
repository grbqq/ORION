"""ORION agent runtime and structured role contracts."""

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
    "PROMPT_BY_ROLE",
    "AgentLimits",
    "AgentResult",
    "AgentRuntime",
    "AuditorReviewOutput",
    "ExperimentDesignOutput",
    "HypothesesOutput",
    "LiteratureAnalystOutput",
    "PlannerOutput",
    "PromptDefinition",
    "ReportWriterOutput",
    "ResearchAnalystOutput",
]
