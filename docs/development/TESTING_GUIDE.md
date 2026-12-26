# Testing Guide

## 1. Test layout

| Directory | Purpose |
| --- | --- |
| `tests/unit/` | Pure functions: config, security, logging, state machines, metrics, experiment calculations |
| `tests/integration/` | Database sessions, migrations, service transactions, API-to-service behaviour, workflow/E2E, security regressions, benchmark harness |
| `tests/contract/` | Package boundaries, provider interfaces, output schemas |
| `apps/web/src/**/*.test.ts` | Frontend unit tests (Vitest): format/status/URL/error/graph/reference helpers and API client |
| `benchmarks/` | Offline benchmark suite (`orion-benchmark`) and committed reports |

Run everything:

```bash
uv run pytest
```

## 2. Markers

- `integration`: needs a database engine (SQLite by default).
- `postgres`: needs a real PostgreSQL server (`ORION_TEST_DATABASE_URL` or CI service).
- `security`: security regression test.
- `e2e`: complete workflow test.
- `benchmark`: benchmark/metric reference test.
- `live`: contacts external services; not enabled by default and never required for CI.

`live` tests must not be part of the default suite. External services are mocked or
served from recorded fixtures in unit/integration/contract tests.

## 3. Database testing

The default fast path uses SQLite with `PRAGMA foreign_keys=ON`. PostgreSQL is the
production target and is exercised in CI with a PostgreSQL 16 service using:

```bash
export ORION_TEST_DATABASE_URL="postgresql+psycopg://orion:orion_ci_password@localhost:5432/orion_test"
uv run pytest -m postgres
```

Locally without Docker or a system PostgreSQL, an optional embedded PostgreSQL server is
available through the `pgserver` dependency group:

```bash
uv sync --all-packages --group dev --group postgres
uv run pytest -m postgres
```

`pgserver` is a test/development convenience only. It is not used by ORION in
production, and its binaries are not shipped by ORION.

Tests must create their own data and must not rely on ordering. A migration test runs
Alembic against the configured test database and verifies constraints and downgrade
behaviour where supported.

## 4. Coverage

Target: at least **85% line coverage for `orion_core`**, measured with:

```bash
uv run pytest --cov=orion_core --cov-report=term-missing --cov-fail-under=85
```

Coverage is a floor, not proof of quality. Security, state-machine, workspace-isolation,
and metric reference tests are required regardless of the percentage.

## 5. Determinism

- Use the mock provider or scripted test providers; never require live API credits.
- Seed all stochastic processes; record seeds in experiment runs.
- Do not depend on wall-clock time except through injected timestamps/fixtures in tests
  that assert timing.
- Do not assert exact provider wording; assert validated structure and invariants.
- Benchmarks and metric tests use manually computed reference cases.

## 6. Security tests

Security tests must verify at least:

- unauthenticated requests to business routes are rejected;
- a valid key cannot read or mutate another workspace's resources;
- no API key, provider credential, or raw stack trace appears in logs/responses;
- artefact paths cannot escape the configured storage root;
- completed experiment runs cannot be modified;
- unknown experiment types or unregistered code paths are rejected;
- untrusted source text/model output is treated as data, not instructions;
- HTML exports sanitise script payloads;
- rate limiting is not implemented yet; do not deploy internet-facing without an edge
  rate limiter and treat this as a release blocker for public SaaS use.

## 7. CI

GitHub Actions runs lint, format, type checking, tests (including PostgreSQL integration
via a service container), coverage, the offline benchmark, dependency audit, frontend
lint/tests/build, and a Docker image build. CI results are not available locally; see
`STATUS.md` for what was actually run. The audit gate ignores the documented Pillow
advisory CVE-2026-137940 until a fixed release exists.


## 8. Benchmark and frontend verification

```bash
uv run orion-benchmark --format markdown
uv run orion-benchmark --format json --output /tmp/orion-benchmark.json
cd apps/web && npm test && npm run lint && npm run build
```

The benchmark suite uses temporary SQLite databases, a deterministic literature fixture,
and the labelled mock provider. It is offline by design. Frontend tests are Vitest unit
tests; the live browser smoke described in STATUS used a temporary Playwright install not
committed to the repository.

## 0.2.0 suites and checks

- Durable runtime: `tests/integration/test_workflow_jobs.py` (claim/heartbeat/finish,
  lease reclaim, exhausted attempts) and API job assertions in
  `tests/integration/test_workflow_api.py`.
- SSE: `tests/integration/test_event_stream.py` (cursor replay, tail start, foreign
  cursor 404 at the route, terminal close) plus frontend `liveStream.test.ts` for parse /
  merge / reconnect / fallback.
- Evidence verification: `tests/integration/test_evidence_verification.py` (service,
  human review, quote checks, superseding, API, cross-workspace) and workflow/report
  assertions.
- Experiments: `tests/unit/test_experiment_registry.py`, `test_experiment_runners.py`,
  `test_agent_experiment_contracts.py`, and API/runner tests; condition-replication API
  run is covered.
- Campaign: `tests/integration/test_campaign_harness.py` (scoring, repeatability,
  accounting, gating, CLI) and the benchmark harness tests.
- Migrations: `tests/integration/test_migrations.py` asserts both `agent_runs` and
  `prompt_templates` include `EVIDENCE_VERIFIER`, plus the new tables.
- Workflow failure redaction: `tests/unit/test_workflow_errors.py`.
- `uv run --no-sync orion-campaign run --manifest
  packages/benchmarks/src/orion_benchmarks/manifests/ci-campaign.json
  --fail-on-failing-profiles` is the CI campaign check; it must not be run with
  `--allow-paid-providers`.
