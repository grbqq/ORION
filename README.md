# ORION — Autonomous Research & Discovery Engine

<p align="center">
  <a href="https://github.com/grbqq/ORION/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/grbqq/ORION/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Version" src="https://img.shields.io/badge/version-0.2.0-0b7285">
  <img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-blue">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white">
  <a href="benchmarks/reports/latest.md"><img alt="Benchmarks" src="https://img.shields.io/badge/benchmarks-11%2F11-brightgreen"></a>
  <a href="docs/development/STATUS.md"><img alt="Tests" src="https://img.shields.io/badge/tests-329%20passed-brightgreen"></a>
</p>

ORION is an open-source research platform for running **evidence-grounded, inspectable
research workflows**: research questions, scholarly metadata and evidence, falsifiable
hypotheses, controlled and pre-approved experiments, deterministic statistical
evaluation, independent audits, a knowledge graph, and provenance-labelled reports.

> **Research question driving ORION:** Can autonomous AI research systems produce
> reproducible, evidence-grounded research through controlled experimentation and
> independent verification?

ORION treats research records as the primary artifact — not generated prose. Sources,
model calls, hypotheses, experiment runs, metrics, audit findings, evidence assessments,
and report sections carry provenance, status, and limitations.

**Status:** `0.2.0` — durable workflow runtime, live research dashboard, Evidence
Verification 2.0, replication-aware experiments, and multi-profile benchmark campaigns,
all tested and documented. It is research infrastructure and an engineering foundation,
not a claim that current AI models produce reliable science. Read
[what is actually verified](docs/development/STATUS.md) and
[known limitations](#known-limitations) before using it for decisions.

**Cost-free by default:** the default provider is an offline mock/demo provider. Real
DeepSeek calls — and every other non-mock provider — are **disabled unless** the operator
sets `ORION_ALLOW_PAID_PROVIDER_CALLS=true`; benchmark campaigns add a second explicit
gate. No paid API call was made while building or verifying 0.2.0.

## Contents

- [Why ORION](#why-orion)
- [What ORION does](#what-orion-does)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Quickstart](#quickstart)
- [Configuration](#configuration)
- [Durable runtime and the live dashboard](#durable-runtime-and-the-live-dashboard)
- [Evidence Verification 2.0](#evidence-verification-20)
- [Experiments](#experiments)
- [Benchmark campaigns](#benchmark-campaigns)
- [Trust, provenance, and safety](#trust-provenance-and-safety)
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
- Support verification by a model is a proposal, not evidence; a human can accept or
  reject it, and neither action silently rewrites claim support.
- Reports label what came from sources, experiments, computation, or a model.

These choices make the research process inspectable, reproducible where possible, and
explicit about what it does **not** establish.

## What ORION does

1. **Plan** a research question into bounded tasks and literature search queries.
2. **Retrieve** scholarly metadata from OpenAlex and Crossref (metadata/abstracts only;
   no full-text or PDF retrieval) with polite limits, retries, caching, and deduplication.
3. **Extract** candidate claims, citations, and evidence records. Metadata existence is
   never treated as semantic support for a claim.
4. **Verify evidence (2.0)** by asking a dedicated `EVIDENCE_VERIFIER` agent whether each
   cited source's supplied abstract/text supports the claim. It stores source-level
   verdicts, confidence, rationale, and only verbatim quotes; proposals are reviewed by a
   human. See [Evidence Verification 2.0](#evidence-verification-20).
5. **Propose falsifiable hypotheses** with variables, expected observations,
   falsification criteria, and traceable source links.
6. **Design controlled experiments** using only explicitly registered implementations
   and prespecified evaluation criteria. Experiments must be approved by a human.
7. **Execute experiments**, record reproducibility metadata and content-addressed
   artifacts, and compute deterministic metrics with confidence intervals. No
   model-generated code is ever executed.
8. **Decide hypotheses** from prespecified criteria applied to completed runs. Model
   narrative cannot turn a hypothesis into `SUPPORTED`.
9. **Audit** sources, citations, evidence coverage, protocols, reproducibility metadata,
   verdict consistency, stored metrics, and dataset checksums. Optional model review is
   advisory and labelled separately.
10. **Report** in structured sections with per-section provenance, limitations,
    references, and Markdown/HTML/JSON/PDF exports.
11. **Explore** the question → sources/claims → hypotheses → experiments → runs →
    conclusions graph in the web UI, with live progress, durable job state, run logs,
    and the research history.
12. **Run a durable research workflow** with persisted jobs, worker leases, crash
    recovery, and an authenticated SSE stream for the live dashboard.

## Screenshots

These are live captures from the running application connected to a real ORION API
with OpenAlex/Crossref metadata and the explicitly labelled mock model provider:

![ORION research overview](docs/assets/screenshots/dashboard.png)

[Research workspace with live stream and durable jobs](docs/assets/screenshots/research-workspace.png) ·
[Evidence verification and human review](docs/assets/screenshots/evidence-verification.png) ·
[Experiment runs, logs, and artifacts](docs/assets/screenshots/experiments.png) ·
[Reports with provenance labels](docs/assets/screenshots/reports.png) ·
[Knowledge graph](docs/assets/screenshots/knowledge-graph.png)

Screenshots are documentation, not benchmark evidence; the
[benchmark report](benchmarks/reports/latest.md) is separate. Captures may include
development runs, including a failed run that was diagnosed and fixed before release.

## Architecture

ORION is a **modular monolith** in a uv workspace. The API, worker, and web app are
separate apps; research logic lives in explicit packages with one-directional
dependencies.

```mermaid
flowchart TD
    Q[Research question] --> P[Planner agent]
    P --> L[OpenAlex / Crossref metadata]
    L --> C[Claims, citations, evidence]
    C --> EV[Evidence verifier proposals]
    EV --> HR[Human review, optional]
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

```mermaid
flowchart LR
    API[FastAPI /api/v1] -->|enqueue| Q[(workflow_jobs)]
    API --> SSE[SSE event stream]
    W[orion-worker or inline worker] -->|claim + lease| Q
    W --> WF[Workflow orchestration]
    WF --> DB[(PostgreSQL / SQLite)]
    SSE --> UI[React live dashboard]
    W --> DB
```

**Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16
(SQLite for fast tests), HTTPX, NumPy/pandas/scikit-learn, NetworkX, ReportLab.
**Worker:** `orion-worker` (dedicated) or an inline loop (`ORION_WORKFLOW_INLINE_WORKER=true`
for local use). **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, TanStack Query,
Recharts, react-markdown. **AI:** provider-independent adapter with DeepSeek
(environment-only credentials, disabled by default for paid calls) and an offline,
explicitly labelled mock/demo provider.

| Path | Responsibility |
| --- | --- |
| [`apps/api`](apps/api) | FastAPI application, routes, dependencies, bootstrap CLI |
| [`apps/worker`](apps/worker) | Dedicated durable workflow worker (`orion-worker`) |
| [`apps/web`](apps/web) | React research cockpit with live dashboard |
| [`packages/core`](packages/core) | Enums, state machines, errors, config, logging, security, events |
| [`infrastructure/`](infrastructure) | ORM models (33 tables), sessions, Alembic migrations, execution environment |
| [`packages/providers`](packages/providers) | Model-provider contract, DeepSeek and mock adapters |
| [`packages/literature`](packages/literature) | OpenAlex/Crossref clients, normalisation, cache, claims/evidence |
| [`packages/research`](packages/research) | Application services, workflow orchestration, worker, jobs, SSE, projects/research |
| [`packages/agents`](packages/agents) | Prompts, typed agent outputs, bounded runtime |
| [`packages/hypotheses`](packages/hypotheses) | Hypothesis lifecycle and provenance |
| [`packages/experiments`](packages/experiments) | Registry, runners, datasets, artifacts, runs |
| [`packages/evaluation`](packages/evaluation) | Metric definitions, reference calculation, decisions |
| [`packages/auditor`](packages/auditor) | Deterministic checks, metadata verification, evidence support verification |
| [`packages/reporting`](packages/reporting) | Structured reports and Markdown/HTML/JSON/PDF exports |
| [`packages/knowledge`](packages/knowledge) | Graph projection over relational records |
| [`packages/storage`](packages/storage) | Content-addressed artifact store and path confinement |
| [`packages/benchmarks`](packages/benchmarks) | Offline benchmark harness, cases, scoring, campaign CLI |
| [`tests`](tests) | Unit, integration, contract, migration, workflow, SSE, security tests |
| [`docs`](docs) | Architecture, ADRs, API reference, security, development guides |

Further reading: [system overview](docs/architecture/SYSTEM_OVERVIEW.md),
[modules](docs/architecture/MODULE_ARCHITECTURE.md),
[data](docs/architecture/DATA_ARCHITECTURE.md),
[workflow](docs/architecture/WORKFLOW_ARCHITECTURE.md),
[durable runtime](docs/architecture/DURABLE_RUNTIME_ARCHITECTURE.md),
[evidence verification](docs/architecture/EVIDENCE_VERIFICATION_ARCHITECTURE.md),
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
responder and is labelled as mock throughout. For local use the API embeds the durable
worker loop by default; no separate worker is required (see below for a dedicated
worker).

There is no hosted demo instance; the app is designed to be run locally or self-hosted.
API reference: `http://127.0.0.1:8000/docs` and
[docs/api/API_REFERENCE.md](docs/api/API_REFERENCE.md).

## Configuration

```bash
export DEEPSEEK_API_KEY="..."                      # environment only; never committed/logged
export ORION_DEFAULT_PROVIDER=deepseek             # real model provider
export ORION_ALLOW_PAID_PROVIDER_CALLS=true        # explicit spend opt-in; default false
```

Or use `GET /api/v1/providers` and `PUT /api/v1/providers/default`. Provider settings
accept provider/model and generation defaults only; there is no credential field.
`GET /providers` reports `deepseek_key_configured` and `paid_provider_calls_allowed`;
the UI displays both. The DeepSeek adapter uses model IDs current at implementation time
(`deepseek-flash`, `deepseek-v4-pro`), explicit thinking toggle, retries/timeouts, and
JSON-mode structured outputs. No seed is sent because the current API does not document
one; requested seeds are still recorded. Copy [`.env.example`](.env.example) to `.env` for
local defaults; never commit `.env`.

**Paid-call guard:** a configured API key alone never triggers a paid call. Non-mock
providers are refused unless `ORION_ALLOW_PAID_PROVIDER_CALLS=true` is set in the API and
worker environment. Benchmark campaigns require both `--allow-paid-providers` and
`ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1`, plus credentials. The default and CI paths use
mock providers only; **no live DeepSeek call was executed for 0.2.0 verification.**

## Durable runtime and the live dashboard

`POST /research/{id}/start`, `/resume`, and `/continue` now persist a `workflow_jobs` row
and return without running the research inside the HTTP request. A worker claims the job
with a lease, renews the lease while stages run, and recovers workflows after a crash
once the lease expires. Final job status is derived from the resulting research state;
task/event rows remain the detailed history.

- **Inline worker (default):** `ORION_WORKFLOW_INLINE_WORKER=true` starts a worker loop in
  the API lifespan; ideal for local use/tests.
- **Dedicated worker:** set `ORION_WORKFLOW_INLINE_WORKER=false` and run
  `uv run --no-sync orion-worker` (or `orion-worker --once`). Docker Compose runs a
  separate `worker` service and disables the API inline worker.
- **Inspect jobs:** `GET /api/v1/research/{id}/jobs` and the Workspace UI's **Workflow
  jobs** card show queued/running/finished jobs, attempts, worker, lease, and safe error.
- **Live events:** `GET /api/v1/research/{id}/events/stream?after=<event_id>` is an
  authenticated SSE stream. Because browser `EventSource` cannot attach an Authorization
  header, the web app uses authenticated `fetch` streaming, dedupes events, reconnects
  with the last event id, backs off, and falls back to polling. `research_event` frames
  carry `id, research_id, event_type, stage, actor, payload, created_at`; the stream ends
  when the research reaches a terminal state. The **Live stream** chip and event timeline
  show connection state; the SSE cursor is validated before the response opens.
- **Durable tasks:** the workflow now has an `evidence_verification` task between
  literature analysis and hypothesis generation. The full task list is visible in the
  workspace; completed tasks are not repeated on resume.

`workflow_jobs` are database-backed; there is no external broker. The worker protocol is
at-least-once (a worker that loses its lease can overlap a reclaiming worker), and SQLite
deployments should use a single worker. PostgreSQL is recommended for multiple workers.
Pause/cancel stay cooperative at stage boundaries. See
[Durable Runtime Architecture](docs/architecture/DURABLE_RUNTIME_ARCHITECTURE.md).

## Evidence Verification 2.0

Metadata verification checks source identity. Evidence Verification 2.0 adds a
claim-linked semantic layer that is **advisory by construction**:

- The dedicated `EVIDENCE_VERIFIER` agent receives one claim and its cited sources'
  supplied metadata/abstracts. It must return one `SUPPORTS`, `CONTRADICTS`, or
  `INCONCLUSIVE` assessment per source with confidence, rationale, and an optional
  verbatim quote. It may not use outside knowledge; metadata-only abstracts stay
  `INCONCLUSIVE`.
- Proposals are stored as `PROPOSED` / `MODEL_REVIEW` with agent-run/provider/model
  provenance. A quote is retained only if it occurs verbatim in the supplied source
  text; otherwise it is discarded and `excerpt_verified=false`. Missing assessments
  become conservative `INCONCLUSIVE` records. A new verification batch supersedes
  earlier `PROPOSED` assessments while preserving accepted/rejected history.
- A human can `ACCEPT` or `REJECT` each proposal with an optional note.
  **Acceptance never rewrites `claim.support_status`**, does not replace experiment
  evidence, and does not turn the assessment into deterministic proof.
- Run it for a claim with `POST /api/v1/claims/{id}/evidence-verification`; list with
  `GET /claims/{id}/support-assessments`; review with
  `POST /support-assessments/{id}/review`. The workflow runs it automatically for
  candidate claims after literature analysis. The UI reaches the claim inspector from
  a cited source in Literature and from Workspace Conclusions; it shows advisory state,
  review actions, rationale, sources, and review history.
- Reports include active assessment counts/verdicts and state the limitation.

See [ADR-0018](docs/decisions/ADR-0018-evidence-verification-model-proposal-human-review.md)
and [Evidence Verification Architecture](docs/architecture/EVIDENCE_VERIFICATION_ARCHITECTURE.md).

## Experiments

Four registered experiment types are implemented; unknown types, arbitrary code,
non-allow-listed metrics, and invalid parameters are rejected, and every experiment needs
human approval before any run:

| Type | Purpose | Key metrics / uncertainty |
| --- | --- | --- |
| `llm_stability` | Repeated answer stability for a fixed question/provider configuration | valid response rate, pairwise agreement, modal choice share; Wilson/bootstrap intervals |
| `llm_condition_replication` | Prompt-framing × temperature grid with within-run repetitions | valid response rate, within/between-condition agreement, condition-majority consensus; capped at 60 calls; Wilson/bootstrap intervals |
| `dataset_classification` | Seeded train/test classification baseline on a registered dataset | accuracy, precision/recall/f1 (macro); bootstrap intervals |
| `dataset_classification_cv` | Repeated stratified k-fold with multiple seeds and out-of-fold predictions | pooled OOF metrics, per-fold/per-seed details, deterministic bootstrap intervals |

Metric definitions are versioned; new versions are inserted lazily while prior versions
and stored results remain interpretable. All statistics are deterministic reference
calculations over recorded data; confidence intervals are not proof of external validity.
The token/cost-free tests and CI use mock providers only. See
[Experiment Architecture](docs/architecture/EXPERIMENT_ARCHITECTURE.md).

## Benchmark campaigns

```bash
# Baseline offline suite: 11 cases across 8 categories
uv run --no-sync orion-benchmark --format markdown

# Multi-profile campaign (default manifest: stable + noisy mock profiles)
uv run --no-sync orion-campaign run --output-dir benchmarks/campaigns

# Stable two-profile campaign used by CI; fails if any case fails
uv run --no-sync orion-campaign run \
  --manifest packages/benchmarks/src/orion_benchmarks/manifests/ci-campaign.json \
  --output-dir /tmp/orion-ci-campaign --fail-on-failing-profiles
```

Campaign reports compare provider/model profiles, aggregate per case/category, repeat
runs, and record token/cost accounting with a declared basis. The default manifest has
two deterministic mock profiles (`stable`, `noisy`); `noisy` intentionally fails one
case, so the recorded campaign is **42/44 case executions**, not a perfect score. The
current 0.2.0 report is in
[benchmarks/campaigns/campaign-orion-0.2.0-mock-campaign.md](benchmarks/campaigns/campaign-orion-0.2.0-mock-campaign.md).
Mock costs are `USD 0.00` with a `mock_no_charge` basis and mock-estimated tokens — not
a price estimate. Benchmark results measure ORION's own mechanics and guardrails, **not**
real-model scientific quality.

Non-mock profiles are fail-closed: both the explicit `--allow-paid-providers` flag (or
`allow_paid_providers=True`) and `ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1` plus credentials
are required before any case runs; the campaign never falls back to mock. Reports record
the gating state. See [ADR-0019](docs/decisions/ADR-0019-paid-provider-opt-in-and-campaign-gating.md)
and [benchmark README](benchmarks/README.md).

## Trust, provenance, and safety

- **Human approval gate** before every experiment execution.
- **Registered experiment types only** — currently `llm_stability`,
  `llm_condition_replication`, `dataset_classification`, and `dataset_classification_cv`;
  strict parameters and allow-listed criteria. No generated code, module paths, scripts,
  or arbitrary URLs are executed.
- **Prespecified criteria are the only path to `SUPPORTED`.** Any failed criterion yields
  `NOT_SUPPORTED`; missing data yields `INCONCLUSIVE`.
- **Deterministic audit first**, with named checks (`SRC`, `CIT`, `EVI`, `HYP`, `EXP`,
  `STAT`, `DAT`, `LIM`). Model findings are advisory (`MODEL_REVIEW`), never authoritative.
- **Metadata verification is not semantic verification.** Evidence support assessments
  are a separate, inspectable layer; model proposals are advisory until a human accepts
  them, and acceptance still does not rewrite claim support.
- **Artifacts and datasets** are content-addressed with SHA-256 and verified before use.
- **Reports** label each section's origin (`SOURCE_BASED`, `MODEL_GENERATED`,
  `EXPERIMENT_OBSERVED`, `STATISTICAL_RESULT`, `SYSTEM_GENERATED`, `MIXED`) and state
  limitations.
- **Secrets:** workspace API keys are hashed; provider credentials are environment-only;
  `.env` is ignored; logs redact known secret patterns; workflow task errors are redacted
  for SQL/provider details.
- **Workspace isolation:** every business route requires an API key bound to one
  workspace; cross-workspace IDs return `404`.

Read [SECURITY.md](SECURITY.md) and the [threat model](docs/security/THREAT_MODEL.md)
before deploying. For production, use PostgreSQL 16, TLS, explicit allowed
origins/hosts, and an edge rate limiter (API rate limiting is not built in yet). Paid
provider calls are off by default.

## Verification status

| Area | Evidence |
| --- | --- |
| Backend | **329 tests passed** (SQLite test schema; PostgreSQL migration test via pgserver/remote URL when available) |
| Coverage | `orion_core` **94.17%** (gate: 85%) |
| Static analysis | Ruff, formatting, and mypy clean; `pip-audit` has one documented Pillow advisory (below) |
| Benchmark | **11/11** offline cases across 8 categories |
| Campaign | **42/44** case executions (stable 22/22; noisy 20/22 by design); CI stable manifest **22/22** |
| Frontend | **85 Vitest tests**, production build, ESLint clean, `npm audit` 0 vulnerabilities |
| CI | GitHub Actions run [51885395793](https://github.com/grbqq/ORION/actions/runs/51885395793) passed: backend (lint, format, types, 329 tests incl. PostgreSQL, coverage, benchmark, campaign, audit), frontend (audit, lint, 85 tests, build), and **Docker image build** |
| Live runtime smoke | 0.2.0 workflow with a durable job (1 attempt), evidence-verification task, support assessments, live SSE connection, and a human ACCEPT review via the web UI; no console errors |
| Live metadata smoke | Real OpenAlex/Crossref metadata workflow with labelled mock provider |

**Verified in CI:** Docker image build, tests, coverage, benchmark, campaign (stable
mock). **Not verified:** Docker Compose runtime in this environment; live DeepSeek calls
(no paid-provider opt-in/credential was used); real-model research quality. These are
stated as limitations, not hidden.

`pip-audit` reports **CVE-2026-137940** in Pillow 13.0.0, a transitive dependency of
ReportLab used for text-only PDF export. No fixed Pillow release was available at the
time of writing. ORION's PDF path does not process untrusted images; the advisory is
accepted and documented in [SECURITY.md](SECURITY.md), and the CI audit uses a scoped
pause for that advisory until a fix exists.

## Known limitations

- **No real-model run was executed for 0.2.0.** Paid provider calls are explicitly
  disabled by default; the DeepSeek adapter's live path remains unverified in this
  environment. The roadmap's real-model research and campaign infrastructure is
  implemented, gated, and tested with mocks, not a validated live model evaluation.
- The durable queue is database-backed and at-least-once. There is no external broker,
  dead-letter administration UI, per-worker health endpoint, or cross-process lock; a
  worker that loses its lease can overlap a reclaiming worker. SQLite should use one
  worker; PostgreSQL is recommended for multiple workers.
- No API-level rate limiting yet (provider calls are bounded; literature clients are
  rate-limited). Use an edge rate limiter for internet-facing deployments.
- Pause/cancel take effect at stage boundaries; an in-flight provider request is allowed
  to finish. Evidence verification is a synchronous POST and closing the dialog does not
  cancel an in-flight request.
- Evidence verification covers only supplied metadata/abstracts/quoted text; full-text
  retrieval and PDF ingestion are not implemented. One model pass proposes assessments;
  confidence is model-reported, not calibrated. Human acceptance does not change claim
  support.
- Experiment evaluation is deterministic but limited: classification uses a
  standard-scaler + logistic-regression pipeline; LLM replication uses at most 60 calls
  and a single verifier pass. Intervals are resampling-based and do not establish
  external validity.
- Model review is advisory; benchmark/campaign results use mock providers and do not
  measure real model quality.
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
uv run --no-sync orion-campaign run \
  --manifest packages/benchmarks/src/orion_benchmarks/manifests/ci-campaign.json \
  --fail-on-failing-profiles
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
- [Benchmark README](benchmarks/README.md), [latest report](benchmarks/reports/latest.md),
  and [campaign report](benchmarks/campaigns/campaign-orion-0.2.0-mock-campaign.md)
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
