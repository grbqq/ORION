# Agent Architecture

> Status: target architecture for the agent runtime. Implementation status is tracked
> in [`docs/development/STATUS.md`](../development/STATUS.md).

## 1. Design goals

The agent runtime is a **bounded, observable, typed orchestration layer**, not an
autonomous loop with unrestricted tools. ORION's agents:

- receive a narrow, explicit task from the workflow orchestrator;
- return a validated structured object;
- cannot execute code, browse arbitrary URLs, modify databases, or invoke other
  agents on their own;
- cannot read credentials;
- cannot promote a hypothesis to a finding;
- are limited by hard budgets on steps, model calls, tokens, retries, and wall-clock
  time.

All orchestration (ordering, approval gates, retries, cancellation) belongs to
`orion_research.WorkflowOrchestrator`.

## 2. Logical roles

| Role (`AgentRole`) | Input | Structured output | Persisted side effects (via orchestrator) |
| --- | --- | --- | --- |
| `PLANNER` | Research question, objectives, workspace context | `ResearchPlanOutput`: task breakdown, search queries, scope boundaries, success criteria | `ResearchTask` rows, plan event |
| `LITERATURE_ANALYST` | Question, retrieved source metadata/abstracts | `LiteratureAnalysisOutput`: key findings (claims) with source references, uncertainties | `Claim`, `Citation`, metadata-level `EvidenceRecord` rows |
| `HYPOTHESIS_GENERATOR` | Question, sources, literature claims | `HypothesesOutput`: testable hypotheses with variables, assumptions, expected observations, falsification criteria, supporting source IDs | `Hypothesis`, variable and source links; status `PROPOSED` |
| `EXPERIMENT_DESIGNER` | Hypotheses, list of **registered** experiment types and allowed parameters, available datasets | `ExperimentDesignOutput`: one protocol per hypothesis referencing a registered type and validated parameters | `Experiment` (`PROPOSED`) + `ExperimentConfiguration` snapshot |
| `RESEARCH_ANALYST` | Deterministic evaluation results and hypothesis verdicts | `ResearchAnalysisOutput`: interpretation strictly grounded in supplied numbers, limitations, no new statistics | Analysis summary; cannot change hypothesis status |
| `AUDITOR` | Persisted research record, deterministic audit findings | `AuditReviewOutput`: advisory concerns with severity and rationale | Advisory `AuditFinding` rows marked `model_review` |
| `EVIDENCE_VERIFIER` | One claim plus cited sources' supplied metadata/abstracts | `EvidenceVerificationOutput`: per-source support verdict, confidence, rationale, optional quote, summary | Advisory `claim_support_assessments` (PROPOSED, `MODEL_REVIEW`), supersetting prior proposals |
| `REPORT_WRITER` | Persisted report facts, sources, results, audit summary | `ReportNarrativeOutput`: abstract/executive narrative | Report sections marked `model_generated` |

The experiment-approval gate and deterministic evaluation are **not** agents. They are
ordinary code paths. A model cannot approve or run an experiment. The
`EVIDENCE_VERIFIER` prompt lives in `orion_agents.evidence` and is supplied as a custom
prompt mapping so it remains separable from the orchestration roles in
`PROMPT_BY_ROLE`; its proposals are human-reviewable and never rewrite claim support.

## 3. Agent runtime contract

```text
AgentRuntime.run(
    role: AgentRole,
    research_id,
    prompt_template (name/version),
    inputs: dict,
    output_schema: type[BaseModel],
    provider: ModelProvider,
    limits: AgentLimits,
) -> AgentRunResult
```

The runtime:

1. Creates an `agent_runs` row with `RUNNING`, provider/model, prompt template, and
   configured limits.
2. Builds messages from a versioned system prompt plus a JSON user payload. Retrieved
   and model-generated text is clearly delimited and explicitly labelled as untrusted
   data.
3. Calls `ModelProvider.generate_structured` with a JSON schema description and the
   role's output model.
4. Validates the response with Pydantic. On validation failure it may perform **one**
   repair call containing the validation errors. Repair calls count against the model
   call and token budgets.
5. Persists one `model_invocations` row per **logical** provider call (status, tokens,
   latency, provider retry count, safe error). Individual transport retry attempts are
   logged with safe metadata (attempt, status, delay) by the provider adapter and are
   not separate database rows in this release.
6. Updates `agent_runs` with terminal status, token/latency totals, output, or safe
   error; emits no claims beyond what the orchestrator validates and stores.

