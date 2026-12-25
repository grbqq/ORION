"""Built-in metric definitions with explicit interpretation and limitations."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MetricDefinitionSpec:
    name: str
    version: int
    description: str
    formula: str
    unit: str
    interpretation: str
    limitations: str
    higher_is_better: bool | None


BUILTIN_DEFINITIONS: tuple[MetricDefinitionSpec, ...] = (
    MetricDefinitionSpec(
        name="valid_response_rate",
        version=1,
        description="Share of attempted samples that produced a valid choice within the supplied list.",
        formula="valid_samples / attempted_samples",
        unit="ratio",
        interpretation="Higher means fewer invalid or unparseable model responses.",
        limitations=(
            "Provider/transport failures fail the run and are not counted here; small sample sizes "
            "make the estimate unstable; validity is not correctness."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="pairwise_agreement",
        version=1,
        description="Share of unordered pairs of valid samples that produced the same choice.",
        formula="same_choice_pairs / all_unordered_valid_pairs",
        unit="ratio",
        interpretation="Higher means more consistent choices across repeated calls.",
        limitations=(
            "Agreement is not correctness or truth; a consistently wrong model scores high; "
            "requires at least two valid samples; depends on valid response rate."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="modal_choice_share",
        version=1,
        description="Share of valid samples selecting the most frequent choice.",
        formula="max_choice_count / valid_samples",
        unit="ratio",
        interpretation="Higher means one choice dominates; it does not say which choice is correct.",
        limitations="Not a measure of truth; unstable with few samples; collapses to 1 when only one valid sample exists.",
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="mean_latency_ms",
        version=1,
        description="Mean provider latency across recorded samples.",
        formula="sum(sample_latency_ms) / samples_with_latency",
        unit="milliseconds",
        interpretation="Descriptive performance measurement, not a scientific outcome.",
        limitations="Network and provider load vary; includes invalid model attempts; not a quality measure.",
        higher_is_better=None,
    ),
    MetricDefinitionSpec(
        name="total_tokens",
        version=1,
        description="Sum of provider-reported total tokens across samples that reported usage.",
        formula="sum(total_tokens for samples with usage)",
        unit="tokens",
        interpretation="Descriptive resource use; missing usage is not imputed.",
        limitations="Provider accounting can differ; includes retries only when reported; not a quality measure.",
        higher_is_better=False,
    ),
    MetricDefinitionSpec(
        name="accuracy",
        version=1,
        description="Share of held-out test predictions that match the ground-truth labels.",
        formula="correct_predictions / test_samples",
        unit="ratio",
        interpretation="Higher means more correct predictions on this split.",
        limitations="Only the recorded dataset and split; not generalisation; small/synthetic datasets cannot support broad claims.",
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="precision_macro",
        version=1,
        description="Unweighted mean per-class precision on the held-out split.",
        formula="mean_over_labels(TP / (TP + FP)) with zero when TP+FP=0",
        unit="ratio",
        interpretation="Higher means fewer false positives across classes, treating classes equally.",
        limitations="Macro averaging ignores class support; zero_division=0 can hide unpredicted classes; one split only.",
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="recall_macro",
        version=1,
        description="Unweighted mean per-class recall on the held-out split.",
        formula="mean_over_labels(TP / (TP + FN)) with zero when TP+FN=0",
        unit="ratio",
        interpretation="Higher means fewer missed positives across classes, treating classes equally.",
        limitations="Macro averaging ignores class support; one split only; not generalisation.",
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="f1_macro",
        version=1,
        description="Unweighted mean per-class F1 on the held-out split.",
        formula="mean_over_labels(2*precision*recall/(precision+recall)) with zero when both are zero",
        unit="ratio",
        interpretation="Balanced summary of precision and recall across classes.",
        limitations="Macro averaging; one split; threshold-free but dependent on the trained model and seed.",
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="evidence_coverage",
        version=1,
        description="Share of evidence-requiring claims with at least one qualifying verified citation.",
        formula="claims_with_qualifying_verified_citation / evidence_requiring_claims",
        unit="ratio",
        interpretation="Higher means more evidence-requiring claims have a verified bibliographic link.",
        limitations=(
            "Qualifying means a source/citation verified through recorded checks; a verified citation does "
            "not prove the source supports the claim. Not applicable when there are no evidence-requiring claims."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="experiment_completion_rate",
        version=1,
        description="Share of approved or proposed experiments with at least one completed run.",
        formula="experiments_with_completed_run / approved_experiments",
        unit="ratio",
        interpretation="Higher means more approved protocols produced completed runs.",
        limitations="Completion does not imply validity or success of the hypothesis; rejection is excluded from the denominator.",
        higher_is_better=True,
    ),
)

DEFINITIONS_BY_NAME: dict[str, MetricDefinitionSpec] = {
    item.name: item for item in BUILTIN_DEFINITIONS
}
