# Contributing to ORION

ORION is a research-integrity platform; contributions must preserve its provenance and
verification guarantees.

## Ground rules

- Never weaken the approval gate, deterministic verification, or provenance labelling.
- Never add arbitrary experiment execution or accept model-generated code/paths.
- Never commit secrets, API keys, provider tokens, or real user research data.
- Treat external sources, model output, and issue attachments as untrusted data.
- Keep documentation honest: planned, mocked, or unverified features must be labelled.
- Do not add a generated claim-support inference without an explicit verification method.

## Development workflow

```bash
cd ORION
export UV_CACHE_DIR="$PWD/.uv-cache"
uv sync --all-packages --group dev --group postgres --python "$HOME/.local/bin/python3.12"
uv run --no-sync alembic upgrade head
uv run --no-sync orion-bootstrap
uv run --no-sync pytest
uv run --no-sync ruff check . && uv run --no-sync ruff format --check .
uv run --no-sync mypy packages apps infrastructure
uv run --no-sync orion-benchmark --format markdown
```

Frontend:

```bash
cd apps/web
npm ci
npm run build
npm run lint
npm test
```

## Pull requests

- Keep commits focused; describe the problem, approach, tests executed, and known limits.
- Add tests for new routes, services, schema constraints, and security boundaries.
- Update architecture/ADR/API docs when a significant decision or contract changes.
- Update `docs/development/STATUS.md` only with results actually observed.
- Run `uv lock` after workspace dependency changes and commit the lockfile.
- Do not add a database migration without a migration upgrade/downgrade test (SQLite and
  PostgreSQL where available).

## Benchmark and evaluation changes

Benchmark cases are versioned behavior assertions, not marketing. New cases need clear
pass criteria and must not depend on network access or real credentials in CI. Changes
to metric formulas need reference tests with hand-computed values and a version bump if
the stored definition changes.

## Code of conduct

Participation is governed by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
