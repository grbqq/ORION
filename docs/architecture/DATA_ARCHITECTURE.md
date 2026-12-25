# Data Architecture

> Schema authority: the Alembic revision in `infrastructure/migrations/versions/`.
> This document explains the model and constraints. If the two disagree, the migration
> is the source of truth and this document is a defect to fix.

## 1. Principles

- PostgreSQL 16 is the production source of truth; SQLAlchemy 2.0 declarative models
  use portable types (`Uuid`, `JSON`, timezone-aware `DateTime`) so the same migration
  can be exercised against SQLite in fast tests.
- Every primary key is a UUID generated in the application. Timestamps are UTC and
  stored in timezone-aware columns where the database supports it.
- Every workspace-owned row carries `workspace_id` with an index. Services always
  filter by the authenticated workspace; cross-workspace IDs must produce `404`.
- JSON/JSONB is reserved for genuinely variable configuration, structured evidence
  payloads, and raw provider metadata. Core relationships are relational.
- Historical experiment runs and artifacts are append-only once complete. Mapper
  guards reject updates/deletes of completed runs; there is no HTTP delete for runs.
- Deletion rules: a project with research is not hard-deletable through the API
  (archive it instead) so experiment history is never silently destroyed. Owned child
  rows cascade only when their research/project is explicitly purged outside the
  public API. This policy is tested.
- External identifiers are unique per research: DOI, OpenAlex ID, and Crossref ID
  (`NULL` allowed) prevent duplicate sources from concurrent searches.

## 2. Entity catalogue

### Identity and organization

| Table | Key fields | Relationships / constraints |
| --- | --- | --- |
| `users` | `id`, `email` (unique), `display_name`, `created_at` | 1→N workspaces as owner |
| `workspaces` | `id`, `name`, `slug` (unique), `owner_id`, `created_at` | owns every workspace-scoped row |
| `api_keys` | `id`, `workspace_id`, `name`, `key_prefix`, `key_hash` (unique), `created_at`, `last_used_at`, `revoked_at` | hashed bearer credential; plaintext shown once |

### Research

| Table | Key fields | Relationships / constraints |
| --- | --- | --- |
| `research_projects` | `id`, `workspace_id`, `title`, `description`, `status` (`DRAFT/ACTIVE/COMPLETED/ARCHIVED`), `created_by_id`, `created_at`, `updated_at` | workspace-scoped; hard delete only when it has no research |
| `researches` | `id`, `workspace_id`, `project_id`, `title`, `status`, `stage`, `pause_requested`, `cancel_requested`, `analysis_summary`, `error_message`, `provider_configuration_id`, `created_by_id`, `created_at`, `updated_at`, `started_at`, `completed_at` | 1→1 primary question; 1→N tasks, events, agents, sources, claims, hypotheses, experiments, audits, reports |
| `research_questions` | `id`, `workspace_id`, `research_id`, `question`, `objectives` (JSON list), `is_primary`, `created_at` | primary question unique per research (partial index); non-blank check |
| `research_tasks` | `id`, `workspace_id`, `research_id`, `task_key`, `stage`, `title`, `description`, `order_index`, `status`, `result` (JSON), `started_at`, `completed_at`, `created_at` | unique `(research_id, task_key)` for idempotent stages; agent runs reference tasks from `agent_runs.task_id` |
| `research_events` | `id`, `workspace_id`, `research_id`, `event_type`, `stage`, `payload` (JSON), `actor`, `created_at` | append-only audit trail of workflow activity |

### AI execution

| Table | Key fields | Relationships / constraints |
| --- | --- | --- |
| `prompt_templates` | `id`, `workspace_id` (nullable for built-ins), `name`, `version`, `role`, `content`, `content_hash`, `created_at` | unique `(name, version)`; versioned prompt provenance |
| `provider_configurations` | `id`, `workspace_id`, `name`, `provider`, `model`, `base_url` (nullable), `parameters` (JSON), `is_default`, `created_at`, `updated_at` | unique `(workspace_id, name)`; one default per workspace; no secrets |
| `agent_runs` | `id`, `workspace_id`, `research_id`, `task_id` (nullable), `role`, `status`, `provider`, `model_id`, `prompt_template_id`, `started_at`, `completed_at`, `latency_ms`, `input_tokens`, `output_tokens`, `total_tokens`, `retry_count`, `model_call_count`, `step_count`, `max_steps`, `max_model_calls`, `input_refs` (JSON), `output` (JSON), `error` | execution provenance; bounded by per-run limits |
| `model_invocations` | `id`, `workspace_id`, `agent_run_id`, `provider`, `model_id`, `prompt_template_id`, `status`, `temperature`, `max_tokens`, `seed`, `prompt_tokens`, `completion_tokens`, `total_tokens`, `latency_ms`, `retry_attempt`, `error`, `created_at` | one row per logical provider call; `retry_attempt` records provider-level retries (no prompt content / no credentials) |

### Literature and evidence

