# ORION Web Workspace

A scientific research cockpit for the ORION API. It is a React + TypeScript + Vite single-page app that lets a researcher move from a question to a defensible, provenance-labelled report:

**Overview → research workspace → literature → hypotheses → experiments → audits → reports**, with a knowledge graph and workspace settings.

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
| `npm test` | Vitest unit tests (pure helpers, API client, layout, error formatting, report references) |
| `npm run preview` | Preview the production build (no API proxy; use `VITE_API_BASE_URL` or same-origin hosting) |

## Routes

| Route | Page |
| --- | --- |
| `/connect` | First-run / session-expired token entry and local-token security notes |
| `/` | Overview dashboard: statistics, project/research tree, recent activity, audit findings, status chart |
| `/research` | Research picker (redirects to the selected workspace when one is chosen) |
| `/research/:researchId` | Research workspace: question, workflow controls, review gate, evidence & testing tabs, tasks, event timeline |
| `/literature` | Literature explorer: OpenAlex/Crossref search, stored-source browser (this research or all research), source detail with citations |
| `/hypotheses` | Hypothesis workspace: list, detail (variables, falsification criteria, supporting sources, linked experiments), create |
| `/experiments` | Experiment center: protocol, configuration, approve/reject, run, runs, metrics, artifacts, rejection |
| `/graph` | Knowledge graph: interactive SVG, type filters, node detail, node list, relationship table, server graph metrics |
| `/reports` | Research reports: audits, report generation, provenance-labelled reader, references, exports (Markdown/HTML/JSON/PDF) |
| `/settings` | Provider/model defaults (no secrets), workspace info, browser session/disconnect, API health, theme |

The selected research is remembered in `localStorage` (`orion.selectedResearch`) and shared by the research-scoped pages through the top-bar switcher. Switching research while on `/research/:id` navigates to that workspace.

## Authentication & security model

- The workspace token is pasted on `/connect`, verified against the API, and only then stored in `localStorage` under `orion.api.token`. It is never placed in a URL, logged, or displayed again. The Settings and Connect screens only show the server-provided key **name/prefix** metadata.
- Every API request attaches `Authorization: Bearer <token>`. A `401` clears the token, clears the TanStack Query cache, and returns the user to `/connect` with an explanation.
- The error envelope (`{"error":{"code","message","details","request_id"}}`) is parsed into a typed `ApiError`. `request_id` is shown in error states for support; messages are safe server copy. Validation errors surface field messages; 409 codes get actionable guidance (e.g. `pending_experiment_review`, `research_not_startable`, `experiment_not_approved`).
- **No provider secrets enter the browser.** Settings only reads the boolean `deepseek_key_configured` and writes non-secret settings (`provider`, `model`, `temperature`, `max_tokens`, `timeout_seconds`, `max_retries`, `thinking`) to `PUT /providers/default`. There are no API-key inputs or displays anywhere.
- Untrusted URLs from the API/providers are allow-listed to `http(s)`/`mailto` before rendering as links. Report Markdown is rendered with `react-markdown` + `remark-gfm` with `skipHtml`; there is no `rehype-raw` and no `dangerouslySetInnerHTML`. Markdown images are converted to links and not auto-loaded.
- Report exports and artifact downloads use an authenticated `fetch` → `Blob` → object URL download; they never put the token in a URL.

## API integration

The client is in `src/services/endpoints.ts`; contracts are in `src/types/api.ts`; the transport is `src/services/apiClient.ts`.

| Area | Endpoints used |
| --- | --- |
| Operations | `GET /health` (via same-origin / configured origin, no auth) |
| Workspace & overview | `GET /workspace`, `GET /overview` |
| Projects | `GET/POST /projects`, `PATCH/DELETE /projects/{id}` |
| Research | `GET /projects/{id}/research`, `POST /projects/{id}/research`, `GET /research/{id}`, `GET /research/{id}/tasks`, `GET /research/{id}/events` |
| Lifecycle | `POST /research/{id}/start|pause|resume|cancel|continue` (202; 409 guidance; 404/405 → explicit "not available on this API version" state) |
| Literature | `POST /research/{id}/sources/search`, `GET /research/{id}/sources`, `GET /sources` (cross-research), `GET /sources/{id}`, `GET /research/{id}/claims` |
| Hypotheses | `GET/POST /research/{id}/hypotheses`, `GET /hypotheses/{id}`, `GET /hypotheses/{id}/experiments` |
| Experiments | `GET /research/{id}/experiments`, `GET /experiments/{id}`, `POST /experiments/{id}/approve|reject|runs`, `GET /experiments/{id}/runs`, `GET /runs/{id}/metrics`, `GET /artifacts/{id}` |
| Audits & reports | `GET /research/{id}/audits`, `POST /research/{id}/audit`, `GET/POST /research/{id}/reports`, `GET /reports/{id}`, `GET /reports/{id}/export?format=markdown|html|json|pdf` |
| Knowledge graph | `GET /research/{id}/knowledge-graph` |
| Providers | `GET /providers`, `PUT /providers/default` |

The backend has no "list every research in the workspace" endpoint yet, so the research catalog is assembled from `GET /projects?limit=100` plus each project's `GET /projects/{id}/research?limit=100` (cached per project). If counts exceed 100, the UI says so instead of implying completeness. Long event timelines are read from the tail using the `total` from the page envelope. Report references resolve against the first 100 sources/claims/hypotheses/experiments and audits loaded for the research; unresolved references fall back to "Type short-id" and are never guessed.

