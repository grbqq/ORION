# ADR-0002: PostgreSQL as source of truth, Alembic migrations, SQLite for fast tests

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

ORION needs relational integrity for research provenance, experiment history, and
workspace isolation. The initial deployment target is PostgreSQL. The development
machine has no PostgreSQL server or Docker installed, while automated tests must run
quickly and deterministically. The schema must be versioned and migratable.

## Decision

- PostgreSQL 16 is the production database and the schema authority is a committed
  Alembic migration.
- SQLAlchemy 2.0 declarative models use portable types: `Uuid` primary keys,
  timezone-aware `DateTime`, `JSON` with a JSONB PostgreSQL variant, and string enums
  with check constraints (`native_enum=False`) so the same schema can be created on
  SQLite for tests.
- Alembic owns production schema creation. Application startup does not call
  `create_all`; it verifies connectivity and expects migrations to have run.
- Tests default to SQLite for speed and isolation. A PostgreSQL test path is provided
  through `ORION_TEST_DATABASE_URL` and is exercised in CI against a PostgreSQL service.
  Statements about what was actually executed are recorded in `STATUS.md`.
- JSON is limited to genuinely variable data; ownership, status, and relationships use
  normal columns and foreign keys.

## Alternatives considered

1. **SQLite only.** Easy locally but rejects the production requirement and offers
   weaker concurrency/type semantics.
2. **PostgreSQL only for all tests.** Correct but requires infrastructure not available
   on the target laptop and slows the unit loop.
3. **Alembic autogenerate without a curated migration.** Fast, but risks drift and
   accidental destructive operations; the initial migration is reviewed and tested.
4. **Native PostgreSQL enums.** Strong DB validation, but complicate migration and
   portability; application enums plus check constraints are sufficient initially.

## Consequences

- Some PostgreSQL-specific features (partial indexes, JSONB) are used conditionally;
  tests cover their portable equivalents.
- A real-PostgreSQL test run is required before a release even when SQLite passes.
- SQLite timezone behavior loses offsets; application code normalises timestamps to UTC.
- Schema changes require a migration, model update, and data-architecture update.
