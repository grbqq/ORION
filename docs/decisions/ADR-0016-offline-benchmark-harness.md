# ADR-0016 — Offline benchmark harness over live model evaluation

**Status:** Accepted

## Context

CI and contributors need reproducible evidence that ORION's workflow mechanics and
guardrails work. Network-dependent model or literature benchmarks would be flaky and
could not run without credentials; they would also blur the line between workflow
correctness and model quality.

## Decision

- Ship an offline benchmark package with temporary SQLite environments, a deterministic
  literature fixture, and the labelled demo mock provider.
- Define categories, cases, named checks, scoring, and Markdown/JSON reports.
- Cover end-to-end approval gating, design contracts, evidence verification, criterion
  verdicts, audit detection, reproducibility, reporting, and safety guardrails.
- Do not present benchmark results as evidence of real model quality.

## Consequences

- Benchmarks run in CI without secrets or network access and are fully repeatable.
- Model capability and real-literature quality are evaluated only through separate,
  explicitly labelled live evaluations (not required for CI).
