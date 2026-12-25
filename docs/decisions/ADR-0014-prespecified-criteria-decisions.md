# ADR-0014 — Hypothesis verdicts from prespecified criteria only

**Status:** Accepted

## Context

Allowing an analyst or model to decide whether a hypothesis was supported creates
post-hoc reasoning, threshold changes, and optimistic interpretation. The platform needs
a mechanical, auditable link from experiment configuration to verdict.

## Decision

- Freeze evaluation criteria and parameter snapshots in `experiment_configurations` when
  an experiment is proposed.
- Compute per-run metrics deterministically; aggregate across completed runs of the same
  configuration by mean; apply operator/threshold comparisons.
- Mark `SUPPORTED` only when every considered experiment is completed and every
  criterion passes. Any failed criterion yields `NOT_SUPPORTED`; missing metrics,
  criteria, runs, or incomplete experiments yield `INCONCLUSIVE`.
- Recompute verdict consistency during audit and fail the audit on a mismatch.
- Create an experiment-conclusion claim with support status tied to the verdict and
  evidence records for the contributing runs.

## Consequences

- Human approval still governs whether an experiment runs; it cannot silently alter
  thresholds (that requires a new configuration/experiment).
- Model narrative is analysis only and cannot change a verdict.
- With no experiments, hypotheses remain untested rather than being assigned a result.
