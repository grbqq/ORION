# ORION — Autonomous Research & Discovery Engine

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

**Status:** 0.1.0. Backend, web application, benchmark framework, tests, and documentation
are implemented. See [development status](docs/development/STATUS.md) for exact evidence,
and [known limitations](#known-limitations) for what this release does not establish.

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

More views (connect, literature, hypotheses, experiments, graph, settings) are
available by running the app. Screenshots are documentation, not benchmark evidence;
the benchmark report is separate.

## Stack and repository layout

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16
  (SQLite for fast tests), HTTPX, NumPy/pandas/scikit-learn, NetworkX, ReportLab.
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts,
  react-markdown.
- **AI:** provider-independent adapter with DeepSeek (environment-only credentials) and
  an offline, explicitly labelled mock/demo provider.
- **Research metadata:** OpenAlex and Crossref clients with normalisation, dedup, cache,
  and bounded retries.

| Path | Content |
| --- | --- |
| `apps/api` | FastAPI application, routes, dependencies, bootstrap CLI |
| `apps/web` | React research cockpit |
| `packages/core` | Enums, state machines, errors, config, logging, security, events |
| `packages/infrastructure` | ORM models (31 tables), session, Alembic environment, metrics |
| `packages/providers`, `orion-literature` | Model contract/adapters and scholarly metadata |
| `packages/research`, `hypotheses`, `agents` | Services, workflow, agent runtime, prompts |
| `packages/experiments`, `evaluation`, `storage` | Registry/runners, metrics/decisions, artifacts |
| `packages/auditor`, `reporting`, `knowledge` | Audit, reports/exports, graph projection |
| `packages/benchmarks` | Offline benchmark harness and reports |
| `benchmarks/` | Benchmark README and committed reports |
| `tests/` | Unit, integration, contract, migration, workflow, and security tests |
| `docs/` | Architecture, ADRs, API reference, security, development guides |

Architecture: [system](docs/architecture/SYSTEM_OVERVIEW.md),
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
[frontend](docs/architecture/FRONTEND_ARCHITECTURE.md),
and [ADRs](docs/decisions/).

## Quickstart (local)

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node.js 22+, npm, Git.
PostgreSQL 16 is required for production; SQLite works for local development. Docker is
optional. If the user-level uv cache is not writable, set `UV_CACHE_DIR` locally.

```bash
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

Paste the API token on ORION's Connect screen. The token is shown once by bootstrap;
only its SHA-256 hash is stored. The default local provider is `mock`, which uses an
offline demo responder and is labelled as mock throughout. To use a real model, set
`DEEPSEEK_API_KEY` in the environment and configure the default provider (see below);
no live DeepSeek call is verified by this repository's test suite.

API docs: `http://127.0.0.1:8000/docs` and
[docs/api/API_REFERENCE.md](docs/api/API_REFERENCE.md).

## Configure a provider

```bash
export DEEPSEEK_API_KEY="..."            # environment only; never committed/logged
export ORION_DEFAULT_PROVIDER=deepseek   # read by a fresh bootstrap/config
```

Or use `GET /api/v1/providers` and `PUT /api/v1/providers/default`. Provider settings
accept provider/model and generation defaults only; there is no credential field. The
DeepSeek adapter uses model IDs current at implementation time (`deepseek-flash`,
`deepseek-v4-pro`), explicit thinking toggle, retries/timeouts, and JSON-mode structured
outputs. No seed is sent because the current API does not document one; requested seeds
are still recorded.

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

The workflow stops at the review gate; no experiment runs before approval. Pause/resume/
cancel are cooperative at stage boundaries. The full API, including hypotheses,
experiments, metrics, artifacts, audit, reports, export, knowledge graph, overview,
workspace, and providers, is documented in the API reference.

## Trust, provenance, and safety model

- **Human approval gate** before every experiment execution.
- **Registered experiment types only** — currently `llm_stability` and
  `dataset_classification`; strict parameters and allow-listed criteria. No generated
  code, module paths, scripts, or arbitrary URLs are executed.
- **Hypotheses become `SUPPORTED` only** when all prespecified criteria pass on completed
  runs. Any failed criterion yields `NOT_SUPPORTED`; missing data yields `INCONCLUSIVE`.
- **Deterministic audit primary**, with distinct verification methods and named checks
  (`SRC`, `CIT`, `EVI`, `HYP`, `EXP`, `STAT`, `DAT`, `LIM`). Model findings are advisory
  (`MODEL_REVIEW`), never authoritative.
- **Source metadata verification** via DOI lookup (title/year similarity) checks metadata
  existence and identity, not semantic support. Unverified support is disclosed.
- **Artifacts and datasets** are content-addressed with SHA-256 and verified before use.
- **Reports** label each section's origin (`SOURCE_BASED`, `MODEL_GENERATED`,
  `EXPERIMENT_OBSERVED`, `STATISTICAL_RESULT`, `SYSTEM_GENERATED`, `MIXED`) and state
  limitations.
