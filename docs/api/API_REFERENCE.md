# ORION API Reference

> **Scope:** This file documents endpoints that are implemented and covered by tests at
> the current phase. Endpoints listed as *planned* are not available yet. The live
> OpenAPI document is served at `/openapi.json` and Swagger UI at `/docs` when
> `ORION_DOCS_ENABLED=true`.

## Base URL and versioning

- All business routes are versioned under `/api/v1`.
- Default local base URL: `http://127.0.0.1:8000`.
- Operational probes are also available at `/health` and `/ready` (not versioned).
- OpenAPI: `GET /openapi.json`, `GET /docs`.

## Authentication and workspace scope

Every business route requires a workspace API key:

```http
Authorization: Bearer orion_...
```

- Issued once by the bootstrap command:
  ```bash
  uv run alembic upgrade head
  uv run orion-bootstrap
  # or: uv run python -m orion_api.bootstrap
  ```
- Keys are stored as SHA-256 hashes. The plaintext cannot be recovered; bootstrap
  again to issue another key.
- A key maps to **exactly one workspace**. There is no workspace-selection header.
  Resources in another workspace return `404` (not `403`), so their existence is not
  disclosed.
- Missing, malformed, invalid, or revoked keys return `401` with
  `WWW-Authenticate: Bearer`.
- Provider credentials (`DEEPSEEK_API_KEY`) are never accepted, stored, logged, or
  returned by this API. Provider settings endpoints expose only provider/model and
  non-secret generation defaults.

## Conventions

- Request/response bodies are JSON unless stated otherwise (`Content-Type:
  application/json`).
- Resource IDs are UUIDs.
- Timestamps in responses are ISO-8601 UTC (`+00:00`).
- Collection endpoints use `limit` (1–100, default 20; tasks/events default 50) and
  `offset` (≥ 0).
- Responses include `X-Request-ID`. A client-supplied `X-Request-ID` is echoed only if
  it matches `[A-Za-z0-9._-]{8,64}`; otherwise a new ID is generated.
- API responses include security headers (`X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`
  for API routes).

### Error envelope

All errors use the same structure:

```json
{
  "error": {
    "code": "not_found",
    "message": "The requested resource was not found.",
    "request_id": "6f7c1b3e0a5c4e5d9b2f8d1c3a4b5c6d"
  }
}
```

- `code` is stable and machine-readable.
- `message` is safe to display; it never contains SQL, stack traces, provider bodies,
  or credentials.
- `details` is present only for some errors (for example validation errors or
  transition metadata).
- Validation errors (`422`) include a bounded list of field locations/messages, not the
  original input values:
  ```json
  {
    "error": {
      "code": "validation_error",
      "message": "Request validation failed.",
      "request_id": "...",
      "details": {
        "errors": [
          {"location": ["body", "title"], "type": "string_too_short", "message": "..."}
        ]
      }
    }
  }
  ```

Common error codes: `authentication_required` (401), `not_found` (404),
`validation_error` (422), `invalid_state_transition` (409), `project_has_research`
(409), `project_has_active_research` (409), `project_archived` (409),
`project_not_editable` (409), `literature_search_failed` (502),
`service_unavailable` (503), `internal_error` (500).

## Implemented endpoints

