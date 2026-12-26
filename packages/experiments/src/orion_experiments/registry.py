"""Allow-list of registered experiment types and strict parameter validation.

No model-generated code, module path, or script is accepted. Only these explicitly
implemented types can run.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from orion_core.errors import DomainValidationError

type ExperimentTypeName = Literal[
    "llm_stability",
    "llm_condition_replication",
    "dataset_classification",
    "dataset_classification_cv",
]

DATASET_EXPERIMENT_TYPES: frozenset[str] = frozenset(
    {"dataset_classification", "dataset_classification_cv"}
)
LLM_EXPERIMENT_TYPES: frozenset[str] = frozenset({"llm_stability", "llm_condition_replication"})

ALLOWED_CRITERIA_METRICS: dict[str, frozenset[str]] = {
    "llm_stability": frozenset({"valid_response_rate", "pairwise_agreement", "modal_choice_share"}),
    "llm_condition_replication": frozenset(
        {
            "valid_response_rate",
            "within_condition_agreement",
            "between_condition_agreement",
            "condition_majority_consensus",
        }
    ),
    "dataset_classification": frozenset(
        {"accuracy", "precision_macro", "recall_macro", "f1_macro"}
    ),
    "dataset_classification_cv": frozenset(
        {"accuracy", "precision_macro", "recall_macro", "f1_macro"}
    ),
}
ALLOWED_OPERATORS = frozenset({">=", "<=", ">", "<", "==", "!="})

_MAX_SEED = 2_147_483_647
_MAX_CONDITION_CALLS = 60


class _Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _clean_target_column(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("target_column must not be blank")
    return stripped


def _clean_feature_columns(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    cleaned: list[str] = []
    for value in values:
        stripped = value.strip()
        if not stripped:
            raise ValueError("feature_columns must not be blank")
        if stripped not in cleaned:
            cleaned.append(stripped)
    if not cleaned:
        raise ValueError("feature_columns must not be empty when provided")
    return cleaned


def _clean_choices(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    for value in values:
        stripped = value.strip()
        if not stripped:
            raise ValueError("choices must not be blank")
        if len(stripped) > 80:
            raise ValueError("each choice must be at most 80 characters")
        cleaned.append(stripped)
    if len({choice.casefold() for choice in cleaned}) != len(cleaned):
        raise ValueError("choices must be unique")
    return cleaned


class LLMStabilityParameters(_Parameters):
    question: str = Field(min_length=10, max_length=2_000)
    choices: list[str] = Field(min_length=2, max_length=8)
    repetitions: int = Field(default=3, ge=2, le=20)
    temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    max_tokens: int = Field(default=200, ge=32, le=512)

    @field_validator("question")
    @classmethod
    def _strip_question(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("question must not be blank")
        return stripped

    @field_validator("choices")
    @classmethod
    def _validate_choices(cls, values: list[str]) -> list[str]:
        return _clean_choices(values)


class LLMConditionReplicationParameters(_Parameters):
    question: str = Field(min_length=10, max_length=2_000)
    choices: list[str] = Field(min_length=2, max_length=8)
    prompt_variants: list[str] = Field(min_length=2, max_length=4)
    temperatures: list[float] = Field(default_factory=lambda: [0.0], min_length=1, max_length=3)
    repetitions: int = Field(default=3, ge=2, le=10)
    max_tokens: int = Field(default=200, ge=32, le=512)

    @field_validator("question")
    @classmethod
    def _strip_question(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("question must not be blank")
        return stripped

    @field_validator("choices")
    @classmethod
    def _validate_choices(cls, values: list[str]) -> list[str]:
        return _clean_choices(values)

    @field_validator("prompt_variants")
    @classmethod
    def _validate_prompt_variants(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for value in values:
            stripped = value.strip()
            if len(stripped) < 5:
                raise ValueError("each prompt variant must be at least 5 characters")
            if len(stripped) > 300:
                raise ValueError("each prompt variant must be at most 300 characters")
            cleaned.append(stripped)
        if len({variant.casefold() for variant in cleaned}) != len(cleaned):
            raise ValueError("prompt_variants must be unique")
        return cleaned

    @field_validator("temperatures")
    @classmethod
    def _validate_temperatures(cls, values: list[float]) -> list[float]:
        for value in values:
            if not 0.0 <= value <= 1.0:
                raise ValueError("temperatures must be between 0 and 1")
        if len(set(values)) != len(values):
            raise ValueError("temperatures must be unique")
        return values

    @model_validator(mode="after")
    def _validate_call_budget(self) -> LLMConditionReplicationParameters:
        conditions = len(self.prompt_variants) * len(self.temperatures)
        total_calls = conditions * self.repetitions
        if total_calls > _MAX_CONDITION_CALLS:
            raise ValueError(
                f"condition replication is limited to {_MAX_CONDITION_CALLS} total model calls "
                f"per run (requested {total_calls})"
            )
        return self


class DatasetClassificationParameters(_Parameters):
    target_column: str = Field(min_length=1, max_length=120)
    feature_columns: list[str] | None = Field(default=None, max_length=50)
    test_fraction: float = Field(default=0.25, ge=0.1, le=0.5)
    seed: int = Field(default=42, ge=0, le=_MAX_SEED)
    max_iter: int = Field(default=500, ge=100, le=5_000)
    max_rows: int = Field(default=5_000, ge=100, le=20_000)

    @field_validator("target_column")
    @classmethod
    def _strip_target(cls, value: str) -> str:
        return _clean_target_column(value)

    @field_validator("feature_columns")
    @classmethod
    def _validate_features(cls, values: list[str] | None) -> list[str] | None:
        return _clean_feature_columns(values)


class DatasetClassificationCVParameters(_Parameters):
    target_column: str = Field(min_length=1, max_length=120)
    feature_columns: list[str] | None = Field(default=None, max_length=50)
    n_splits: int = Field(default=5, ge=3, le=10)
    seeds: list[int] = Field(default_factory=lambda: [42, 43], min_length=2, max_length=3)
    max_iter: int = Field(default=500, ge=100, le=5_000)
    max_rows: int = Field(default=5_000, ge=100, le=20_000)
    bootstrap_resamples: int = Field(default=300, ge=100, le=1_000)
    confidence_level: float = Field(default=0.95, ge=0.8, le=0.99)

    @field_validator("target_column")
    @classmethod
    def _strip_target(cls, value: str) -> str:
        return _clean_target_column(value)

    @field_validator("feature_columns")
    @classmethod
    def _validate_features(cls, values: list[str] | None) -> list[str] | None:
        return _clean_feature_columns(values)

    @field_validator("seeds")
    @classmethod
    def _validate_seeds(cls, values: list[int]) -> list[int]:
        for value in values:
            if value < 0 or value > _MAX_SEED:
                raise ValueError(f"seeds must be between 0 and {_MAX_SEED}")
        if len(set(values)) != len(values):
            raise ValueError("seeds must be unique")
        return values


PARAMETER_MODELS: dict[str, type[BaseModel]] = {
    "llm_stability": LLMStabilityParameters,
    "llm_condition_replication": LLMConditionReplicationParameters,
    "dataset_classification": DatasetClassificationParameters,
    "dataset_classification_cv": DatasetClassificationCVParameters,
}


def validate_parameters(experiment_type: str, parameters: dict[str, Any]) -> BaseModel:
    model = PARAMETER_MODELS.get(experiment_type)
    if model is None:
        raise DomainValidationError(
            f"Experiment type '{experiment_type}' is not registered.",
            code="unknown_experiment_type",
        )
    try:
        return model.model_validate(parameters)
    except ValidationError as exc:
        errors = [
            {
                "location": ".".join(str(part) for part in item.get("loc", [])),
                "type": str(item.get("type", "validation_error")),
                "message": str(item.get("msg", "Invalid value")),
            }
            for item in exc.errors()[:20]
        ]
        raise DomainValidationError(
            "Invalid experiment parameters for the registered type.",
            details={"errors": errors, "experiment_type": experiment_type},
        ) from exc


def validate_criteria(experiment_type: str, criteria: list[dict[str, Any]]) -> list[dict[str, Any]]:
    allowed = ALLOWED_CRITERIA_METRICS.get(experiment_type)
    if allowed is None:
        raise DomainValidationError(
            f"Experiment type '{experiment_type}' is not registered.",
            code="unknown_experiment_type",
        )
    if not criteria:
        raise DomainValidationError("At least one evaluation criterion is required.")
    normalised: list[dict[str, Any]] = []
    for criterion in criteria:
        metric = str(criterion.get("metric", "")).strip()
        operator = str(criterion.get("operator", "")).strip()
        threshold = criterion.get("threshold")
        if metric not in allowed:
            raise DomainValidationError(
                f"Metric '{metric}' is not allowed for {experiment_type}.",
                details={"allowed_metrics": sorted(allowed)},
            )
        if operator not in ALLOWED_OPERATORS:
            raise DomainValidationError(f"Operator '{operator}' is not allowed.")
        if (
            isinstance(threshold, bool)
            or not isinstance(threshold, (int, float))
            or not 0.0 <= float(threshold) <= 1.0
        ):
            raise DomainValidationError("Criterion thresholds must be numbers in [0, 1].")
        entry: dict[str, Any] = {
            "metric": metric,
            "operator": operator,
            "threshold": float(threshold),
        }
        description = criterion.get("description")
        if isinstance(description, str) and description.strip():
            entry["description"] = description.strip()[:300]
        normalised.append(entry)
    return normalised


EXPERIMENT_TYPE_CATALOGUE: dict[str, dict[str, Any]] = {
    "llm_stability": {
        "description": (
            "Repeated multiple-choice answer stability for a model. Measures consistency, "
            "not correctness. Provider/transport errors fail the run; invalid model outputs "
            "reduce valid_response_rate. Metric details include a Wilson interval for "
            "valid_response_rate and percentile bootstrap intervals for agreement."
        ),
        "parameters": {
            "question": "string, 10-2000 chars",
            "choices": "2-8 unique short strings",
            "repetitions": "integer 2-20",
            "temperature": "number 0-1",
            "max_tokens": "integer 32-512",
        },
        "criteria_metrics": sorted(ALLOWED_CRITERIA_METRICS["llm_stability"]),
        "requires_dataset": False,
    },
    "llm_condition_replication": {
        "description": (
            "Within-run replication of one multiple-choice question across prompt-variant "
            "and temperature conditions. Measures consistency within and between conditions, "
            "not correctness. Provider/transport errors fail the run; invalid model outputs "
            "reduce valid_response_rate. At most 60 model calls per run."
        ),
        "parameters": {
            "question": "string, 10-2000 chars",
            "choices": "2-8 unique short strings",
            "prompt_variants": "2-4 unique framing strings, each 5-300 chars",
            "temperatures": "1-3 unique numbers 0-1 (optional, default [0.0])",
            "repetitions": "integer 2-10 per condition",
            "max_tokens": "integer 32-512",
        },
        "criteria_metrics": sorted(ALLOWED_CRITERIA_METRICS["llm_condition_replication"]),
        "requires_dataset": False,
    },
    "dataset_classification": {
        "description": (
            "Seeded logistic-regression benchmark on a registered CSV dataset. Evaluated on a "
            "held-out test split with ground-truth labels; one split only. Metric details "
            "include deterministic percentile bootstrap confidence intervals."
        ),
        "parameters": {
            "target_column": "string, must exist",
            "feature_columns": "optional list of numeric columns",
            "test_fraction": "number 0.1-0.5",
            "seed": "integer",
            "max_iter": "integer 100-5000",
            "max_rows": "integer 100-20000",
        },
        "criteria_metrics": sorted(ALLOWED_CRITERIA_METRICS["dataset_classification"]),
        "requires_dataset": True,
    },
    "dataset_classification_cv": {
        "description": (
            "Repeated stratified k-fold cross-validation on a registered CSV dataset with "
            "multiple seeds. Records out-of-fold predictions per seed and per-fold metrics; "
            "reported metrics are the mean across seeds of pooled out-of-fold metrics, with "
            "bootstrap confidence intervals and per-fold details. Each class needs at least "
            "n_splits rows."
        ),
        "parameters": {
            "target_column": "string, must exist",
            "feature_columns": "optional list of numeric columns",
            "n_splits": "integer 3-10",
            "seeds": "2-3 unique integers",
            "max_iter": "integer 100-5000",
            "max_rows": "integer 100-20000",
            "bootstrap_resamples": "integer 100-1000",
            "confidence_level": "number 0.8-0.99",
        },
        "criteria_metrics": sorted(ALLOWED_CRITERIA_METRICS["dataset_classification_cv"]),
        "requires_dataset": True,
    },
}
