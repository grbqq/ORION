from __future__ import annotations

import pytest
from pydantic import ValidationError

from orion_agents.prompts import (
    EXPERIMENT_DESIGNER,
    PROMPT_BY_ROLE,
    PromptDefinition,
)
from orion_agents.schemas import (
    EvaluationCriterion,
    ExperimentDesignOutput,
    ExperimentProposal,
)
from orion_core.domain.enums import AgentRole

NEW_CONDITION_METRICS = (
    "within_condition_agreement",
    "between_condition_agreement",
    "condition_majority_consensus",
)


def _proposal(experiment_type: str, metric: str, parameters: dict) -> dict:
    return {
        "hypothesis_key": "H1",
        "title": "Registered experiment contract",
        "objective": "Verify that the experiment agent contract accepts registered experiments.",
        "experiment_type": experiment_type,
        "protocol": {
            "design": "Compare recorded outcomes under a registered protocol.",
            "variables": ["choice"],
            "controls": ["fixed question", "fixed choices"],
            "evaluation_criteria": [{"metric": metric, "operator": ">=", "threshold": 0.5}],
            "limitations": ["Small sample."],
        },
        "parameters": parameters,
    }


def test_experiment_proposal_accepts_condition_replication_type() -> None:
    data = _proposal(
        "llm_condition_replication",
        "within_condition_agreement",
        {
            "question": "Which option is most consistent across the listed framings?",
            "choices": ["A", "B"],
            "prompt_variants": ["Answer directly.", "Think step by step, then answer."],
            "temperatures": [0.0],
            "repetitions": 2,
            "max_tokens": 64,
        },
    )
    proposal = ExperimentProposal.model_validate(data)
    assert proposal.experiment_type == "llm_condition_replication"
    assert proposal.protocol.evaluation_criteria[0].metric == "within_condition_agreement"


def test_experiment_proposal_accepts_cross_validation_type() -> None:
    data = _proposal(
        "dataset_classification_cv",
        "accuracy",
        {
            "target_column": "label",
            "feature_columns": ["x1", "x2"],
            "n_splits": 3,
            "seeds": [1, 2],
            "max_iter": 100,
            "max_rows": 100,
            "bootstrap_resamples": 100,
            "confidence_level": 0.9,
        },
    )
    data["dataset_key"] = "D1"
    proposal = ExperimentProposal.model_validate(data)
    assert proposal.experiment_type == "dataset_classification_cv"
    assert proposal.dataset_key == "D1"
    assert proposal.protocol.evaluation_criteria[0].metric == "accuracy"
    # The design output wraps proposals for the workflow.
    output = ExperimentDesignOutput.model_validate(
        {"experiments": [data], "rationale": "A single registered experiment."}
    )
    assert output.experiments[0].experiment_type == "dataset_classification_cv"


@pytest.mark.parametrize("metric", NEW_CONDITION_METRICS)
def test_evaluation_criterion_accepts_condition_metrics(metric: str) -> None:
    criterion = EvaluationCriterion.model_validate(
        {"metric": metric, "operator": ">=", "threshold": 0.5}
    )
    assert criterion.metric == metric


def test_experiment_contract_rejects_unregistered_values() -> None:
    with pytest.raises(ValidationError):
        ExperimentProposal.model_validate(_proposal("llm_stability", "accuracy_v2", {}))
    with pytest.raises(ValidationError):
        EvaluationCriterion.model_validate(
            {"metric": "unsupported_metric", "operator": ">=", "threshold": 0.5}
        )
    with pytest.raises(ValidationError):
        EvaluationCriterion.model_validate(
            {"metric": "accuracy", "operator": ">=", "threshold": 1.5}
        )


def test_experiment_designer_prompt_version_and_registered_types() -> None:
    assert isinstance(EXPERIMENT_DESIGNER, PromptDefinition)
    assert EXPERIMENT_DESIGNER.version == 2
    assert PROMPT_BY_ROLE[AgentRole.EXPERIMENT_DESIGNER] == EXPERIMENT_DESIGNER
    assert len(EXPERIMENT_DESIGNER.content_hash) == 64
    for token in (
        "llm_condition_replication",
        "dataset_classification_cv",
        "within_condition_agreement",
        "between_condition_agreement",
        "condition_majority_consensus",
        "bootstrap_resamples",
        "confidence_level",
        "n_splits",
        "At most 60 total model calls",
    ):
        assert token in EXPERIMENT_DESIGNER.content
    for role, definition in PROMPT_BY_ROLE.items():
        if role is not AgentRole.EXPERIMENT_DESIGNER:
            assert definition.version == 1