### Operations

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/api/v1/health` | No | Process liveness and version; does not touch the database |
| GET | `/api/v1/ready` | No | Readiness; checks the database and returns `503` if unavailable |
| GET | `/health`, `/ready` | No | Unversioned aliases for probes |

`GET /api/v1/health` response:

```json
{
  "status": "ok",
  "service": "ORION",
  "version": "0.2.0",
  "environment": "development",
  "timestamp": "2026-12-25T14:22:05.123456Z"
}
```

`GET /api/v1/ready` response when healthy:

```json
{
  "status": "ready",
  "service": "ORION",
  "database": "ok",
  "timestamp": "2026-12-25T14:22:05.123456Z"
}
```

### Projects

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| POST | `/api/v1/projects` | Yes | Create a project (`DRAFT`) |
| GET | `/api/v1/projects` | Yes | Paginated list; optional `status` filter |
| GET | `/api/v1/projects/{project_id}` | Yes | Get a project |
| PATCH | `/api/v1/projects/{project_id}` | Yes | Update title/description/status |
| DELETE | `/api/v1/projects/{project_id}` | Yes | Delete an empty project (no research) |

Create request:

```json
{
  "title": "Evidence-grounded research",
  "description": "Optional project description."
}
```

Project response:

```json
{
  "id": "d7f7f6a4-8e73-4e8e-a6a0-6e7c6d5f4a11",
  "title": "Evidence-grounded research",
  "description": "Optional project description.",
  "status": "DRAFT",
  "created_at": "2026-12-25T14:30:00.000000+00:00",
  "updated_at": "2026-12-25T14:30:00.000000+00:00",
  "research_count": 0
}
```

List response envelope:

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

Rules enforced by tests:

- Project statuses: `DRAFT → ACTIVE → COMPLETED → ARCHIVED`; `DRAFT → ARCHIVED`.
  Other transitions return `409 invalid_state_transition`.
- Archived projects are read-only (`409 project_archived`).
- `DELETE` is refused if any research exists (`409 project_has_research`, with
  `details.research_count`). Archive the project instead so history is preserved.
- Archiving or completing a project is refused while non-terminal research exists
  (`409 project_has_active_research`).
- A project becomes `ACTIVE` automatically when its first research is created.

### Research

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| POST | `/api/v1/projects/{project_id}/research` | Yes | Create a research investigation with its primary question |
| GET | `/api/v1/projects/{project_id}/research` | Yes | Paginated list of research in a project |
| GET | `/api/v1/research/{research_id}` | Yes | Get a research investigation with its primary question |
| GET | `/api/v1/research/{research_id}/tasks` | Yes | Paginated research tasks (empty before workflow execution) |
| GET | `/api/v1/research/{research_id}/events` | Yes | Paginated append-only event timeline (oldest first) |

Create request:

```json
{
  "title": "Sampling stability",
  "question": "Does repeated sampling change a model's answer?",
  "objectives": ["Measure answer stability", "Compare with a fixed seed"]
}
```

- `title` is optional; if omitted, a bounded title is derived from the question.
- `question` must be 5–5,000 characters after trimming.
- `objectives` are optional (0–20 entries, each non-blank and ≤500 characters).
- The created research is `DRAFT`, stage `CREATED`; a `research_created` event is
  recorded; the project becomes `ACTIVE` if it was `DRAFT`.
- Research in an archived or completed project is refused (`409
  project_not_editable`).

Research response:

```json
{
  "id": "6a2e0d5c-1f69-4a95-9d35-1e53f8e43b2f",
  "project_id": "d7f7f6a4-8e73-4e8e-a6a0-6e7c6d5f4a11",
  "title": "Sampling stability",
  "status": "DRAFT",
  "stage": "CREATED",
  "question": "Does repeated sampling change a model's answer?",
  "objectives": ["Measure answer stability", "Compare with a fixed seed"],
  "pause_requested": false,
  "cancel_requested": false,
  "analysis_summary": null,
  "error_message": null,
  "provider_configuration_id": "0d5c14a6-8e0e-4d5f-8e8b-1a2b3c4d5e6f",
  "created_at": "2026-12-25T14:35:00.000000+00:00",
  "updated_at": "2026-12-25T14:35:00.000000+00:00",
  "started_at": null,
  "completed_at": null
}
```

Task item fields: `id`, `task_key`, `stage`, `title`, `description`, `order_index`,
`status`, `result`, `started_at`, `completed_at`, `created_at`.

Event item fields: `id`, `event_type`, `stage`, `actor`, `payload`, `created_at`.

Cross-workspace requests for a project/research return `404 not_found`.

### Literature, claims, and evidence

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| POST | `/api/v1/research/{research_id}/sources/search` | Yes | Search OpenAlex/Crossref, normalise, deduplicate, store new sources, record an event |
| GET | `/api/v1/research/{research_id}/sources` | Yes | Paginated stored sources; optional `q` filter over title/abstract/venue |
| GET | `/api/v1/sources/{source_id}` | Yes | Source metadata plus claiming citations |
| GET | `/api/v1/research/{research_id}/claims` | Yes | Paginated claims with citation/evidence counts and support status |
| GET | `/api/v1/claims/{claim_id}` | Yes | Claim with citations and evidence records |

#### Search request

```json
{
  "query": "retrieval augmented generation",
  "limit": 10,
  "providers": ["openalex", "crossref"],
  "year_from": 2020,
  "year_to": 2026
}
```

- `query`: 3–500 characters after trimming.
- `limit`: 1–25 (default 10). This is the per-provider page size; deduplication can
  reduce the number of returned items.
- `providers`: optional subset of `openalex`, `crossref`; default is both in that order.
- `year_from`/`year_to`: optional 1500–2100; `year_from <= year_to`.
- Only bibliographic metadata and available abstracts are retrieved. No full texts or
  PDF downloads occur.
- Search is cached in-process for 15 minutes per provider/query/limit/year key; failed
  provider requests are not cached. The cache is not persistent or shared across
  processes.

Search response (HTTP 200):

```json
{
  "query": "retrieval augmented generation",
  "providers_requested": ["openalex", "crossref"],
  "providers_succeeded": ["openalex", "crossref"],
  "providers_failed": [],
  "warnings": [],
  "cache_hits": 0,
  "new_sources": 2,
  "existing_sources": 0,
  "provider_totals": {"openalex": 287049, "crossref": 1014213},
  "items": [
    {
      "id": "b6d9a9c0-2e5a-4bd9-9a51-6a5f3d2b0f11",
      "research_id": "6a2e0d5c-1f69-4a95-9d35-1e53f8e43b2f",
      "title": "Active Retrieval Augmented Generation",
      "authors": [{"name": "Example Author", "orcid": "0000-0002-1825-0097"}],
      "publication_year": 2023,
      "venue": "Conference on Empirical Methods in Natural Language Processing",
      "abstract": "Plain-text abstract reconstructed from provider metadata.",
      "doi": "10.18653/v1/2023.emnlp-main.495",
      "openalex_id": "W4389519118",
      "crossref_id": null,
      "semantic_scholar_id": null,
      "url": "https://doi.org/10.18653/v1/2023.emnlp-main.495",
      "pdf_url": null,
      "license": "cc-by",
      "source_provider": "openalex",
      "verification_status": "UNVERIFIED",
      "verified_at": null,
      "retrieved_at": "2026-12-25T18:30:00.000000+00:00",
      "source_metadata": {
        "providers": ["openalex"],
        "provider_records": {"openalex": {"cited_by_count": 1234}}
      },
      "created_at": "2026-12-25T18:30:00.000000+00:00"
    }
  ]
}
```

- `provider_totals` are provider-reported total match counts for the query; they are not
  deduplicated and do not imply that ORION retrieved all of them.
- New sources start `verification_status = UNVERIFIED`; metadata retrieval is not
  independent verification.
- `source_metadata` preserves bounded provider-specific provenance and all providers
  that contributed to a merged record.
- Partial provider failures are reported in `providers_failed`/`warnings`; results
  from successful providers are still returned.
- If **all** providers fail, the endpoint returns `502` with
  `error.code = literature_search_failed` and `details.providers_failed`; a
  `sources_search_failed` event is recorded and no source is fabricated.
- Unlike the per-provider error class, the search endpoint never returns raw provider
  bodies.

`GET /research/{research_id}/sources` returns the standard page envelope of source
objects. `q` is an optional case-insensitive filter over title, abstract, and venue.
Pagination `limit` is 1–100.

Source detail adds `citations`:

```json
{
  "citations": [
    {
      "citation_id": "…",
      "claim_id": "…",
      "claim_statement": "The source reports a measurable effect.",
      "claim_origin": "MODEL_GENERATED",
      "claim_support_status": "EVIDENCE_LINKED",
      "citation_verification_status": "UNVERIFIED",
      "locator": "Abstract",
      "verified_at": null,
      "created_at": "2026-12-25T18:31:00.000000+00:00"
    }
  ]
}
```

#### Claims and evidence

Claims currently exist through the literature/workflow services; the HTTP API exposes
read access. Claim creation is wired into the workflow in a later phase.

`GET /research/{research_id}/claims` item fields:

```json
{
  "id": "…",
  "research_id": "…",
  "hypothesis_id": null,
  "statement": "Evidence-grounded research requires traceable citations.",
  "claim_type": "FINDING",
  "origin": "MODEL_GENERATED",
  "evidence_required": true,
  "support_status": "EVIDENCE_LINKED",
  "citation_count": 1,
  "evidence_count": 1,
  "created_at": "…",
  "updated_at": "…"
}
```

`GET /claims/{claim_id}` adds `citations` and `evidence`:

- Citation fields: `id`, `source_id`, `source_title`, `source_verification_status`,
  `locator`, `quoted_text`, `verification_status`, `verification_method`, `verified_at`,
  `created_at`.
- Evidence fields: `id`, `source_id`, `citation_id`, `experiment_run_id`,
  `evidence_type`, `excerpt`, `direction`, `verification_method`, `created_at`.

Semantics enforced by tests:

- A claim with no citation stays `UNVERIFIED`; adding a citation changes it to
  `EVIDENCE_LINKED`, not to "supported".
- Source and citation verification remain `UNVERIFIED` until an explicit verification
  step (auditor phase) records a method and timestamp.
- Evidence direction defaults to `UNASSESSED`.
- A citation for a claim must reference a source in the **same research**; an evidence
  record must reference a basis (source, citation, or experiment run) and consistent
  records; invalid links are rejected by the application service.
- Cross-workspace sources, claims, and lists return `404`.

### Workflow control (Phases 5–6)

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/research/{id}/start` | Start (or restart from `DRAFT`/`FAILED`); returns 202 with the research record. Enqueues a durable workflow job. |
| POST | `/research/{id}/pause` | Request a checkpoint pause; applies at the next stage boundary. |
| POST | `/research/{id}/resume` | Resume a `PAUSED` workflow; phase is derived from the recorded stage. |
| POST | `/research/{id}/cancel` | Cancel immediately in non-running states or cooperatively while running. |
| POST | `/research/{id}/continue` | Continue from `REVIEWING` after all proposed experiments are approved or rejected. |
| GET | `/research/{id}/jobs` | List durable workflow jobs (phase, status, attempts, lease, worker, error). |
| GET | `/research/{id}/events/stream` | Authenticated SSE stream of new research events (`after=<event_id>` cursor, heartbeats, ends on terminal status). |

