# ADR-0017 — Durable workflow jobs with leases and a worker process

**Status:** Accepted

## Context

At 0.1.0 the workflow ran only inside an API background task. A process restart could
leave a research `RUNNING` with no record of the work to resume. The 0.2.0 roadmap
requires persistence, worker lifecycle, and crash recovery without introducing an
external message broker that would be expensive to operate locally.

## Decision

- Persist one `workflow_jobs` row per phase attempt with `QUEUED`, `RUNNING`,
  `SUCCEEDED`, `FAILED`, or `CANCELLED` status, attempt count, `available_at`, lease
  expiry, worker id, and safe last error.
- Use a partial unique index to keep at most one active job per research phase.
- Workers claim work transactionally, increment attempts, set a lease, and renew it
  while running. PostgreSQL claims use `FOR UPDATE SKIP LOCKED`; SQLite is supported for
  local use and tests with a single worker recommendation.
- Run the orchestrator from the worker and finalise the job from the terminal research
  state. Lease-expired jobs are reclaimed until `max_attempts`; exhausted jobs mark the
  research `FAILED` with a safe error and fail any running tasks.
- Provide the worker both as an optional in-process loop (`ORION_WORKFLOW_INLINE_WORKER`)
  and a dedicated `orion-worker` process. Docker Compose runs the API with the inline
  worker disabled and a separate worker service.
- Pause/cancel stay cooperative at stage boundaries; graceful worker shutdown requeues
  the owned job and does not consume an attempt.

## Consequences

- A crash or restart no longer loses queued work; recovery occurs after lease expiry.
- A job is at-least-once at the orchestration boundary. The existing task rows, state
  transitions, and idempotent checks make replay safe; duplicate execution during a
  lease race is still possible if a worker continues after losing its lease.
- API-level queue administration (pause/resume queue, per-worker metrics) is minimal.
- SQLite deployments should use a single worker process; PostgreSQL is recommended for
  multiple workers.
- Rate limiting at the API boundary remains a separate post-0.2.0 concern.
