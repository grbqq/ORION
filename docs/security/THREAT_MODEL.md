# ORION Threat Model

## Assets

- Workspace API keys and provider credentials (the latter only in process environment).
- Research records: questions, sources, claims, hypotheses, protocols, runs, metrics,
  audits, reports, and artifact/dataset files.
- Integrity of provenance fields, approval decisions, and deterministic verdicts.
- Availability of the local API and background workflow execution.

## Actors and trust boundaries

| Actor | Capability | Trust |
| --- | --- | --- |
| Browser/API client | Authenticated workspace requests | Untrusted input; validated and workspace-scoped |
| Workspace API key holder | Full workspace access | Trusted for authorization only; no cross-workspace access |
| External model provider | Returns untrusted structured text | Untrusted content; schema-validated; no tools |
| Scholarly metadata providers | Return untrusted metadata | Untrusted content; normalised and verified within bounds |
| Uploaded datasets | CSV data for registered classifier | Untrusted data; size/columns/rows validated; no code |
| Framework/core dependencies | Supply-chain surface | Audited by `pip-audit`; must not import outward from core |

## Threats and controls

| Threat | Control |
| --- | --- |
| Cross-workspace data access | API key resolves to one workspace; every query filters by workspace; cross-workspace IDs return 404 |
| API key theft/logging | Keys stored hashed; shown once; request logs redact patterns; auth failures do not reveal existence |
| Provider credential exposure | Environment-only; no credential fields in API/DB/settings; logs redacted; `.env` ignored |
| Prompt injection from sources or model outputs | Inputs labelled untrusted; no tools; keys resolved only from supplied context; only registered experiment types; strict schemas |
| Arbitrary code execution | Registry allow-list; strict parameters; no eval/exec/subprocess from model output; data processed by fixed code |
| Forged support claims | Claim support separate from citation existence; verdicts computed only from prespecified criteria; audit recomputes |
| Silent metric manipulation | Metrics recomputed and compared during audit (`STAT-001`); completed runs immutable; artifacts hashed |
| Path traversal via artifacts | Relative storage paths, path confinement, checksum verification; artifact lookup scoped by workspace |
| Oversized/malformed uploads | 10 MiB limit, row/column/parameter caps, CSV parse checks, target/feature validation |
| Data exfiltration through reports | Report bodies built server-side from persisted data; no arbitrary URL fetch; HTML sanitized |
| Workflow approval bypass | Execution requires experiment `APPROVED` and human `continue`; audit checks reproducibility/config |
| Denial of service through expensive calls | Bounded agent calls/tokens/wall clock, provider timeouts/retries, literature rate limiter and cache; rate limiting at API level is not implemented |
| Accidental paid-provider spend | Non-mock providers fail closed unless `ORION_ALLOW_PAID_PROVIDER_CALLS=true`; campaigns require an additional explicit flag and env opt-in; no mock fallback for a requested real provider |
| Background task loss after restart | Durable `workflow_jobs` with lease claims, heartbeat renewal, expired-lease reclamation, retry limits, and a dedicated worker; at-least-once overlap remains a residual risk |
| Fabricated semantic support | Model support assessments are advisory `PROPOSED`/`MODEL_REVIEW` rows; quotes must be verbatim in supplied text; human accept/reject is recorded separately; claim support is never rewritten automatically |
| SSE cursor/data leakage | Authenticate and scope the research; validate the foreign cursor before streaming; stream only workspace/research-scoped event payloads |

## Residual risks

- A compromised host or database administrator can alter records; audit is not
  tamper-evident at rest (hashing artifacts helps but is not a full ledger).
- Metadata verification (title/year similarity) does not prove source identity or
  semantic support.
- The offline demo/mock provider is deterministic and must never be presented as a real
  model evaluation.
- The durable queue is at-least-once (a worker that loses its lease can overlap a
  reclaiming worker); SQLite should use one worker. API rate limiting remains absent;
  use a reverse proxy with rate limits for internet-facing deployments.
- Model support assessments can be wrong or overconfident; human acceptance is recorded
  but does not establish truth or change claim support.
- Real-provider opt-in and campaign gating are tested fail-closed with mocks; live
  DeepSeek behavior was not exercised for 0.2.0.
- Every workspace key grants full workspace access; there are no roles or per-resource
  permissions yet.
