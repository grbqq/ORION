# ORION Web Workspace

A scientific research cockpit for the ORION API. It is a React + TypeScript + Vite single-page app that lets a researcher move from a question to a defensible, provenance-labelled report:

**Overview → research workspace → literature → hypotheses → experiments → audits → reports**, with a knowledge graph, a live research dashboard (SSE event stream + durable job queue), claim-level evidence verification with human review, and workspace settings.

It is intentionally not a generic admin dashboard: provenance labels, verification states, review gates, and explicit "not verified" language run through every screen.

## Quick start

Requirements: Node.js 22+, npm 10+, and a running ORION API (default `http://127.0.0.1:8000`).

```bash
# 1. In the repository root: start the API and issue a workspace token
uv run alembic upgrade head
uv run orion-bootstrap                 # prints the token once — copy it
uv run uvicorn orion_api.main:app --reload --host 127.0.0.1 --port 8000

# 2. In apps/web
npm install                            # use a local cache if needed: npm_config_cache=../.npm-cache npm install
npm run dev                            # http://localhost:5173
```

Open the app, paste the token on the Connect screen, and you land on the Overview. The token is verified before it is stored.

The API runs an inline workflow worker by default. If you set `ORION_WORKFLOW_INLINE_WORKER=false`, also start the dedicated worker (`uv run orion-worker`); the workspace's **Workflow jobs** card will show a queued job until a worker claims it.

### Configuration

| Variable | When | Meaning |
| --- | --- | --- |
| `VITE_API_BASE_URL` | Production / deployed builds | API **origin** (optional `/api/v1` suffix is stripped), e.g. `https://orion.example.org`. Empty (default) = same origin. |
| `VITE_API_PROXY_TARGET` | Dev server | Overrides the Vite proxy target for `/api`, `/health`, `/ready`. Default `http://127.0.0.1:8000`. |