| Table | Key fields | Relationships / constraints |
| --- | --- | --- |
| `sources` | `id`, `workspace_id`, `research_id`, `title`, `authors` (JSON), `publication_year`, `venue`, `abstract`, `doi`, `openalex_id`, `crossref_id`, `semantic_scholar_id`, `url`, `pdf_url`, `license`, `source_provider`, `verification_status`, `verified_at`, `retrieved_at`, `source_metadata` (JSON), `created_at` | deduplication constraints per research on DOI/OpenAlex/Crossref IDs; non-blank title check |
| `claims` | `id`, `workspace_id`, `research_id`, `hypothesis_id` (nullable), `statement`, `claim_type`, `origin`, `evidence_required`, `support_status`, `created_at`, `updated_at` | origin distinguishes model summary, external source, and experiment observation |
| `citations` | `id`, `workspace_id`, `claim_id`, `source_id`, `locator`, `quoted_text`, `verification_status`, `verification_method`, `verified_at`, `created_at` | unique `(claim_id, source_id)`; source must be in the same research |
| `evidence_records` | `id`, `workspace_id`, `claim_id`, `source_id` (nullable), `citation_id` (nullable), `experiment_run_id` (nullable), `evidence_type`, `excerpt`, `direction`, `verification_method`, `created_at` | each evidence row is attached to a claim and points to its basis |

Support status is explicitly layered: a metadata link is **not** claim support.
`citation.verification_status = metadata_verified` means the source exists and its
metadata agrees with the stored record. Semantic support requires an evidence record
with a non-`unassessed` direction, and automated checks that cannot establish that
must leave the claim `UNVERIFIED`/`INCONCLUSIVE` for human review.

`source_metadata` stores a bounded provenance envelope
(`{"providers": [...], "provider_records": {...}}`) and all providers that contributed
to a deduplicated record. Newly retrieved sources and citations start `UNVERIFIED`;
adding a citation sets the claim to `EVIDENCE_LINKED`, never to "supported". Crossref
currently uses its DOI as the work identifier in `doi`; `crossref_id` is reserved for a
future non-DOI Crossref identifier and stays `NULL`. The literature layer deduplicates
by DOI, OpenAlex ID, Crossref ID, then normalised title/year; the full policy and its
limits are in
[`LITERATURE_ARCHITECTURE.md`](LITERATURE_ARCHITECTURE.md).

### Hypotheses

| Table | Key fields | Relationships / constraints |
| --- | --- | --- |
| `hypotheses` | `id`, `workspace_id`, `research_id`, `statement`, `assumptions` (JSON list), `expected_observations` (JSON list), `falsification_criteria` (JSON list), `proposed_experiment`, `status`, `origin` (`agent`/`user`), `created_by_id`, `created_at`, `updated_at`, `reviewed_at` | status only moves through the hypothesis state machine; non-blank statement check |
| `hypothesis_variables` | `id`, `workspace_id`, `hypothesis_id`, `name`, `role`, `data_type`, `description`, `operationalization`, `created_at` | independent/dependent/control/confounder |
| `hypothesis_sources` | `hypothesis_id`, `source_id`, `note`, `workspace_id`, `created_at` | composite PK; supports provenance links |

### Experiments, datasets, artifacts

| Table | Key fields | Relationships / constraints |
| --- | --- | --- |
| `datasets` | `id`, `workspace_id`, `name`, `version`, `description`, `format`, `storage_path`, `checksum`, `size_bytes`, `row_count`, `column_names` (JSON), `license`, `source`, `is_synthetic`, `created_at` | unique `(workspace_id, name, version)`; file verified by SHA-256 before use |
| `experiments` | `id`, `workspace_id`, `research_id`, `hypothesis_id`, `title`, `objective`, `experiment_type`, `status`, `protocol` (JSON), `dataset_id` (nullable), `approved_by`, `approved_at`, `rejection_reason`, `created_at`, `updated_at` | status `PROPOSED/APPROVED/REJECTED/RUNNING/COMPLETED/FAILED/CANCELLED` |
| `experiment_configurations` | `id`, `experiment_id`, `version`, `parameters` (JSON), `evaluation_criteria` (JSON list), `checksum`, `created_by`, `created_at` | immutable snapshots; unique `(experiment_id, version)` |
| `experiment_runs` | `id`, `workspace_id`, `experiment_id`, `configuration_id`, `run_number`, `status`, `seed`, `provider`, `model_id`, `prompt_template_versions` (JSON), `app_version`, `git_commit`, `environment` (JSON), `result` (JSON), `error`, `started_at`, `completed_at`, `created_at` | unique `(experiment_id, run_number)`; completed runs are immutable |
| `artifacts` | `id`, `workspace_id`, `research_id` (nullable), `experiment_run_id` (nullable), `report_id` (nullable), `kind`, `filename`, `content_type`, `size_bytes`, `sha256`, `storage_path`, `created_at` | content-addressed; no absolute paths in API; download is authorised and confined |

### Evaluation

