# ORION Development Status

> This file is updated after every phase. It records what was actually done and
> verified, not what is planned. Planned work is marked explicitly.

## Current state

- **Last completed phase:** Phase 0 — Repository inspection and architectural baseline
- **Next phase:** Phase 1 — Project foundation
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
