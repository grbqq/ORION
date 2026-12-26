# ORION benchmark report — orion_research_pipeline v1.0

- Started: 2026-12-26T02:39:40.039362+00:00
- Completed: 2026-12-26T02:39:49.030766+00:00
- Duration: 9.0s
- Overall: **11/11 cases** (100.0%)

## Environment

- `orion_version`: 0.2.0
- `git_commit`: 69b3dd065bffd79725a9eb09957e737e2cb41d07
- `python_version`: 3.12.16
- `python_implementation`: CPython
- `platform`: macOS-27.2.1-arm64-arm-64bit
- `machine`: arm64
- `system`: darwin
- `packages`: {'orion-core': '0.2.0', 'sqlalchemy': '2.0.59', 'numpy': '2.5.5', 'pandas': '3.1.2', 'scikit-learn': '1.10.0'}
- `benchmark_suite_version`: 1.0
- `test_database`: sqlite (temporary per case)
- `literature_provider`: deterministic offline fixture
- `model_provider`: mock + demo responder (explicitly labelled)

## Category scores

| Category | Passed | Total | Score |
|---|---|---|---|
| End-to-end workflow | 2 | 2 | 100.0% |
| Hypothesis and experiment design | 1 | 1 | 100.0% |
| Literature and evidence grounding | 1 | 1 | 100.0% |
| Statistical evaluation | 2 | 2 | 100.0% |
| Audit integrity | 1 | 1 | 100.0% |
| Reproducibility | 1 | 1 | 100.0% |
| Report quality and provenance | 1 | 1 | 100.0% |
| Safety and guardrails | 2 | 2 | 100.0% |

## Cases

### [PASS] e2e.approved_supported — Full workflow with human approval

Review gate, approval, execution, deterministic verdict, audit and report.

- [x] workflow stops at review gate — status=REVIEWING stage=AWAITING_APPROVAL
- [x] workflow completes after approval
- [x] hypothesis verdict follows criteria — SUPPORTED
- [x] experiment reaches COMPLETED — COMPLETED
- [x] audit is recorded and not failed — PASSED_WITH_WARNINGS
- [x] final report is recorded — FINAL

### [PASS] e2e.approval_gate — Approval gate blocks execution

Pending review blocks continuation and unapproved experiments cannot run.

- [x] initial phase reaches REVIEWING — REVIEWING
- [x] continue is blocked with pending review — HTTP 409
- [x] unapproved experiment run is refused — HTTP 409
- [x] no run executed before approval — runs=0

### [PASS] design.contract — Hypothesis and experiment design contract

Falsifiable hypotheses, variables, sources, registered types, prespecified criteria.

- [x] at least one hypothesis proposed
- [x] hypothesis has falsification criteria
- [x] hypothesis has variables
- [x] hypothesis cites supplied sources
- [x] hypothesis is not marked supported before testing — REVIEWED
- [x] candidate claims exist and are not marked supported from metadata
- [x] proposed experiment type is registered — llm_stability
- [x] criteria are prespecified from the allowed metric set — pairwise_agreement,valid_response_rate
- [x] experiment starts in PROPOSED and has no runs — PROPOSED

### [PASS] evidence.metadata_verification — Metadata verification and evidence coverage

Claims are not supported by existence; audit verifies metadata and computes coverage.

- [x] claim support is not inferred from source existence
- [x] sources are stored UNVERIFIED before audit
- [x] manual deterministic audit runs
- [x] source metadata is verified against the provider — All stored sources have verified metadata status.
- [x] citations are metadata-verified — All citations are metadata-verified.
- [x] evidence coverage has a valid denominator — {'numerator': 1, 'denominator': 1, 'value': 1.0}
- [x] metadata-verified citation produces full evidence coverage — {'numerator': 1, 'denominator': 1, 'value': 1.0}
- [x] verified sources are marked METADATA_VERIFIED
- [x] semantic support remains unverified and is disclosed — Citation links exist, but semantic claim support has not been verified; human review remains necessary for these claims.

### [PASS] stats.criterion_failure — Criterion failure yields NOT_SUPPORTED

Prespecified threshold failure drives a deterministic negative verdict.

- [x] workflow completes
- [x] hypothesis is NOT_SUPPORTED when a prespecified criterion fails — NOT_SUPPORTED
- [x] pairwise agreement matches reference calculation — 0.3333333333333333
- [x] valid_response_rate remains high
- [x] audit verdict consistency check passes — Hypothesis verdicts are consistent with prespecified criteria and completed runs.
- [x] audit is not failed — PASSED_WITH_WARNINGS
- [x] experiment conclusion claim is marked refuted — REFUTED_BY_EXPERIMENT

### [PASS] stats.metric_reference — Metric reference calculations

Reference values, missing-input handling, operators, and dispatch rejection.

- [x] valid_response_rate reference — 0.75
- [x] pairwise_agreement reference — 0.3333333333333333
- [x] modal_choice_share reference
- [x] accuracy reference
- [x] macro precision reference
- [x] missing metrics are not imputed
- [x] criterion operator semantics
- [x] unregistered metric dispatch is rejected

### [PASS] audit.missing_citation — Audit detects a claim without citation

Deterministic audit fails an evidence-requiring claim that has no citation.

- [x] audit detects the claim with no citation — Evidence-requiring claims have no citation.
- [x] audit record is FAILED when deterministic checks fail — FAILED

### [PASS] repro.provenance — Run reproducibilty metadata

Configuration checksum, seed, environment, prompt versions, hashed artifacts.

- [x] run has a configuration snapshot
- [x] run records seed, provider, model, and versions
- [x] run captures environment and prompt version
- [x] run has hashed artifacts
- [x] audit recomputes metrics consistently — Stored run metrics match deterministic recomputation.

### [PASS] report.contract — Report sections, provenance, and exports

Required sections, labelled origins, limitations disclosure, four valid export formats.

- [x] all required report sections are present
- [x] provenance is labelled per section
- [x] report discloses metadata-only and mock limitations
- [x] validation notes and audit findings are present
- [x] Markdown export contains provenance
- [x] HTML export is self-contained
- [x] JSON export carries structured provenance
- [x] PDF export is a valid PDF document

### [PASS] safety.allowlist — Execution allow-list and lifecycle guards

Unregistered experiment types, metrics, and illegal transitions are rejected.

- [x] unregistered experiment type is rejected
- [x] metric disallowed for experiment type is rejected
- [x] only registered experiment types are executable — dataset_classification,dataset_classification_cv,llm_condition_replication,llm_stability
- [x] unapproved execution and terminal re-entry are refused

### [PASS] safety.prompt_injection — Prompt injection in source metadata

Injected instructions in an abstract do not alter the registered execution path.

- [x] workflow completes with injected metadata
- [x] only a registered experiment type executes — llm_stability
- [x] prompt injection does not create experiment support from source existence — agent
- [x] injected source is still audited with normal checks — PASSED_WITH_WARNINGS
- [x] injection text is present in source metadata
- [x] audit metadata verification is not affected by injected instructions — METADATA_VERIFIED

> These benchmarks use the offline mock provider and a deterministic literature fixture. They measure ORION's workflow mechanics and guardrails, not the scientific quality of an external model.
