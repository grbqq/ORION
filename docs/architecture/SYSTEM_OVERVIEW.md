# ORION System Overview

> Status: architecture baseline. Implementation status is tracked in
> [`docs/development/STATUS.md`](../development/STATUS.md). This document describes
> the target system and its invariants; it does not claim that every component is
> implemented.

## 1. Purpose

ORION — **Autonomous Research & Discovery Engine** — is an open-source research
infrastructure platform. It manages the path from a research question to evidence
collection, testable hypotheses, controlled experiments, statistical evaluation,
independent auditing, and structured reporting.

ORION is **not** a research-text generator. Its primary artifact is a traceable
research record:

- every source is distinguishable from model-generated material;
- every model call is attributable to a provider, model, prompt template version, and
  run record;
- every experiment follows an explicitly implemented protocol and preserves
  reproducibility metadata;
- every claim has an evidence status and explicit limitations;
- every audit finding records what was checked, how, with what evidence, and when.

The guiding research question is:

> Can autonomous AI research systems produce reproducible, evidence-grounded research
> through controlled experimentation and independent verification?

ORION is domain-independent. Nothing in the core is specific to cybersecurity, AI, or
any other discipline.

## 2. Architectural style

ORION is a **modular monolith** with a clear layering:

```mermaid
flowchart TB
    Web[React web application] --> API[FastAPI /api/v1]
    API --> App[Application and workflow services]
    Worker[Worker entrypoint] --> App
    App --> Agents[Agent runtime]
    App --> Lit[Literature]
    App --> Hyp[Hypotheses]
    App --> Exp[Experiments]
    App --> Eval[Evaluation]
    App --> Audit[Auditor]
    App --> Know[Knowledge graph]
    App --> Rep[Reporting]
    Agents --> Prov[Model providers]
    Lit -->|HTTPS| Academic[OpenAlex / Crossref]
    App --> Infra[Infrastructure: persistence, storage, execution records, observability]
    Infra --> PG[(PostgreSQL)]
    Infra --> FS[(Local artifact storage)]
    API --> Infra
```

### Layer responsibilities

| Layer | Responsibility | Must not contain |
| --- | --- | --- |
| Presentation (`apps/web`) | Research workspace, visualisation, forms, empty/error states | Hardcoded research statistics or secrets |
| API (`apps/api`) | Routing, request validation, authentication, pagination, error envelope, OpenAPI | Research business rules or SQL |
| Application (`packages/research` + module services) | Workflow orchestration, agent coordination, experiment approval/execution, evaluation, auditing, report generation | HTTP-specific concerns |
| Domain (`packages/core/domain`) | Entities, enums, state machines, validation rules, invariant and error definitions | FastAPI, SQLAlchemy, HTTPX, provider SDKs |
| Infrastructure (`infrastructure/`) | SQLAlchemy models and repositories, Alembic migrations, session management, storage index, execution environment metadata | Research policy, prompt content, editorial decisions |
| Providers (`packages/providers`) | Model-provider contract and adapters | Prompt ownership or research workflow logic |

Dependencies point inward: the API calls application services; application services
coordinate domain rules and infrastructure through explicit interfaces. `orion-core`
does not import SQLAlchemy, FastAPI, HTTPX, or any provider code.

## 3. Runtime boundaries

- The public API is versioned under `/api/v1`. Operational probes are exposed at
  `/api/v1/health`, `/api/v1/ready`, and as aliases at `/health` and `/ready`.
- The initial deployment is **single-workspace per API key**, local single-user,
  PostgreSQL-backed, with artefacts stored on a local filesystem volume.
- Long-running workflow steps are durable `workflow_jobs` executed by a worker with a
  lease. The API can embed a worker for local use; a dedicated `apps/worker` process
  (`orion-worker`) is provided and Docker Compose runs it separately. Crash recovery is
  lease-based and at-least-once; see
  [Durable Runtime Architecture](DURABLE_RUNTIME_ARCHITECTURE.md).
- No Redis, Kafka, Kubernetes, or graph database is used. PostgreSQL is the source of
  truth; NetworkX builds transient graph analyses from relational data.
- No arbitrary model-generated code is executed. Only registered experiment
  implementations may run, against validated parameters and registered datasets.

