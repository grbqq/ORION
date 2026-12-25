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
- Provider credentials (`DEEPSEEK_API_KEY`) are never returned by this API. Provider
  configuration endpoints arrive in a later phase.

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
`project_not_editable` (409), `service_unavailable` (503), `internal_error` (500).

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
  "version": "0.1.0",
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

### Not yet implemented

The following are planned and must not be treated as available:

- Research lifecycle control: `POST /research/{id}/start`, `/pause`, `/resume`,
  `/cancel`, and workflow execution/approval endpoints.
- Literature discovery and sources/claims/citations/evidence endpoints.
- Hypothesis creation/listing and experiment approval/run endpoints.
- Evaluation, audit, report, export, knowledge graph, provider settings, datasets,
  artifact download, and metrics endpoints.
- Rate limiting on expensive operations is not enforced yet.
- Server-Sent Events / websocket progress streams are not implemented.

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

curl -sS "$BASE/api/v1/research/<research_id>/events" -H "$HELLO"
```

The bootstrap token is shown once. Do not paste it into logs, issues, or commits.