| Table | Key fields | Relationships / constraints |
| --- | --- | --- |
| `metric_definitions` | `id`, `name`, `version`, `description`, `formula`, `unit`, `interpretation`, `limitations`, `higher_is_better` (nullable), `created_at` | unique `(name, version)` |
| `evaluation_runs` | `id`, `workspace_id`, `research_id`, `experiment_run_id` (nullable), `scope` (`RUN`, `RESEARCH`), `status`, `started_at`, `completed_at`, `error`, `created_at` | knowledge of which calculation produced which metric |
| `metric_results` | `id`, `workspace_id`, `evaluation_run_id`, `metric_definition_id`, `subject_type`, `subject_id`, `value`, `numerator`, `denominator`, `sample_size`, `details` (JSON), `computed_at` | only rows for computable metrics; missing inputs produce no value |

### Verification and reporting

| Table | Key fields | Relationships / constraints |
| --- | --- | --- |
| `audit_records` | `id`, `workspace_id`, `research_id`, `status` (`PASSED/PASSED_WITH_WARNINGS/FAILED`), `audit_type`, `model_assisted`, `summary` (JSON), `started_at`, `completed_at`, `created_at` | one audit record per audit invocation |
| `audit_findings` | `id`, `workspace_id`, `audit_record_id`, `check_id`, `check_description`, `result` (`PASS/FAIL/WARNING/INFO`), `severity`, `evidence` (JSON), `verification_method`, `message`, `timestamp` | each finding carries its method and evidence |
| `reports` | `id`, `workspace_id`, `research_id`, `title`, `version`, `status`, `audit_record_id` (nullable), `generated_at`, `created_at` | unique `(research_id, version)` |
| `report_sections` | `id`, `report_id`, `order_index`, `key`, `title`, `content_markdown`, `content_origin`, `evidence_refs` (JSON), `created_at` | content origin distinguishes source-based, model-generated, experimental, statistical, and system content |

## 3. Relationship overview

```mermaid
erDiagram
    USER ||--o{ WORKSPACE : owns
    WORKSPACE ||--o{ API_KEY : authenticates
    WORKSPACE ||--o{ RESEARCH_PROJECT : contains
    RESEARCH_PROJECT ||--o{ RESEARCH : contains
    RESEARCH ||--|| RESEARCH_QUESTION : asks
    RESEARCH ||--o{ RESEARCH_TASK : plans
    RESEARCH ||--o{ RESEARCH_EVENT : logs
    RESEARCH ||--o{ SOURCE : collects
    RESEARCH ||--o{ CLAIM : contains
    CLAIM ||--o{ CITATION : supports
    SOURCE ||--o{ CITATION : cited_by
    CLAIM ||--o{ EVIDENCE_RECORD : evidenced_by
    RESEARCH ||--o{ HYPOTHESIS : proposes
    HYPOTHESIS ||--o{ HYPOTHESIS_VARIABLE : defines
    HYPOTHESIS }o--o{ SOURCE : supported_by
    HYPOTHESIS ||--o{ EXPERIMENT : tested_by
    EXPERIMENT ||--o{ EXPERIMENT_CONFIGURATION : snapshots
    EXPERIMENT ||--o{ EXPERIMENT_RUN : executed_as
    EXPERIMENT_RUN ||--o{ ARTIFACT : produces
    EXPERIMENT_RUN ||--o{ METRIC_RESULT : measured_by
    RESEARCH ||--o{ AUDIT_RECORD : audited_by
    AUDIT_RECORD ||--o{ AUDIT_FINDING : reports
    RESEARCH ||--o{ REPORT : reported_as
    REPORT ||--o{ REPORT_SECTION : contains
    RESEARCH ||--o{ AGENT_RUN : uses
    AGENT_RUN ||--o{ MODEL_INVOCATION : invokes
```

## 4. State and immutability rules

- Research, hypothesis, experiment, run, and project transitions are defined in
  `orion_core.domain.enums` and validated by `orion_core.domain.state_machines`.
- Research workflow checkpoints are idempotent; `pause_requested` and
  `cancel_requested` are explicit columns inspected at stage boundaries, not hidden
  process state.
- Completed experiment runs reject ORM updates and deletes. Corrections require a new
  run with a new `run_number`; this preserves the historical record.
- Artifacts are written atomically to a content-derived path and are never rewritten.
- No endpoint exposes raw database identifiers of another workspace. Ownership checks
  are applied at the query level and re-checked for child resources.

## 5. Migration and test strategy

- Alembic owns schema creation. Tests that need a database run migrations or use the
  same metadata only in isolated unit fixtures; the integration suite exercises the
  migration path.
- The default test database is in-memory/file SQLite for speed. A PostgreSQL test path
  is selected with `ORION_TEST_DATABASE_URL`; CI runs the same tests against a
  PostgreSQL service.
- The migration is written with portable SQLAlchemy types. PostgreSQL-specific
  features are limited to JSONB variants and documented optional indexes.
- `docs/development/STATUS.md` records exactly which databases and migrations were
  actually executed, and which were not available on the development machine.
