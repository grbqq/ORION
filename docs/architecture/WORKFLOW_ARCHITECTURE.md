# Workflow Architecture

ORION's workflow is a checkpointed state machine over persisted research records. It is
implemented by `orion_research.workflow.WorkflowOrchestrator` and executed by a durable
worker (`orion-worker`, or an embedded worker loop in the API). `POST /research/{id}/start`,
`/resume`, and `/continue` persist a `workflow_jobs` row and return without waiting for
execution. See [ADR-0017](../decisions/ADR-0017-durable-workflow-jobs-and-leases.md) and
[Durable Runtime Architecture](DURABLE_RUNTIME_ARCHITECTURE.md).

## Stages and durable tasks

Each stage has a `research_tasks` row with a key and `ResearchStage`; task state is
`PENDING`, `RUNNING`, `COMPLETED`, `FAILED`, or `SKIPPED`. The same task rows are reused
across start/resume/retry, so completed work is not repeated.

| Task | Agent / code | Output |
| --- | --- | --- |
| `planning` | `PLANNER` agent | Plan summary, 1–3 search queries, planned tasks, scope, success criteria |
| `literature_search` | `orion_literature.LiteratureService` | Sources stored by OpenAlex/Crossref with partial failure reporting |
| `literature_analysis` | `LITERATURE_ANALYST` agent | Candidate claims, citations, evidence records; source keys validated against supplied sources |
| `evidence_verification` | `EVIDENCE_VERIFIER` agent | Source-level support proposals per cited source; advisory `PROPOSED` assessments and verified quotes; human review is separate |
| `hypotheses` | `HYPOTHESIS_GENERATOR` agent | Hypotheses with falsification criteria, variables, and source links |
| `experiment_design` | `EXPERIMENT_DESIGNER` agent | Proposed experiments using only registered types, allow-listed metrics, and supplied datasets |
| (human review gate) | User via API/UI | Approve/reject every proposed experiment; research status `REVIEWING` |
| `experiment_execution` | `ExperimentService` | Runs only `APPROVED` experiments; provider/transport errors fail the run and the research stage |
| `evaluation` | `orion_evaluation.evaluate_run` | Metrics and metric results for completed runs, if not already evaluated |
| `analysis` | deterministic decision + `RESEARCH_ANALYST` agent | Hypothesis verdicts, conclusion claims with experiment evidence, analysis summary |
| `audit` | deterministic checks + optional `AUDITOR` agent | Audit record; model findings are advisory and labelled |
| `report` | `REPORT_WRITER` agent + deterministic report builder | Versioned structured report with provenance-labelled sections |

## Control and failure semantics

- `start`/`resume`/`continue` enqueue one active job per research phase. Workers claim it
  with a lease and renew the lease while the orchestrator runs. A crashed worker's job is
  reclaimed after lease expiry, up to the configured attempt limit. Final job status is
  derived from the resulting research status, which remains the source of truth.
- `POST /research/{id}/pause` sets `pause_requested`; the orchestrator observes it at the
  next stage boundary, keeps the current stage, transitions to `PAUSED`, and records
  `workflow_paused`. `resume` derives `initial` or `continue` from the recorded stage.
- `POST /research/{id}/cancel` transitions terminal-able states immediately; while
  `RUNNING` it sets `cancel_requested` and the orchestrator transitions to `CANCELLED`
  at the next checkpoint (before the next stage; an in-flight agent call is not
  interrupted). There is no hard cancellation of an in-flight provider request.
- Any stage exception is caught by the orchestrator: the session is rolled back, the
  current task is marked `FAILED`, the research status becomes `FAILED`, the error is
  sanitized and stored in `error_message`, and a `workflow_failed` event is recorded.
  Completed task rows are retained.
- `start` on a `FAILED` research resets unfinished tasks and derives the phase from the
  recorded stage. `continue` requires `REVIEWING` and no `PROPOSED` experiments.
- The provider is constructed once per workflow invocation and closed in `finally`.
  Missing DeepSeek credentials or a disabled paid-provider opt-in fail the workflow with
  a safe configuration error. The evidence-verification stage reuses that provider.

## Data write policy

- Agent output is untrusted draft data. Source keys, hypothesis keys, and dataset keys
  are resolved only against records supplied to that call.
- Literature findings create claims and citations only after key validation; an
  `evidence_excerpt` is stored as a quoted excerpt only if it occurs verbatim in the
  stored abstract.
- Hypothesis creation requires source IDs from the same research; experiment creation
  validates parameters, criteria, dataset columns, and allow-listed types before writing.
- A stage commits only after all outputs in that stage validate. On failure the session is
  rolled back before the failure record is written.
- Experiment execution writes results and artifacts only after the registered runner
  returns; evaluation then recomputes metrics deterministically from the result.
- Completed experiment runs and reports are immutable; retries create new report versions.

## Concurrency and limitations

- The worker protocol is at-least-once. A worker that loses its lease and keeps running
  can overlap with a reclaiming worker; state/task checks and queue uniqueness reduce but
  do not eliminate duplicate execution. PostgreSQL is recommended when multiple workers
  run; SQLite deployments should use one worker.
- The queue is database-backed; there is no external broker, dead-letter application,
  or per-worker metrics endpoint in 0.2.0. A lease-expired job at its attempt limit marks
  the research failed; operators can restart it.
- Pause/cancel are cooperative at stage boundaries. A long provider request is allowed
  to finish before the checkpoint; an in-flight provider call is not interrupted.
- An experiment can be run only while it is `APPROVED`; one successful run moves it to
  `COMPLETED`. Replication is within-run for LLM types (within-run repetitions) and dataset CV
  (multiple seeds) or requires a new approved experiment/configuration.
- The evidence-verification stage is model-assisted. If its verifier output cannot be
  validated, the stage fails honestly rather than storing unverified assessments; human
  review remains a separate API/UI action.
