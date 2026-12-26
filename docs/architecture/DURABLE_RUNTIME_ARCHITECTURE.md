# Durable Runtime Architecture (0.2.0)

Workflow phases are persisted as `workflow_jobs` and executed by a worker process. The
API and the worker share the same orchestration code; no research logic is duplicated.

## Queue records

`workflow_jobs` stores: research, phase (`initial`/`continue`), status (`QUEUED`,
`RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLED`), attempts/max attempts, availability time,
lease expiry, worker id, safe error, and timestamps. A partial unique index allows only
one active job per research phase.

## Claim and lease protocol

1. A worker reaps lease-expired jobs that have exhausted attempts (marking the job and,
   when still running, the research/task `FAILED`).
2. It claims the oldest queued job or an expired-lease running job. PostgreSQL uses
   `FOR UPDATE SKIP LOCKED`; SQLite uses a single-worker local mode.
3. Claim sets `RUNNING`, increments `attempts`, sets `worker_id`, `started_at`, and a
   lease. A background lease-renewal loop extends it every third of the lease duration.
4. The orchestrator runs; stage boundaries call the heartbeat as an extra renewal point.
5. On completion the worker finalises from the research state: `FAILED` -> failed job,
   `CANCELLED` -> cancelled job, `REVIEWING`/`COMPLETED`/`PAUSED` -> succeeded job.
   An unexpected still-`RUNNING` research is a failed job.
6. A graceful worker cancellation requeues the owned job and restores the attempt count.
   A hard crash leaves `RUNNING`; another worker reclaims it after the lease expires.

## Worker deployment

- **In-process:** `ORION_WORKFLOW_INLINE_WORKER=true` (default) starts a worker loop in
  the API lifespan for local use and tests.
- **Dedicated:** set it false and run `orion-worker` (optionally `--once`, `--worker-id`,
  `--poll-seconds`, `--lease-seconds`). Docker Compose configures a separate `worker`
  service and disables the API's inline worker.
- The worker resolves the workspace's default provider through the same guarded
  resolver; paid providers require `ORION_ALLOW_PAID_PROVIDER_CALLS=true`.

## Limits

- There is still no external broker, dead-letter UI, per-worker metrics endpoint, or
  cross-process lock. The lease protocol is at-least-once; a worker that loses a lease
  and continues can overlap with a reclaiming worker. Task idempotence and state checks
  limit damage. PostgreSQL is recommended when running more than one worker.
- Lease expiry is the recovery clock; tune `ORION_WORKFLOW_JOB_LEASE_SECONDS` to the
  longest expected stage/provider call and keep heartbeat running.
- Pause/cancel remain cooperative at stage boundaries; they do not interrupt an in-flight
  provider request.