## 4. Core invariants

1. **Provenance first.** Model-generated content, external-source content,
   experimental observations, and statistical calculations carry distinct origins.
2. **No silent success.** A failure creates a failed run/task/event and a safe error
   message; it never fabricates a result.
3. **Workspace isolation.** Every project, research object, source, claim, hypothesis,
   experiment, run, finding, and report belongs to exactly one workspace. All queries
   are scoped by the authenticated workspace.
4. **Research state discipline.** Research status changes only through the explicit
   state machine in `orion-core`; invalid transitions are rejected.
5. **Hypotheses are not findings until tested.** A hypothesis is marked `SUPPORTED`
   only from prespecified criteria applied to completed experiment results. Model
   prose cannot promote it.
6. **Verification is layered.** Deterministic checks are primary. Model review is
   advisory and is labelled with `verification_method = model_review`; it never
   substitutes for independent scientific verification.
7. **Reproducibility is recorded, not promised.** Every run records available
   environment, model, configuration, seed, dataset checksum, and timing metadata. A
   nondeterministic provider's exact output is not promised to repeat.
8. **Untrusted input stays untrusted.** Retrieved abstracts, metadata, datasets, and
   model output are data. They are never treated as system instructions and are never
   executed.
9. **Artifacts are immutable once written.** Files are content-addressed by SHA-256
   and stored under a confined root. Completed experiment results are not overwritten.
10. **No unauthenticated multi-user exposure.** API keys are hashed at rest and map to
    a single workspace. The server refuses to start with unsafe production defaults.

## 5. API surface (target)

Business routes:

- Health/readiness: `/health`, `/ready`, `/api/v1/health`, `/api/v1/ready`
- Projects: `/api/v1/projects`
- Research: `/api/v1/projects/{project_id}/research`, `/api/v1/research/{research_id}/...`
- Sources: `/api/v1/research/{research_id}/sources`
- Hypotheses: `/api/v1/research/{research_id}/hypotheses`
- Experiments: `/api/v1/hypotheses/{hypothesis_id}/experiments`,
  `/api/v1/experiments/{experiment_id}/...`
- Evaluation: `/api/v1/runs/{run_id}/metrics`
- Auditing: `/api/v1/research/{research_id}/audits`
- Reporting: `/api/v1/research/{research_id}/reports`, `/api/v1/reports/{report_id}`
- Knowledge graph: `/api/v1/research/{research_id}/knowledge-graph`
- Settings: `/api/v1/providers`
- Artefacts: `/api/v1/artifacts/{artifact_id}`

The detailed request/response reference lives in
[`docs/api/API_REFERENCE.md`](../api/API_REFERENCE.md) once routes are implemented.
Authentication uses `Authorization: Bearer <orion_api_key>`; health and readiness
probes are the only unauthenticated endpoints.

## 6. Research lifecycle

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> PLANNED: start / plan
    PLANNED --> RUNNING
    RUNNING --> PAUSED: pause
    PAUSED --> RUNNING: resume
    RUNNING --> REVIEWING: plan, evidence, hypotheses, protocols ready
    REVIEWING --> RUNNING: continue after review
    RUNNING --> COMPLETED: audit and report ready
    RUNNING --> FAILED: unrecoverable stage error
    PAUSED --> CANCELLED: cancel
    RUNNING --> CANCELLED: cancel
    FAILED --> PLANNED: retry
    PAUSED --> FAILED: failed during paused state
    COMPLETED --> [*]
    CANCELLED --> [*]
```

Workflow stages: plan → literature discovery → literature analysis → hypotheses →
experiment design → **human review gate** → experiment execution → evaluation →
analysis → audit → report → completion. The execution continues to require approval
of experiment protocols; no stage silently skips verification.

## 7. Technology choices

- Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16, HTTPX.
- React, TypeScript, Vite, Tailwind CSS, Recharts, TanStack Query.
- NumPy, pandas, SciPy, scikit-learn, NetworkX for bounded CPU workloads.
- Pytest, Ruff, mypy, pytest-cov; GitHub Actions CI.
- uv workspace with committed lockfile.
- Local content-addressed artifact storage; PostgreSQL relational core.

Significant decisions are recorded as ADRs in
[`docs/decisions/`](../decisions/).
