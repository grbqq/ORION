# ORION — Autonomous Research & Discovery Engine

> **Project status:** under active development. See
> [`docs/development/STATUS.md`](docs/development/STATUS.md) for what is actually
> implemented and verified. Planned or scaffolded work is never presented as complete.

ORION is an open-source research infrastructure platform for managing a research
workflow from a question to evidence collection, testable hypotheses, controlled
experiments, statistical evaluation, independent auditing, and structured reports.

Its guiding research question is:

> Can autonomous AI research systems produce reproducible, evidence-grounded research
> through controlled experimentation and independent verification?

ORION treats research records as the primary artifact — not generated prose. Every
source, model call, hypothesis, experiment run, metric, audit finding, and report
section is designed to carry provenance, status, and limitations.

## Why ORION

Most AI research assistants produce plausible text. ORION aims to make the research
process inspectable:

- External sources are kept distinct from model-generated summaries.
- Model providers, model identifiers, prompt versions, seeds, and timings are recorded.
- Experiments run only through explicitly registered, validated implementations — never
  arbitrary model-generated code.
- Hypotheses become `SUPPORTED` only from prespecified criteria applied to completed
  runs.
- Audit findings separate deterministic checks from advisory model review.
- Reports state what was and was not established.

## Architecture (target design)

ORION is a modular monolith:

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16.
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Recharts (planned; not built yet).
- **AI:** provider-independent adapter; DeepSeek and an offline mock provider (implemented).
- **Research:** OpenAlex and Crossref metadata, claims, citations, and evidence
  records are implemented. Hypothesis lifecycle, registered experiments, evaluation,
  deterministic audit, NetworkX graph projections, and reports are planned; see
  `STATUS.md`.
- **Infrastructure:** Docker Compose, GitHub Actions, local content-addressed artifact
  storage, structured logging.

See [`docs/architecture/SYSTEM_OVERVIEW.md`](docs/architecture/SYSTEM_OVERVIEW.md),
[`MODULE_ARCHITECTURE.md`](docs/architecture/MODULE_ARCHITECTURE.md), and the
[architecture decision records](docs/decisions/). The architecture documents describe
the target system; only work recorded as complete in `STATUS.md` is implemented.

## Current implementation

As of Phase 4:

- uv workspace with core, infrastructure, providers, research, and API packages.
- FastAPI application factory, structured logging, security headers, request IDs, safe
  error envelope, health/readiness probes.
- PostgreSQL/SQLAlchemy schema for 31 entities, Alembic initial migration verified on
  SQLite and PostgreSQL 16, explicit state machines.
- Workspace-scoped API-key authentication (hashed keys) and a bootstrap CLI.
- Project CRUD and research creation/read/tasks/events endpoints.
- Provider-independent model contract with a DeepSeek HTTPX adapter (bounded retries,
  timeouts, Retry-After, JSON mode, usage/error normalization) and an offline scripted
  mock provider. Provider credentials are environment-only.
- Literature discovery via OpenAlex and Crossref: metadata normalisation, cross-provider
  and persisted-source deduplication, polite rate limiting, bounded retries, an
  in-process TTL cache, source storage, and explicit partial/all-provider failure
  handling.
- Claims, citations, and evidence records with distinct verification/support semantics
  (metadata existence is not claim support); read APIs for sources, claims, and evidence.
- 201 automated tests, including provider and literature wire-contract tests with
  `httpx.MockTransport`, migration upgrade/downgrade, PostgreSQL, and cross-workspace
  isolation tests. Measured coverage for core + providers + literature: 90%.
- Live metadata smoke checks against OpenAlex and Crossref (no full-text retrieval).

Not yet implemented: workflow execution, hypotheses, experiments, evaluation, auditor,
reports, knowledge graph, provider settings API, rate limiting, and the web application.

DeepSeek defaults to the current `deepseek-flash` model; set `DEEPSEEK_API_KEY` in the
environment and `ORION_DEFAULT_PROVIDER=deepseek` to use it. No live DeepSeek call has
been verified in this environment; see
[`docs/architecture/PROVIDER_ARCHITECTURE.md`](docs/architecture/PROVIDER_ARCHITECTURE.md).

## Development setup

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, npm, Git.
PostgreSQL 16 is required for the production configuration; SQLite is supported for
local development and fast tests. Docker is optional. On a machine where the user-level
uv cache is not writable, set `UV_CACHE_DIR` to a local directory.

```bash
cd ORION
uv sync --all-packages --group dev
# Optional local embedded PostgreSQL for migration/integration tests:
# uv sync --all-packages --group dev --group postgres

export ORION_DATABASE_URL="sqlite:///./data/orion.db"
uv run alembic upgrade head
uv run orion-bootstrap            # prints the first API key once
uv run uvicorn orion_api.main:app --reload --host 127.0.0.1 --port 8000
uv run pytest
```

Swagger UI is at `http://127.0.0.1:8000/docs`. See the
[API reference](docs/api/API_REFERENCE.md) for implemented endpoints.

## Documentation

- [Repository inspection](docs/development/REPOSITORY_INSPECTION.md)
- [Roadmap](docs/development/ROADMAP.md)
- [Development status](docs/development/STATUS.md)
- [Development guide](docs/development/DEVELOPMENT_GUIDE.md)
- [Testing guide](docs/development/TESTING_GUIDE.md)
- [API reference](docs/api/API_REFERENCE.md)
- [System overview](docs/architecture/SYSTEM_OVERVIEW.md)
- [Data architecture](docs/architecture/DATA_ARCHITECTURE.md)
- [Provider architecture](docs/architecture/PROVIDER_ARCHITECTURE.md)
- [Literature architecture](docs/architecture/LITERATURE_ARCHITECTURE.md)
- [Agent architecture](docs/architecture/AGENT_ARCHITECTURE.md)
- [Experiment architecture](docs/architecture/EXPERIMENT_ARCHITECTURE.md)
- [ADRs](docs/decisions/)

## License

Apache License 2.0. See [LICENSE](LICENSE).
