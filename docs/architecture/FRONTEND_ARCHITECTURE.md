# Frontend Architecture

`apps/web` is a React 19 + TypeScript + Vite + Tailwind single-page application. It is a
research cockpit over the real `/api/v1` API and never ships fabricated statistics.

## Structure

- **Pages:** Connect, Overview/Dashboard, Research workspace, Literature, Hypotheses,
  Experiments, Reports & audits, Knowledge graph, Settings.
- **Data:** TanStack Query for server state; a typed endpoint/service layer and
  query-key registry; all writes invalidate the affected query prefixes.
- **Auth:** the workspace API key is pasted on the Connect page, validated with
  `/workspace`, kept in local storage, and attached by the API client. It is never shown
  again in full or embedded in build output.
- **Styling:** Tailwind design tokens, a reusable UI primitive set, common badges and
  status metadata, light/dark theme, responsive layouts, and 44px-class touch targets.
- **Reports:** the report viewer renders Markdown with `react-markdown`/`remark-gfm`,
  badges each section's provenance, shows references, limitations, and audit findings,
  and downloads exports through authenticated fetch/blob calls.
- **Knowledge graph:** returned nodes/edges are rendered as an interactive graph with
  filters, legend, and list/detail views; counts come from the API summary.
- **Research workflow:** lifecycle controls (`start`, `pause`, `resume`, `cancel`,
  `continue`), a workflow timeline, task/event views, and approval actions are shown with
  context-specific disabled/error states.
- **Live dashboard (0.2.0):** `useResearchEventStream` consumes authenticated SSE with
  `fetch` (not `EventSource`, which cannot attach Authorization). Pure helpers parse
  frames, validate research id, dedupe, seed the cursor from the REST tail, reconnect
  with `after=<last id>` and backoff, and fall back to polling. The stream only opens
  while the research is live; terminal research shows ended. New events merge into the
  timeline immediately and invalidate scoped query prefixes. `LiveStatusChip` exposes
  Connecting/Live/Reconnecting/Polling fallback/Stream ended in the workspace.
- **Durable jobs and logs:** the workspace sidebar shows research jobs (phase, status,
  attempts, worker, lease, safe error, queued-waiting guidance) and task completion
  progress. Run artifacts include inline, authenticated run-log previews and downloads.
- **Evidence review:** the claim inspector (from workspace conclusions or a cited source
  in Literature) shows claim, citations, evidence records, and source-level support
  assessments; PROPOSED proposals are visually advisory, with Accept/Reject plus note
  and superseded-history toggle.
- **New experiment types:** labels cover condition replication and cross-validation; the
  report-reference experiment metadata uses the same label helper.
- **Provider gating:** Settings shows both key configuration and paid-call allow state;
  DeepSeek warnings name the missing condition(s).

## Contract discipline

- Types in `src/types/api.ts` mirror backend Pydantic schemas. The backend overview,
  workspace, provider, report, audit, experiment, and knowledge-graph shapes were
  reconciled with the frontend during Phase 9.
- Endpoints that may be unavailable return structured `404/405` markers; pages show an
  explicit "not available on this API version" state rather than failing or inventing
  data.
- Dates are rendered with locale- and timezone-aware formatting; timestamps are UTC from
  the API.
- Audit `summary` is a structured object and is rendered as structured detail or raw
  JSON, not as a string.

## Verification

- `npm run build` runs TypeScript checks and a production Vite build; `npm run typecheck`
  is available separately.
- `npm run lint`, `npm test` (8 files / 85 tests at 0.2.0), and manual browser checks are
  part of the release checklist. Pure SSE parse/merge/backoff behavior is unit-tested.
- The app does not contain provider credentials or model API calls; all model work is
  server-side.


## Live verification (0.2.0)

A local browser smoke test against a real API validated: connected SSE state, jobs card
and evidence task, claim evidence dialog, human ACCEPT with note, provider gating display,
and no console errors. The UI has not been run against a live DeepSeek provider, and
there are no committed browser E2E tests yet.
