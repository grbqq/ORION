# Literature and Evidence Architecture

> Implementation status is tracked in
> [`docs/development/STATUS.md`](../development/STATUS.md). This layer is implemented
> as of Phase 4 for OpenAlex and Crossref metadata.

## 1. Scope

`orion-literature` discovers and normalises **scholarly metadata**, persists sources
in a research investigation, and provides traceable claims, citations, and evidence
records.

It does **not**:

- download copyrighted full texts or bypass access controls;
- treat an abstract, snippet, or metadata record as proof of a paper's claims;
- equate "the source exists" with "the source supports this claim";
- verify facts or claims by itself (the auditor does layered verification later);
- perform semantic-similarity or citation-network analysis in this release.

Search results and stored metadata are external, untrusted data. They are rendered as
text, never executed and never used as instructions.

## 2. Providers and terms

Initial clients:

- **OpenAlex** — `GET https://api.openalex.org/works` for search and DOI lookup.
- **Crossref** — `GET https://api.crossref.org/works` for search and DOI lookup.

Semantic Scholar is not implemented in this release. Its public API has separate
rate/access terms and an optional API key; adding it requires a reviewed adapter and
recorded access assumptions. The client contract is ready for an additional provider.

Provider conventions:

- A descriptive `User-Agent` (`ORION/<version> ...`) is sent.
- `ORION_LITERATURE_CONTACT_EMAIL` (optional) is sent as `mailto` for polite-pool
  identification; it is not required and is not a secret.
- Requests are spaced by at least 0.2s per client (a simple in-process limiter).
- Timeouts default to 20s; bounded retries (default 2) cover 408/429/5xx and transport
  failures. `Retry-After` (numeric or HTTP date) is honoured and capped at 30s.
- Only metadata and legitimately provided abstract text are retrieved. No PDF or
  full-text URL is downloaded.

## 3. Normalisation

Providers are mapped into a single `SourceMetadata` shape:

- DOI is normalised to lowercase bare form (`10.xxxx/...`); malformed DOIs are dropped.
- OpenAlex IDs are stripped of URL prefixes; ORCIDs are normalised to bare iD form.
- OpenAlex abstracts are reconstructed from `abstract_inverted_index`.
- Crossref JATS/HTML-ish abstracts are converted to plain text; markup is never
  interpreted.
- Publication year is taken from provider fields (Crossref prefers
  `published-print`, then `published-online`, then `issued`).
- URLs are kept only if public `http(s)`; credentials and non-http schemes are dropped.
- Text fields are whitespace-normalised, control-character-cleaned, and length-bounded.
- Provider-specific provenance is stored in a bounded `dict`.

Crossref's `DOI` is used as the work identifier and is stored in `sources.doi`.
`sources.crossref_id` is reserved for any future non-DOI Crossref identifier and is not
populated with the DOI in this release. Deduplication therefore uses DOI, OpenAlex ID,
or a normalised title/year key.

## 4. Search, deduplication, and persistence

`POST /api/v1/research/{research_id}/sources/search` calls the requested providers
(default: OpenAlex, then Crossref) with `query`, `limit` (1–25), optional `year_from`
and `year_to`.

Each provider page is cached per `(provider, normalised query, limit, year_from,
year_to)` for 15 minutes in a process-local, bounded LRU/TTL cache. Failed provider
requests are never cached. Cache hits are reported in the response and search event.

Deduplication happens twice:

1. **Within a search batch** — records sharing a DOI, then OpenAlex/Crossref/Semantic
   Scholar ID, then normalised title+year are merged. The primary record supplies the
   title; missing fields are filled from duplicates. Provider provenance is preserved
   in `source_metadata.providers` and `source_metadata.provider_records`.
2. **Against persisted sources** — for the same research, existing rows are matched by
   DOI, OpenAlex ID, Crossref ID, or (when at least one side has no persistent ID) by
   normalised title+year. Existing rows are reused and are not silently rewritten.

New sources are stored with:

- `verification_status = UNVERIFIED` and `verified_at = NULL`;
- `retrieved_at` (UTC) and `source_provider` (primary provider);
- bounded provider-specific metadata;
- no full text.

The response includes all matched/new sources, counts, per-provider totals, cache hits,
successful/failed providers, and warnings. It is not a claim that results are complete
or that search ordering is a systematic review.

### Failure handling

- A provider error is reported in `providers_failed` and `warnings`; other providers
  still contribute results.
