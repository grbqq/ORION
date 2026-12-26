# ADR-0019 — Paid provider calls require explicit opt-in

**Status:** Accepted

## Context

A configured API key should not imply that an operator consented to spending money on
model calls. Benchmark campaigns and automated research can multiply calls quickly, and
the 0.2.0 development constraint is to incur no paid API costs without explicit
permission.

## Decision

- `ORION_ALLOW_PAID_PROVIDER_CALLS` defaults to `false`. The workspace provider resolver
  refuses non-mock providers unless it is explicitly true; no network call is attempted.
- The API exposes `paid_provider_calls_allowed` and `deepseek_key_configured` as booleans.
  Credentials never cross the API boundary.
- Benchmark campaigns use a second gate: non-mock profiles require both
  `--allow-paid-providers` (or `allow_paid_providers=True`) and
  `ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1`, plus provider credentials in the process
  environment. Missing requirements fail closed before any case runs.
- Campaign reports record gating and cost basis. Mock profiles report zero cost with
  `mock_no_charge`/mock-estimated tokens; they are not a price estimate.
- Tests and CI use mock providers only; no paid call is made.

## Consequences

- A key present in the environment is not sufficient to spend money; operators must
  take a second explicit action, or set the env for the worker.
- Real model research and campaign runs are available but were not executed in the
  cost-free development environment; their results remain unverified until an operator
  enables them and supplies credentials.
