# ADR-0010: Source metadata existence is not claim support

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

ORION must distinguish external sources from model-generated information and must not
present an abstract, snippet, or retrieved metadata record as proof of a paper's
conclusions. The literature engine retrieves metadata and abstracts from OpenAlex and
Crossref. A citation link between a claim and a source can be created long before any
independent verification of whether the source supports the claim. Conflating these
states would create false confidence and make evidence-coverage metrics misleading.

## Decision

- Store source provenance and verification separately:
  - Newly retrieved sources start `UNVERIFIED`; metadata retrieval is not independent
    verification.
  - `sources.verification_status` can later become `METADATA_VERIFIED` or `INVALID`
    only through a recorded check (auditor phase).
- Store claim support and citation integrity separately:
  - A new claim starts `UNVERIFIED`.
  - Adding a citation links the claim to a source and sets the claim to
    `EVIDENCE_LINKED`; it does not set "supported".
  - Citation `verification_status` starts `UNVERIFIED`; checking source
    existence/metadata sets `METADATA_VERIFIED`/`METADATA_MISMATCH`/`INVALID` and is
    recorded with method and timestamp.
- Evidence records always carry a verification method. Their direction defaults to
  `UNASSESSED`; `SUPPORTS`/`CONTRADICTS` must be an explicit recorded assessment, not
  an automatic consequence of retrieving metadata or an abstract. Automated
  extraction that cannot establish support leaves the record `UNASSESSED` and the
  claim for human review.
- Experiment-derived claim outcomes use distinct support statuses
  (`SUPPORTED_BY_EXPERIMENT` / `REFUTED_BY_EXPERIMENT`) derived from prespecified
  criteria; they are not merged with bibliographic citation status.
- Evidence coverage (auditor phase) counts evidence-requiring claims with at least one
  qualifying **verified** citation; the denominator and criterion are reported.
- The API returns source verification status, citation verification status, claim
  support status, and evidence direction as distinct fields. UI labels must not
  collapse them.

## Alternatives considered

1. **Mark every provider-retrieved source "verified".** Not independent verification;
   it would inflate coverage and mislead readers. Rejected.
2. **Set a claim to "supported" when a citation or abstract exists.** Semantically
   false; an abstract can mention a paper without supporting the specific claim.
   Rejected.
3. **Require full texts before any citation.** Rigorous but incompatible with
   open-access constraints and the initial scope; would block useful metadata work.
   Metadata existence and evidence coverage remain bounded, explicit measures.
4. **Use a single status field for claim/citation/source.** Simple schema but invites
   accidental conflation and loss of auditability. Rejected.

## Consequences

- Initially all sources/citations are unverified; evidence coverage will be low until
  the auditor runs metadata verification. This is intended.
- The UI and reports must use precise labels ("metadata verified", "citation linked",
  "claim support unassessed").
- Automated claim verification cannot be claimed from metadata alone; limitations must
  be stated.
- The auditor needs DOI/metadata lookup and must record deterministic methods.
- Human review remains meaningful for semantic support; its absence is visible.
