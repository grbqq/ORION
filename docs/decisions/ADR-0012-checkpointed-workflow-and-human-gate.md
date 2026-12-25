# ADR-0012 — Checkpointed workflow with a mandatory human gate

**Status:** Accepted

## Context

Research automation must be inspectable, resumable after failure, and must never run an
experiment just because a model proposed it. A fully implicit pipeline would make
partial progress unrecoverable and would hide where errors occurred.

## Decision

- Model the workflow as an explicit sequence of durable `research_tasks` rows and
  `ResearchStage` transitions.
- Stop at `REVIEWING` before execution; require every proposed experiment to be
  approved or rejected before `continue`.
- Run stages in-process from FastAPI background tasks, with cooperative pause/cancel
  observed at stage boundaries.
- On failure, roll back the stage, mark the current task and research failed with a
  sanitized error, and allow `start` from `FAILED` to retry unfinished tasks.
- Resume the phase (`initial` or `continue`) from the recorded research stage.

## Consequences

- Progress is observable via tasks/events and recoverable at stage granularity.
- There is no durable worker queue or crash recovery; this is an explicit limitation,
  documented in the workflow architecture and release notes.
- A model proposal can never execute an experiment without recorded human approval.
- Pause/cancel cannot interrupt an in-flight provider request.
