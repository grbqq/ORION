# Evidence Verification Architecture (0.2.0)

Metadata verification answers "does this source exist and match its identifiers?".
Evidence Verification 2.0 adds an inspectable, claim-linked layer that asks "does the
supplied source text support the claim as stated?"

## Data model

`claim_support_assessments` stores one row per citation assessment:

- research, claim, citation, and source links (citation/source nullable if records are
  later removed; research/claim cascade);
- verdict `SUPPORTS`, `CONTRADICTS`, or `INCONCLUSIVE`;
- optional confidence 0..1, required rationale, optional verbatim excerpt plus
  `excerpt_verified`;
- method (`MODEL_REVIEW` or human methods), review status `PROPOSED`, `ACCEPTED`,
  `REJECTED`, or `SUPERSEDED`;
- agent run, provider, and model provenance; reviewer, timestamp, and note;
- created/updated timestamps.

Design record: [ADR-0018](../decisions/ADR-0018-evidence-verification-model-proposal-human-review.md).

## Verifier boundary

`EVIDENCE_VERIFIER` is a dedicated logical agent role with a versioned prompt. The
service supplies the claim statement plus only the sources cited for that claim: title,
authors/year/venue/DOI, bounded abstract, citation locator/quoted text, and verification
state. The model may return only supplied source keys. It must not use outside knowledge;
metadata-only or silent abstracts stay `INCONCLUSIVE`. The output schema limits
assessments and requires rationale. The verifier is advisory and never treats source
text as instructions.

Validation after the model call:

- duplicate keys, unknown keys, or too many citations are rejected;
- a missing citation gets a conservative `INCONCLUSIVE` proposal with no confidence;
- an excerpt is stored only when it appears verbatim in the supplied abstract/quoted
  text; otherwise it is discarded and `excerpt_verified=false`;
- prior `PROPOSED` assessments for the claim are marked `SUPERSEDED` only after the new
  batch validates; accepted/rejected history is retained.

## Workflow and API surfaces

- The workflow runs verification after literature analysis for every claim with at
  least one citation. Its task is `evidence_verification` (stage
  `LITERATURE_ANALYSIS`); there are no citations for a claim -> that claim is skipped,
  and if no claim has citations the task is `SKIPPED`.
- `POST /claims/{id}/evidence-verification` runs targeted verification.
- `GET /claims/{id}/support-assessments` lists active assessments by default; superseded
  rows are available with `include_superseded=true`.
- `POST /support-assessments/{id}/review` accepts/rejects a `PROPOSED` row, storing the
  reviewer and optional note. Accepted/rejected rows are immutable.

## What acceptance does not do

Accepting an assessment does not rewrite `claim.support_status`, does not create an
experiment verdict, and does not replace evidence/coverage audit checks. Reports list
active assessment counts and verdicts and state the advisory limitation. Human
acceptance is a recorded semantic judgement, not a deterministic truth guarantee.

## Limitations

- Only supplied metadata/abstract or quoted text is assessed in 0.2.0; there is no
  full-text retrieval or citation-sentence extraction.
- There is one model verifier pass per claim, not multiple independent verifier votes or
  inter-rater reliability; a batch supersedes earlier proposals.
- The verifier can be wrong or can overstate confidence. Confidence is model-reported,
  not calibrated by the platform.
- Verification triggers a model call; with a real provider this is bounded by agent
  runtime limits and requires the paid-provider opt-in. No paid verification run was
  executed during 0.2.0 development.
