from __future__ import annotations

import pytest

from orion_core.errors import DomainValidationError
from orion_experiments import (
    ALLOWED_CRITERIA_METRICS,
    DATASET_EXPERIMENT_TYPES,
    EXPERIMENT_TYPE_CATALOGUE,
    LLM_EXPERIMENT_TYPES,
    DatasetClassificationCVParameters,
    LLMConditionReplicationParameters,
    validate_criteria,
    validate_parameters,
)

CONDITION_PARAMS: dict[str, object] = {
    "question": "Which option is the most consistent under the listed conditions?",
    "choices": ["A", "B"],
    "prompt_variants": ["Answer directly and briefly.", "Think step by step, then answer."],
    "temperatures": [0.0, 0.5],
    "repetitions": 3,
}

CV_PARAMS: dict[str, object] = {
    "target_column": "label",
    "feature_columns": ["x1", "x2"],
    "n_splits": 4,
    "seeds": [7, 11],
    "max_iter": 300,
    "max_rows": 1_000,
    "bootstrap_resamples": 200,
    "confidence_level": 0.9,
}


def test_catalogue_matches_registry_allow_lists() -> None:
    assert set(EXPERIMENT_TYPE_CATALOGUE) == {
        "llm_stability",
        "llm_condition_replication",
        "dataset_classification",
        "dataset_classification_cv",
    }
    assert set(DATASET_EXPERIMENT_TYPES) == {
        "dataset_classification",
        "dataset_classification_cv",
    }
    assert set(LLM_EXPERIMENT_TYPES) == {"llm_stability", "llm_condition_replication"}
    for experiment_type, entry in EXPERIMENT_TYPE_CATALOGUE.items():
        assert entry["criteria_metrics"] == sorted(ALLOWED_CRITERIA_METRICS[experiment_type])
        assert entry["description"]
        assert entry["parameters"]
        assert entry["requires_dataset"] is (experiment_type in DATASET_EXPERIMENT_TYPES)
    assert ALLOWED_CRITERIA_METRICS["llm_condition_replication"] == {
        "valid_response_rate",
        "within_condition_agreement",
        "between_condition_agreement",
        "condition_majority_consensus",
    }


def test_condition_replication_parameters_valid_and_defaulted() -> None:
    params = validate_parameters("llm_condition_replication", CONDITION_PARAMS)
    assert isinstance(params, LLMConditionReplicationParameters)
    assert params.temperatures == [0.0, 0.5]
    assert params.repetitions == 3

    defaulted = validate_parameters(
        "llm_condition_replication",
        {
            "question": CONDITION_PARAMS["question"],
            "choices": ["A", "B"],
            "prompt_variants": CONDITION_PARAMS["prompt_variants"],
        },
    )
    assert isinstance(defaulted, LLMConditionReplicationParameters)
    assert defaulted.temperatures == [0.0]
    assert defaulted.repetitions == 3
    assert defaulted.max_tokens == 200


def test_cv_parameters_valid_and_defaulted() -> None:
    params = validate_parameters("dataset_classification_cv", CV_PARAMS)
    assert isinstance(params, DatasetClassificationCVParameters)
    assert params.seeds == [7, 11]
    assert params.n_splits == 4

    defaulted = validate_parameters(
        "dataset_classification_cv", {"target_column": "label", "max_rows": 500}
    )
    assert isinstance(defaulted, DatasetClassificationCVParameters)
    assert defaulted.n_splits == 5
    assert defaulted.seeds == [42, 43]
    assert defaulted.bootstrap_resamples == 300
    assert defaulted.confidence_level == 0.95
    assert defaulted.feature_columns is None


@pytest.mark.parametrize(
    "parameters",
    [
        {**CONDITION_PARAMS, "unexpected": 1},
        {**CONDITION_PARAMS, "choices": ["A"]},
        {**CONDITION_PARAMS, "choices": ["A", "a"]},
        {**CONDITION_PARAMS, "prompt_variants": ["Only one framing."]},
        {**CONDITION_PARAMS, "prompt_variants": ["tiny", "Valid framing text."]},
        {
            **CONDITION_PARAMS,
            "prompt_variants": ["Duplicate framing.", "duplicate framing."],
        },
        {**CONDITION_PARAMS, "temperatures": [0.0, 0.0]},
        {**CONDITION_PARAMS, "temperatures": [0.0, 1.5]},
        {**CONDITION_PARAMS, "repetitions": 1},
        {**CONDITION_PARAMS, "max_tokens": 16},
        {**CONDITION_PARAMS, "question": "too short"},
    ],
)
def test_invalid_condition_replication_parameters_are_rejected(
    parameters: dict[str, object],
) -> None:
    with pytest.raises(DomainValidationError) as exc_info:
        validate_parameters("llm_condition_replication", parameters)
    assert exc_info.value.code == "validation_error"
    assert exc_info.value.details["experiment_type"] == "llm_condition_replication"
    assert exc_info.value.details["errors"]


