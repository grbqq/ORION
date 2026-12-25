# ORION Development Status

> This file is updated after every phase. It records what was actually done and
> verified, not what is planned. Planned work is marked explicitly.

## Current state

- **Last completed phase:** Phase 1 — Project foundation
- **Next phase:** Phase 2 — Domain core and database
- **Date (UTC):** 2026-12-25
- **Branch:** `main`
- **Remote:** none configured; nothing has been pushed.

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
