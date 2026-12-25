# Evaluation Architecture

Evaluation is deterministic and separate from narrative generation. Metric definitions
are persisted with name, version, formula, unit, interpretation, limitations, and
directionality. Values are calculated from raw run results; missing inputs are never
imputed or replaced with zero.

## Metrics

| Metric | Experiment type | Reference calculation |
| --- | --- | --- |
| `valid_response_rate` | `llm_stability` | valid samples / attempted samples |
| `pairwise_agreement` | `llm_stability` | same-choice unordered valid pairs / all valid pairs (omitted below two valid samples) |
| `modal_choice_share` | `llm_stability` | max choice count / valid samples |
| `mean_latency_ms` | `llm_stability` | mean recorded latency in ms |
| `total_tokens` | `llm_stability` | sum of recorded token usage |
| `accuracy` | `dataset_classification` | correct test predictions / test samples |
| `precision_macro` | `dataset_classification` | unweighted per-class precision; zero division = 0 |
| `recall_macro` | `dataset_classification` | unweighted per-class recall; zero division = 0 |
| `f1_macro` | `dataset_classification` | unweighted per-class F1 |
| `evidence_coverage` | research-level audit | evidence-requiring claims with a metadata-verified citation / evidence-requiring claims |
| `experiment_completion_rate` | research-level audit | approved/executed experiments with at least one completed run / approved experiments |

Reference calculations live in `orion_evaluation.metrics`; tests compare manual values.
`mean_latency_ms` is descriptive, not a quality metric. `total_tokens` is marked
lower-is-better but is not a quality criterion. Experiment criteria are restricted to
task-appropriate metrics by the registry.

## Hypothesis decisions

`orion_evaluation.decision.decide_hypothesis`:

1. Consider experiments in `APPROVED`, `RUNNING`, `COMPLETED`, or `FAILED` states;
   `PROPOSED`, `REJECTED`, and `CANCELLED` are ignored.
2. For each considered experiment, read its latest configuration snapshot. Each
   prespecified criterion is evaluated against the mean of that metric across completed
   runs. A missing metric, run, criterion, or invalid operator makes the experiment
   inconclusive.
3. Any failed criterion makes the hypothesis `NOT_SUPPORTED`; otherwise any incomplete
   experiment, missing value, or inconclusive experiment makes it `INCONCLUSIVE`;
   otherwise `SUPPORTED`.
4. The workflow transitions `TESTING` hypotheses according to this decision and records
   a conclusion claim with experiment evidence. The service never marks a hypothesis
   `SUPPORTED` from model prose.

Verdicts are recomputed by the auditor (`HYP-002`) and by `STAT-001` for stored metrics,
making silent inconsistency detectable. Rationale: pre-specification is what prevents
post-hoc threshold changes from manufacturing support.

## Research-level metrics

During audit, `evidence_coverage` and `experiment_completion_rate` are stored as
research-scoped evaluation metrics only when their denominators exist. If there are no
evidence-requiring claims, coverage is omitted and the report says so. These values feed
assessment and reports; they are not substitutes for semantic claim verification.
