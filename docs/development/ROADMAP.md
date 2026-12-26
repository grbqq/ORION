# ORION Development Roadmap

> **Execution status:** Phases 0–10 completed for release 0.1.0; the six 0.2.0
> workstreams (durable runtime, real-model guardrails, Evidence Verification 2.0,
> Advanced Experiment Lab, live dashboard, benchmark campaigns) are recorded as
> completed in [`STATUS.md`](STATUS.md). See that file for verification and known
> limitations.

The roadmap is executed in controlled phases. Each phase ends with tests, static
analysis, documentation updates, and (when Git is available) a focused commit. A phase
is not marked complete until its acceptance checks have actually been run and their
results recorded in [`STATUS.md`](STATUS.md).

| Phase | Scope | Exit criteria |
| --- | --- | --- |
| 0 | Repository inspection, architecture baseline, initial ADRs, roadmap, status | Inspection report, architecture documents, ADRs, roadmap, STATUS; new Git repository initialized |
| 1 | Foundation: uv workspace, config, logging, FastAPI app factory, health/ready, SQLAlchemy/Alembic baseline, tests, Docker/CI skeleton | Backend starts; health/ready work; config validation fails clearly; tests pass; no secrets committed; static checks run |
| 2 | Domain core and persistence: all entities, constraints, migration, workspace-scoped auth, project/research services and API | Migration applies; state transitions and CRUD tested; workspace isolation tests pass |
| 3 | Provider infrastructure: interface, DeepSeek + mock, retries/timeouts, usage, invocation records | Mock tests work offline; credential handling tested; provider failures safe |
| 4 | Literature and evidence: OpenAlex/Crossref adapters, normalisation, dedup, sources, claims, citations, evidence APIs | Fixture and live-safe tests; duplicate handling; unverified claims visible; provenance timestamps |
| 5 | Workflow and agent runtime: seven roles, prompt versions, typed outputs, budgets, pause/cancel/retry | Research question decomposes into persisted tasks; agent runs observable; mock workflow passes; limits enforced |
| 6 | Hypotheses and experiments: lifecycle, protocol registry, dataset integrity, approval gate, runs, artifacts | Hypothesis/experiment links; no run without approval; checksums; immutable completed runs; no arbitrary code execution |
| 7 | Evaluation and auditor: metric definitions/calculations, evidence coverage, deterministic audit, benchmark framework | Reference metric tests; unsupported claims identifiable; findings carry method/evidence; benchmark cases and runner |
| 8 | Reporting: structured sections, provenance labels, limitations, Markdown/HTML/JSON/PDF exports | Reports assembled only from persisted data; citations preserved; exports validated and HTML sanitised |
| 9 | Web application: design system and all eight pages with real API integration | Production build passes; loading/error/empty states; real data only; responsive light/dark; no secrets exposed |
| 10 | Integration, security, release preparation: E2E, security, contract tests, CI, Docker validation, docs review, benchmark examples, release checklist | Complete sample workflow works; required test suites pass; docs match implementation; known gaps recorded honestly |

## Cross-cutting obligations

- Maintain structured logging, request IDs, and safe error envelopes from Phase 1.
- Keep `orion_core` free of infrastructure imports (contract test).
- Update architecture docs and ADRs whenever a significant decision changes.
- Never mark planned, stubbed, mocked, or unconnected work as complete.
- Never push to a remote or publish a release.
- Use Apache-2.0; preserve attribution and third-party license obligations.
- Keep CPU/RAM usage within the 16 GiB Apple Silicon target; no GPU training.


## 0.2.0 workstreams (delivered)

| Workstream | Delivered scope |
| --- | --- |
| Durable Research Runtime | `workflow_jobs`, lease/worker lifecycle, recovery, `orion-worker`, jobs API |
| Real Model Research | Guarded DeepSeek path, paid-call opt-in, new LLM experiment support, provenance |
| Evidence Verification 2.0 | Source-level support proposals, verbatim quotes, human review, workflow/API/UI/report integration |
| Advanced Experiment Lab | Condition replication, repeated-stratified CV, CIs, versioned metrics, prompt v2 |
| Live Research Dashboard | Authenticated SSE, jobs/task progress, logs/artifacts, evidence review, research history |
| Scientific Benchmark Campaign | Multi-profile manifests, repetitions, scoring/accounting, reports, CLI, gating, CI |

Next (not delivered): API rate limiting, queue admin/worker health, live real-provider
evaluation, full-text retrieval, broader verification consensus, and RBAC.
