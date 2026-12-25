# ADR-0008: Transactional application services over an explicit unit of work

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

A repository-per-entity abstraction would add a large amount of boilerplate around a
schema of 30+ entities while offering limited value for this modular monolith. At the
same time, the domain layer must not depend on SQLAlchemy, and workspace isolation must
be enforced consistently. Application services need multi-entity transactions (e.g.
creating a hypothesis with variables and source links; executing a run with artifacts,
metrics, and events).

## Decision

- `orion_core` contains pure domain types, state machines, validation, settings,
  logging, and interfaces. It does not import SQLAlchemy or HTTP/Pydantic-web tools.
- `orion_infrastructure` owns SQLAlchemy models, engine/session setup, migrations, and
  **workspace-scoped repository helpers** for core aggregates. A request-scoped
  SQLAlchemy `Session` is the unit of work; services receive it explicitly and commit
  only at clean transaction boundaries.
- Services in application packages may query through scoped helpers or ORM models for
  their own module, but must always filter by `workspace_id` and verify ownership of
  related child records. Cross-module side effects go through public service
  functions, not private table manipulation.
- Application services raise typed domain/application errors; the API maps them to a
  consistent error envelope and never exposes SQL or stack traces.
- Repositories/interfaces exist where substitution matters or where a security
  boundary is involved (artifact store, literature clients, model providers, clock).
  A repository per table is intentionally not used.
- Tests exercise services with real SQLAlchemy sessions on SQLite and verify workspace
  isolation at the query level.

## Alternatives considered

1. **Repository interface + implementation per entity.** More abstraction but heavy
   boilerplate and leaky aggregate boundaries; not justified yet.
2. **Active Record / ORM models as domain entities everywhere.** Smaller code, but
   couples business rules and API schemas to persistence; violates the domain boundary.
3. **Raw SQL in services.** Explicit but error-prone; loses portable typing and
   relationship handling.
4. **Full CQRS/event sourcing.** Interesting for auditability, but far beyond the
   initial resource and complexity budget. Append-only events and immutable runs cover
   the immediate provenance needs.

## Consequences

- Transactions are explicit and easy to reason about; services must be careful not to
  commit mid-operation.
- Query scoping is a service responsibility backed by shared helpers and tests.
- `orion_core` stays unit-testable without a database.
- If the project grows, aggregate-specific repositories can be introduced behind
  interfaces without changing the domain.
