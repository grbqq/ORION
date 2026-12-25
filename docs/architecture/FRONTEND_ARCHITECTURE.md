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

- `npm run build` runs TypeScript checks and a production Vite build.
- `npm run lint`, `npm test` (Vitest where tests exist), and manual browser checks are
  part of the release checklist.
- The app does not contain provider credentials or model API calls; all model work is
  server-side.
