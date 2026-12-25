# Audit Architecture

The auditor (`orion_auditor`) is an independent check layer over persisted records. Its
deterministic findings are primary; an optional `AUDITOR` agent may add advisory findings
which are labelled `MODEL_REVIEW` and never treated as verification.

## Inputs and method

The audit reads sources, claims, citations, evidence records, hypotheses, experiments,
configuration snapshots, completed runs, datasets, evaluation results, and reports. It
receives the content-addressed artifact store (for dataset checksum verification) and
may receive the literature service (for DOI-based metadata verification).

## Deterministic checks

| Check | Purpose |
| --- | --- |
| `SRC-001` | Every source has at least one identifier or URL |
| `SRC-002` | Source metadata verification status (invalid sources fail; unverified sources warn) |
| `CIT-001` | Citation/source/claim referential integrity and same-research linking |
| `CIT-002` | Citation metadata verification status |
| `EVI-001` | Evidence-requiring claims have at least one citation |
| `EVI-002` | Semantic support is not inferred from a link; discloses unverified support |
| `HYP-001` | Hypotheses have falsification criteria, expected observations, and variables |
| `HYP-002` | Terminal hypothesis verdicts match deterministic criteria decisions |
| `EXP-001` | Approved/executed experiments have configuration snapshots |
| `EXP-002` | Completed runs carry provider/model, prompt versions, timestamps, environment, and results |
| `STAT-001` | Stored metrics equal recomputation from raw run results |
| `DAT-001` | Dataset files match recorded SHA-256 checksums |
| `LIM-001` | Latest report limitations section exists and is non-empty |

Findings carry check id, result (`PASS`, `WARNING`, `FAIL`, `INFO`), severity, evidence
object, verification method, message, and timestamp. An audit is `FAILED` if any check
fails, `PASSED_WITH_WARNINGS` if warnings exist, otherwise `PASSED`.

## Metadata verification

When a literature service is supplied, sources with a DOI are looked up via the
configured literature clients. A source is `METADATA_VERIFIED` when the returned title
is sufficiently similar (deterministic normalised title ratio ≥ 0.85) and the year is
compatible (if both years exist, difference ≤ 1). A returned but non-matching record, or
a clean not-found result from all providers, marks the source `INVALID`; provider errors
leave it unverified. Citations for that source are updated with the same
verification method (`METADATA_LOOKUP`) and timestamp.

This verifies metadata, not that the source supports a claim. Claim support remains
`EVIDENCE_LINKED` until an experiment-derived or human/model assessment records a
different status. `EVI-002` surfaces this limitation rather than hiding it.

## Advisory model review

The workflow runs the `AUDITOR` agent after deterministic state is available and passes
its findings to the audit service. Such findings become `MODEL-001...` warnings with
`verification_method=MODEL_REVIEW`. The audit records `model_assisted=true` and the
summary explicitly says model review is advisory. If the agent is unavailable, the
deterministic audit still runs and the workflow records a note.

## Known limitations

- DOI verification depends on external providers being reachable; provider outages
  produce warnings, not fabricated verification.
- Source metadata verification does not inspect full texts or validate every author/year
  field; title and year similarity is a bounded heuristic, not a proof of identity.
- Semantic support assessment is out of scope for automated deterministic checks.
