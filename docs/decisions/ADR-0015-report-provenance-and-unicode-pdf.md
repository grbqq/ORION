# ADR-0015 — Provenance-labelled reports and bundled Unicode PDF font

**Status:** Accepted

## Context

A report can mix bibliographic facts, model prose, experiment observations, and
statistical results. If those are indistinguishable, a reader may attribute model text to
evidence. PDF generation must also handle non-Latin characters.

## Decision

- Store each section with a `content_origin` and generate report sections only from
  persisted records and optional labelled narrative.
- Render provenance in Markdown/HTML/PDF and include it structurally in JSON.
- Label narrative sections `MODEL_GENERATED` or `MIXED`; keep results
  `EXPERIMENT_OBSERVED`, statistics `STATISTICAL_RESULT`, and references `SOURCE_BASED`.
- Sanitize HTML with `nh3` and restrict link schemes.
- Bundle the DejaVu Sans font (and its license) with the reporting package for PDF output.

## Consequences

- Readers can tell what is source-derived, observation, computation, or model prose.
- The PDF renderer is simple and not a full Markdown layout engine; JSON is the
  authoritative machine-readable export.
- Reports can be regenerated with new versions; old versions remain stored.
