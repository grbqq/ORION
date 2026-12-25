# Changelog

All notable changes are recorded here. Versions follow semantic versioning once a
public release exists.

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
