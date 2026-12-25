# ADR-0004: Registered experiment types only; no arbitrary generated code execution

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

ORION's agents generate experiment protocols. Executing model-generated code would be
the most direct path to arbitrary code execution on the host. The target machine has no
Docker and no dedicated sandbox infrastructure. A future capability may need isolated
execution, but the initial release must be safe by construction and honest about what
it does not support.

## Decision

- The only executable experiments are explicitly implemented Python classes registered
  in `ExperimentRegistry`. The registry validates an allow-listed type name and a strict
  Pydantic parameter schema.
- Agents may select a registered type and propose parameters. They may not provide
  scripts, module paths, shell commands, URLs to execute, or dynamic imports. Unknown
  fields are rejected.
- Runners receive only validated parameters, a workspace-scoped dataset from the
  database, a configured artifact store, and (for model-based experiments) the
  provider abstraction with research-level limits.
- No `eval`, `exec`, `pickle`, subprocess, or arbitrary network operation is used in
  experiment execution. A security test scans the execution path for these.
- Dataset files are read only from a confined storage root; checksums are verified
  before use; row/size limits are enforced.
- Ordinary Docker usage is not represented as a secure arbitrary-code sandbox. A future
  arbitrary-code experiment capability requires its own design, threat model,
  independent security test, resource limits, restricted filesystem, restricted
  network, and explicit user approval before being enabled.
- Completed runs are immutable; a new run is required to correct or repeat work.

## Alternatives considered

1. **Docker-based execution of generated Python scripts.** Convenient, but Docker is
   absent locally and container configuration alone is not a robust untrusted-code
   boundary. Deferred.
2. **Restricted Python AST sandbox interpreted in-process.** Still risky, hard to
   validate, and easy to misrepresent as secure. Rejected.
3. **Only mock experiments (no real runner).** Would make the system a demo and violate
   the requirement for real controlled experiments. Rejected.
4. **Allow arbitrary code but document the risk.** Unacceptable.

## Consequences

- Research flexibility is intentionally limited to the currently registered experiment
  types; adding a type requires a reviewed code change and tests.
- Hypotheses that need an unsupported experimental method remain untested or are marked
  inconclusive; the report must state this limitation rather than simulate an outcome.
- The two initial types (`llm_stability`, `dataset_classification`) exercise both model
  nondeterminism and a ground-truthed statistical workflow.
- No separate `apps/worker` exists in the 0.1.0 release; experiment execution is reached
  only through the API service/orchestrator. Any future worker must call the same
  registry and must never evaluate model output as code.
