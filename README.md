# ORION — Autonomous Research & Discovery Engine

<p align="center">
  <a href="https://github.com/grbqq/ORION/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/grbqq/ORION/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Version" src="https://img.shields.io/badge/version-0.1.0-0b7285">
  <img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-blue">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white">
  <a href="benchmarks/reports/latest.md"><img alt="Benchmarks" src="https://img.shields.io/badge/benchmarks-11%2F11-brightgreen"></a>
  <a href="docs/development/STATUS.md"><img alt="Tests" src="https://img.shields.io/badge/tests-236%20passed-brightgreen"></a>
</p>

ORION is an open-source research platform for running **evidence-grounded, inspectable
research workflows**: research questions, scholarly metadata and evidence, falsifiable
hypotheses, controlled and pre-approved experiments, deterministic statistical
evaluation, independent audits, a knowledge graph, and provenance-labelled reports.

> **Research question driving ORION:** Can autonomous AI research systems produce
> reproducible, evidence-grounded research through controlled experimentation and
> independent verification?

ORION treats research records as the primary artifact — not generated prose. Sources,
model calls, hypotheses, experiment runs, metrics, audit findings, and report sections
carry provenance, status, and limitations.

**Status:** `0.1.0` — tested, runnable, and documented. It is research infrastructure
and an engineering foundation, not a claim that current AI models produce reliable
science. Read [what is actually verified](docs/development/STATUS.md) and
[known limitations](#known-limitations) before using it for decisions.

## Contents

- [Why ORION](#why-orion)
- [What ORION does](#what-orion-does)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Quickstart](#quickstart)
- [Configuration](#configuration)
- [Running the workflow](#running-the-workflow)
- [Trust, provenance, and safety](#trust-provenance-and-safety)
- [Benchmarks](#benchmarks)
- [Verification status](#verification-status)
- [Known limitations](#known-limitations)
- [Development](#development)
- [Documentation](#documentation)
- [Contributing, security, and license](#contributing-security-and-license)

## Why ORION

Most AI research assistants optimize for plausible prose. ORION optimizes for an
auditable chain from a question to a conclusion:

- A source existing is not the same as a source supporting a claim.
- A hypothesis becoming `SUPPORTED` requires prespecified criteria on completed runs.
- Experiments must be approved by a human and use only registered implementations.
- Model review is advisory; deterministic checks and raw results remain primary.
- Reports label what came from sources, experiments, computation, or a model.

These choices make the research process inspectable, reproducible where possible, and
explicit about what it does **not** establish.

## What ORION does

1. **Plan** a research question into bounded tasks and literature search queries.
2. **Retrieve** scholarly metadata from OpenAlex and Crossref (metadata/abstracts only;
   no full-text or PDF retrieval) with polite limits, retries, caching, and deduplication.
3. **Extract** candidate claims, citations, and evidence records. Metadata existence is
   never treated as semantic support for a claim.
4. **Propose falsifiable hypotheses** with variables, expected observations,
   falsification criteria, and traceable source links.
5. **Design controlled experiments** using only explicitly registered implementations
   and prespecified evaluation criteria. Experiments must be approved by a human.
6. **Execute experiments**, record reproducibility metadata and content-addressed
   artifacts, and compute deterministic metrics. No model-generated code is ever executed.
7. **Decide hypotheses** from prespecified criteria applied to completed runs. Model
   narrative cannot turn a hypothesis into `SUPPORTED`.
8. **Audit** sources, citations, evidence coverage, protocols, reproducibility metadata,
   verdict consistency, stored metrics, and dataset checksums. Optional model review is
   advisory and labelled separately.
9. **Report** in structured sections with per-section provenance, limitations, references,
   and Markdown/HTML/JSON/PDF exports.
10. **Explore** the resulting question → sources/claims → hypotheses → experiments → runs
    → conclusions graph in the web UI.

## Screenshots

These are live captures from the running application connected to a real ORION API
with OpenAlex/Crossref metadata and the explicitly labelled mock model provider:

![ORION research overview](docs/assets/screenshots/dashboard.png)

[Research workspace](docs/assets/screenshots/research-workspace.png) ·
[Reports with provenance labels](docs/assets/screenshots/reports.png) ·
[Knowledge graph](docs/assets/screenshots/knowledge-graph.png)

Screenshots are documentation, not benchmark evidence; the
[benchmark report](benchmarks/reports/latest.md) is separate.

## Architecture

ORION is a **modular monolith** in a uv workspace. The API and web app are separate
apps; research logic lives in explicit packages with one-directional dependencies.

```mermaid
flowchart TD
    Q[Research question] --> P[Planner agent]
    P --> L[OpenAlex / Crossref metadata]
    L --> C[Claims, citations, evidence]
    C --> H[Falsifiable hypotheses]
    H --> D[Experiment design]
    D --> G{Human review gate}
    G -->|approved| E[Registered experiment execution]
    G -->|rejected| A[Audit + report still possible]
    E --> M[Deterministic metrics + criteria]
    M --> V[Hypothesis verdicts]
    V --> A
    A --> R[Provenance-labelled report]
```

**Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16
(SQLite for fast tests), HTTPX, NumPy/pandas/scikit-learn, NetworkX, ReportLab.
**Frontend:** React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts,
react-markdown. **AI:** provider-independent adapter with DeepSeek (environment-only
credentials) and an offline, explicitly labelled mock/demo provider.

| Path | Responsibility |
| --- | --- |
| [`apps/api`](apps/api) | FastAPI application, routes, dependencies, bootstrap CLI |
| [`apps/web`](apps/web) | React research cockpit |
| [`packages/core`](packages/core) | Enums, state machines, errors, config, logging, security, events |
| [`infrastructure/`](infrastructure) | ORM models (31 tables), sessions, Alembic migrations, execution environment |
| [`packages/providers`](packages/providers) | Model-provider contract, DeepSeek and mock adapters |
| [`packages/literature`](packages/literature) | OpenAlex/Crossref clients, normalisation, cache, claims/evidence |
| [`packages/research`](packages/research) | Application services, workflow orchestration, project/research APIs |
| [`packages/agents`](packages/agents) | Prompts, typed agent outputs, bounded runtime |
| [`packages/hypotheses`](packages/hypotheses) | Hypothesis lifecycle and provenance |
| [`packages/experiments`](packages/experiments) | Registry, runners, datasets, artifacts, runs |
| [`packages/evaluation`](packages/evaluation) | Metric definitions, reference calculation, decisions |
| [`packages/auditor`](packages/auditor) | Deterministic checks, metadata verification, findings |
| [`packages/reporting`](packages/reporting) | Structured reports and Markdown/HTML/JSON/PDF exports |
| [`packages/knowledge`](packages/knowledge) | Graph projection over relational records |
| [`packages/storage`](packages/storage) | Content-addressed artifact store and path confinement |
| [`packages/benchmarks`](packages/benchmarks) | Offline benchmark harness, cases, scoring, CLI |
| [`tests`](tests) | Unit, integration, contract, migration, workflow, and security tests |
| [`docs`](docs) | Architecture, ADRs, API reference, security, development guides |

Further reading: [system overview](docs/architecture/SYSTEM_OVERVIEW.md),
[modules](docs/architecture/MODULE_ARCHITECTURE.md),
[data](docs/architecture/DATA_ARCHITECTURE.md),
[workflow](docs/architecture/WORKFLOW_ARCHITECTURE.md),
[agents](docs/architecture/AGENT_ARCHITECTURE.md),
[experiments](docs/architecture/EXPERIMENT_ARCHITECTURE.md),
[evaluation](docs/architecture/EVALUATION_ARCHITECTURE.md),
[audit](docs/architecture/AUDIT_ARCHITECTURE.md),
[reporting](docs/architecture/REPORTING_ARCHITECTURE.md),
[knowledge graph](docs/architecture/KNOWLEDGE_ARCHITECTURE.md),
[benchmark](docs/architecture/BENCHMARK_ARCHITECTURE.md),
[frontend](docs/architecture/FRONTEND_ARCHITECTURE.md), and
[ADRs](docs/decisions/).

## Quickstart

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, npm, Git.
PostgreSQL 16 is required for production; SQLite works for local development. Docker is
optional. If the user-level uv cache is not writable, set `UV_CACHE_DIR` locally.

```bash
git clone https://github.com/grbqq/ORION.git
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"

# 1. Backend
uv sync --all-packages --group dev --group postgres --python "$HOME/.local/bin/python3.12"
export ORION_DATABASE_URL="sqlite:///./data/orion.db"
uv run --no-sync alembic upgrade head
TOKEN=$(uv run --no-sync orion-bootstrap | awk '/^    orion_/ {print $1}')
uv run --no-sync uvicorn orion_api.main:app --host 127.0.0.1 --port 8000

# 2. Frontend (second terminal)
cd apps/web
npm ci
npm run dev        # http://localhost:5173
```

Open `http://localhost:5173`, paste the token from `orion-bootstrap` into the Connect
screen, and you will land on the Overview. The token is shown once; only its SHA-256
hash is stored. The default local provider is `mock`, which uses an offline demo
responder and is labelled as mock throughout. To use a real model, set
`DEEPSEEK_API_KEY` in the environment and configure the default provider (see below).

There is no hosted demo instance; the app is designed to be run locally or self-hosted.
API reference: `http://127.0.0.1:8000/docs` and
[docs/api/API_REFERENCE.md](docs/api/API_REFERENCE.md).

## Configuration

```bash
export DEEPSEEK_API_KEY="..."            # environment only; never committed/logged
export ORION_DEFAULT_PROVIDER=deepseek   # read by bootstrap/config resolution
```

Or use `GET /api/v1/providers` and `PUT /api/v1/providers/default`. Provider settings
accept provider/model and generation defaults only; there is no credential field. The
DeepSeek adapter uses model IDs current at implementation time (`deepseek-flash`,
`deepseek-v4-pro`), explicit thinking toggle, retries/timeouts, and JSON-mode structured
outputs. No seed is sent because the current API does not document one; requested seeds
are still recorded. Copy [`.env.example`](.env.example) to `.env` for the local defaults;
never commit `.env`.

## Running the workflow

Start a research from the workspace UI, or via the API:

```bash
BASE=http://127.0.0.1:8000
AUTH="Authorization: Bearer $TOKEN"

# create project + research, then:
curl -sS -X POST "$BASE/api/v1/research/<research_id>/start" -H "$AUTH"
# poll GET /api/v1/research/<research_id> until REVIEWING / AWAITING_APPROVAL
# review and approve/reject every proposed experiment:
curl -sS -X POST "$BASE/api/v1/experiments/<experiment_id>/approve" -H "$AUTH"
curl -sS -X POST "$BASE/api/v1/research/<research_id>/continue" -H "$AUTH"
# poll until COMPLETED; view audit, report, runs, metrics, and knowledge graph
```

The workflow stops at the review gate; no experiment runs before approval. Pause, resume,
and cancel are cooperative at stage boundaries. The full API — hypotheses, experiments,
metrics, artifacts, audit, reports, export, knowledge graph, overview, workspace, and
providers — is documented in the [API reference](docs/api/API_REFERENCE.md).

## Trust, provenance, and safety

- **Human approval gate** before every experiment execution.
- **Registered experiment types only** — currently `llm_stability` and
  `dataset_classification`; strict parameters and allow-listed criteria. No generated
  code, module paths, scripts, or arbitrary URLs are executed.
- **Prespecified criteria are the only path to `SUPPORTED`.** Any failed criterion yields
  `NOT_SUPPORTED`; missing data yields `INCONCLUSIVE`.
- **Deterministic audit first**, with named checks (`SRC`, `CIT`, `EVI`, `HYP`, `EXP`,
  `STAT`, `DAT`, `LIM`). Model findings are advisory (`MODEL_REVIEW`), never authoritative.
- **Metadata verification is not semantic verification.** DOI/title/year lookup checks
  metadata identity; unverified support is disclosed.
- **Artifacts and datasets** are content-addressed with SHA-256 and verified before use.
- **Reports** label each section's origin (`SOURCE_BASED`, `MODEL_GENERATED`,
  `EXPERIMENT_OBSERVED`, `STATISTICAL_RESULT`, `SYSTEM_GENERATED`, `MIXED`) and state
  limitations.
- **Secrets:** workspace API keys are hashed; provider credentials are environment-only;
  `.env` is ignored; logs redact known secret patterns.
- **Workspace isolation:** every business route requires an API key bound to one
  workspace; cross-workspace IDs return `404`.

Read [SECURITY.md](SECURITY.md) and the [threat model](docs/security/THREAT_MODEL.md)
before deploying. For production, use PostgreSQL 16, TLS, explicit allowed
origins/hosts, and an edge rate limiter (API rate limiting is not built in yet).

## Benchmarks

```bash
uv run --no-sync orion-benchmark --format markdown
```

The offline harness ([`packages/benchmarks`](packages/benchmarks)) runs 11 cases across 8
categories: end-to-end workflow, hypothesis/experiment design, literature/evidence,
statistical evaluation, audit integrity, reproducibility, report quality, and safety
guardrails. It uses temporary SQLite databases, a deterministic literature fixture, and
the mock provider, so it is fully repeatable and requires no network or credentials.
Latest recorded result: **11/11 cases passed** — see
[benchmarks/reports/latest.md](benchmarks/reports/latest.md). By design this measures
ORION's workflow mechanics and guardrails, **not** the scientific quality of an external
model.

## Verification status

| Area | Evidence |
| --- | --- |
| Backend | **236 tests passed** (SQLite test schema; PostgreSQL migration test via pgserver/remote URL when available) |
| Coverage | `orion_core` **93.90%** (gate: 85%) |
| Static analysis | Ruff, formatting, and mypy clean; `pip-audit` has one documented Pillow advisory (below) |
| Benchmark | **11/11** offline cases across 8 categories |
| Frontend | **52 Vitest tests**, production build, ESLint clean, `npm audit` 0 vulnerabilities |
| CI | GitHub Actions: backend (lint, format, types, tests, coverage, benchmark, audit), frontend (audit, lint, tests, build), and **Docker API image build** all pass ([run](https://github.com/grbqq/ORION/actions/runs/51844630603)) |
| Live smoke | Real OpenAlex/Crossref metadata workflow with labelled mock provider; all primary pages loaded without console errors |

**Verified in CI:** the Docker image builds successfully in GitHub Actions. **Not
verified:** Docker Compose runtime in this environment; live DeepSeek calls (no
credential configured); real-model research quality. These are stated as limitations,
not hidden.

`pip-audit` reports **CVE-2026-137940** in Pillow 13.0.0, a transitive dependency of
ReportLab used for text-only PDF export. No fixed Pillow release was available at the
time of writing. ORION's PDF path does not process untrusted images; the advisory is
accepted and documented in [SECURITY.md](SECURITY.md), and CI uses a scoped ignore until
a fix exists.

## Known limitations

- Workflow execution is in-process (`BackgroundTasks`), not a durable queue; a process
  crash while running is not recovered automatically. There is no cross-process lock.
- No API-level rate limiting yet (provider calls are bounded; literature clients are
  rate-limited). Use an edge rate limiter for internet-facing deployments.
- No SSE/WebSocket progress stream; clients poll research/tasks/events.
- Pause/cancel take effect at stage boundaries; an in-flight provider request is allowed
  to finish.
- Only two experiment types; `dataset_classification` uses a single train/test split with
  a logistic-regression pipeline and does not establish broad generalisation.
- Evidence verification is metadata/abstract-level; semantic claim support is not
  automatically established. Full-text and PDF ingestion are not implemented.
- Model review is advisory; benchmark results use the mock provider and do not measure
  real model quality.
- Docker Compose is provided but was not executed in the development environment. The
  Docker API image build is verified by GitHub Actions CI.
- The frontend has no manual experiment/dataset creation UI; datasets and experiments are
  created via the API or workflow. Some list views read the first 100 records.
- There is no role-based access control; a workspace key has full workspace access.

## Development

```bash
uv run --no-sync pytest
uv run --no-sync pytest --cov=orion_core --cov-fail-under=85
uv run --no-sync ruff check . && uv run --no-sync ruff format --check .
uv run --no-sync mypy packages apps infrastructure
uv run --no-sync pip-audit --skip-editable --ignore-vuln CVE-2026-137940
uv run --no-sync orion-benchmark --format markdown
cd apps/web && npm run lint && npm test && npm run build
```

See [CONTRIBUTING.md](CONTRIBUTING.md), the
[development guide](docs/development/DEVELOPMENT_GUIDE.md), the
[testing guide](docs/development/TESTING_GUIDE.md), and the
[release checklist](docs/development/RELEASE_CHECKLIST.md).

## Documentation

- [Development status](docs/development/STATUS.md) — what is actually verified
- [Roadmap](docs/development/ROADMAP.md)
- [API reference](docs/api/API_REFERENCE.md)
- [Architecture docs](docs/architecture/) and [ADRs](docs/decisions/)
- [Security policy](SECURITY.md) and [threat model](docs/security/THREAT_MODEL.md)
- [Benchmark README](benchmarks/README.md) and [latest report](benchmarks/reports/latest.md)
- [Changelog](CHANGELOG.md)
- [Web app README](apps/web/README.md)

## Contributing, security, and license

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Do not weaken provenance, verification, or
approval guarantees, and never commit credentials or real research data.

For vulnerabilities, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

ORION is licensed under the [Apache License 2.0](LICENSE). The reporting package bundles
DejaVu Sans under its own license in
[`packages/reporting/src/orion_reporting/fonts/`](packages/reporting/src/orion_reporting/fonts/).

## Citation

Until a release DOI exists, cite this repository and the commit/tag you used. ORION is
research infrastructure, not a substitute for domain expertise, peer review, or
independent replication.
