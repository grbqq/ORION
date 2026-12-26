# Module Architecture

## 1. Repository layout

ORION is a Python **uv workspace** monorepo. Each logical module in the target
architecture is an installable distribution with an isolated import package. This
avoids an ambiguous top-level `packages` Python package and prevents application code
from reaching into another module's private files.

```text
ORION/
  apps/
    api/            orion-api            FastAPI entrypoint and HTTP adapters
    worker/         orion-worker         durable workflow worker entrypoint
    web/                                 React + TypeScript application
  packages/
    core/           orion-core           domain, enums, state machines, config,
                                         errors, logging, security helpers
    research/       orion-research       workflow orchestration and research API
                                         application services
    agents/         orion-agents         agent definitions, prompts, runtime
    literature/     orion-literature     scholarly discovery and normalisation
    hypotheses/     orion-hypotheses     hypothesis lifecycle services
    experiments/    orion-experiments    protocol registry, execution, datasets
    evaluation/     orion-evaluation     metric definitions and calculations
    auditor/        orion-auditor        deterministic research audit checks,
                                         evidence support verification and human review
    knowledge/      orion-knowledge      NetworkX graph projection
    reporting/      orion-reporting      report construction and exports
    providers/      orion-providers      model provider contract + adapters
    storage/        orion-storage        artifact store, checksums, path safety
    benchmarks/     orion-benchmarks     offline benchmark categories/cases/runner and
                                         multi-profile scientific campaign harness
  infrastructure/
    src/orion_infrastructure/            SQLAlchemy models, session/repositories,
                                         observability helpers, execution metadata
    migrations/                          Alembic environment and revisions
    execution/                           registry/execution boundary documentation
    observability/                       structured logging and metrics helpers
  configs/                               non-secret example configuration
  datasets/examples/                     clearly labelled synthetic example data
  docs/
  scripts/
  tests/
```

**Mapping to the original target tree.** The requested `packages/<module>/` modules
exist as workspace distributions with `src/orion_<module>/` import packages. The
requested `infrastructure/database` and `infrastructure/migrations` directories exist;
in addition, the SQLAlchemy code is an installable `orion-infrastructure` distribution
under `infrastructure/src`. This deviation is recorded in
[ADR-0001](../decisions/ADR-0001-modular-monolith-and-uv-workspace.md).

## 2. Distribution and dependency rules

| Distribution | Import package | Primary responsibility | May depend on |
| --- | --- | --- | --- |
| `orion-core` | `orion_core` | Pure domain types, validation, state machines, settings, logging, redaction, errors | third-party: pydantic, pydantic-settings |
| `orion-storage` | `orion_storage` | Content-addressed local artifact store; path confinement; checksums | core |
| `orion-infrastructure` | `orion_infrastructure` | ORM models, SQLAlchemy session, repositories, Alembic environment | core, sqlalchemy, alembic, psycopg |
| `orion-providers` | `orion_providers` | ModelProvider contract, DeepSeek and mock adapters, retries, usage | core, httpx |
| `orion-literature` | `orion_literature` | OpenAlex/Crossref clients, normalisation, dedup, source persistence | core, infrastructure, httpx |
| `orion-agents` | `orion_agents` | Prompt templates, typed role outputs, execution limits, runtime | core, infrastructure, providers |
| `orion-hypotheses` | `orion_hypotheses` | Hypothesis validation and state transitions | core, infrastructure |
| `orion-evaluation` | `orion_evaluation` | Metric definitions, pure calculation functions, deterministic decisions, persistence | core, infrastructure, numpy |
| `orion-experiments` | `orion_experiments` | Protocol registry, dataset integrity, controlled runners, run records | core, infrastructure, storage, evaluation, hypotheses, providers, numpy, pandas, scikit-learn |
| `orion-auditor` | `orion_auditor` | Deterministic checks, source metadata verification, audit persistence | core, infrastructure, evaluation, literature, storage |
| `orion-knowledge` | `orion_knowledge` | Graph projection from persisted research records | core, infrastructure, networkx |
| `orion-reporting` | `orion_reporting` | Report assembly, sanitised HTML, Markdown, JSON, PDF exports | core, infrastructure, auditor, hypotheses, experiments, literature, markdown, nh3, reportlab |
| `orion-research` | `orion_research` | Application services and resumable workflow orchestration | all domain packages |
| `orion-api` | `orion_api` | HTTP routes, auth dependency, error envelope, app lifecycle, in-process background workflow launch | orion-research and packages required by routes |
| `orion-benchmarks` | `orion_benchmarks` | Offline benchmark categories, cases, scoring, CLI/report | API/app packages for isolated test environments, core, evaluation, experiments, literature |

