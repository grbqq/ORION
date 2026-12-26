# Experiment Architecture

> Status: target architecture for the controlled experiment engine. Implementation
> status is tracked in [`docs/development/STATUS.md`](../development/STATUS.md).

## 1. Safety boundary

**ORION never executes arbitrary AI-generated code on the host.** This includes code
in an experiment protocol, a "custom script", a notebook, or a shell command embedded
in a prompt response.

The initial release only runs experiment types that are:

1. explicitly implemented in this repository;
2. registered in the `ExperimentRegistry`;
3. validated against a strict Pydantic parameter schema;
4. executed by trusted Python code with bounded inputs and time.

The model may only pick a registered type and fill validated parameters. Unknown
types and extra fields are rejected during structured-output validation and again by
the registry before execution.

Docker is not used as an arbitrary-code sandbox, and this document makes no claim
that ordinary Docker usage is a sufficient security boundary. A future arbitrary-code
capability would require a separately designed, threat-modelled and independently
tested isolation boundary (resource limits, restricted filesystem, no unrestricted
network, explicit user approval) before any code path is enabled.

## 2. Lifecycle

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> APPROVED: human approval
    PROPOSED --> REJECTED: human rejection
    APPROVED --> RUNNING: run started
    RUNNING --> COMPLETED: successful result
    RUNNING --> FAILED: execution error
    RUNNING --> CANCELLED: cancellation
    COMPLETED --> [*]
    FAILED --> [*]
    REJECTED --> [*]
    CANCELLED --> [*]
