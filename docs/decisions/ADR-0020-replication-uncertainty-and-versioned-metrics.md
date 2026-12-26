# ADR-0020 — Replication-aware experiment metrics and versioned definitions

**Status:** Accepted

## Context

Single-sample and single-split metrics overstate certainty. Adding new experiment types
also changes metric semantics; overwriting definitions would make historical runs
impossible to interpret correctly.

## Decision

- Add `dataset_classification_cv` (repeated stratified k-fold, multiple seeds, pooled
  out-of-fold predictions, per-fold/per-seed metrics, deterministic bootstrap intervals).
- Add `llm_condition_replication` (prompt-variant × temperature conditions with
  within-condition repetitions, strict call cap) with validity, within/between-condition
  agreement, and majority-consensus metrics.
- Keep deterministic reference calculations; encode uncertainty as confidence intervals
  in metric `details`, with declared resamples/confidence/seed.
- Keep old metric definition versions and insert new versions lazily on evaluation; run
  results retain the definitions applied at evaluation time.
- Enforce strict allow-lists per experiment type and keep the experiment registry the
  sole source of executable types.

## Consequences

- Reports show uncertainty and plan-level replication instead of single point values.
- Cross-version metric comparisons need the version label; the definitions table is
  append-only by version.
- No price or power analysis is implied; intervals are deterministic resampling of
  recorded data, not a guarantee of external validity.
