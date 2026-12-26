# ORION Development Status

> This file is updated after every phase. It records what was actually done and
> verified, not what is planned. Planned work is marked explicitly.

## Current state

- **Last completed phase:** 0.2.0 roadmap delivery — durable runtime, real-model
  guardrails, Evidence Verification 2.0, Advanced Experiment Lab, live dashboard, and
  scientific benchmark campaigns
- **Next phase:** 0.2.x hardening — API rate limiting, queue administration/worker
  health, live real-provider evaluation, full-text/support verification improvements
- **Date (UTC):** 2026-12-26
- **Branch:** `main`
- **Remote:** public GitHub repository at <https://github.com/grbqq/ORION>; `main` pushed.
- **Version:** 0.2.0

> Phase sections below are historical records of what was verified at the time. Statements
> such as "CI has not run" reflect that earlier point; they are superseded by the final
> snapshot and the post-release verification section at the end of this file.

### 0.1.0 final verification snapshot (historical)

- Backend: **236 passed**, 1 third-party TestClient deprecation warning; PostgreSQL-marked
  migration test passed with the local `pgserver` runtime.
- Coverage: `orion_core` **93.90%** (594 statements, 24 missed); coverage gate 85%.
- Ruff check/format: clean; 193 files formatted.
- mypy: success, 119 source files.
- `pip-audit --skip-editable`: one transitive advisory, CVE-2026-137940 in Pillow 13.0.0
  via ReportLab, with no fixed release available at the time. Accepted and documented in
  `SECURITY.md`; CI uses the scoped ignore. Not a clean audit result.
- Offline benchmark: **11/11** cases across 8 categories, recorded in
  `benchmarks/reports/latest.md` and `latest.json`.
- Frontend: `npm run build` passed; `npm run lint` 0 errors/0 warnings; Vitest **52/52**
  passed in 7 files; `npm audit` reports **0 vulnerabilities** after upgrading Vitest to
  5.1.2 (the earlier install reported critical advisories in Vitest/tinypool).
