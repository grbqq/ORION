# ORION Release Checklist

Use this checklist for release candidates. Do not mark an item complete unless it was
actually executed; record the date, environment, and result.

## Code and migrations

- [ ] `git status` reviewed; no credentials, `.env`, generated caches, or unrelated files.
- [ ] `uv sync --all-packages --group dev --group postgres` succeeds and `uv.lock` is committed.
- [ ] Alembic upgrade/downgrade tests pass on SQLite and (when available) PostgreSQL.
- [ ] No schema change without a migration and migration test.
- [ ] State transition, approval-gate, and workspace-isolation tests pass.

## Backend verification

- [ ] `uv run --no-sync ruff check .`
- [ ] `uv run --no-sync ruff format --check .`
- [ ] `uv run --no-sync mypy packages apps infrastructure`
- [ ] `uv run --no-sync pytest -q` — record pass/skip counts.
- [ ] `uv run --no-sync pytest --cov=orion_core --cov-fail-under=85`
- [ ] `uv run --no-sync pip-audit --skip-editable --ignore-vuln CVE-2026-137940` and
      review the documented Pillow advisory in SECURITY.md.
- [ ] `uv run --no-sync orion-benchmark --format markdown` — all cases pass; update
      `benchmarks/reports/latest.md` / `latest.json` if behavior changed.

## Frontend

- [ ] `cd apps/web && npm ci && npm run build` succeeds.
- [ ] `npm run lint` and `npm test` pass.
- [ ] `npm audit --audit-level=high` reports no vulnerabilities.
- [ ] Manual smoke of all eight pages against a real API: loading, empty, error, retry,
      responsive and light/dark states.
- [ ] Token storage/removal works; no provider secrets appear in UI or build output.
- [ ] Reports/audit/settings/graph pages show real data and handle unavailable endpoints
      honestly.

## Deployment artifacts

- [ ] Docker image build verified where Docker is available; otherwise state clearly
      that it is unverified.
- [ ] `.env.example` covers new variables and contains no real values.
- [ ] Health/readiness probes, storage root permissions, and allowed hosts/origins
      reviewed.
- [ ] Backup/restore of PostgreSQL and artifact root documented and tested.

## Documentation and honesty

- [ ] README, STATUS, API reference, architecture docs, ADRs, threat model, and
      benchmark report match implementation.
- [ ] Known limitations are explicit (in-process workflows, no rate limiting, no durable
      queue, metadata-only sources, no live DeepSeek verification unless actually done).
- [ ] No live-LLM or Docker claim is made without recorded evidence.
- [ ] `CHANGELOG.md` updated and versioned.
- [ ] License and third-party notices (including bundled DejaVu font license) preserved.

## Release

- [ ] Tag created only after the above; do not push to a remote from this environment
      unless the maintainer explicitly authorizes it.
- [ ] Publish notes with test, benchmark, and known-issue summary.

## 0.2.0 release additions

- Migration head includes `workflow_jobs`, evidence assessments, and the
  `EVIDENCE_VERIFIER` constraint updates for both `agent_runs` and `prompt_templates`;
  verify `alembic upgrade head` on SQLite and PostgreSQL (migration tests).
- Run backend suite + coverage, Ruff/format, mypy, and `pip-audit` with the documented
  advisory ignore.
- Run benchmark (11/11) and stable CI campaign (22/22); do not enable paid provider flags.
- Run frontend `npm run typecheck`, `lint`, tests (85), build, and audit.
- Confirm `/providers` reports `paid_provider_calls_allowed=false` by default and that
  DeepSeek stays blocked without the env opt-in.
- Verify worker path: API inline worker path is tested; the dedicated worker CLI and
  Compose worker service should be smoke-tested in a real deployment before claiming
  Compose runtime.
- Verify no real credentials are present in repo/history; `.env.example` remains blank of
  secrets.
- Regenerate `benchmarks/reports/latest.*` and campaign reports after version changes.
