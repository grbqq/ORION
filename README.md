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

## Architecture

ORION is a modular monolith:

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16.
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Recharts.
- **AI:** provider-independent adapter; DeepSeek and an offline mock provider.
- **Research:** OpenAlex and Crossref metadata, evidence tracking, hypothesis
  lifecycle, registered experiments, evaluation, deterministic audit, NetworkX graph
  projections, Markdown/HTML/JSON/PDF reports.
- **Infrastructure:** Docker Compose, GitHub Actions, local content-addressed artifact
  storage, structured logging.

See [`docs/architecture/SYSTEM_OVERVIEW.md`](docs/architecture/SYSTEM_OVERVIEW.md),
[`MODULE_ARCHITECTURE.md`](docs/architecture/MODULE_ARCHITECTURE.md), and the
[architecture decision records](docs/decisions/).

## Development setup

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, npm, Git.
PostgreSQL 16 is required for the production configuration; SQLite is supported for
local development and fast tests. Docker is optional.

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv sync --all-packages --group dev
uv run pytest
```

More detailed setup, database, and frontend instructions will be completed as the
corresponding phases land. At the time of writing, the backend foundation is being
implemented; see `STATUS.md`.

## Documentation

- [Repository inspection](docs/development/REPOSITORY_INSPECTION.md)
- [Roadmap](docs/development/ROADMAP.md)
- [Development status](docs/development/STATUS.md)
- [System overview](docs/architecture/SYSTEM_OVERVIEW.md)
- [Data architecture](docs/architecture/DATA_ARCHITECTURE.md)
- [Agent architecture](docs/architecture/AGENT_ARCHITECTURE.md)
- [Experiment architecture](docs/architecture/EXPERIMENT_ARCHITECTURE.md)
- [ADRs](docs/decisions/)

## License

Apache License 2.0. See [LICENSE](LICENSE).