- CI: GitHub Actions run [51844630603](https://github.com/grbqq/ORION/actions/runs/51844630603)
  passed all three jobs: backend, frontend, and Docker API image build.
- Live browser smoke: all primary pages loaded against a local API with no console
  errors; screenshots are in `docs/assets/screenshots/`.
- Live workflow smoke: a real OpenAlex/Crossref metadata search reached the review gate,
  one approved `llm_stability` experiment ran with the labelled mock provider, the
  research completed, the audit was `PASSED_WITH_WARNINGS`, and a FINAL report was
  generated. This verifies the integration path, not real-model research quality.
- Not verified: Docker Compose runtime in this environment; live DeepSeek calls (no
  credential configured); real-model benchmark quality.

## Phase 0 — Repository inspection and architectural baseline

**Status:** COMPLETED

### Completed

- Inspected the workspace and confirmed there was no existing ORION repository.
- Verified available tooling: uv 0.13.14, Python 3.12.16 (uv-managed), Node 22.17.0,
  npm 10.9.2, Git 2.54.0, Playwright Chromium cache. Docker, system PostgreSQL, and
  pnpm are unavailable locally.
- Created a new standalone Git repository in `ORION/` with no remote.
- Created the architecture baseline:
  - `docs/architecture/SYSTEM_OVERVIEW.md`
  - `docs/architecture/MODULE_ARCHITECTURE.md`
  - `docs/architecture/DATA_ARCHITECTURE.md`
  - `docs/architecture/AGENT_ARCHITECTURE.md`
  - `docs/architecture/EXPERIMENT_ARCHITECTURE.md`
- Created ADRs 0001–0008.
- Created repository inspection report, roadmap, and this status file.
- Defined module boundaries, the 31-table data model, agent limits, experiment safety
  boundary, and security/auth direction.

### Files created

- `docs/development/REPOSITORY_INSPECTION.md`
- `docs/development/ROADMAP.md`
- `docs/development/STATUS.md`
- `docs/architecture/SYSTEM_OVERVIEW.md`
- `docs/architecture/MODULE_ARCHITECTURE.md`
- `docs/architecture/DATA_ARCHITECTURE.md`
- `docs/architecture/AGENT_ARCHITECTURE.md`
- `docs/architecture/EXPERIMENT_ARCHITECTURE.md`
- `docs/decisions/ADR-0001-...` through `ADR-0008-...`
- Empty directory skeleton under `apps/`, `packages/`, `infrastructure/`, `configs/`,
  `datasets/examples/`, `scripts/`, `tests/`, and `.github/workflows/`.

No application code has been implemented yet.

### Decisions

- Modular monolith, uv workspace, `orion_*` import packages (ADR-0001).
- PostgreSQL 16 + Alembic; SQLite for fast tests with a PostgreSQL CI path (ADR-0002).
- Workspace-scoped hashed API keys; environment-only provider secrets (ADR-0003).
- Registered experiment types only; no arbitrary generated code execution (ADR-0004).
- Deterministic verification primary; model review advisory (ADR-0005).
- Apache-2.0 license (ADR-0006).
- Content-addressed local artifacts (ADR-0007).
- Transactional services with a SQLAlchemy unit of work; no repository per table
  (ADR-0008).

### Tests executed

- None yet: no executable code exists. Workspace inspection commands only.
- Verification: `git rev-parse --is-inside-work-tree` failed at the workspace root
  before creation (confirming no existing repo); `git status` after initialization
  showed a clean new repository.
- Environment commands actually run: `uv --version`, Python 3.12 `--version`,
  `node --version`, `npm --version`, `docker --version` (not found),
  `psql --version` (not found), HTTPS reachability checks for OpenAlex/Crossref/PyPI.

### Known issues / limitations

- Docker is unavailable on this machine; Docker/Compose files will be statically
  validated but cannot be executed locally without installing Docker.
- No local PostgreSQL server is currently available. Real-PostgreSQL migration and
  integration verification needs a separate runtime (CI service or local install);
  results will be reported explicitly.
- No live AI provider credentials are present; provider work will be tested with mocks
  and recorded fixtures.

### Next phase

**Phase 1 — Project foundation.** Create the uv workspace and package metadata, core
configuration/logging, FastAPI application factory, health/readiness endpoints,
SQLAlchemy engine/session foundation, initial Alembic environment, test infrastructure,
environment template, and development Docker/Compose/CI foundations. Run tests and
static checks, then record actual results here.

## Phase 1 — Project foundation

**Status:** COMPLETED

### Completed

- Created a uv workspace with `orion-core`, `orion-infrastructure`, and `orion-api`
  distributions, a root lockfile, and a Python 3.12 pin.
- Implemented environment-driven settings with production validation and safe summaries.
- Implemented structured JSON/text logging with request/research context, secret
  redaction, and Uvicorn server-log forwarding.
- Implemented typed ORION errors, API key generation/hashing, and secret redaction.
- Implemented SQLAlchemy engine/session management for PostgreSQL and SQLite, with
  SQLite foreign-key enforcement and transactional `session_scope`.
- Implemented baseline FastAPI application factory, CORS, trusted hosts, request IDs,
  security headers, safe error envelope, request duration logging, in-process metrics,
  `/api/v1/health`, `/api/v1/ready`, and `/health`/`/ready` aliases.
- Implemented Alembic environment and `alembic.ini`; no schema migration exists yet
  (Phase 2).
- Added tests for config, security, logging, time, metrics, database basics, core
  import boundaries, and API behaviour.
- Added `.env.example`, Apache-2.0 `LICENSE`, `Dockerfile`, `.dockerignore`,
  `docker-compose.yml`, and a CI workflow.
- Added initial `README.md`, `DEVELOPMENT_GUIDE.md`, and `TESTING_GUIDE.md`.
- Verified an embedded PostgreSQL 16 server can start via the optional `pgserver` dev
  dependency (availability test only; no ORION schema yet).

### Files created

- Root: `pyproject.toml`, `uv.lock`, `.python-version`, `.env.example`, `LICENSE`,
  `README.md`, `alembic.ini`, `Dockerfile`, `.dockerignore`, `docker-compose.yml`,
  `.github/workflows/ci.yml`.
- `packages/core/src/orion_core/`: `__init__.py`, `config.py`, `errors.py`,
  `logging.py`, `security.py`, `time.py`.
- `infrastructure/src/orion_infrastructure/`: `database/base.py`,
  `database/session.py`, `execution/environment.py`, `observability/metrics.py`.
- `infrastructure/migrations/`: `env.py`, `script.py.mako`.
- `apps/api/src/orion_api/`: `__init__.py`, `main.py`, `dependencies.py`, `errors.py`,
  `middleware.py`, `routes/health.py`.
- `tests/`: `conftest.py`, `unit/test_*.py`, `integration/test_health.py`,
  `integration/test_database_foundation.py`, `contract/test_core_boundaries.py`.
- `docs/development/`: `DEVELOPMENT_GUIDE.md`, `TESTING_GUIDE.md`.

### Tests executed

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv sync --all-packages --group dev --group postgres --python "$HOME/.local/bin/python3.12"
uv run --no-sync pytest -q
uv run --no-sync pytest -q --cov=orion_core --cov-report=term-missing
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy packages apps infrastructure
uv run --no-sync pip-audit --skip-editable
```

### Test results

- `pytest -q`: **55 passed**, 1 warning (Starlette/FastAPI `TestClient` deprecation
  warning from the installed library versions).
- Core line coverage: **91%** overall (config 88%, errors 92%, logging 90%, security
  96%); 320 statements, 21 missed.
- `ruff check .`: all checks passed.
- `ruff format --check .`: 49 files already formatted.
- `mypy packages apps infrastructure`: success, no issues in 22 source files.
- `pip-audit --skip-editable`: no known vulnerabilities; the three editable ORION
  packages were skipped by the tool.
- YAML files `docker-compose.yml` and `.github/workflows/ci.yml` parse successfully.
- Live API smoke test with Uvicorn on `127.0.0.1`: `/api/v1/health` 200,
  `/api/v1/ready` 200, `/health` 200, `/openapi.json` lists `/api/v1/health` and
  `/api/v1/ready`. Structured JSON request logs (request ID, method, route, status,
  duration) were observed.

### Known issues / limitations

- **Docker was not executed.** `Dockerfile` and `docker-compose.yml` are unverified in
  this environment; CI includes an image-build job that has not run here.
- **No ORION schema or migration yet.** PostgreSQL is available only through the
  optional `pgserver` development dependency; no ORION migration has been applied.
- No business routes, authentication middleware, datasets, providers, or frontend exist
  yet.
- Uvicorn's first startup lines (before application lifespan) are plain text; logs after
  lifespan configuration are JSON.
- Third-party `TestClient` deprecation warning remains.
- CI workflow has not been executed on GitHub (no remote configured).
- README is an initial version and will be expanded as features land.

### Next phase

**Phase 2 — Domain core and database.** Implement enums and state machines, the full
ORM schema, Alembic initial migration, bootstrap/auth with workspace-scoped API keys,
project/research services and routes, workspace isolation, and migration tests
(including PostgreSQL via `pgserver`/CI).

## Phase 2 — Domain core and database

**Status:** COMPLETED

### Completed

- Implemented domain enums and pure state machines for projects, research,
  hypotheses, experiments, and experiment runs, with invalid transitions rejected as
  `409 invalid_state_transition`.
- Implemented the complete ORM schema: 31 tables covering identity, research, AI
  execution, literature/evidence, hypotheses, experiments/datasets/artifacts,
  evaluation, audit, and reporting.
  - UUID primary keys, workspace scope, UTC timestamps, foreign keys, check
    constraints, unique constraints, and partial unique indexes.
  - JSON columns use JSONB on PostgreSQL and JSON on SQLite.
  - Split ORM package under `infrastructure/src/orion_infrastructure/database/models/`.
- Created the initial Alembic migration (`fc6c4f61f46c`).
- Implemented API-key authentication with SHA-256 hashed keys, revocation checks,
  `last_used_at` updates, and workspace-scoped principals.
- Implemented the `orion-bootstrap` CLI (also `python -m orion_api.bootstrap`):
  migration check, workspace/user/provider-config creation, one-time key output.
- Implemented project CRUD and research creation/read/tasks/events services and HTTP
  routes with pagination, validation, consistent error envelopes, and workspace
  isolation.
- Implemented project lifecycle policy: draft activation on first research, read-only
  archived projects, refusal to delete projects with research, refusal to close
  projects with active research.
- Implemented research event recording and an internal status-transition helper used
  by tests and later workflow phases.
- Added domain event constants in `orion_core.events`.
- Updated README, development guide, data architecture, and wrote
  `docs/api/API_REFERENCE.md`.
- Extended test fixtures with database schema setup, workspace bootstrap, two-workspace
  isolation support, and auth headers.

### Files created

- `infrastructure/src/orion_infrastructure/database/models/`: `common.py`, `identity.py`,
  `research.py`, `agents.py`, `literature.py`, `hypotheses.py`, `experiments.py`,
  `evaluation.py`, `verification.py`, `reporting.py`, `__init__.py`.
- `infrastructure/migrations/versions/fc6c4f61f46c_initial_orion_schema.py`.
- `packages/core/src/orion_core/domain/`: enums, state machines, shared types.
- `packages/core/src/orion_core/events/`.
- `packages/research/`: distribution with auth, project service, research service,
  schemas, events, pagination.
- `apps/api/src/orion_api/`: `auth.py`, `bootstrap.py`, `startup.py`,
  `routes/projects.py`, `routes/research.py`.
- Tests: `test_state_machines.py`, `test_auth.py`, `test_projects_api.py`,
  `test_research_api.py`, `test_migrations.py`, `test_bootstrap_cli.py`.
- `docs/api/API_REFERENCE.md`.

### Tests executed

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv sync --all-packages --group dev --group postgres --python "$HOME/.local/bin/python3.12"
uv run --no-sync pytest -q
uv run --no-sync pytest -q --cov=orion_core --cov-report=term-missing
uv run --no-sync pytest -m postgres -q -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy packages apps infrastructure
uv run --no-sync pip-audit --skip-editable
```

Additional verification actually executed:

- Alembic `upgrade head`, `check`, and `downgrade base` on SQLite and on an embedded
  PostgreSQL 16 server (`pgserver`), including partial-index, check-constraint,
  JSONB-type, and enum-constraint checks.
- Manual Uvicorn + bootstrap smoke test against a freshly migrated SQLite database:
  unauthenticated `/api/v1/projects` → 401; authenticated list → 200; create project →
  201; token absent from stderr.

### Test results

- `pytest -q`: **96 passed**, 1 third-party deprecation warning.
- PostgreSQL-marked suite: **1 passed** (migration upgrade/check/downgrade against
  PostgreSQL; not skipped).
- `orion_core` coverage: **94%** (545 statements, 24 missed); target ≥85%.
- `alembic check`: **no new upgrade operations detected** on SQLite; the migration
  test also runs `command.check` on PostgreSQL.
- `ruff check .`: all checks passed; `ruff format --check .`: 84 files formatted.
- `mypy packages apps infrastructure`: success, 50 source files.
- `pip-audit --skip-editable`: no known vulnerabilities (editable workspace packages
  skipped).
- Smoke test: bootstrap issued a key, key did not appear in stderr; API returned
  expected 401/200/201 statuses.

### Known issues / limitations

- Repository interfaces per entity were intentionally replaced by workspace-scoped
  service queries over a SQLAlchemy unit of work; see ADR-0008. Protocols for external
  boundaries (providers, artifact store, literature clients) will arrive with those
  boundaries. This is a documented deviation from the Phase 2 task list.
- Research workflow control routes (`start`, `pause`, `resume`, `cancel`), workflow
  execution, evidence, experiments, evaluation, audit, and reporting are not yet
  implemented as APIs.
- Rate limiting, artifact storage, and dataset upload endpoints are not implemented
  yet.
- `orion-bootstrap` creates a new key on every successful invocation by design; there
  is no key-revocation CLI or endpoint yet.
- Docker/Compose remain unexecuted locally; CI has not run on GitHub.
- The only PostgreSQL run used `pgserver` (PostgreSQL 16) locally; the CI PostgreSQL
  service path has not executed in this environment.

### Next phase

**Phase 3 — Provider infrastructure.** Implement the provider-independent contract,
DeepSeek adapter with timeouts/retries/usage, deterministic offline mock provider,
provider configuration factory, invocation/agent-run recording primitives, and
contract/unit tests without external API credits.

## Phase 3 — Provider infrastructure

**Status:** COMPLETED (live DeepSeek API call not executed; no credential available)

### Completed

- Implemented the provider-independent `ModelProvider` contract with typed
  `ChatMessage`, `GenerationRequest`, `ModelResponse`, `TokenUsage`, and
  `StructuredGeneration`.
- Implemented `DeepSeekProvider` over HTTPX:
  - current `deepseek-flash` default model (configurable; current API also documents
    `deepseek-v4-pro`);
  - explicit thinking toggle (disabled by default, configurable);
  - JSON mode plus schema instruction for structured output;
  - typed errors, safe messages, no prompt/response/credential logging;
  - bounded retries for 408/429/5xx and transport failures, exponential backoff,
    `Retry-After` (numeric and HTTP-date) with a cap;
  - per-call timeouts; missing usage preserved as `None` with an estimated flag only
    for the mock;
  - documented seed limitation: current DeepSeek API does not expose a seed, so the
    adapter does not transmit one or claim determinism.
- Implemented `MockProvider`: offline scripted queue or sync/async responder, scripted
  errors, estimated usage, structured-output validation, explicit exhaustion error.
- Implemented validated non-secret `ProviderConfig` / `ProviderDefaults` and the
  provider factory; credentials come only from environment-backed settings.
- Added contract tests enforcing provider import isolation and common behaviour.
- Added 46 provider tests using `httpx.MockTransport`; no network or API credits needed.
- Documented the provider architecture and recorded ADR-0009. Updated README.

### Files created

- `packages/providers/src/orion_providers/`: `base.py`, `config.py`, `deepseek.py`,
  `mock.py`, `factory.py`, `errors.py`, `__init__.py`.
- `packages/providers/pyproject.toml`.
- `tests/unit/test_provider_base.py`, `tests/unit/test_deepseek_provider.py`,
  `tests/contract/test_provider_contract.py`.
- `docs/architecture/PROVIDER_ARCHITECTURE.md`.
- `docs/decisions/ADR-0009-provider-contract-and-current-deepseek-api.md`.

### Tests executed

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv run --no-sync pytest -q
uv run --no-sync pytest -q --cov=orion_core --cov=orion_providers --cov-report=term-missing
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy packages apps infrastructure
uv run --no-sync pip-audit --skip-editable
```

### Test results

- Full suite: **142 passed**, 1 third-party deprecation warning.
- Provider tests: **46 passed** (base, mock, DeepSeek wire contract, contract tests).
- `orion_core` coverage: **94%** (551 statements, 23 missed).
- `orion_providers` coverage: **92%** (444 statements, 25 missed).
- Combined core+providers coverage: **93%**.
- `ruff check .`: all checks passed; `ruff format --check .`: 98 files formatted.
- `mypy packages apps infrastructure`: success, 58 source files.
- `pip-audit --skip-editable`: no known vulnerabilities; editable workspace packages
  skipped.
- All provider wire tests used `httpx.MockTransport`; no live provider call was made.

### Known issues / limitations

- Live DeepSeek API behaviour was not executed; there is no credential in the
  environment. Wire behaviour is tested against synthetic responses only.
- DeepSeek does not expose a seed; requested seeds are recorded as requested, not
  honoured. `llm_stability` must interpret agreement accordingly.
- No streaming, tool/function calling, native JSON-Schema enforcement, or generic
  arbitrary OpenAI-compatible endpoint configuration yet.
- Provider-level retries are not separate `model_invocations` rows; one row per logical
  call will record retry count, with retry details in structured logs.
- Provider settings API and UI are not implemented; configuration is bootstrap/env
  based.
- Docker/Compose remain unexecuted locally; CI has not run on GitHub.

### Next phase

**Phase 4 — Literature and evidence.** Implement OpenAlex/Crossref clients with
timeouts and fixtures, metadata normalisation/deduplication, source persistence,
claims/citations/evidence relations, literature APIs, and honest citation-status
semantics (metadata existence versus claim support).

## Phase 4 — Literature and evidence

**Status:** COMPLETED

### Completed

- Implemented `orion-literature` with a `LiteratureClient` contract and real HTTPX
  clients for OpenAlex and Crossref:
  - metadata search, DOI lookup, bounded timeouts/retries, `Retry-After`;
  - optional polite-pool contact email, descriptive User-Agent, per-client 0.2s request
    interval;
  - in-process 15-minute TTL/LRU search-page cache;
  - no full-text/PDF downloads, no access-control bypass.
- Implemented normalisation: DOI/ORCID/ID/URL/year sanitisation, plain-text abstracts
  (OpenAlex inverted-index reconstruction; Crossref JATS stripping), bounded fields,
  provider provenance.
- Implemented deduplication within a search batch and against persisted sources, with
  provider-record merging and reuse of existing rows without silent rewrites.
- Implemented source persistence with `UNVERIFIED` initial status and a search event;
  partial provider failures are reported; all-provider failure returns a safe
  `502 literature_search_failed` and records a failure event.
- Implemented claims, citations, and evidence-record services with explicit layered
  semantics: citation linking marks a claim `EVIDENCE_LINKED`, not supported; source
  and citation verification remain `UNVERIFIED`; evidence direction defaults to
  `UNASSESSED`.
- Added workspace-scoped read APIs: search sources, list sources (with `q` filter),
  source detail with citing claims, list claims, claim detail with citations/evidence.
- Added unit, contract, and integration tests with fake literature clients; tests do
  not require external network access.
- Wrote `docs/architecture/LITERATURE_ARCHITECTURE.md`, ADR-0010, and ADR-0011;
  updated API reference, README, development guide, and data architecture.
- Performed manual live smoke tests against real OpenAlex and Crossref endpoints and a
  live API search through a migrated SQLite instance.

### Files created

- `packages/literature/`: distribution with `models.py`, `normalization.py`, `cache.py`,
  `transport.py`, `schemas.py`, `service.py`, `evidence.py`, `factory.py`, and
  `clients/{base,openalex,crossref}.py`.
- `apps/api/src/orion_api/routes/literature.py`.
- `tests/unit/test_literature_{normalization,support,transport,clients}.py`.
- `tests/contract/test_literature_contract.py`.
- `tests/integration/test_literature_api.py`.
- `docs/architecture/LITERATURE_ARCHITECTURE.md`.
- `docs/decisions/ADR-0010-metadata-existence-is-not-claim-support.md`,
  `docs/decisions/ADR-0011-polite-literature-clients-and-in-process-cache.md`.

### Tests executed

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv run --no-sync pytest -q
uv run --no-sync pytest -q --cov=orion_core --cov=orion_providers --cov=orion_literature --cov-report=term-missing
uv run --no-sync pytest -m postgres -q -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy packages apps infrastructure
uv run --no-sync pip-audit --skip-editable
```

Additional manual verification:

- Real OpenAlex search (`retrieval augmented generation`, limit 3): 3 sources returned,
  reported total 287,049; DOI lookup matched the title; 9 authors and a 1,290-character
  reconstructed abstract on the first record.
- Real Crossref search: 3 sources returned, reported total 1,014,213; first record had a
  DOI, year 2024, and no abstract/author list; DOI lookup matched the title.
- Live API search (migrated SQLite, bootstrap, Uvicorn, authenticated POST): HTTP 200;
  both providers succeeded; 4 sources stored and listed; first source
  `Active Retrieval Augmented Generation`, DOI `10.18653/v1/2023.emnlp-main.495`,
  provider `openalex`, status `UNVERIFIED`.

### Test results

- Full suite: **201 passed**, 1 third-party deprecation warning.
- PostgreSQL-marked migration test: passed (not skipped).
- Coverage: `orion_core` **94%**, `orion_providers` **92%**, `orion_literature` **87%**;
  combined core+providers+literature **90%**.
- `ruff check .`: all checks passed; `ruff format --check .`: 121 files formatted.
- `mypy packages apps infrastructure`: success, 75 source files.
- `pip-audit --skip-editable`: no known vulnerabilities.
- No live provider call is part of the automated test suite.

### Known issues / limitations

- Semantic Scholar is not implemented; no automated tests depend on it.
- No full-text access or automated semantic claim-support verification. Metadata
  existence is deliberately not treated as support.
- `sources.crossref_id` remains `NULL`; DOI is the Crossref identifier in this release.
- Source/citation verification is not implemented yet; the auditor phase must perform
  it. Evidence coverage will be low until then.
- Claim/citation/evidence write paths exist only as services, not HTTP endpoints; the
  workflow phase will create them.
- Cache is in-process and not shared/persistent; HTTP-route rate limiting for searches
  is not yet enforced.
- Literature search routes are async while database access remains synchronous; loads
  are small/local, but this should be revisited for high-volume deployment.
- Docker/Compose remain unexecuted locally; CI has not run on GitHub.

### Next phase

**Phase 5 — Research workflow and agent runtime.** Implement prompt templates, typed
agent outputs for the seven logical roles, execution limits, retry/repair, pause/cancel
checkpoints, workflow orchestration through literature → hypotheses → experiment
design, review gate, and agent/model-invocation records.

## Phase 5 — Research workflow and agent runtime

**Status:** COMPLETED

### Completed

- Agent runtime with seven roles (`PLANNER`, `LITERATURE_ANALYST`,
  `HYPOTHESIS_GENERATOR`, `EXPERIMENT_DESIGNER`, `RESEARCH_ANALYST`, `AUDITOR`,
  `REPORT_WRITER`), versioned model prompts with content hashes, typed Pydantic outputs,
  bounded calls/tokens/wall-clock, one schema-repair attempt, and persisted `AgentRun` /
  `ModelInvocation` rows.
- Workflow orchestration with durable research tasks for planning, literature search,
  literature analysis, hypotheses, experiment design, execution, evaluation, analysis,
  audit, and reporting.
- Human review gate, explicit experiment approval, cooperative pause/cancel, failure
  recovery from `FAILED`, and provider lifecycle management.
- Deterministic offline demo responder for the `mock` provider, explicitly labelled;
  model outputs treated as untrusted drafts.
- `POST /research/{id}/start|pause|resume|cancel|continue` endpoints.
- Tests for initial workflow, review gate, pending-review blocking, approve/run/continue,
  pause/resume, cancel, and failure states.

### Files created/modified (high level)

- `packages/agents/**`, `packages/research/src/orion_research/{workflow,demo,providers}.py`.
- `apps/api/src/orion_api/routes/{research,meta,audits,reports,knowledge}.py` and wiring.
- `tests/integration/test_agent_runtime.py`, `test_workflow_api.py`.
- Workflow architecture and ADR-0012.

### Tests / verification

- Workflow integration tests: 5 passed; agent runtime tests: passed.
- No real DeepSeek calls were made.

## Phase 6 — Hypotheses and controlled experiments

**Status:** COMPLETED

### Completed

- Hypothesis service/API with variables, assumptions, expected observations,
  falsification criteria, source links, and state transitions.
- Experiment registry and allow-list: `llm_stability` and `dataset_classification` only.
  Strict parameter validation, criteria allow-list by type, unknown types rejected.
- Dataset registration from CSV with SHA-256 checksum, row/column metadata, provenance,
  and size/row limits; dataset file verification before use.
- Experiment configuration snapshots with canonical checksums, human approval/rejection,
  run execution, failed-run retry semantics, immutable completed experiments/runs.
- Artifacts: result JSON, logs, prediction CSV; content-addressed storage; authenticated
  workspace-scoped downloads.
- Reproducibility metadata: provider/model, seed, app version, git commit, environment,
  prompt template versions/hashes.
- Tests for approval gating, validation, invalid choice handling, metrics, artifacts,
  and CSV classification end-to-end.

### Files created/modified

- `packages/hypotheses/**`, `packages/experiments/**`, `packages/storage/**`.
- `apps/api/src/orion_api/routes/{hypotheses,experiments}.py`.
- `tests/integration/test_experiments_api.py`, `tests/unit/test_storage.py`.

## Phase 7 — Evaluation, audit, and benchmarks

**Status:** COMPLETED

### Completed

- Metric definitions registry with version, formula, unit, interpretation, limitations,
  and directionality; pure reference calculations for stability and classification
  metrics; criteria evaluation and deterministic research-level metrics.
- Hypothesis decisions from prespecified criteria only; conclusion claims with
  experiment evidence (support/refute/inconclusive).
- Independent audit: 13 deterministic checks (sources, citations, evidence, hypotheses,
  experiments, reproducibility, metric recomputation, dataset checksums, report
  limitations), source DOI metadata verification, human/method labels, and optional
  model review marked advisory.
- Research-level evidence coverage and experiment completion rate.
- Offline benchmark harness: 11 cases, 8 categories, explicit checks, scoring, Markdown
  and JSON reports, CLI; 11/11 pass.
- Tests for metrics, criteria, decisions, audit findings, and benchmark scoring.

### Files created/modified

- `packages/evaluation/**`, `packages/auditor/**`, `packages/benchmarks/**`,
  `benchmarks/**`, `tests/unit/test_evaluation_metrics.py`,
  `tests/integration/test_benchmark_harness.py`.
- Audit/evaluation/benchmark architecture docs and ADRs 0013, 0014, 0016.

## Phase 8 — Reporting

**Status:** COMPLETED

### Completed

- Versioned structured reports with sections built from persisted data: abstract,
  executive summary, question, methodology, literature, hypotheses, design, results,
  statistics, evidence assessment, audit findings, limitations, conclusion, references,
  reproducibility.
- Per-section provenance, model-narrative labelling, references, and explicit
  limitations.
- Markdown, sanitized HTML, JSON, and Unicode-capable PDF exports; bundled DejaVu Sans
  font and license.
- Manual report generation endpoint; workflow Report Writer stage.

### Files created/modified

- `packages/reporting/**`, `apps/api/src/orion_api/routes/reports.py`,
  `packages/reporting/src/orion_reporting/fonts/**`.
- Reporting architecture and ADR-0015.

## Phase 9 — Web application

**Status:** COMPLETED

### Completed

- React/TypeScript/Vite/Tailwind app under `apps/web` with Connect, Overview, Research
  index/workspace, Literature, Hypotheses, Experiments, Reports/Audits, Knowledge graph,
  and Settings pages; responsive shell, light/dark/system theme, accessible controls,
  loading/empty/error/retry states.
- Real API integration with typed contracts, authenticated fetch and blob downloads,
  token verification-before-store, 401 handling, polling, and safe Markdown rendering.
- Provider settings UI showing only non-secret configuration and a DeepSeek-key boolean;
  no credential inputs.
- 52 Vitest tests, lint clean, production build passing.
- Lead-run live browser smoke (Playwright) against a local API: dashboard, research
  workspace, literature, hypotheses, experiments, reports, graph, settings loaded without
  console errors; screenshots captured under `docs/assets/screenshots/`.
- API/frontend contract reconciliation: overview, workspace, providers, reports,
  experiments/runs, audit summary, knowledge graph.

### Files created/modified

- `apps/web/**`; frontend architecture doc; screenshots.

### Limitations

- No manual experiment/dataset creation UI; catalog/report-reference resolution reads at
  most 100 records per collection; no browser E2E harness is committed (Lead smoke used a
  temporary Playwright install); polling rather than SSE.

## Phase 10 — Integration, security, and release preparation

**Status:** COMPLETED

### Completed

- End-to-end API tests covering the complete workflow; security checks for workspace
  isolation, auth, secret exclusion, allow-listed execution, and prompt-injection
  metadata; contract tests for provider/literature clients.
- CI workflow: backend lint/format/type/tests/coverage/benchmark/dependency-audit;
  frontend lint/tests/build; Docker image build job (not executed locally).
- Documentation and community files: README, architecture docs, ADRs 0012–0016, API
  reference, threat model, security policy, contributing guide, code of conduct, release
  checklist, changelog, benchmark reports, screenshots.
- Static checks and test/benchmark results recorded above.

### Verification actually run

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv run --no-sync pytest -q                                       # 236 passed
uv run --no-sync pytest -q --cov=orion_core --cov-fail-under=85  # 93.90%
uv run --no-sync ruff check .                                    # clean
uv run --no-sync ruff format --check .                           # 193 files
uv run --no-sync mypy packages apps infrastructure               # success, 119 files
uv run --no-sync pip-audit --skip-editable                       # 1 advisory (Pillow)
uv run --no-sync orion-benchmark --format markdown               # 11/11
cd apps/web && npm run build && npm run lint && npm test          # pass; 52/52
```

### Known issues / limitations

- Docker Compose was not executed in this environment; the Docker API image build is
  verified by GitHub Actions CI.
- Live DeepSeek calls were not verified; only the adapter contracts and mock path.
- `pip-audit` is not clean: accepted Pillow 13.0.0 advisory, documented in SECURITY.md.
- The workflow background runner is in-process; no durable queue, no crash sweep, no
  cross-process lock; pause/cancel are cooperative at stage boundaries.
- No API rate limiting; no SSE/WebSocket; semantic claim support remains human/model
  assessment (model advice is not verification).
- Only two experiment types; dataset classification uses a single split.
- Benchmark results use mock/deterministic fixtures and do not measure real model quality.

### Next phase

Release hardening after 0.1.0: durable worker/queue, API rate limiting, recovery sweeper,
re-evaluate the Pillow advisory/upgrade, live DeepSeek evaluation campaign, richer
semantic evidence review, and broader experiment registry.


## Post-release verification — GitHub upload and CI

**Status:** COMPLETED

- Public repository created at <https://github.com/grbqq/ORION>; `main` tracks
  `origin/main`.
- First CI run failed before jobs started because a job-level `if` used `hashFiles`,
  which GitHub Actions does not allow there. The condition was removed and the workflow
  validated with `actionlint`.
- The Docker build then revealed that `packages/storage` had been hidden from Git by the
  old `.gitignore` rule `storage/`. The ignore rules are now repository-root anchored,
  and the storage package is tracked. This was a real remote-clone defect caught by CI.
- Backend CI failed when `ORION_ENVIRONMENT=test` was set because a defaults test did
  not isolate itself from ambient environment variables. The test now clears
  `ORION_*`/`DEEPSEEK_API_KEY` variables for that assertion.
- Final run: [51844630603](https://github.com/grbqq/ORION/actions/runs/51844630603) —
  backend, frontend, and Docker image build all passed.
- The 0.1.0 benchmark report still reflects its earlier recorded environment; the
  benchmark also ran successfully in CI.


## Release 0.2.0 — roadmap delivery

**Status:** COMPLETED (cost-free verification; paid providers not invoked)

Six roadmap workstreams were implemented, tested, and documented:

1. **Durable Research Runtime** — `workflow_jobs` with `QUEUED/RUNNING/SUCCEEDED/FAILED/
   CANCELLED`, `initial`/`continue` phases, lease claims (PostgreSQL
   `FOR UPDATE SKIP LOCKED`; SQLite local single-worker), heartbeat renewal, lease
   expiry reclamation, attempts/max-attempts, finalisation from research state, graceful
   cancellation requeue, job events, a jobs API, and `orion-worker`. API enqueues work;
   inline worker remains the local default. Docker Compose runs a separate worker.
2. **Real Model Research guardrails** — the DeepSeek adapter and both LLM experiment types
   are available, but all non-mock providers fail closed unless
   `ORION_ALLOW_PAID_PROVIDER_CALLS=true`. Campaigns additionally require
   `--allow-paid-providers` + `ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1` + credentials.
   No paid call was executed; live DeepSeek behavior remains unverified.
3. **Evidence Verification 2.0** — dedicated `EVIDENCE_VERIFIER` role/prompt,
   `claim_support_assessments` table, source-level verdicts/confidence/rationale,
   verbatim-only quote verification, superseding proposals, human ACCEPT/REJECT review,
   workflow stage, API, claim inspector UI, and report counts. Model proposals are
   advisory and never rewrite claim support.
4. **Advanced Experiment Lab** — `llm_condition_replication` and
   `dataset_classification_cv`, repeated seeds/folds, out-of-fold predictions,
   within/between-condition agreement, majority consensus, Wilson/bootstrap intervals,
   bounded calls, versioned metric definitions, and updated prompt/agent contracts.
5. **Live Research Dashboard** — authenticated SSE event stream consumed by fetch,
   cursor/reconnect/backoff/polling fallback, dedupe and scoped invalidation, live state
   chip, durable job card, task progress, run log viewer, artifact browser, and claim
   evidence/review UI.
6. **Scientific Benchmark Campaign** — manifest-driven multi-profile campaigns,
   repetitions, category/case aggregation, token/cost accounting, Markdown/JSON reports,
   `orion-campaign` CLI, stable/negative mock profiles, gating, CI step, and recorded
   reports.

### 0.2.0 verification actually run

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv run --no-sync pytest -q                                       # 329 passed
uv run --no-sync pytest -q --cov=orion_core --cov-fail-under=85  # 94.17%
uv run --no-sync ruff check .                                    # clean
uv run --no-sync ruff format --check .                           # clean
uv run --no-sync mypy packages apps infrastructure               # success, 135 files
uv run --no-sync orion-benchmark --format markdown               # 11/11
uv run --no-sync orion-campaign run --manifest \                 # stable CI manifest: 22/22
  packages/benchmarks/src/orion_benchmarks/manifests/ci-campaign.json   --fail-on-failing-profiles
cd apps/web && npm run typecheck && npm run lint && npm test && npm run build  # 85/85
```

- Default campaign report: **42/44** case executions; stable profile 22/22, noisy profile
  20/22 (intentionally fails `e2e.approved_supported`). Reports:
  `benchmarks/campaigns/campaign-orion-0.2.0-mock-campaign.{md,json}`.
- Frontend: 85 Vitest tests in 8 files; build passed; `npm audit` 0 vulnerabilities.
- Live runtime smoke (local, real API + web): durable job succeeded in 1 attempt;
  workflow task `evidence_verification` completed; support assessments created; SSE
  showed **Live stream**; jobs card showed attempt/worker; a human ACCEPT with note was
  recorded through the claim dialog; no console errors. A first live attempt exposed a
  missing `prompt_templates` role-constraint migration; it was fixed with migration
  `08fa332a3718`, and migration tests now cover both agent/prompt role constraints.
- CI: GitHub Actions run [51885395793](https://github.com/grbqq/ORION/actions/runs/51885395793) passed all three jobs for
  the 0.2.0 release code (backend: lint, format, mypy, 329 tests incl. PostgreSQL,
  coverage, benchmark, campaign, pip-audit; frontend; Docker image build).
- No API request to a paid provider was made. Docker Compose was not executed locally.
  `pip-audit` retains the documented Pillow CVE-2026-137940 advisory.

### Known limitations at 0.2.0

- Durable queue is database-backed and at-least-once; no external broker/dead-letter UI/
  per-worker health; SQLite should use one worker.
- No API-level rate limiting; pause/cancel are cooperative at stage boundaries.
- Evidence verification is abstract/quoted-text-only, one model pass, model confidence
  uncalibrated; human acceptance does not change claim support.
- Full-text/PDF ingestion and claim/citation write APIs are still absent.
- Real-provider research/campaign execution is gated and untested live (no paid calls).
- Benchmark/campaign results use deterministic mocks and measure ORION mechanics, not
  real model quality.
- Docker Compose runtime not executed locally; CI builds the Docker image.
- No RBAC; workspace key has full workspace access.
