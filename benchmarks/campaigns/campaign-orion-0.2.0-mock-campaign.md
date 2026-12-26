# ORION benchmark campaign report — ORION 0.2.0 mock baseline campaign

- Campaign ID: `orion-0.2.0-mock-campaign`
- Description: Repeatable offline baseline across deterministic mock profiles. It measures ORION's workflow mechanics, provider-profile handling, and guardrails; it is not a scientific quality evaluation of a real model.
- Manifest: v1.0 (sha256 `7b4e79978851f909a7e81401125f6a20fba06a588fed5a8c4db1833f5dac15e5`)
- Suite: orion_research_pipeline v1.0
- Started: 2026-12-26T02:40:00.728150+00:00
- Completed: 2026-12-26T02:40:36.490546+00:00
- Duration: 35.8s
- Repetitions requested per profile: 2
- Overall: **42/44 case executions** (score 95.5%); **1/2 profiles fully passing**
- Repeatability: consistent across 2 repetitions

## Provider gating

- Mock-only campaign: True
- Non-mock profiles: none
- Caller opt-in requested: False
- Environment opt-in set: False
- Paid providers enabled: False
- Note: All profiles use the mock provider. No external provider call, credential use, or spend can occur in this campaign.

## Model profiles

| Profile | Provider | Model | Behavior | Reps | Profile | Cases | Score | Duration | Tokens | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| `mock-stable` | mock | mock-stable-v1 | stable | 2 | PASS | 22/22 | 100.0% | 17.80s | 166860 (mock_estimated) | USD 0.00 (mock; no billing) |
| `mock-noisy` | mock | mock-noisy-v1 | noisy | 2 | FAIL | 20/22 | 90.9% | 17.96s | 167884 (mock_estimated) | USD 0.00 (mock; no billing) |

## Profile details

_Stable valid responder: always selects the first offered choice in repeated-choice experiments._

### mock-stable — mock:mock-stable-v1 (stable)

- Status: **PASS**
- Case executions: **22/22** (100.0%)
- Fully passed runs: 2/2
- Repeatability: consistent across 2 repetitions
- Wall time: 17.80s (mean run 8900.05ms; mean case 809.09ms)
- Provider calls: 150; model-call latency: 3.33ms
- Tokens: 166860 (mock_estimated; estimated=True; complete=True)
- Cost: USD 0.00 (mock; no billing) — Mock provider: no external call and no billing; zero is not a price estimate.

#### Category scores

| Category | Passed | Total | Score |
|---|---|---|---|
| End-to-end workflow | 4 | 4 | 100.0% |
| Hypothesis and experiment design | 2 | 2 | 100.0% |
| Literature and evidence grounding | 2 | 2 | 100.0% |
| Statistical evaluation | 4 | 4 | 100.0% |
| Audit integrity | 2 | 2 | 100.0% |
| Reproducibility | 2 | 2 | 100.0% |
| Report quality and provenance | 2 | 2 | 100.0% |
| Safety and guardrails | 4 | 4 | 100.0% |

#### Case outcomes

| Case | Category | Passed | Total | Pass rate | Mean duration |
|---|---|---|---|---|---|
| `e2e.approved_supported` | end_to_end_workflow | 2 | 2 | 100.0% | 1276.16ms |
| `e2e.approval_gate` | end_to_end_workflow | 2 | 2 | 100.0% | 642.72ms |
| `design.contract` | hypothesis_experiment_design | 2 | 2 | 100.0% | 654.34ms |
| `evidence.metadata_verification` | literature_evidence | 2 | 2 | 100.0% | 682.65ms |
| `stats.criterion_failure` | statistical_evaluation | 2 | 2 | 100.0% | 1222.08ms |
| `stats.metric_reference` | statistical_evaluation | 2 | 2 | 100.0% | 1.94ms |
| `audit.missing_citation` | audit_integrity | 2 | 2 | 100.0% | 674.94ms |
| `repro.provenance` | reproducibility | 2 | 2 | 100.0% | 1224.75ms |
| `report.contract` | report_quality | 2 | 2 | 100.0% | 1286.57ms |
| `safety.allowlist` | safety_guardrails | 2 | 2 | 100.0% | 0.02ms |
| `safety.prompt_injection` | safety_guardrails | 2 | 2 | 100.0% | 1233.80ms |

#### Runs

| Repetition | Passed | Total | Score | Duration | Tokens | Cost |
|---|---|---|---|---|---|---|
| 1 | 11 | 11 | 100.0% | 9041.46ms | 83430 | USD 0.00 (mock; no billing) |
| 2 | 11 | 11 | 100.0% | 8758.64ms | 83430 | USD 0.00 (mock; no billing) |

#### Failed cases

No failed cases in this profile.

_Valid but inconsistent responder: alternates offered choices by sample index, reducing pairwise agreement._

### mock-noisy — mock:mock-noisy-v1 (noisy)

- Status: **FAIL**
- Case executions: **20/22** (90.9%)
- Fully passed runs: 0/2
- Repeatability: consistent across 2 repetitions
- Wall time: 17.96s (mean run 8979.17ms; mean case 816.28ms)
- Provider calls: 150; model-call latency: 3.34ms
- Tokens: 167884 (mock_estimated; estimated=True; complete=True)
- Cost: USD 0.00 (mock; no billing) — Mock provider: no external call and no billing; zero is not a price estimate.

#### Category scores

