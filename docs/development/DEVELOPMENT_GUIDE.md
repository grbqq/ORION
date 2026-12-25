# Development Guide

> This guide is updated as phases land. The current implementation status is always in
> [`STATUS.md`](STATUS.md).

## 1. Prerequisites

| Tool | Version used | Notes |
| --- | --- | --- |
| Python | 3.12.16 | Managed by `uv` or installed locally |
| uv | 0.13.14 | Workspace, lockfile, virtualenv |
| Node.js | 22.17.0 | Frontend, once `apps/web` lands |
| npm | 10.9.2 | Frontend lockfile |
| Git | 2.54+ | Local commits only |
| Docker / Compose | Optional | Required only for container workflows; not used on the current development machine |
| PostgreSQL 16 | Production / CI | Not installed natively on the current development machine; CI and optional local test path provided |

## 2. Repository layout

- `apps/api` — FastAPI entrypoint (`orion_api`).
- `apps/web` — React/TypeScript frontend.
- `apps/worker` — controlled worker entrypoint.
- `packages/*` — ORION workspace distributions (core, providers, literature, etc.).
- `infrastructure` — SQLAlchemy/Alembic and execution/observability infrastructure.
- `tests/` — unit, integration, contract, end-to-end, security, benchmark suites.
- `docs/` — architecture, research methodology, security, ADRs, development status.

Each Python package has its own `pyproject.toml`. Dependencies between packages use
`uv` workspace sources, and the root `uv.lock` is committed.

## 3. Environment setup

```bash
cd ORION
uv sync --all-packages --group dev
# Optional: local embedded PostgreSQL for migration/integration tests
uv sync --all-packages --group dev --group postgres
```

If the user-level uv cache is not writable in a sandbox, set a local cache:

```bash
export UV_CACHE_DIR="$PWD/.uv-cache"
```

The repository uses a Python 3.12 interpreter (`.python-version`). Do not commit a
virtualenv or caches.

## 4. Configuration

Copy `.env.example` to `.env` and edit non-secret settings. `.env` is ignored by Git.
All ORION settings use the `ORION_` prefix; `DEEPSEEK_API_KEY` is accepted directly
because it is the conventional provider variable.

Important settings:

- `ORION_ENVIRONMENT`: `development`, `test`, or `production`.
- `ORION_DATABASE_URL`: SQLite for local development; PostgreSQL in production.
- `ORION_STORAGE_ROOT`: root for artifacts and datasets (relative to the working
  directory).
- `ORION_DEFAULT_PROVIDER`: `mock` offline or `deepseek`.
- `DEEPSEEK_API_KEY`: read only from the environment; never put a real value in a
  tracked file.
- `ORION_ALLOWED_ORIGINS` / `ORION_ALLOWED_HOSTS`: JSON arrays or comma-separated lists.

Production validation rejects SQLite, wildcard CORS origins, wildcard hosts, missing
`DEEPSEEK_API_KEY` when DeepSeek is the default provider, and non-JSON logging. Missing
or invalid configuration produces a startup/config validation error, not a silent
fallback.

## 5. Running the API

```bash
uv run uvicorn orion_api.main:app --reload --host 127.0.0.1 --port 8000
```

- Swagger UI: `http://127.0.0.1:8000/docs`
- Liveness: `GET /api/v1/health` (also `/health`)
- Readiness (checks the database): `GET /api/v1/ready` (also `/ready`)

At the current phase only health/readiness routes exist; authenticated business routes
are added in later phases. Do not expose the development server to untrusted networks.

## 6. Database and migrations

Production uses PostgreSQL 16. Alembic configuration lives in `alembic.ini` and
`infrastructure/migrations/`. The URL is resolved from `-x db_url=...`, an explicit
`sqlalchemy.url`, or `ORION_DATABASE_URL` (in that order).

The schema migration is added in the persistence phase. Until then, SQLite development
tables are created only as tests require; there is no production schema to apply yet.
This section is updated with exact commands once migrations exist.

## 7. Tests and quality checks

```bash
uv run pytest
uv run pytest --cov=orion_core --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
uv run mypy packages apps infrastructure
```

See [`TESTING_GUIDE.md`](TESTING_GUIDE.md) for markers, fixtures, PostgreSQL testing,
and security/benchmark suites.

## 8. Structured logging

`orion_core.logging` emits JSON logs with timestamp, level, module, message, request ID,
and workflow/agent context when bound. Secret-shaped values are redacted. Uvicorn server
error logs are routed through the same handler; HTTP access logs are emitted by the
application middleware with request IDs and durations. No telemetry is sent externally.

## 9. Docker and Compose (not verified locally)

`Dockerfile`, `.dockerignore`, and `docker-compose.yml` are present. The current
development machine has no Docker binary, so these files have been syntax-reviewed but
**not built or run**. Commands to use on a machine with Docker:

```bash
docker compose build
docker compose up -d
docker compose run --rm api alembic upgrade head
```

Do not treat the Compose configuration as validated until those commands are executed on
a Docker-capable host and the results are recorded in `STATUS.md`.

## 10. Conventions

- Code, identifiers, comments, documentation, API descriptions, and commit messages are
  in English. User-facing project reports are provided in Turkish.
- Never commit secrets or real API keys.
- Keep `orion_core` free of FastAPI/SQLAlchemy/HTTPX imports.
- Update `STATUS.md` and relevant ADRs for significant decisions.
- Never push to a remote or publish a release from this project's automation.
- Use typed public functions and explicit transactions; raise typed errors rather than
  returning ambiguous failure values.