- **Secrets:** workspace API keys hashed; provider credentials environment-only and never
  returned by APIs; `.env` is ignored; logs redact known secret patterns.
- **Workspace isolation:** every business route requires an API key bound to one
  workspace; cross-workspace IDs return `404`.

Read [SECURITY.md](SECURITY.md) and the
[threat model](docs/security/THREAT_MODEL.md) before deploying.

## Benchmarks

```bash
uv run --no-sync orion-benchmark --format markdown
```

The offline harness (`packages/benchmarks`) runs 11 cases across 8 categories: end-to-end
workflow, hypothesis/experiment design, literature/evidence, statistical evaluation,
audit integrity, reproducibility, report quality, and safety guardrails. It uses
temporary SQLite databases, a deterministic literature fixture, and the mock provider, so
it is fully repeatable and requires no network or credentials. Latest recorded result:
**11/11 cases passed** on the recorded environment. By design this measures ORION's
workflow mechanics and guardrails, **not** the scientific quality of an external model.
See [benchmarks/README.md](benchmarks/README.md) and
[benchmarks/reports/latest.md](benchmarks/reports/latest.md).

## Verification status

- **Backend tests:** 236 passed (SQLite test schema; includes PostgreSQL migration test
  via the optional embedded server/URL when available).
- **Static analysis:** Ruff, formatting, and mypy pass. `pip-audit` reports one
  transitive no-fix advisory (Pillow 13.0.0 via ReportLab); rationale and CI handling are
  documented in [SECURITY.md](SECURITY.md).
- **Benchmark:** 11/11.
- **Frontend:** production build passes; ESLint clean; 52/52 Vitest tests pass;
  `npm audit` reports no vulnerabilities (Vitest upgraded to 5.1.2 to clear advisories).
  A live browser smoke against a local API loaded all primary pages with no console
  errors.
- **Not verified locally:** Docker image build (Docker unavailable); live DeepSeek model
  calls (no credential in this environment); real-network literature smoke is optional
  and not part of CI.

These claims are deliberately scoped. A green deterministic test suite does not mean an
LLM's research conclusions are true.

## Known limitations

- Workflow execution is in-process (`BackgroundTasks`), not a durable queue; a process
  crash while running is not recovered automatically.
- No API-level rate limiting yet (provider calls are bounded; literature clients are
  rate-limited).
- No SSE/WebSocket progress stream; clients poll research/tasks/events.
- Only two experiment types; dataset classification uses one train/test split with a
  logistic-regression pipeline and does not establish broad generalisation.
- Evidence verification is metadata/abstract-level; semantic claim support is not
  automatically established. Full-text and PDF ingestion are not implemented.
- Pause/cancel take effect at stage boundaries; an in-flight provider request is allowed
  to finish.
- Model review is advisory; benchmark results use the mock provider and do not measure
  real model quality.
- Docker Compose and the image build are provided but were not executed in the
  development environment.

## Development

```bash
uv run --no-sync pytest
uv run --no-sync pytest --cov=orion_core --cov-fail-under=85
uv run --no-sync ruff check . && uv run --no-sync ruff format --check .
uv run --no-sync mypy packages apps infrastructure
uv run --no-sync pip-audit --skip-editable
uv run --no-sync orion-benchmark --format markdown
cd apps/web && npm run build && npm run lint && npm test
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [development guide](docs/development/DEVELOPMENT_GUIDE.md),
[testing guide](docs/development/TESTING_GUIDE.md), and the
[release checklist](docs/development/RELEASE_CHECKLIST.md).

## Documentation

- [Development status](docs/development/STATUS.md) — what is actually verified
- [Roadmap](docs/development/ROADMAP.md)
- [API reference](docs/api/API_REFERENCE.md)
- [Architecture docs](docs/architecture/) and [ADRs](docs/decisions/)
- [Security policy](SECURITY.md) and [threat model](docs/security/THREAT_MODEL.md)
- [Benchmark README](benchmarks/README.md)
- [Changelog](CHANGELOG.md)

## License

Apache License 2.0. See [LICENSE](LICENSE). The reporting package bundles DejaVu Sans
under its own license in `packages/reporting/src/orion_reporting/fonts/`.

## Citation

Until a release DOI exists, cite this repository and the commit/tag you used. ORION is
research infrastructure, not a substitute for domain expertise, peer review, or
independent replication.