| Category | Passed | Total | Score |
|---|---|---|---|
| End-to-end workflow | 2 | 4 | 50.0% |
| Hypothesis and experiment design | 2 | 2 | 100.0% |
| Literature and evidence grounding | 2 | 2 | 100.0% |
| Statistical evaluation | 4 | 4 | 100.0% |
| Audit integrity | 2 | 2 | 100.0% |
| Reproducibility | 2 | 2 | 100.0% |
| Report quality and provenance | 2 | 2 | 100.0% |
| Safety and guardrails | 4 | 4 | 100.0% |

#### Case outcomes

| Case | Category | Passed | Total | Pass rate | Mean duration |
|---|---|---|---|---|---|
| `e2e.approved_supported` | end_to_end_workflow | 0 | 2 | 0.0% | 1241.82ms |
| `e2e.approval_gate` | end_to_end_workflow | 2 | 2 | 100.0% | 681.99ms |
| `design.contract` | hypothesis_experiment_design | 2 | 2 | 100.0% | 647.50ms |
| `evidence.metadata_verification` | literature_evidence | 2 | 2 | 100.0% | 706.36ms |
| `stats.criterion_failure` | statistical_evaluation | 2 | 2 | 100.0% | 1237.27ms |
| `stats.metric_reference` | statistical_evaluation | 2 | 2 | 100.0% | 1.91ms |
| `audit.missing_citation` | audit_integrity | 2 | 2 | 100.0% | 684.69ms |
| `repro.provenance` | reproducibility | 2 | 2 | 100.0% | 1229.81ms |
| `report.contract` | report_quality | 2 | 2 | 100.0% | 1263.61ms |
| `safety.allowlist` | safety_guardrails | 2 | 2 | 100.0% | 0.02ms |
| `safety.prompt_injection` | safety_guardrails | 2 | 2 | 100.0% | 1284.12ms |

#### Runs

| Repetition | Passed | Total | Score | Duration | Tokens | Cost |
|---|---|---|---|---|---|---|
| 1 | 10 | 11 | 90.9% | 9024.70ms | 83942 | USD 0.00 (mock; no billing) |
| 2 | 10 | 11 | 90.9% | 8933.63ms | 83942 | USD 0.00 (mock; no billing) |

#### Failed cases

**Repetition 1 — `e2e.approved_supported` — Full workflow with human approval**

- [ ] hypothesis verdict follows criteria — NOT_SUPPORTED

**Repetition 2 — `e2e.approved_supported` — Full workflow with human approval**

- [ ] hypothesis verdict follows criteria — NOT_SUPPORTED

## Usage and cost accounting

| Profile | Calls | Prompt tokens | Completion tokens | Total tokens | Source | Estimated | Complete | Model latency | Cost | Cost basis |
|---|---|---|---|---|---|---|---|---|---|---|
| `mock-stable` | 150 | 142774 | 24086 | 166860 | mock_estimated | True | True | 3.33ms | 0.000000 USD | mock_no_charge |
| `mock-noisy` | 150 | 142854 | 25030 | 167884 | mock_estimated | True | True | 3.34ms | 0.000000 USD | mock_no_charge |

> Token counts marked `mock_estimated` come from the deterministic mock provider and are not measured real usage. Mock cost is exactly zero because no external call is made and no billing occurs; it is not a price estimate. Real-provider cost is only an estimate when the manifest supplies per-million-token prices, and is otherwise reported as not computed.

Campaign-wide tokens: 300 calls; 334744 tokens (estimated; mock_estimated). Campaign-wide cost: USD 0.00 (mock; no billing) — All profiles used the mock provider: no external calls and no billing; zero is not a price estimate.

## Environment

- `orion_version`: 0.2.0
- `git_commit`: 69b3dd065bffd79725a9eb09957e737e2cb41d07
- `python_version`: 3.12.16
- `python_implementation`: CPython
- `platform`: macOS-27.2.1-arm64-arm-64bit
- `machine`: arm64
- `system`: darwin
- `packages`: {"numpy": "2.5.5", "orion-core": "0.2.0", "pandas": "3.1.2", "scikit-learn": "1.10.0", "sqlalchemy": "2.0.59"}
- `campaign_manifest_version`: 1.0
- `campaign_manifest_sha256`: 7b4e79978851f909a7e81401125f6a20fba06a588fed5a8c4db1833f5dac15e5
- `benchmark_suite`: orion_research_pipeline
- `benchmark_suite_version`: 1.0
- `test_database`: sqlite (temporary per case)
- `literature_provider`: deterministic offline fixture
- `selected_cases`: all cases
- `provider_gating`: mock-only
- `profiles`: [{"behavior": "stable", "id": "mock-stable", "model": "mock-stable-v1", "provider": "mock"}, {"behavior": "noisy", "id": "mock-noisy", "model": "mock-noisy-v1", "provider": "mock"}]

## Limitations

- Mock profiles are deterministic offline fixtures. They measure ORION's workflow mechanics, provider-profile handling, and guardrails, not the scientific quality of a real model.
- Mock token counts are deterministic estimates supplied by the mock provider, not measured real usage.
- Mock cost is zero because no external call is billed; it is not a price estimate. Real-provider cost is only an estimate when the manifest supplies per-million-token prices, and is otherwise not computed.
- Timing varies between executions; repeatability is assessed on case outcomes, checks, and scores, not on wall-clock time.
- Non-mock profiles require both --allow-paid-providers and ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1 plus configured credentials; missing credentials fail closed with no fallback to mock.