Important errors: `research_not_startable`, `research_not_running`,
`research_not_paused`, `research_not_reviewing`, `pending_experiment_review`,
`research_not_cancellable`, `experiment_not_approved`, `experiment_not_approvable`,
`experiment_not_rejectable`, `hypothesis_not_testable`.

The workflow stops at `REVIEWING` / `AWAITING_APPROVAL`; no experiment executes before an
explicit approval. Pause and cancel are cooperative and are observed at stage
boundaries. Task rows (`GET /research/{id}/tasks`), job rows, and events expose durable
progress. Start/resume/continue persist a job and return before execution; a worker
(embedded by default, or `orion-worker`) claims it with a lease and recovers crashed
jobs after lease expiry. Job events (`workflow_job_*`) are recorded in the event
timeline. The SSE endpoint requires `Authorization: Bearer`; browser `EventSource`
cannot set that header, so the web client consumes the stream with authenticated fetch
and sends the newest event id as `after`.

The final outcome of a phase is always reflected in the research status; a job is not a
second source of truth.

### Hypotheses, experiments, runs, datasets, artifacts

| Method | Path | Purpose |
| --- | --- | --- |
| GET/POST | `/research/{id}/hypotheses` | List or create hypotheses (user-created hypotheses are origin `user`). |
| GET | `/hypotheses/{id}` | Hypothesis with variables and supporting sources. |
| GET/POST | `/hypotheses/{id}/experiments` | List or propose experiments for a hypothesis. |
| GET | `/research/{id}/experiments` | List experiments for a research. |
| GET | `/experiments/{id}` | Experiment, protocol, configuration snapshot, approval state. |
| POST | `/experiments/{id}/approve` | Human approval gate. |
| POST | `/experiments/{id}/reject` | Reject a proposed experiment, optionally with a reason. |
| POST | `/experiments/{id}/runs` | Execute an approved experiment through the registered implementation. |
| GET | `/experiments/{id}/runs` | List runs. |
| GET | `/runs/{id}` | Run with result, environment, prompt versions, and artifact metadata. |
| GET | `/runs/{id}/metrics` | Deterministically calculated metrics with definitions and limitations. |
| GET | `/datasets` | List registered workspace datasets. |
| GET | `/artifacts/{id}` | Download a workspace-scoped artifact. |