```

- Only `APPROVED` experiments can be run. A run on a `PROPOSED` experiment returns
  `409`.
- Approval is an explicit HTTP action. It records approver and timestamp.
- Each experiment has at least one immutable `ExperimentConfiguration` snapshot with
  parameters, evaluation criteria, and a SHA-256 checksum. A run references the
  configuration it used.
- If an experiment is rejected, the hypothesis may be `REJECTED` only when all its
  experiments are rejected; otherwise it stays pending/ready.
- Re-running a completed experiment creates a new `ExperimentRun` with a new
  `run_number`; it never overwrites the previous result.
- Completed runs are immutable at the ORM layer. Corrections are new runs, and code
  changes are new application versions.

## 3. Registered experiment types (0.2.0)

### 3.1 `llm_stability` — repeated decision stability

**Purpose:** measure how stable a model's structured answer is to the same
multiple-choice question across repeated calls. This directly probes the
reproducibility of model-mediated research steps.

**Inputs (validated):**

| Parameter | Constraint | Notes |
| --- | --- | --- |
| `question` | 10–2,000 characters | Prompt asking for one choice |
| `choices` | 2–8 unique short labels | The model must return one |
| `repetitions` | 2–20 | Each repetition is a separate provider call |
| `temperature` | 0.0–1.0, default 0.0 | Recorded; provider may be nondeterministic anyway |
| `max_tokens` | 32–512, default 200 | Per call |

**Execution:** for each repetition, call the configured provider with a strict JSON
schema `{ "choice": <one of choices> }`, a fixed prompt template, and a recorded seed
(0, 1, …). A provider call is not retried into the measured sample silently; each
attempt and its failure are recorded. Invalid JSON or a choice outside the list is an
invalid sample, not a silently repaired one.

**Metrics (computed only when valid attempts exist):**

- `valid_response_rate` = valid samples / attempted samples. Denominator includes
  provider/parse failures and is recorded.
- `pairwise_agreement` = unordered pairs of valid samples with the same choice /
  all unordered pairs of valid samples.
- `modal_choice_share` = largest choice count / valid samples.
- `mean_latency_ms`, `total_tokens` when usage is reported.

**Interpretation limits:** agreement across samples is not correctness, truth, or
scientific validity. A model can be consistently wrong. Low temperature reduces but
does not guarantee determinism. Provider-side nondeterminism and silent version
changes cannot be excluded.

**Reproducibility record:** provider, model ID, generation parameters, prompt template
name/version/hash, app version, Git commit, Python/platform, timestamps, seed values,
per-sample latency/usage, raw labels, and error codes.

### 3.2 `dataset_classification` — seeded supervised benchmark

**Purpose:** provide a controlled, ground-truthed statistical evaluation path using a
registered dataset. It demonstrates that experiments run against explicit data,
splits, and metrics rather than invented numbers.

**Inputs (validated):**

| Parameter | Constraint | Notes |
| --- | --- | --- |
| `dataset_id` (from experiment dataset) | registered in the same workspace | file path comes from DB, never from model |
| `target_column` | exists in dataset | categorical label |
| `feature_columns` | 1–50 columns, numeric; defaults to all other numeric columns | no target leakage |
| `test_fraction` | 0.1–0.5 | held-out test split |
| `seed` | integer, default 42 | deterministic split and model |
| `max_iter` | 100–5,000, default 500 | logistic regression solver budget |
| `max_rows` | 100–50,000 | hard cap; refuse larger datasets in the initial release |

**Execution:** load CSV only from the workspace dataset root; verify SHA-256 against
the dataset record; validate types and class counts; create a stratified train/test
split when feasible; standardise features inside a pipeline fitted only on training
data; fit `LogisticRegression` with a fixed seed; predict held-out rows. The test
split is the only source of reported metrics.

**Metrics:**

- `accuracy`
- `precision_macro`, `recall_macro`, `f1_macro` (macro averaging; explicitly stated)
- `test_sample_size`, class support in `details`.

**Limitations:** results apply only to the registered dataset and split, not to
generalisation. A model trained on a small synthetic example dataset cannot support
claims about real-world domains. Macro precision is undefined if a class is never
predicted and is reported as a metric only when computable. No code or hyperparameter
search is performed automatically; configuration is fixed before execution.

### 3.3 `llm_condition_replication` — prompt-frame / temperature replication

**Purpose:** check whether a model's choice depends on framing and sampling settings by
running a grid of prompt variants × temperatures with within-condition repetitions.

**Inputs (validated):** a question, 2–8 unique choices, 2–4 unique prompt variants,
1–3 temperatures, 2–10 repetitions per condition, and a token limit. The total calls
(prompt variants × temperatures × repetitions) are capped at 60. Every condition uses
the same registered experiment and human approval.

**Outputs and metrics:** valid response rate, within-condition agreement,
between-condition agreement, and condition-majority consensus. Every sample records
provider/model, requested seed, latency, token usage, validity, and any invalid-choice
error. Metrics carry Wilson/bootstrap confidence intervals with declared resamples,
confidence level, and deterministic seed. Missing/invalid answers are recorded, never
repaired.

### 3.4 `dataset_classification_cv` — repeated stratified cross-validation

**Purpose:** replace a single train/test split with repeated stratified k-fold evaluation.

**Inputs (validated):** a registered dataset, target/feature columns, 3–10 folds, 2–3
unique seeds, iteration/row caps, bootstrap resamples, and confidence level. Each class
must have at least the requested number of rows.

**Outputs and metrics:** out-of-fold predictions for every seed (with a `seed` column in
the predictions artifact), per-fold and per-seed metrics over a shared label universe,
mean pooled out-of-fold metrics, and deterministic percentile bootstrap CIs. The
model remains `standard_scaler+logistic_regression`; no model-generated code runs.

**Metric versioning:** `valid_response_rate`, `pairwise_agreement`,
`modal_choice_share`, `accuracy`, `precision_macro`, `recall_macro`, and `f1_macro` have
v2 definitions with interval details; prior v1 rows and recorded results remain. New
condition metrics start at v1. Definitions are inserted lazily by
`ensure_metric_definitions`.

## 4. Datasets

- A dataset is a workspace-scoped record with name, version, format, checksum, row
  count, columns, license, source, and a stored file.
- Files are written/read only through the artifact/dataset storage layer under a
  configured root. Absolute paths are never accepted from API clients or model output.
- Checksums are verified at execution time. A mismatch fails the experiment.
- Example datasets under `datasets/examples/` are explicitly synthetic and documented
  as such. They are for demonstration and tests, not evidence for scientific claims.
- Dataset registration uses a local file path or uploaded bytes through the API; if a
  path is accepted, it is resolved against the configured data root and must remain
  inside it. The initial release does not download arbitrary URLs as datasets.

## 5. Artifacts and logs

Each run writes a JSON result (validated), a JSONL/text execution log, and, for
dataset experiments, optionally a predictions CSV. Artifacts are content-addressed
under the storage root, with SHA-256, size, content type, and an authorised download
endpoint. The API never returns an absolute storage path.

## 6. Reproducibility metadata

Every run records, when available:

- ORION application version and Git commit;
- provider and model ID (for model-based experiments);
- generation parameters and seed;
- prompt template name/version/content hash;
- dataset ID, version, SHA-256, row count;
- configuration snapshot/checksum and evaluation criteria;
- Python version, platform, and package versions needed for the experiment;
- UTC start/completion timestamps;
- output artifacts and their checksums;
- safe error records.

The record explicitly does **not** claim deterministic outcomes for external model
providers. For `dataset_classification`, determinism depends on library versions and
platform numerics, which are recorded.

## 7. Resource limits

- 16 GiB RAM target; experiments are CPU-only and bounded.
- Dataset row cap and feature cap as above; CSV file size cap (default 10 MiB).
- Repetition cap for provider calls; provider HTTP timeout; overall run deadline.
- No GPU, no training of large models, no arbitrary network calls from experiment
  runners.
- Experiment execution is sequential by default. Concurrency must be added only with
  explicit resource analysis.

## 8. Testing requirements

- Registry rejection of unknown types and malformed parameters.
- Approval gate: proposed experiment cannot run; unapproved dataset access fails.
- Deterministic classification reference test with a fixed synthetic dataset and
  hand-checked metrics (at least accuracy on a separable fixture).
- Stability metric unit tests with hand-computed agreement values.
- Missing ground truth / missing metric inputs produce no metric row.
- Dataset checksum mismatch and path traversal attempts fail safely.
- Completed run cannot be updated or deleted through the ORM.
- `llm_stability` and `llm_condition_replication` use scripted/mock providers in tests and
  never need internet; condition replication enforces the 60-call cap.
- Cross-validation tests cover repeated seeds, out-of-fold coverage, deterministic CIs,
  and labels shared across folds.
- Security scan: no `eval`, `exec`, `pickle`, or subprocess usage in experiment
  execution paths.