- If **all** requested providers fail, no source is fabricated: the service records a
  `sources_search_failed` event, returns `502 literature_search_failed`, and lists safe
  provider failures in `details.providers_failed`.
- A successful call records a `sources_searched` event with query, provider status,
  counts, cache hits, totals, and bounded warnings.
- Search input validation rejects unknown providers, limit >25, blank/too-short
  queries, and inverted year ranges.

## 5. Claims, citations, and evidence semantics

These concepts are deliberately layered:

| Concept | Meaning | Does **not** mean |
| --- | --- | --- |
| Source | Bibliographic record retrieved from an external provider | The work supports a claim |
| Citation | A claim is linked to a source (optionally with locator/quote) | The source actually supports the claim |
| Evidence record | A recorded basis attached to a claim (excerpt/metadata/experiment result) | Independently verified truth |
| Claim support status | Whether the claim has evidence links or experiment outcomes | Degree of truth |
| Citation verification status | Whether the citation's source metadata was checked | Semantic entailment |

Initial values:

- New sources: `UNVERIFIED`.
- New claims: `UNVERIFIED`; an evidence-requiring claim can be created without a
  citation and the auditor will flag it later.
- Adding a citation sets the claim to `EVIDENCE_LINKED` (not "supported") and leaves
  the citation `UNVERIFIED` until the auditor verifies metadata.
- New evidence records default to `direction = UNASSESSED`. "SUPPORTS"/"CONTRADICTS"
  require a recorded verification method and must not be inferred from mere citation.
- Experiment-derived claim outcomes use separate statuses
  (`SUPPORTED_BY_EXPERIMENT` / `REFUTED_BY_EXPERIMENT`) and experiment evidence runs.
- Primary research provenance and model summaries are marked with their `ClaimOrigin`;
  they never become experimental findings by assertion.

The auditor (later phase) will verify source existence/metadata, flag unsupported
citations and missing evidence, and compute evidence coverage using an explicit
denominator. Abstract text is not a full-text proof.

The claim/citation/evidence **write** functions exist as application services for the
workflow; the HTTP API currently exposes read routes. Workflow integration arrives in
Phase 5. No endpoint currently creates claims or marks a citation verified.

## 6. HTTP API added in this phase

- `POST /api/v1/research/{research_id}/sources/search` — retrieve/normalise/dedupe/store.
- `GET /api/v1/research/{research_id}/sources` — paginated sources; optional `q` filter
  over title/abstract/venue.
- `GET /api/v1/sources/{source_id}` — source metadata plus claim citations.
- `GET /api/v1/research/{research_id}/claims` — paginated claims with citation/evidence
  counts and support status.
- `GET /api/v1/claims/{claim_id}` — claim with citations (including source title and
  source verification status) and evidence records.

All routes require workspace API-key auth and are workspace-scoped. Cross-workspace
IDs return `404`. See [`docs/api/API_REFERENCE.md`](../api/API_REFERENCE.md).

## 7. Live verification (2026-12-25)

A bounded live smoke test was run from this repository with real OpenAlex and Crossref
endpoints, retrieving three metadata records for the query "retrieval augmented
generation" (no full texts):

- OpenAlex: 3 records returned, total reported 287,049; first record had a normalised
  DOI, OpenAlex ID, 9 authors, a reconstructed 1,290-character abstract; DOI lookup
  returned the same title.
- Crossref: 3 records returned, total reported 1,014,213; first record had a DOI,
  year 2024, and no abstract/author list (fields absent from that record); DOI lookup
  returned the same title.

These were manual smoke checks, not test-suite guarantees; provider data changes over
time.

## 8. Known limitations

- No Semantic Scholar, PubMed, arXiv-specific, or citation-graph integrations yet.
- No full-text retrieval; claim support cannot be established from metadata alone.
- Automated semantic claim-support verification is not implemented; model review is
  advisory and remains for the auditor phase.
- Search results are provider-ranked; ORION does not perform a systematic review or
  PRISMA-style screening.
- Deduplication is heuristic; title/year matching can miss or over-merge records,
  especially where identifiers are absent.
- Cache is in-process only, lost on restart, and not shared across workers.
- Provider API terms and rate limits may change; adapters and contact settings must be
  reviewed before production use.
- No rate limit is yet enforced on the ORION HTTP route itself; external provider
  intervals and retries are bounded, and HTTP-level expensive-operation limits are a
  later security/release task.
