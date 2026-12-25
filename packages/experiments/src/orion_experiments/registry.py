"""Allow-list of registered experiment types and strict parameter validation.

No model-generated code, module path, or script is accepted. Only these explicitly
implemented types can run.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from orion_core.errors import DomainValidationError

type ExperimentTypeName = Literal["llm_stability", "dataset_classification"]

ALLOWED_CRITERIA_METRICS: dict[str, frozenset[str]] = {
    "llm_stability": frozenset({"valid_response_rate", "pairwise_agreement", "modal_choice_share"}),
    "dataset_classification": frozenset(
        {"accuracy", "precision_macro", "recall_macro", "f1_macro"}
    ),
}
ALLOWED_OPERATORS = frozenset({">=", "<=", ">", "<", "==", "!="})


class _Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")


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


class DatasetClassificationParameters(_Parameters):
    target_column: str = Field(min_length=1, max_length=120)
    feature_columns: list[str] | None = Field(default=None, max_length=50)
    test_fraction: float = Field(default=0.25, ge=0.1, le=0.5)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    max_iter: int = Field(default=500, ge=100, le=5_000)
    max_rows: int = Field(default=5_000, ge=100, le=20_000)

    @field_validator("target_column")
    @classmethod
    def _strip_target(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("target_column must not be blank")
        return stripped

    @field_validator("feature_columns")
    @classmethod
    def _validate_features(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned = []
        for value in values:
            stripped = value.strip()
            if not stripped:
                raise ValueError("feature_columns must not be blank")
            if stripped not in cleaned:
                cleaned.append(stripped)
        if not cleaned:
            raise ValueError("feature_columns must not be empty when provided")
        return cleaned


PARAMETER_MODELS: dict[str, type[BaseModel]] = {
    "llm_stability": LLMStabilityParameters,
    "dataset_classification": DatasetClassificationParameters,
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
            "reduce valid_response_rate."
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
    "dataset_classification": {
        "description": (
            "Seeded logistic-regression benchmark on a registered CSV dataset. Evaluated on a "
            "held-out test split with ground-truth labels; one split only."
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
}