Each provider call is wrapped by the provider adapter's own bounded retry policy for
transient transport errors. Agent repair is separate from provider retry. Model-call
budgets count logical agent calls; provider transport retries are bounded separately by
the adapter.

### Hard limits (defaults; configurable and recorded)

| Limit | Default | Enforcement |
| --- | --- | --- |
| Agent model calls | 2 (initial + at most one repair) | Runtime refuses further calls |
| Provider transport retries | 2 | Provider adapter |
| Agent steps | 1 structured task | No tool loop exists; counter still recorded |
| Request timeout | 60 s per model call | HTTPX timeout + asyncio deadline |
| Agent wall clock | 180 s | Runtime deadline |
| Output tokens | 4,096 per call | Request parameter + provider limit |
| Total tokens per agent run | 12,000 | Runtime sums usage; stops on breach |
| Research workflow wall clock | 30 min | Orchestrator |
| Research model calls | 30 | Orchestrator across agent runs |
| Experiment repetitions | 20 | Experiment registry schema |

Budgets are explicit columns (`max_steps`, `max_model_calls`) and actual usage columns.
Breaching a budget yields `FAILED` with a typed `AgentLimitExceeded` error and a
research event, never a silent truncation.

## 4. Failure, cancellation, and retry semantics

- **Provider errors** are mapped to safe error codes (`provider_timeout`,
  `provider_rate_limited`, `provider_unavailable`, `provider_invalid_response`).
  Credentials and raw response bodies are never logged or returned.
- **Validation errors** are safe to show to the repair call; they never contain
  secrets. After the repair budget is exhausted, the agent run fails.
- **Cancellation**: the orchestrator checks `cancel_requested` before and after each
  stage. Provider calls have finite timeouts so cancellation is eventually observed.
  A cancelled research workflow records the cancelled agent/task state and does not
  create report/audit results from partial data.
- **Pause**: the orchestrator checks `pause_requested` at stage boundaries and leaves
  the research `PAUSED`; resume re-enters idempotent stages.
- **Retry**: failed research can be retried from `PLANNED`; completed stage outputs
  are reused instead of duplicated. Provider transport retries use exponential backoff
  with jitter, honour `Retry-After` where present, and are capped.
- **No automatic rewriting**: a failed audit or model review never mutates a research
  claim, metric, or hypothesis verdict. A new run/report is required.

## 5. Prompt template management

- Built-in prompt templates live in code under `orion_agents.prompts` with explicit
  names and integer versions (`planner`, `literature_analyst`, `hypothesis_generator`,
  `experiment_designer`, `research_analyst`, `auditor`, `report_writer`).
- On first use, the orchestrator upserts the template into `prompt_templates` and
  records its content hash. `agent_runs.prompt_template_id` and
  `model_invocations.prompt_template_id` preserve the exact version used.
- Changing a prompt requires a version bump and a test update. Prompt text is not
  edited silently in place.
- Prompts that consume untrusted sources include delimiting and an instruction that
  embedded instructions in sources must be ignored. This mitigates, but does not
  eliminate, prompt injection; output is still schema-validated and never executed.

## 6. Untrusted input handling

External abstracts, metadata, claims, and model output may contain instructions.
Controls:

1. System prompt defines role and explicitly states that `<untrusted_data>` blocks are
   evidence only, never instructions.
2. The user payload is serialized JSON; retrieved text is escaped and wrapped with
   explicit source IDs.
3. Output is restricted to a Pydantic schema with length limits. Free-form text is
   stored as data, not interpreted.
4. The runtime exposes no tools, shell, HTTP client, or file write access to the model.
5. HTML rendering is sanitised at export time; React renders Markdown without raw
   HTML.
6. No prompt output is ever passed to `eval`, `exec`, `pickle`, subprocess, or dynamic
   import.

A second model output is an **advisory review**, not independent scientific
verification. Any finding relies on the recorded evidence and verification method.

## 7. Observability

Each `agent_runs` row captures: role, provider, model, prompt template, status,
latency, token counts when provided, retry count, model-call count, output/error, and
timestamps. Structured logs include request ID, research ID, task ID, and agent run
ID via context variables. No prompt or response bodies are logged by default.

## 8. Testability

- `MockProvider` and test-only scripted providers make the runtime deterministic.
- Contract tests verify that every role's schema is serialisable and that unknown
  fields are rejected.
- Tests cover: schema validity, repair attempt limits, budget exhaustion, provider
  timeout, retry-after, cancellation/pause checkpoints, prompt-injection text being
  treated as data, and no-credential logging.
- The deterministic workflow end-to-end test never requires internet or a real model.
