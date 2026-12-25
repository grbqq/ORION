# Knowledge Graph Architecture

`GET /research/{id}/knowledge-graph` projects workspace-scoped relational records into a
read-only graph. `orion_knowledge` builds it from SQLAlchemy records and uses NetworkX
for weakly connected component count and degree centrality.

## Node types

`RESEARCH_QUESTION`, `SOURCE`, `CLAIM`, `HYPOTHESIS`, `EXPERIMENT`, `RESULT`, `DATASET`,
and `CONCLUSION`. Nodes carry the underlying object id, a short label, a status where
applicable, and safe metadata (identifiers, verification/support status, experiment
type, provider/model, seed).

## Edge types

`HAS_SOURCE`, `HAS_CLAIM`, `HAS_HYPOTHESIS`, `CITES`, `RELATES_TO_HYPOTHESIS`,
`SUPPORTED_BY_SOURCE`, `TESTED_BY`, `USED_BY`, `HAS_RUN`, `CONCLUDED_AS`, and `EVIDENCES`.
Experiment runs are `RESULT` nodes; experiment-derived conclusion claims become
`CONCLUSION` nodes linked from runs by evidence records. The graph is a projection, not
an independent source of truth; mutations go through their owning services.

## Limits and semantics

- Graph labels are truncated; metadata is a safe subset, not full records.
- `RESULT` nodes represent run status and provenance; no raw sample arrays are exposed.
- Query/transversal endpoints (e.g., shortest path) are not implemented; the web UI
  filters and inspects the returned graph client-side.
