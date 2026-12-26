# Changelog

All notable changes are recorded here. Versions follow semantic versioning once a
public release exists.

## [0.2.0] — 2026-12-26

### Added

- **Durable Research Runtime:** persisted `workflow_jobs`, lease-based worker claims,
  heartbeat renewal, crash reclamation, bounded retries, safe error finalisation, job
  events, `GET /research/{id}/jobs`, and the standalone `orion-worker` process. The API
  embeds a worker by default for local use; Docker Compose runs a separate worker.
- **Live Research Dashboard:** authenticated SSE at `GET /research/{id}/events/stream`
  with cursor replay, heartbeats, reconnect/backoff, polling fallback, deduplicated
  timeline updates, scoped query invalidation, a durable jobs card, task progress bars,
  live connection state, run-log inline viewing, and artifact browsing.
- **Evidence Verification 2.0:** dedicated `EVIDENCE_VERIFIER` agent, source-level
  assessment table/API, verbatim-quote verification, superseding proposals, and
  human ACCEPT/REJECT review. Proposals are advisory and never rewrite claim support.
  The workflow runs verification after literature analysis; reports include assessment
  counts and limitations.
- **Advanced Experiment Lab:** `llm_condition_replication` (prompt × temperature grid,
  within-run repetitions, ≤60 calls) and `dataset_classification_cv` (repeated
  stratified k-fold, multiple seeds, out-of-fold predictions). Confidence intervals
  (Wilson/bootstrap) were added to existing and new metrics; metric definitions are
  versioned (v1 retained, v2 inserted lazily). The experiment-design prompt is version 2.
- **Scientific Benchmark Campaign:** declarative manifests, multiple mock provider
  profiles, repetitions, per-profile/category/case aggregation, token and cost
  accounting, Markdown/JSON reports, `orion-campaign` CLI, fail-closed paid-provider
  gating, default and CI manifests, and recorded campaign reports.
- **Real-model guardrails:** `ORION_ALLOW_PAID_PROVIDER_CALLS` (default false) blocks
  every non-mock provider unless explicitly enabled; `/providers` exposes
  `paid_provider_calls_allowed`. Campaigns require an additional CLI flag and
  `ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1` plus credentials.
- ADRs 0017–0020, durable-runtime and evidence-verification architecture docs, updated
  API reference, threat model, status, roadmap, benchmark documentation, screenshots,
  and README.

### Fixed

- Evidence-verifier prompts initially failed on migrated databases because
  `prompt_templates` had its own `AgentRole` CHECK constraint; a second migration
  extends both role constraints. Migration tests now assert both.
- Workflow failures now redact database errors instead of persisting SQL/prompt text.
- SSE `after` cursors are validated before the streaming response starts, so foreign
  cursors return a 404 JSON envelope.
- The OpenAPI/frontend provider display now distinguishes a configured key from paid
  calls being allowed.
- Wilson interval endpoints are returned exactly as 0 for 0 successes and 1 for all
  successes, avoiding platform-dependent floating-point dust that failed CI.

### Verification (recorded)

- Backend: **329 passed**; coverage of `orion_core` **94.17%** (gate 85%); Ruff,
  formatting, and mypy clean. PostgreSQL migration test passed in the local pgserver
  path.
- Benchmark suite **11/11**; default campaign **42/44** case executions (stable 22/22,
  noisy 20/22 by design); CI stable campaign **22/22**.
- Frontend: **85 Vitest tests** in 8 files, TypeScript check, ESLint clean, production
  build, `npm audit` 0 vulnerabilities.
- Live runtime smoke: workflow with a durable job, evidence-verification task,
  assessments, SSE live connection, jobs card, and an ACCEPT review through the web UI;
  no console errors. Real OpenAlex/Crossref metadata retrieval continued to work.
- CI: GitHub Actions run [51885395793](https://github.com/grbqq/ORION/actions/runs/51885395793) passed backend (329 tests
  including PostgreSQL, coverage, benchmark, campaign, audit), frontend, and Docker
  image build for the 0.2.0 release code.
- No paid model call was made. Live DeepSeek research and non-mock campaigns were not
  executed; Docker Compose was not executed locally; Docker image build is checked in
  CI. `pip-audit` retains the documented Pillow advisory.

## [0.1.0] — 2026-12-25

### Added

- Modular ORION backend: FastAPI, SQLAlchemy 2, Alembic, provider-independent model
  contract, DeepSeek adapter, offline mock provider, OpenAlex/Crossref literature
  metadata clients with caching/rate limiting, evidence records, hypotheses, registered
  experiments, deterministic metrics, audit, knowledge graph, and reports.
- Checkpointed research workflow with durable tasks, mandatory human experiment
  approval, cooperative pause/cancel, failure recovery, and provider resolution.
- Two registered experiment types: `llm_stability` and `dataset_classification`, with
  dataset checksums, retries of failed experiments, artifacts, and reproducibility
  metadata.
- Deterministic audit checks with DOI metadata verification, evidence coverage, metric
  recomputation, and optional labelled advisory model review.
- Structured reports with per-section provenance, limitations, references, and
  Markdown/HTML/JSON/PDF exports.
- React/TypeScript/Vite/Tailwind web application with eight pages, token handling,
  real-API integration, light/dark themes, loading/error/empty states, and knowledge
  graph view.
- Offline benchmark framework with 11 cases across eight categories; 100% pass on the
  recorded environment.
- Documentation: architecture docs, ADRs 0001–0016, API reference, security policy,
  threat model, contributing guide, code of conduct, release checklist.

### Verification (recorded)

- 236 backend tests passed (SQLite test schema; PostgreSQL migration test included).
- Ruff, formatting, mypy clean on 119 source files (recorded run).
- Frontend production build, ESLint, and 52 Vitest tests passed; `npm audit` clean
  after a Vitest 5.1.2 upgrade (see final engineering report for exact commands).
- Benchmark suite 11/11 (mock provider, deterministic literature fixture).
- Published to the public repository at <https://github.com/grbqq/ORION>; CI and Docker
  image build passed on GitHub Actions. No live DeepSeek call was verified.
- `pip-audit` reports CVE-2026-137940 in Pillow 13.0.0 (transitive via ReportLab) with
  no fixed release available at the time; accepted and documented in SECURITY.md.

### Fixed after first GitHub CI run

- Removed an invalid job-level `hashFiles` condition from the workflow.
- Tracked `packages/storage` (previously hidden by a broad `storage/` gitignore rule).
- Isolated the default-settings test from ambient `ORION_*` environment variables.

### Known limitations

- Workflow background execution is in-process (no durable queue/crash sweeper).
- Rate limiting is configured but not enforced.
- Sources are metadata/abstract-level; semantic support is not automatically verified.
- Docker Compose was not executed locally; the Docker API image build is verified by
  GitHub Actions.
