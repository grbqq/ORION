# ADR-0005: Deterministic verification is primary; model review is advisory

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

ORION is meant to investigate whether autonomous research systems can produce
reproducible, evidence-grounded research. A second model opinion is cheap and can
surface issues, but it is not independent scientific verification: models can share
training data, failure modes, and prompt susceptibility. The auditor must be able to
distinguish what was mechanically verified from what a model suggested.

## Decision

- The auditor runs deterministic checks first (existence/consistency of sources,
  citation-reference integrity, evidence presence, configuration snapshots, run
  provenance, dataset checksums, recomputation of stored metrics where inputs allow,
  required limitations, and status/verdict consistency).
- Each finding records `check_id`, description, result, evidence, severity,
  verification method, and timestamp. Deterministic findings use
  `verification_method = deterministic` (or `metadata_lookup` where external metadata is
  compared).
- An optional model review produces findings marked `verification_method = model_review`
  with severity typically `INFO`–`MEDIUM`. It can never mark a deterministic failure as
  passed, suppress a deterministic finding, or change a hypothesis verdict.
- Citation verification distinguishes (a) source existence/metadata match from
  (b) claim support. Automated metadata checks can establish (a). Claim support is only
  asserted when a recorded evidence excerpt and method establish it; otherwise the
  claim remains unverified/inconclusive and is flagged for human review.
- Reports and UI clearly label model-generated/al advisory content and audit method.
- Audit `FAIL` findings do not silently mutate results. They are reported, and the
  research record remains as produced.

## Alternatives considered

1. **Second-model review as the main auditor.** Cheap but not independent verification
   and invites false assurance. Rejected.
2. **Deterministic checks only.** Safe but misses semantic concerns models might flag;
   acceptable fallback if no provider is available, but optional model review adds
   value as advisory.
3. **Human-only audit.** Not practical at each run; supported implicitly as an external
   review, but not automated.

## Consequences

- Some scientific concerns cannot be automatically resolved and must be surfaced as
  unverified/limitations.
- Audit reports have an explicit distinction between mechanical and model evidence.
- Testing is deterministic; model review tests use scripted providers and assert it
  cannot override deterministic outcomes.
