# ADR-0013 — Deterministic audit primary, model review advisory

**Status:** Accepted

## Context

An LLM asked to review research can raise useful concerns but can also hallucinate or be
manipulated by injected text. An audit that relied on it would not be independent in a
meaningful sense.

## Decision

- Implement deterministic checks for evidence coverage, citation integrity, protocol
  existence, reproducibility metadata, verdict consistency, metric recomputation,
  dataset checksums, and report limitations.
- Verify source metadata externally when a literature service is available using DOI
  lookup and a bounded title/year similarity check; record the method and timestamp.
- Allow an `AUDITOR` agent to add advisory findings with
  `verification_method=MODEL_REVIEW`; never let those findings change deterministic
  results or upgrade claim support.
- Record audit type and model-assistance flag; state prominently that model review is
  advisory.

## Consequences

- Audits are reproducible and meaningful offline for internal consistency.
- Metadata verification is still not semantic verification; the evidence model and report
  limitations state this.
- External metadata provider failures reduce verification (warnings) rather than
  producing false passes.
