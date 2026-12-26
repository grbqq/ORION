# ADR-0018 — Evidence verification as model proposals plus human review

**Status:** Accepted

## Context

Source metadata verification establishes existence and identity, not whether a source
supports a claim. Automatically relabelling a claim as supported by a model would
manufacture epistemic authority and make provenance harder to inspect.

## Decision

- Add a dedicated `EVIDENCE_VERIFIER` agent role and `claim_support_assessments` table.
- The verifier assesses each cited source against the claim using only the supplied
  abstract/text; verdicts are `SUPPORTS`, `CONTRADICTS`, or `INCONCLUSIVE`, with
  confidence, rationale, optional quote, and model/agent provenance.
- Model assessments are stored as `PROPOSED` and labelled `MODEL_REVIEW`. Quotes are
  retained only when they occur verbatim in the supplied source text; otherwise the
  quote is discarded and `excerpt_verified=false`.
- A human can `ACCEPT` or `REJECT` a proposal. Acceptance records reviewer identity,
  timestamp, and optional note. Accepted assessments remain separate; they never
  rewrite `claim.support_status` or replace experiment outcomes.
- A new verification batch supersedes prior `PROPOSED` assessments; accepted/rejected
  history remains. Missing responses become conservative `INCONCLUSIVE` proposals.
- The workflow runs verification after literature analysis; the API also exposes
  claim-level verification and review. Model calls are bounded by the existing agent
  runtime and are only available when the configured provider is allowed.

## Consequences

- Semantic support is inspectable and reviewable without pretending it is deterministic.
- A human decision is still required for any stronger semantic interpretation; the
  platform does not auto-promote source support.
- Classification remains limited to supplied abstracts/text; full-text verification is
  still out of scope.
- Model proposals can be wrong; reports and audit must retain that limitation.