In development the Vite proxy forwards `/api`, `/health`, and `/ready` to the API, so the browser talks to a single origin. In production you can serve the built `dist/` behind the same origin as the API or set `VITE_API_BASE_URL` (the API's `ORION_ALLOWED_ORIGINS` must then include the web origin).

## Scripts

| Command | Purpose |
| --- | --- |
| `npm run dev` | Vite dev server with API proxy |
| `npm run build` | Type-check (app + node configs) and build to `dist/` |
| `npm run typecheck` | `tsc --noEmit` for the app and Vite config |
| `npm run lint` | ESLint (flat config, TypeScript + React hooks) |
| `npm test` | Vitest unit tests (pure helpers, API client, SSE parsing, live-event invalidation, layout, error formatting, report references) |
| `npm run preview` | Preview the production build (no API proxy; use `VITE_API_BASE_URL` or same-origin hosting) |

## Routes

| Route | Page |
| --- | --- |
| `/connect` | First-run / session-expired token entry and local-token security notes |
| `/` | Overview dashboard: statistics, project/research tree, recent activity, audit findings, status chart |
| `/research` | Research picker (redirects to the selected workspace when one is chosen) |
| `/research/:researchId` | Research workspace: question, workflow controls, review gate, evidence & testing tabs, tasks with a completion bar, live event timeline (SSE + polling fallback), durable workflow jobs, claim inspector for evidence verification |
| `/literature` | Literature explorer: OpenAlex/Crossref search, stored-source browser (this research or all research), source detail with citations and a claim/evidence inspector |
| `/hypotheses` | Hypothesis workspace: list, detail (variables, falsification criteria, supporting sources, linked experiments), create |
| `/experiments` | Experiment center: protocol, configuration, approve/reject, run, runs with inline log viewer + artifacts across runs, metrics, rejection; labels for all four experiment types |
| `/graph` | Knowledge graph: interactive SVG, type filters, node detail, node list, relationship table, server graph metrics |
| `/reports` | Research reports: audits, report generation, provenance-labelled reader, references, exports (Markdown/HTML/JSON/PDF) |
| `/settings` | Provider/model defaults (no secrets), DeepSeek key + paid-call allowance status, workspace info, browser session/disconnect, API health, theme |

The selected research is remembered in `localStorage` (`orion.selectedResearch`) and shared by the research-scoped pages through the top-bar switcher. Switching research while on `/research/:id` navigates to that workspace.

## Authentication & security model

- The workspace token is pasted on `/connect`, verified against the API, and only then stored in `localStorage` under `orion.api.token`. It is never placed in a URL, logged, or displayed again. The Settings and Connect screens only show the server-provided key **name/prefix** metadata.
- Every API request attaches `Authorization: Bearer <token>`. A `401` clears the token, clears the TanStack Query cache, and returns the user to `/connect` with an explanation.
- The error envelope (`{"error":{"code","message","details","request_id"}}`) is parsed into a typed `ApiError`. `request_id` is shown in error states for support; messages are safe server copy. Validation errors surface field messages; 409 codes get actionable guidance (e.g. `pending_experiment_review`, `research_not_startable`, `experiment_not_approved`).
- **No provider secrets enter the browser.** Settings only reads the booleans `deepseek_key_configured` and `paid_provider_calls_allowed` and writes non-secret settings (`provider`, `model`, `temperature`, `max_tokens`, `timeout_seconds`, `max_retries`, `thinking`) to `PUT /providers/default`. There are no API-key inputs or displays anywhere. The paid-call allowance is explained on the Settings page (`ORION_ALLOW_PAID_PROVIDER_CALLS=true` is operator-only).
- The live SSE stream uses the same `Authorization: Bearer` header via `fetch` (never a query-string token, since EventSource cannot send headers); it is not opened while the research is terminal and is aborted on unmount/research change.
- Untrusted URLs from the API/providers are allow-listed to `http(s)`/`mailto` before rendering as links. Report Markdown is rendered with `react-markdown` + `remark-gfm` with `skipHtml`; there is no `rehype-raw` and no `dangerouslySetInnerHTML`. Markdown images are converted to links and not auto-loaded.
- Report exports and artifact downloads use an authenticated `fetch` → `Blob` → object URL download; they never put the token in a URL.

## API integration

The client is in `src/services/endpoints.ts`; contracts are in `src/types/api.ts`; the transport is `src/services/apiClient.ts`.

| Area | Endpoints used |
| --- | --- |
| Operations | `GET /health` (via same-origin / configured origin, no auth) |
| Workspace & overview | `GET /workspace`, `GET /overview` |
| Projects | `GET/POST /projects`, `PATCH/DELETE /projects/{id}` |
| Research | `GET /projects/{id}/research`, `POST /projects/{id}/research`, `GET /research/{id}`, `GET /research/{id}/tasks`, `GET /research/{id}/events`, `GET /research/{id}/events/stream?after={event_id}` (SSE), `GET /research/{id}/jobs` |
| Lifecycle | `POST /research/{id}/start|pause|resume|cancel|continue` (202; 409 guidance; 404/405 → explicit "not available on this API version" state) |
| Literature | `POST /research/{id}/sources/search`, `GET /research/{id}/sources`, `GET /sources` (cross-research), `GET /sources/{id}`, `GET /research/{id}/claims`, `GET /claims/{id}` |
| Evidence verification | `GET /claims/{id}/support-assessments?include_superseded=`, `POST /claims/{id}/evidence-verification`, `POST /support-assessments/{id}/review` |
| Hypotheses | `GET/POST /research/{id}/hypotheses`, `GET /hypotheses/{id}`, `GET /hypotheses/{id}/experiments` |
| Experiments | `GET /research/{id}/experiments`, `GET /experiments/{id}`, `POST /experiments/{id}/approve|reject|runs`, `GET /experiments/{id}/runs`, `GET /runs/{id}/metrics`, `GET /artifacts/{id}` |
| Audits & reports | `GET /research/{id}/audits`, `POST /research/{id}/audit`, `GET/POST /research/{id}/reports`, `GET /reports/{id}`, `GET /reports/{id}/export?format=markdown|html|json|pdf` |
| Knowledge graph | `GET /research/{id}/knowledge-graph` |
| Providers | `GET /providers` (items, `deepseek_key_configured`, `paid_provider_calls_allowed`), `PUT /providers/default` |

The backend has no "list every research in the workspace" endpoint yet, so the research catalog is assembled from `GET /projects?limit=100` plus each project's `GET /projects/{id}/research?limit=100` (cached per project). If counts exceed 100, the UI says so instead of implying completeness. Long event timelines are read from the tail using the `total` from the page envelope. Report references resolve against the first 100 sources/claims/hypotheses/experiments and audits loaded for the research; unresolved references fall back to "Type short-id" and are never guessed.

Fallbacks for older API versions remain in place: a 404/405/501 on a lifecycle, jobs, support-assessment, or other newer read endpoint renders an explicit "… isn't available on this API yet" panel (`FeatureUnavailable`) with the status code and request id, rather than an error or mock data. The 0.2.0 UI degrades to REST polling when the SSE endpoint is missing.

### Contract notes (verified against the backend code)

- `Report POST` returns **ReportDetail** (all sections), not just `ReportRead`; the client types it accordingly.
- `AuditRecordRead.summary` is a structured dict (checks, evidence coverage, experiment completion rate, source verification); it is rendered as scalar facts plus a raw-JSON disclosure, not as a string.
- `ExperimentRunRead` includes `prompt_template_versions`; `ExperimentRead` includes `run_count` and `approved_by_id`; metrics are `{run_id, evaluation_run_id, computed, items[]}` with `limitations` as a **string**.
- `WorkspaceRead` includes `slug`, `owner_email`, `research_count`, `project_count`; Settings displays them.
- `ProviderRead` includes `deepseek_key_configured` per item; the form never sends a key.
- Lifecycle rules mirrored in the UI: `/start` accepts `DRAFT | PLANNED | FAILED`; `/continue` only from `REVIEWING` with zero `PROPOSED` experiments; `/pause` only `RUNNING`; `/resume` only `PAUSED`; `/cancel` for every non-terminal status. The API remains the authority (409 messages are shown).
- 0.2.0 additions: `ProviderListResponse.paid_provider_calls_allowed` (top-level boolean); SSE `research_event` frames with `{id, research_id, event_type, stage, actor, payload, created_at}`, `retry:` hints and `: keepalive` comments; `WorkflowJobRead` fields (`phase`, `status`, `attempts`, `max_attempts`, `available_at`, `started_at`, `completed_at`, `lease_expires_at`, `worker_id`, `last_error`, timestamps); `SupportAssessmentRead` fields (`verdict`, `confidence` 0–1, `rationale`, `excerpt`, `excerpt_verified`, `review_status`, `verification_method`, `provider`, `model_id`, `agent_run_id`, reviewer/timestamps) and `EvidenceVerificationResult {claim_id, agent_run_id, summary, assessments[]}`.
- Experiment types registered by the API are `llm_stability`, `llm_condition_replication`, `dataset_classification`, and `dataset_classification_cv`; the UI labels the two 0.2.0 additions and otherwise displays protocol/metrics/artifacts generically (artifact kinds remain `run_result`, `run_log`, `predictions`).

## Live research dashboard & evidence verification (0.2.0)

### Live event stream

- `GET /research/{id}/events/stream` is consumed with an authenticated `fetch` (`openEventStream` in `src/services/apiClient.ts`) rather than `EventSource`, because EventSource cannot attach `Authorization`. The hook is `src/hooks/useResearchEventStream.ts`; the pure parser/merge/invalidation helpers are in `src/lib/liveStream.ts` and are unit-tested.
- Cursor: the stream is seeded with `after=<newest event id>` from the REST timeline, so loaded history and the live tail meet without a gap. With no events it starts at the current tail; when the connection opens the client refetches the REST tail once to close the connect window, and duplicate ids are dropped.
- Reconnect: after a drop/EOF the hook reconnects with `after=<last received event id>`, doubling the server's `retry:` hint (capped at 15 s). After three consecutive failures it shows **Polling fallback** while still retrying transient errors; a missing endpoint (404/405/422/501) or an auth failure stops retrying. A 401 goes through the normal global logout path. Fetch, reader, and timers are aborted on unmount, disable, and research change; the hook returns a fresh timeline for a new research and filters frames by `research_id`.
- Visible state: `LiveStatusChip` shows Connecting / Live stream / Reconnecting (attempt N) / Polling fallback / Stream ended in the Workflow status card and the Event timeline; the status card also describes the current feed and the timeline shows the time of the last streamed event. A task completion bar (`role="progressbar"`) visualizes real completed/total task counts.
- The stream is opened only while the workflow is active (`PLANNED`/`RUNNING`/`REVIEWING`, or a pause/cancel request is pending). DRAFT and PAUSED research shows the feed idle (no open stream); terminal research shows "Stream ended". Starting or resuming from the workspace flips the research to RUNNING and the feed connects immediately.
- SSE contract notes (backend, current working tree; no API files were changed): frames are `id: <event id>`, `event: research_event`, `data: {id, research_id, event_type, stage, actor, payload, created_at}`, preceded by `retry: 3000`, with `: keepalive` comments every 15 s. The stream ends on terminal status with **no explicit terminal frame**, so EOF is combined with the research status (the client reconnects with backoff until its research query reports a terminal state, then ends). Cursor validation for a foreign `after` id happens inside the streaming generator after the 200 response starts, so a bad cursor looks like a 200 stream that closes immediately rather than a 404 JSON error; this client only uses ids it received from the REST timeline or the stream, treats a premature EOF as a drop/fallback, and keeps polling. The stream request adds no header outside the API's CORS allow-list (`Accept: text/event-stream` is safelisted; `Authorization` is allowed); it deliberately does not send `Cache-Control` and uses `fetch(..., {cache: 'no-store'})`.

### Durable workflow jobs

- `src/features/workspace/WorkflowJobsCard.tsx` (workspace sidebar) reads `GET /research/{id}/jobs` (`WorkflowJobRead`: phase, status, attempts/max_attempts, available_at, started_at, completed_at, lease_expires_at, worker_id, last_error, timestamps). It shows queued/running jobs first, then finished jobs (server order: newest first inside each group), with queued/running/failed count chips and "Show all" beyond four jobs.
- Each job shows its phase (Initial workflow / Continue after review), attempt count, worker, timestamps, lease end while running, and last error. Queued jobs say "Waiting for a worker"; a note explains the API's inline worker and the dedicated `orion-worker` process. The card fetches the newest 100 jobs and states when fewer than the server total are shown.
- Polling runs every 2 s while any job is QUEUED/RUNNING and stops when all known jobs are terminal; job/workflow SSE events also refresh it immediately.

### Evidence Verification 2.0 (claims)

- `src/features/claims/ClaimDetailDialog.tsx` is a claim inspector reachable from the Conclusions tab of the research workspace ("Inspect claim & evidence" on each conclusion claim) and from the citations list of a source's detail dialog in Literature ("Inspect claim & evidence" on each citing claim). It shows the statement, type/origin/support chips, citations with source and citation verification, and evidence records. A model-generated claim gets an explicit "wording is not verified" note.
- Support assessments: `GET /claims/{id}/support-assessments` (limit 100, `include_superseded` toggle) renders each assessment with verdict (Supports / Contradicts / Inconclusive), review status, verification method, model-reported confidence, rationale, excerpt with verbatim-quote status, source, provider/model, and agent run id. PROPOSED items are advisory: dashed warning chip, warning-tinted card, an explicit "Advisory model proposal — not a verified finding" line, and Accept/Reject actions. ACCEPTED/REJECTED show reviewer/review note and state that the claim's support status was not changed; SUPERSEDED items are revealed by the toggle.
- Trigger: "Run evidence verification" calls `POST /claims/{id}/evidence-verification`; it can take a while (one EVIDENCE_VERIFIER model call per cited source) and shows a pending panel explaining that the default provider may consume paid quota and that previous PROPOSED assessments are superseded when the batch lands. The button is disabled when the claim has no citations. The response refreshes the list and produces a toast with verdict counts.
- Review: Accept/Reject opens a review dialog with an optional note (≤2,000 chars) and calls `POST /support-assessments/{id}/review` with `{decision: "ACCEPT"|"REJECT", note?}`. Only PROPOSED assessments are reviewable (409 `assessment_not_reviewable` is formatted with guidance); accepting never rewrites the claim's support status. Verification/review invalidate the claim, its assessments, and the research event timeline; live evidence events also refresh claim and support-assessment queries.
- Provider errors from verification (`provider_not_configured`, `provider_rate_limited`, `provider_timeout`, …) are formatted as provider-specific errors with server-side guidance instead of generic 5xx messages.

### Run logs & artifacts

- `src/features/experiments/RunArtifacts.tsx` provides a shared artifact row/download button and an inline log viewer. Log artifacts (`run_log`, `text/plain`, or `*.log`) expand in the run dialog and in the experiment center's "Logs & artifacts across runs" section; the text is fetched with the authenticated artifact endpoint only on request, previewed up to 20,000 characters, and the full file remains downloadable. Result JSON and prediction CSV artifacts keep their size, content type, SHA-256, and download action. Run cards note when a log is available.

### Settings: paid calls and experiment types

- Settings shows the top-level `paid_provider_calls_allowed` flag from `GET /providers` with the explanation that paid DeepSeek calls are disabled by default and enabled only when the server operator sets `ORION_ALLOW_PAID_PROVIDER_CALLS=true` (after reviewing pricing and run limits); the mock provider stays available. If DeepSeek is the default while the key is missing or paid calls are disabled, a warning names the blocking condition(s). A missing flag from an older API is treated as disabled.
- `EXPERIMENT_TYPE_LABELS` covers all four registered types: `llm_stability`, `llm_condition_replication`, `dataset_classification`, and `dataset_classification_cv` ("Dataset classification (cross-validation)"); protocol, criteria, metrics, and artifacts stay generic over the type. Run/report payload shapes (`result`, metrics, artifact kinds) are unchanged.

## Polling (fallback and safety net)

- Research record: every 2 s while `PLANNED`/`RUNNING` or while `pause_requested`/`cancel_requested`; every 4 s while `REVIEWING`; stops on terminal or stable states. This remains the authoritative lifecycle check even when the SSE stream is live.
- Event timeline: SSE is primary while connected; the REST tail is polled every 15 s as a safety net when the stream is live and every 2.5 s while it is connecting, reconnecting, or in polling fallback. Streamed events are merged into the timeline immediately and invalidate affected queries (research, tasks, jobs, sources, claims, hypotheses, experiments, audits, reports, graph, overview) in a 350 ms batch.
- The rest of a live workspace (tasks, sources, hypotheses, experiments, claims) still refreshes every 3 s so nothing depends on the stream alone.
- Durable jobs: every 2 s while any job is `QUEUED`/`RUNNING`; stops once all known jobs are terminal. Job events over SSE also refresh it immediately.
- Claim assessments: refreshed after verification/review mutations and by live evidence events; no polling loop of its own.
- Experiment list/detail: 2–3 s while any experiment is `RUNNING`; runs: 2 s while any run is `QUEUED`/`RUNNING`; overview: 5 s while any research/experiment is live.
- All polling stops when the data is terminal/stable and is disabled for background tabs by TanStack Query defaults; SSE is aborted on unmount, disable, or research change.

## Project structure

```
src/
  App.tsx, main.tsx, index.css
  components/ui/        Button, Card, Badge, Input, Textarea, Select, Dialog, Tabs, Skeleton, EmptyState, ErrorState, PageHeader
  components/common/    Status/provenance/support-assessment badges, LiveStatusChip, Pagination, Markdown, JsonBlock/Disclosure, ExternalLink, FeatureUnavailable, ResearchPicker, ResearchRequiredState
  components/layout/    AppShell, Sidebar, Topbar, ResearchSwitcher
  features/             research dialogs, dashboard cards/chart, workspace workflow + jobs cards, claims evidence-verification inspector, literature source card/detail, hypothesis create dialog, experiment run artifacts/log viewer + run dialog, reports viewer/audits/references, graph view, settings provider form
  hooks/                auth, theme, toast, research selection, queries, live event stream (SSE), debounce, media query, document title
  pages/                Connect, Dashboard, ResearchIndex, ResearchWorkspace, Literature, Hypotheses, Experiments, KnowledgeGraph, Reports, Settings, NotFound
  services/             apiClient (fetch, authenticated SSE open, blob downloads, query strings), endpoints, tokenStore, queryClient, queryKeys
  lib/                  cn, format, errors (ApiError + provider/domain formatting), status metadata, url, payload, graphLayout, liveStream (SSE parse/merge/invalidation), research helpers
  types/api.ts          API contracts
```

### Design system

Tailwind CSS 3 with CSS-variable tokens (`src/index.css`): warm "paper" light theme, deep green-black dark theme, petrol accent, persistent dark navigation rail. Fonts are a local/system stack only (serif display headings, sans UI, mono metadata) — no CDN fonts or runtime external assets. Dark/light/system theme is set before first paint by an inline script in `index.html`; preference lives in `localStorage` (`orion.theme`). Status chips always pair color with text; model-generated content has a warning tone + dashed border; running states pulse only in their dot. Motion is minimal and disabled under `prefers-reduced-motion`.

## Testing

`npm test` runs focused Vitest tests in Node (no jsdom, no production mocks):

- `src/lib/format.test.ts` — relative time, bytes, durations, metric formatting, token humanization
- `src/lib/url.test.ts` — protocol allow-list, DOI links, payload summaries
- `src/lib/graphLayout.test.ts` — deterministic layout, bounds, degenerate inputs
- `src/lib/status.test.ts` — lifecycle flags mirrored from the API, polling intervals, metadata fallbacks, job statuses, experiment-type labels, support-assessment metadata
- `src/lib/errors.test.ts` — error envelope parsing, field errors, 401/409/422/429/502/offline formatting, domain-validation messages, provider error guidance
- `src/services/apiClient.test.ts` — auth headers, query strings, envelope → `ApiError`, offline/gateway handling, download filename parsing, authenticated SSE request opening
- `src/lib/liveStream.test.ts` — SSE frame parsing (chunking, CRLF, comments, restore/retry, malformed frames), event validation, dedupe/sort merge, cursor lookup, live invalidation scopes, connection-state labels
- `src/features/reports/references.test.ts` — evidence-ref normalization and resolution with fallbacks

Test fixtures are minimal object literals local to the tests. No mock API or sample research data exists in production code.

## Known limits / next steps

- The research catalog and report-reference resolution read the first 100 records per collection; pagination beyond that is not yet surfaced everywhere. Events use a tail read so the live timeline stays accurate. The jobs card reads the newest 100 jobs; claim assessments are capped at the first 100 with the API's superseded toggle.
- The live stream opens only while the workflow is live; DRAFT/PAUSED research shows the feed idle and resumes streaming when work starts. If the connected API lacks the SSE endpoint, the client shows "Polling fallback" and relies on REST polling (including a 2.5 s event-tail poll). There is no explicit terminal frame from the backend, so the client combines EOF with the research status; a foreign `after` cursor may truncate the stream instead of returning a JSON 404 (the client avoids arbitrary cursors).
- The experiment center lists the first 100 experiments for a research (it does not paginate experiments within a research yet).
- There is no UI for manually creating experiments or datasets; experiments are proposed by the workflow (or through the API). Hypothesis creation is fully supported.
- Provider `base_url` is displayed as read-only metadata and is not editable here; it is preserved (sent back unchanged) when the provider is unchanged and omitted when switching providers. Only the safe generation defaults are editable.
- Report generation and audit runs are POST actions from the Reports page; their durations depend on the API (audits may query OpenAlex/Crossref). Evidence verification is a single long-running POST (no separate job status endpoint yet): it may take one model call per cited source and is not cancelled by closing the dialog. Paid provider calls are disabled by default, so DeepSeek-backed verification requires the server key and `ORION_ALLOW_PAID_PROVIDER_CALLS=true`; the mock provider works offline.
- Claim evidence verification is reachable for conclusion claims (workspace) and for claims that cite a visible source (source detail citations). There is no standalone all-claims browser page; non-conclusion claims without a citation cannot be verified anyway (the API requires at least one citation).
- No browser/E2E automation is included in this package; verification was done with TypeScript, ESLint, Vitest, and the production build. Inspect live behavior against a running API before release.
