# ADR-0011: Direct polite literature clients with an in-process TTL cache

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

ORION needs scholarly metadata discovery without heavy infrastructure. The development
machine has no Docker, Redis, or system PostgreSQL, and the initial deployment is a
single node. OpenAlex and Crossref expose public HTTP APIs with usage expectations
(contact/identification, rate limits, retries). Tests must not depend on live network
calls. Adding a search API should not silently fabricate results when a provider fails.

## Decision

- Implement direct HTTPX clients for OpenAlex and Crossref behind a
  `LiteratureClient` contract. No SDK or third-party scholarly library is introduced.
- Send a descriptive User-Agent and an optional `mailto` from
  `ORION_LITERATURE_CONTACT_EMAIL` (no email configured by default). Space requests per
  client with a simple async interval limiter (0.2s default).
- Use per-provider timeouts (20s default), bounded retries for 408/429/5xx and
  transport failures, and capped `Retry-After` handling.
- Cache provider search pages in-process for 15 minutes (bounded LRU, 256 entries).
  Cache keys include provider, normalised query, limit, and year bounds. Failures are
  never cached. The cache is not persistent and not shared across workers.
- Search is a two-provider merge; partial failures are returned explicitly. If all
  providers fail, raise a safe `literature_search_failed` error and record an event.
- DOI lookup methods are part of the client contract for later deterministic source
  verification; no full texts are downloaded.
- Tests use recorded fixture shapes and `httpx.MockTransport`; optional live smoke
  checks are manual/explicit and never required for CI.
- Semantic Scholar is deferred because its public access terms/rate limits and optional
  key handling need a separate review. A new provider can implement the same contract.

## Alternatives considered

1. **Use a scholarly library (e.g. pyalex, habanero).** Convenient but adds
   dependencies and couples to their abstractions; ORION needs explicit normalisation,
   dedup, and provenance. Direct HTTPX is small and testable.
2. **Call providers synchronously inside sync routes.** Fits the sync DB session but
   blocks the worker; async HTTPX with awaited routes keeps provider latency from
   blocking the event loop while DB calls remain short/local.
3. **Persistent cache table or Redis.** Durable/shared, but adds schema or
   infrastructure without a measured need; can be revisited when multi-worker or
   higher-volume use is real.
4. **Fail the whole search if any provider fails.** Loses useful results; partial
   results with explicit failures and warnings are more useful and still honest.
5. **Retry aggressively or ignore provider rate limits.** Disrespectful and unsafe;
   rejected.

## Consequences

- Web routes for search are async; database access remains synchronous.
- Cache is per process; different workers can make duplicate provider calls.
- Provider outages degrade results with explicit warnings.
- Live API terms and response shapes can change; fixtures and smoke checks must be
  maintained.
- The initial DB/transaction pattern stays simple (one session per request), and the
  service holds async HTTP resources created/closed in the app lifespan.
- No Semantic Scholar results are claimed until an adapter exists.