def test_condition_replication_call_budget_is_enforced() -> None:
    parameters = {
        **CONDITION_PARAMS,
        "prompt_variants": [
            "Variant one framing.",
            "Variant two framing.",
            "Variant three framing.",
            "Variant four framing.",
        ],
        "temperatures": [0.0, 0.5, 1.0],
        "repetitions": 10,
    }
    with pytest.raises(DomainValidationError) as exc_info:
        validate_parameters("llm_condition_replication", parameters)
    messages = " ".join(item["message"] for item in exc_info.value.details["errors"])
    assert "60" in messages


@pytest.mark.parametrize(
    "parameters",
    [
        {**CV_PARAMS, "unexpected": 1},
        {**CV_PARAMS, "n_splits": 2},
        {**CV_PARAMS, "n_splits": 11},
        {**CV_PARAMS, "seeds": [42]},
        {**CV_PARAMS, "seeds": [42, 42]},
        {**CV_PARAMS, "seeds": [42, -1]},
        {**CV_PARAMS, "seeds": [42, 43, 44, 45]},
        {**CV_PARAMS, "confidence_level": 0.5},
        {**CV_PARAMS, "bootstrap_resamples": 50},
        {**CV_PARAMS, "bootstrap_resamples": 1_001},
        {**CV_PARAMS, "max_rows": 50},
        {**CV_PARAMS, "max_iter": 50},
        {**CV_PARAMS, "target_column": "   "},
        {**CV_PARAMS, "feature_columns": []},
    ],
)
def test_invalid_cv_parameters_are_rejected(parameters: dict[str, object]) -> None:
    with pytest.raises(DomainValidationError) as exc_info:
        validate_parameters("dataset_classification_cv", parameters)
    assert exc_info.value.code == "validation_error"
    assert exc_info.value.details["experiment_type"] == "dataset_classification_cv"
    assert exc_info.value.details["errors"]


def test_unknown_experiment_type_is_rejected_everywhere() -> None:
    with pytest.raises(DomainValidationError) as params_error:
        validate_parameters("custom_generated_code", {"source": "print(1)"})
    assert params_error.value.code == "unknown_experiment_type"
    with pytest.raises(DomainValidationError) as criteria_error:
        validate_criteria(
            "custom_generated_code",
            [{"metric": "accuracy", "operator": ">=", "threshold": 0.5}],
        )
    assert criteria_error.value.code == "unknown_experiment_type"


def test_criteria_allow_lists_are_type_specific_for_new_types() -> None:
    condition_criteria = validate_criteria(
        "llm_condition_replication",
        [
            {
                "metric": "within_condition_agreement",
                "operator": ">=",
                "threshold": 0.6,
                "description": "Repeatability under fixed conditions.",
            },
            {
                "metric": "between_condition_agreement",
                "operator": ">=",
                "threshold": 0.5,
            },
        ],
    )
    assert [item["metric"] for item in condition_criteria] == [
        "within_condition_agreement",
        "between_condition_agreement",
    ]
    assert condition_criteria[0]["threshold"] == 0.6
    assert condition_criteria[0]["description"] == "Repeatability under fixed conditions."

    cv_criteria = validate_criteria(
        "dataset_classification_cv",
        [{"metric": "f1_macro", "operator": ">=", "threshold": 0.75}],
    )
    assert cv_criteria == [{"metric": "f1_macro", "operator": ">=", "threshold": 0.75}]

    with pytest.raises(DomainValidationError) as wrong_metric:
        validate_criteria(
            "llm_condition_replication",
            [{"metric": "accuracy", "operator": ">=", "threshold": 0.5}],
        )
    assert "accuracy" in wrong_metric.value.message
    assert "within_condition_agreement" in wrong_metric.value.details["allowed_metrics"]

    with pytest.raises(DomainValidationError):
        validate_criteria(
            "dataset_classification_cv",
            [{"metric": "between_condition_agreement", "operator": ">=", "threshold": 0.5}],
        )
    with pytest.raises(DomainValidationError):
        validate_criteria(
            "llm_stability",
            [{"metric": "within_condition_agreement", "operator": ">=", "threshold": 0.5}],
        )
    with pytest.raises(DomainValidationError):
        validate_criteria(
            "llm_condition_replication",
            [{"metric": "valid_response_rate", "operator": "~=", "threshold": 0.5}],
        )
    with pytest.raises(DomainValidationError):
        validate_criteria(
            "llm_condition_replication",
            [{"metric": "valid_response_rate", "operator": ">=", "threshold": 1.5}],
        )
    with pytest.raises(DomainValidationError):
        validate_criteria("llm_condition_replication", [])