Planned-endpoint fallbacks remain in place: a 404/405/501 on a lifecycle or read endpoint renders an explicit "… isn't available on this API yet" panel (`FeatureUnavailable`) with the status code and request id, rather than an error or mock data.

### Contract notes (verified against the backend code)

- `Report POST` returns **ReportDetail** (all sections), not just `ReportRead`; the client types it accordingly.
- `AuditRecordRead.summary` is a structured dict (checks, evidence coverage, experiment completion rate, source verification); it is rendered as scalar facts plus a raw-JSON disclosure, not as a string.
- `ExperimentRunRead` includes `prompt_template_versions`; `ExperimentRead` includes `run_count` and `approved_by_id`; metrics are `{run_id, evaluation_run_id, computed, items[]}` with `limitations` as a **string**.
- `WorkspaceRead` includes `slug`, `owner_email`, `research_count`, `project_count`; Settings displays them.
- `ProviderRead` includes `deepseek_key_configured` per item; the form never sends a key.
- Lifecycle rules mirrored in the UI: `/start` accepts `DRAFT | PLANNED | FAILED`; `/continue` only from `REVIEWING` with zero `PROPOSED` experiments; `/pause` only `RUNNING`; `/resume` only `PAUSED`; `/cancel` for every non-terminal status. The API remains the authority (409 messages are shown).

## Polling

- Research record: every 2 s while `PLANNED`/`RUNNING` or while `pause_requested`/`cancel_requested`; every 4 s while `REVIEWING`; stops on terminal or stable states.
- A live research also refreshes tasks, events, sources, hypotheses, experiments, claims, and reports every 3 s so the workspace stays current.
- Experiment list/detail: 2–3 s while any experiment is `RUNNING`; runs: 2 s while any run is `QUEUED`/`RUNNING`; overview: 5 s while any research/experiment is live.
- All polling stops when the data is terminal/stable and is disabled for background tabs by TanStack Query defaults.

## Project structure

```
src/
  App.tsx, main.tsx, index.css
  components/ui/        Button, Card, Badge, Input, Textarea, Select, Dialog, Tabs, Skeleton, EmptyState, ErrorState, PageHeader
  components/common/    Status/provenance badges, Pagination, Markdown, JsonBlock/Disclosure, ExternalLink, FeatureUnavailable, ResearchPicker, ResearchRequiredState
  components/layout/    AppShell, Sidebar, Topbar, ResearchSwitcher
  features/             research dialogs, dashboard cards/chart, workspace workflow card, literature source card/detail, hypothesis create dialog, experiment run dialog, reports viewer/audits/references, graph view, settings provider form
  hooks/                auth, theme, toast, research selection, queries, debounce, media query, document title
  pages/                Connect, Dashboard, ResearchIndex, ResearchWorkspace, Literature, Hypotheses, Experiments, KnowledgeGraph, Reports, Settings, NotFound
  services/             apiClient (fetch, blob downloads, query strings), endpoints, tokenStore, queryClient, queryKeys
  lib/                  cn, format, errors (ApiError + formatting), status metadata, url, payload, graphLayout, research helpers
  types/api.ts          API contracts
```

### Design system

Tailwind CSS 3 with CSS-variable tokens (`src/index.css`): warm "paper" light theme, deep green-black dark theme, petrol accent, persistent dark navigation rail. Fonts are a local/system stack only (serif display headings, sans UI, mono metadata) — no CDN fonts or runtime external assets. Dark/light/system theme is set before first paint by an inline script in `index.html`; preference lives in `localStorage` (`orion.theme`). Status chips always pair color with text; model-generated content has a warning tone + dashed border; running states pulse only in their dot. Motion is minimal and disabled under `prefers-reduced-motion`.

## Testing

`npm test` runs focused Vitest tests in Node (no jsdom, no production mocks):

- `src/lib/format.test.ts` — relative time, bytes, durations, metric formatting, token humanization
- `src/lib/url.test.ts` — protocol allow-list, DOI links, payload summaries
- `src/lib/graphLayout.test.ts` — deterministic layout, bounds, degenerate inputs
- `src/lib/status.test.ts` — lifecycle flags mirrored from the API, polling intervals, metadata fallbacks
- `src/lib/errors.test.ts` — error envelope parsing, field errors, 401/409/422/429/502/offline formatting
- `src/services/apiClient.test.ts` — auth headers, query strings, envelope → `ApiError`, offline/gateway handling, download filename parsing
- `src/features/reports/references.test.ts` — evidence-ref normalization and resolution with fallbacks

Test fixtures are minimal object literals local to the tests. No mock API or sample research data exists in production code.

## Known limits / next steps

- The research catalog and report-reference resolution read the first 100 records per collection; pagination beyond that is not yet surfaced everywhere. Events use a tail read so the live timeline stays accurate.
- The experiment center lists the first 100 experiments for a research (it does not paginate experiments within a research yet).
- There is no UI for manually creating experiments or datasets; experiments are proposed by the workflow (or through the API). Hypothesis creation is fully supported.
- Provider `base_url` is displayed as read-only metadata and is not editable here; it is preserved (sent back unchanged) when the provider is unchanged and omitted when switching providers. Only the safe generation defaults are editable.
- Report generation and audit runs are POST actions from the Reports page; their durations depend on the API (audits may query OpenAlex/Crossref).
- No browser/E2E automation is included in this package; verification was done with TypeScript, ESLint, Vitest, and the production build. Inspect live behavior against a running API before release.
