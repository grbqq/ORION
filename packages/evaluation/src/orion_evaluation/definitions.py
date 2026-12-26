"""Built-in metric definitions with explicit interpretation and limitations.

Definitions are versioned. Version 1 entries remain available because previously
recorded metric results point at them; new evaluations use the latest version of each
metric name. Bump a version whenever the formula, interpretation, or limitations of a
metric change.
"""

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
    # --- LLM stability / validity (version 1, retained for recorded results) ---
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
    # --- Classification (version 1, retained for recorded results) ---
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
    # --- LLM stability / validity (version 2: confidence intervals in details) ---
    MetricDefinitionSpec(
        name="valid_response_rate",
        version=2,
        description=(
            "Share of attempted samples that produced a valid choice within the supplied "
            "list. Details include a Wilson score interval for the same proportion."
        ),
        formula="valid_samples / attempted_samples",
        unit="ratio",
        interpretation="Higher means fewer invalid or unparseable model responses.",
        limitations=(
            "Provider/transport failures fail the run and are not counted here; small sample "
            "sizes make the estimate unstable; the Wilson interval is approximate and assumes "
            "independent attempts; validity is not correctness."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="pairwise_agreement",
        version=2,
        description=(
            "Share of unordered pairs of valid samples that produced the same choice. "
            "Details include a percentile bootstrap interval over valid samples."
        ),
        formula="same_choice_pairs / all_unordered_valid_pairs",
        unit="ratio",
        interpretation="Higher means more consistent choices across repeated calls.",
        limitations=(
            "Agreement is not correctness or truth; a consistently wrong model scores high; "
            "requires at least two valid samples; depends on valid response rate; the bootstrap "
            "treats samples as exchangeable and is unstable with very few samples."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="modal_choice_share",
        version=2,
        description=(
            "Share of valid samples selecting the most frequent choice. Details include a "
            "percentile bootstrap interval when at least two valid samples exist."
        ),
        formula="max_choice_count / valid_samples",
        unit="ratio",
        interpretation="Higher means one choice dominates; it does not say which choice is correct.",
        limitations=(
            "Not a measure of truth; unstable with few samples; collapses to 1 when only one "
            "valid sample exists; the bootstrap interval treats samples as exchangeable."
        ),
        higher_is_better=True,
    ),
    # --- Classification (version 2: cross-validation and confidence intervals) ---
    MetricDefinitionSpec(
        name="accuracy",
        version=2,
        description=(
            "Share of held-out predictions that match ground-truth labels: the test split for "
            "dataset_classification, or the mean across seeds of pooled out-of-fold accuracy for "
            "dataset_classification_cv. Details include a deterministic percentile bootstrap interval."
        ),
        formula=(
            "correct_predictions / held_out_predictions (for cross-validation: mean across seeds "
            "of out-of-fold accuracy)"
        ),
        unit="ratio",
        interpretation="Higher means more correct predictions on the recorded held-out rows.",
        limitations=(
            "Only the recorded dataset, split, and seeds; not generalisation; small or synthetic "
            "datasets cannot support broad claims; bootstrap intervals are descriptive and do not "
            "cover model-selection uncertainty."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="precision_macro",
        version=2,
        description=(
            "Unweighted mean per-class precision on the recorded held-out predictions. For "
            "dataset_classification_cv, the value is the mean across seeds of pooled out-of-fold "
            "precision over the global label universe."
        ),
        formula="mean_over_labels(TP / (TP + FP)) with zero when TP+FP=0",
        unit="ratio",
        interpretation="Higher means fewer false positives across classes, treating classes equally.",
        limitations=(
            "Macro averaging ignores class support; zero_division=0 can hide unpredicted classes; "
            "one split only for dataset_classification; bootstrap intervals in details are "
            "descriptive."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="recall_macro",
        version=2,
        description=(
            "Unweighted mean per-class recall on the recorded held-out predictions. For "
            "dataset_classification_cv, the value is the mean across seeds of pooled out-of-fold "
            "recall over the global label universe."
        ),
        formula="mean_over_labels(TP / (TP + FN)) with zero when TP+FN=0",
        unit="ratio",
        interpretation="Higher means fewer missed positives across classes, treating classes equally.",
        limitations=(
            "Macro averaging ignores class support; one split only for dataset_classification; "
            "not generalisation; bootstrap intervals in details are descriptive."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="f1_macro",
        version=2,
        description=(
            "Unweighted mean per-class F1 on the recorded held-out predictions. For "
            "dataset_classification_cv, the value is the mean across seeds of pooled out-of-fold "
            "F1 over the global label universe."
        ),
        formula="mean_over_labels(2*precision*recall/(precision+recall)) with zero when both are zero",
        unit="ratio",
        interpretation="Balanced summary of precision and recall across classes.",
        limitations=(
            "Macro averaging; one split only for dataset_classification; dependent on the trained "
            "model, seeds, and recorded data; bootstrap intervals in details are descriptive."
        ),
        higher_is_better=True,
    ),
    # --- Condition replication (new in 0.2.0) ---
    MetricDefinitionSpec(
        name="within_condition_agreement",
        version=1,
        description=(
            "Mean within-condition pairwise agreement of valid choices across repeated calls "
            "under each fixed prompt-variant/temperature condition."
        ),
        formula=(
            "mean_over_conditions_with_at_least_two_valid_samples("
            "same_choice_pairs / all_unordered_valid_pairs)"
        ),
        unit="ratio",
        interpretation=(
            "Higher means more repeatable choices under a fixed condition; it does not say "
            "which choice is correct."
        ),
        limitations=(
            "Agreement is not correctness; conditions with fewer than two valid samples are "
            "omitted rather than imputed; few repetitions make the estimate unstable; the "
            "bootstrap treats samples within a condition as exchangeable."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="between_condition_agreement",
        version=1,
        description=(
            "Mean pairwise agreement between valid choices from different conditions, taking "
            "one sample from each of two conditions."
        ),
        formula="mean_over_condition_pairs(same_choice_pairs / all_cross_condition_pairs)",
        unit="ratio",
        interpretation=(
            "Higher means choices are less sensitive to the prompt-variant/temperature "
            "conditions; it does not say which choice is correct."
        ),
        limitations=(
            "Agreement is not correctness; conditions with no valid samples are excluded; each "
            "condition pair is weighted equally regardless of sample counts; depends on the "
            "chosen condition set; the bootstrap treats samples within a condition as exchangeable."
        ),
        higher_is_better=True,
    ),
    MetricDefinitionSpec(
        name="condition_majority_consensus",
        version=1,
        description=(
            "Share of conditions with a unique modal choice that agree with the most common "
            "condition-level modal choice."
        ),
        formula=("max_count_of_condition_modal_choices / conditions_with_a_unique_modal_choice"),
        unit="ratio",
        interpretation=(
            "Higher means the same answer wins in most conditions; it does not say which answer "
            "is correct."
        ),
        limitations=(
            "Not a measure of truth; conditions with tied votes are excluded from the "
            "denominator; modal choices ignore within-condition spread (see "
            "within_condition_agreement); conditions without valid samples are excluded; the "
            "bootstrap can be unavailable when resamples tie."
        ),
        higher_is_better=True,
    ),
    # --- Research-level audit metrics (unchanged) ---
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

DEFINITIONS_BY_KEY: dict[tuple[str, int], MetricDefinitionSpec] = {
    (item.name, item.version): item for item in BUILTIN_DEFINITIONS
}
DEFINITIONS_BY_NAME: dict[str, MetricDefinitionSpec] = {}
for _item in BUILTIN_DEFINITIONS:
    _current = DEFINITIONS_BY_NAME.get(_item.name)
    if _current is None or _item.version > _current.version:
        DEFINITIONS_BY_NAME[_item.name] = _item
