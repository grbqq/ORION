"""All ORM models.

Importing this package registers every table on ``Base.metadata``. Alembic and the
persistence tests import it for that side effect.
"""

from orion_infrastructure.database.models.agents import (
    AgentRun,
    ModelInvocation,
    PromptTemplate,
    ProviderConfiguration,
)
from orion_infrastructure.database.models.evaluation import (
    EvaluationRun,
    MetricDefinition,
    MetricResult,
)
from orion_infrastructure.database.models.evidence_verification import ClaimSupportAssessment
from orion_infrastructure.database.models.experiments import (
    Artifact,
    Dataset,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
)
from orion_infrastructure.database.models.hypotheses import (
    Hypothesis,
    HypothesisSource,
    HypothesisVariable,
)
from orion_infrastructure.database.models.identity import ApiKey, User, Workspace
from orion_infrastructure.database.models.literature import (
    Citation,
    Claim,
    EvidenceRecord,
    Source,
)
from orion_infrastructure.database.models.reporting import Report, ReportSection
from orion_infrastructure.database.models.research import (
    Research,
    ResearchEvent,
    ResearchProject,
    ResearchQuestion,
    ResearchTask,
)
from orion_infrastructure.database.models.verification import AuditFinding, AuditRecord
from orion_infrastructure.database.models.workflow import WorkflowJob

__all__ = [
    "AgentRun",
    "ApiKey",
    "Artifact",
    "AuditFinding",
    "AuditRecord",
    "Citation",
    "Claim",
    "ClaimSupportAssessment",
    "Dataset",
    "EvaluationRun",
    "EvidenceRecord",
    "Experiment",
    "ExperimentConfiguration",
    "ExperimentRun",
    "Hypothesis",
    "HypothesisSource",
    "HypothesisVariable",
    "MetricDefinition",
    "MetricResult",
    "ModelInvocation",
    "PromptTemplate",
    "ProviderConfiguration",
    "Report",
    "ReportSection",
    "Research",
    "ResearchEvent",
    "ResearchProject",
    "ResearchQuestion",
    "ResearchTask",
    "Source",
    "User",
    "WorkflowJob",
    "Workspace",
]
