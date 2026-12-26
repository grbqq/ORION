# Benchmark Architecture

`orion-benchmark` (package `orion-benchmarks`) is an offline, repeatable benchmark suite
defined by categories, cases, checks, and a scored report. It uses temporary SQLite
environments, a deterministic literature fixture, and the demo mock provider, so results
are stable and do not depend on external services or credentials.

- **Categories:** end-to-end workflow, hypothesis/experiment design, literature/evidence,
  statistical evaluation, audit integrity, reproducibility, report quality, safety.
- **Cases:** 11 cases across those categories, each returning explicit named checks.
- **Scoring:** a case passes only if all checks pass and no exception occurs; category
  and overall scores are passed/total.
- **Report:** suite version, timestamps, duration, environment facts, category scores,
  case checks and details; JSON and Markdown via CLI.
- **Safety:** benchmark cases run no generated code and no network calls. The injected
  prompt-injection case asserts that execution remains limited to registered types.
- **Limitations:** this measures ORION's own mechanics and guardrails, not the scientific
  capability of a model. The mock provider and fixture are intentional and disclosed.


## Campaign layer (0.2.0)

`orion-campaign` (or `orion-benchmark campaign run`) runs the same suite repeated across
multiple provider/model profiles. A JSON manifest selects cases, repetitions, and
profiles; reports aggregate per profile, category, and case, and record token/cost
accounting. The default manifest has two deterministic mock profiles (`stable` and
`noisy`) so the report measures workflow mechanics and guardrails, not scientific model
quality. Mock cost is reported as `USD 0.00` with a `mock_no_charge` basis, not a price
estimate.

Non-mock profiles are fail-closed: both the explicit CLI/API `--allow-paid-providers`
flag and `ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1`, plus configured credentials, are
required before any case runs. Campaigns additionally honor the global
`ORION_ALLOW_PAID_PROVIDER_CALLS` guard for workflow model calls. Tests and CI use mock
profiles only. See [ADR-0019](../decisions/ADR-0019-paid-provider-opt-in-and-campaign-gating.md)
and [benchmarks/README.md](../../benchmarks/README.md).