`orion_core` **must not** import FastAPI, SQLAlchemy, HTTPX, Alembic, NetworkX,
scikit-learn, or any application package. This is enforced by a contract test that
scans imports.

## 3. Package responsibilities

### `orion-core`
- `domain/enums.py` — all enumerations and documented allowed transitions.
- `domain/state_machines.py` — pure state-transition validators for research and
  hypothesis lifecycle plus experiment/run guards.
- `domain/validation.py` — domain-level validation (e.g. required evidence, criteria).
- `domain/models.py` — small immutable value objects used across interfaces.
- `interfaces/` — protocols for repositories, literature clients, artifact storage,
  and clocks.
- `events/` — typed event names and payload helpers.
- `config.py` — environment-driven settings with safe defaults and validation.
- `logging.py` — structured JSON logging and context binding.
- `security.py` — token generation/hashing and secret redaction.

### `orion-infrastructure`
- `database/base.py` — SQLAlchemy declarative base and metadata conventions.
- `database/models.py` — all persistent entities and database constraints.
- `database/session.py` — engine/session factory for PostgreSQL and SQLite test mode.
- `database/repositories.py` — workspace-scoped repository helpers for core
  aggregates and shared query scoping.
- `execution/environment.py` — captures non-sensitive execution environment data for
  reproducibility records.
- `migrations/` — Alembic revisions; migrations are the schema authority.

### Application modules
`literature`, `hypotheses`, `experiments`, `evaluation`, `auditor`, `knowledge`, and
`reporting` expose service classes with typed inputs/outputs. They do not import
FastAPI. They take an explicit `Session` and `workspace_id` and always scope reads and
writes to that workspace.

### `orion-research`
Owns the orchestration that spans modules. A single `WorkflowOrchestrator` executes
idempotent stages, writes `ResearchTask` and `ResearchEvent` records, enforces agent
and execution budgets, and respects pause/cancel checkpoints. Agents never call other
modules directly; the orchestrator passes them the data they need.

### API and worker
The API translates HTTP into application calls. It contains no research domain rules.
The worker invokes the same orchestrator for a selected research ID; it is not a
second implementation of the workflow.

## 4. Module interfaces

- **Models:** `orion_providers.ModelProvider` is the single AI boundary. Domain modules
  never import DeepSeek-specific code.
- **Literature:** each connector implements a `LiteratureClient` protocol returning a
  common `SourceMetadata` shape. OpenAlex and Crossref are separate connectors.
- **Artifacts:** application code writes through `ArtifactStore`; it never constructs
  arbitrary filesystem paths. `LocalArtifactStore` confines all writes beneath a
  configured root and verifies SHA-256 on read.
- **Experiment execution:** the experiment registry is the only place experiment
  types are registered. The agent runtime can select a registered type and propose
  validated parameters, but cannot supply or execute code.
- **Repository/unit of work:** core aggregate services receive a `Session` as the
  transaction boundary (unit of work) and use workspace-scoped query helpers. This is
  an intentional pragmatic choice over a repository-per-table abstraction; see
  [ADR-0008](../decisions/ADR-0008-persistence-services-and-unit-of-work.md).

## 5. Configuration and secrets

- Runtime configuration is loaded from environment variables (and an optional local
  `.env`, never committed) via `pydantic-settings`.
- `DEEPSEEK_API_KEY` is read only by the provider factory at runtime. It is never
  written to the database, logs, API responses, or errors.
- Provider configuration stored in PostgreSQL contains only non-secret fields
  (provider, model, base URL, generation parameters).
- API keys are shown once at creation, stored as SHA-256 hashes with a searchable
  prefix, and never returned again.
- No telemetry, analytics, or external logging is enabled by default.

## 6. Failure boundaries

- Provider network failures are normalised into typed provider errors; retries are
  bounded and observable.
- A failed workflow stage sets the research to `FAILED` or `PAUSED` only through the
  state machine and records a visible event. A task can be retried.
- External literature errors never fabricate sources. They either return a partial
  result with an explicit warning/error event or fail the stage visibly.
- Audit failures do not automatically rewrite research results; they create findings
  and affect the audit summary.
- Missing metrics are omitted, not replaced with zero.

## 7. Extensibility points

1. Add a provider adapter implementing `ModelProvider` and register it in the provider
   factory; no workflow change required.
2. Add an experiment type by implementing a registered `ExperimentRunner` with a
   parameter schema and tests; the registry enforces the allow-list.
3. Add a literature connector implementing `LiteratureClient`; normalisation and
   deduplication are shared.
4. Add an audit check implementing the check protocol; deterministic checks are
   preferred.
5. Add a benchmark category/case under `orion_evaluation.benchmarks` with a scoring
   rule and documented limitations.
