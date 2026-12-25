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
