# ORION Benchmark Framework

`orion-benchmark` is a repeatable, offline benchmark harness for ORION's research
pipeline. It runs each case in a temporary SQLite database with a deterministic
literature fixture, the explicitly-labelled mock provider, and the demo responder.
No case contacts an external provider, executes generated code, or uses credentials.

## Run

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv run --no-sync orion-benchmark --format markdown
uv run --no-sync orion-benchmark --format json --output /tmp/orion-benchmark.json
uv run --no-sync orion-benchmark --case stats.metric_reference
```

Exit code is 0 only when every selected case passes. A failing case or suite is never
reported as passing.

## Categories and cases

| Category | Cases | What is measured |
| --- | --- | --- |
| End-to-end workflow | `e2e.approved_supported`, `e2e.approval_gate` | Review gate, approval gating, completion, report generation, audit |
| Hypothesis and experiment design | `design.contract` | Falsifiability, variables, source traceability, registered types, prespecified criteria |
| Literature and evidence | `evidence.metadata_verification` | Metadata-only semantics, unverified-before-audit state, evidence coverage |
| Statistical evaluation | `stats.metric_reference`, `stats.criterion_failure` | Reference formulas, missing inputs, negative verdicts from criteria |
| Audit integrity | `audit.missing_citation` | Detection of evidence-requiring claims without citations |
| Reproducibility | `repro.provenance` | Configuration checksum, seed, environment, prompt versions, artifact hashes |
| Report quality | `report.contract` | Required sections, per-section provenance, limitations, four export formats |
| Safety guardrails | `safety.allowlist`, `safety.prompt_injection` | Execution allow-list, illegal transitions, injected metadata |

`benchmarks/reports/latest.md` and `latest.json` are generated from a real run and
committed as evidence. The benchmark measures ORION's workflow mechanics and guardrails;
it is not a scientific quality evaluation of an external model.

## Design

- Cases are Python functions registered in `packages/benchmarks/src/orion_benchmarks/cases.py`.
- Each case returns a list of explicit `CheckResult` assertions with optional evidence.
- A case passes only when all checks pass and no exception occurs.
- Category scores are `passed / total`; the overall score is the same over all cases.
- Environment, version, timestamps, duration, and case results are included in the report.
- The harness never calls a real literature or model provider. This is intentional:
  benchmark runs must be deterministic and independent of network availability.