Four experiment types are registered: `llm_stability`, `llm_condition_replication`,
`dataset_classification`, and `dataset_classification_cv`. Unknown types, arbitrary code,
non-allow-listed metrics, and invalid parameter combinations are rejected. A completed
experiment is immutable; a failed experiment can be re-approved and retried. Completed
runs record provider/model, requested seed, prompt-template version/hash, app version,
git commit, environment, and artifact SHA-256 values. Metrics are deterministic and now
include confidence intervals in their `details` where defined; metric definitions are
versioned (`valid_response_rate` and others have v2 entries while old v1 rows remain).

LLM experiment provider resolution applies to both `llm_stability` and
`llm_condition_replication`. Verification campaigns and paid-provider gating: non-mock
providers require `ORION_ALLOW_PAID_PROVIDER_CALLS=true`; the workspace provider list
exposes this as `paid_provider_calls_allowed`. Provider credentials remain environment
only. No paid provider call is made by tests or CI.

### Audit, knowledge graph, reports, and workspace

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/research/{id}/audit` | Run deterministic audit and source metadata verification; returns the audit record. |
| GET | `/research/{id}/audits` | List audit records with findings. |
| GET | `/research/{id}/knowledge-graph` | Nodes/edges for question → sources/claims/hypotheses → experiments → runs → conclusions. |
| POST/GET | `/research/{id}/reports` | Generate or list structured reports. |
| GET | `/reports/{id}` | Report with ordered, provenance-labelled sections. |
| GET | `/reports/{id}/export?format=markdown\|html\|json\|pdf` | Download a report export. |
| GET | `/overview` | Workspace dashboard counts, status distribution, recent activity and findings. |
| GET | `/workspace` | Current workspace metadata, including API-key name/prefix (never the secret). |
| GET | `/providers` | Non-secret provider configurations plus `deepseek_key_configured` and `paid_provider_calls_allowed`. |
| PUT | `/providers/default` | Update provider/model and non-secret generation defaults. No credential fields exist. |
| GET | `/sources` | Cross-research source browser (`research_id`, `q`, pagination). |
| POST | `/claims/{id}/evidence-verification` | Run the `EVIDENCE_VERIFIER` agent over the claim's citations; creates PROPOSED advisory assessments. |
| GET | `/claims/{id}/support-assessments` | List claim support assessments (`include_superseded`, pagination). |
| POST | `/support-assessments/{id}/review` | Human `ACCEPT`/`REJECT` review of a PROPOSED assessment; reviewer and note are stored. |

Audit records use `summary` as a structured object (check counts, evidence coverage,
experiment completion rate, source verification, model-assistance flag). Model review in
the workflow is advisory; the manual `POST /research/{id}/audit` endpoint runs the
deterministic checks and metadata verification.

Evidence Verification 2.0 is a separate semantic layer: each assessment compares one
cited source's supplied abstract/text with the claim and stores verdict, confidence,
rationale, optional verified quote, model/agent provenance, and review status. Model
proposals are `MODEL_REVIEW` and `PROPOSED`; they never rewrite
`claim.support_status`. Acceptance/rejection is a human decision. A verification batch
supersedes earlier PROPOSED proposals; original quotes are retained only when verbatim
in the supplied text. Claims with no citations are rejected with
`claim_has_no_citations`.

The workflow also runs evidence verification for candidate claims after literature
analysis and reports assessment counts in the Evidence Assessment section. The manual
claim endpoint remains available for targeted re-verification.

### Still not implemented

- API-level rate limiting for expensive operations (configured but not enforced).
- A queue administration API (dead-letter inspection, per-worker metrics, job replay
  buttons); `orion-worker` and the jobs list cover basic operation.
- Batch research-wide evidence verification in one request; verification is claim-level
  (the workflow invokes it for all candidate claims).
- WebSocket progress; SSE with authenticated fetch is implemented.
- Claim/citation/evidence write endpoints (the workflow and services create these).
- Full-text retrieval, PDF ingestion, and citation-sentence extraction.
- Real-provider campaign execution was not run in the cost-free development
  environment; non-mock profiles are gated and require explicit opt-in.

## Example session (implemented endpoints only)

```bash
export ORION_DATABASE_URL="sqlite:///./data/orion.db"
uv run alembic upgrade head
TOKEN=$(uv run orion-bootstrap | awk '/^    orion_/ {print $1}')
BASE=http://127.0.0.1:8000
HELLO="Authorization: Bearer $TOKEN"

curl -sS -X POST "$BASE/api/v1/projects" \
  -H "$HELLO" -H 'Content-Type: application/json' \
  -d '{"title":"Evidence-grounded research"}'

curl -sS -X POST "$BASE/api/v1/projects/<project_id>/research" \
  -H "$HELLO" -H 'Content-Type: application/json' \
  -d '{"question":"Does repeated sampling change a model answer?","objectives":["Measure stability"]}'

curl -sS -X POST "$BASE/api/v1/research/<research_id>/sources/search" \
  -H "$HELLO" -H 'Content-Type: application/json' \
  -d '{"query":"retrieval augmented generation","limit":5}'

curl -sS "$BASE/api/v1/research/<research_id>/sources" -H "$HELLO"
curl -sS "$BASE/api/v1/research/<research_id>/events" -H "$HELLO"
```

The bootstrap token is shown once. Do not paste it into logs, issues, or commits.
