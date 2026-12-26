/**
 * ORION API contracts.
 *
 * These types mirror the FastAPI/Pydantic schemas served under `/api/v1`.
 * Implemented endpoints are documented in docs/api/API_REFERENCE.md; planned
 * endpoints follow the same conventions and are handled defensively by the UI
 * when a connected API does not expose them yet.
 *
 * Server enums are serialized as upper-case strings; the string-literal unions
 * below mirror `orion_core.domain.enums`.
 */

export type ISODateString = string;

/* ------------------------------------------------------------------ */
/* Transport envelopes                                                 */
/* ------------------------------------------------------------------ */

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id: string;
    details?: Record<string, unknown> | null;
  };
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

/* ------------------------------------------------------------------ */
/* Operations & workspace                                              */
/* ------------------------------------------------------------------ */

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp: ISODateString;
}

export interface WorkspaceRead {
  id: string;
  name: string;
  slug: string;
  owner_email: string | null;
  api_key_name: string | null;
  api_key_prefix: string | null;
  research_count: number;
  project_count: number;
  created_at: ISODateString;
}

/* ------------------------------------------------------------------ */
/* Enumerations                                                        */
/* ------------------------------------------------------------------ */

export type ProjectStatus = 'DRAFT' | 'ACTIVE' | 'COMPLETED' | 'ARCHIVED';

export type ResearchStatus =
  | 'DRAFT'
  | 'PLANNED'
  | 'RUNNING'
  | 'REVIEWING'
  | 'PAUSED'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED';

export type ResearchStage =
  | 'CREATED'
  | 'PLANNING'
  | 'LITERATURE_SEARCH'
  | 'LITERATURE_ANALYSIS'
  | 'HYPOTHESES'
  | 'EXPERIMENT_DESIGN'
  | 'AWAITING_APPROVAL'
  | 'EXPERIMENT_EXECUTION'
  | 'EVALUATION'
  | 'ANALYSIS'
  | 'AUDIT'
  | 'REPORTING'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED'
  | 'PAUSED';

export type TaskStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'SKIPPED';

export type SourceVerificationStatus = 'UNVERIFIED' | 'METADATA_VERIFIED' | 'INVALID';

export type CitationVerificationStatus =
  | 'UNVERIFIED'
  | 'METADATA_VERIFIED'
  | 'METADATA_MISMATCH'
  | 'INVALID';

export type ClaimType = 'FINDING' | 'BACKGROUND' | 'METHOD' | 'LIMITATION' | 'CONCLUSION';

export type ClaimOrigin =
  | 'EXTERNAL_SOURCE'
  | 'MODEL_GENERATED'
  | 'EXPERIMENT_OBSERVATION'
  | 'SYSTEM';

export type ClaimSupportStatus =
  | 'UNVERIFIED'
  | 'EVIDENCE_LINKED'
  | 'SUPPORTED_BY_EXPERIMENT'
  | 'REFUTED_BY_EXPERIMENT'
  | 'INCONCLUSIVE';

export type VerificationMethod =
  | 'DETERMINISTIC'
  | 'METADATA_LOOKUP'
  | 'MODEL_REVIEW'
  | 'HUMAN_REVIEW';

export type EvidenceDirection = 'SUPPORTS' | 'CONTRADICTS' | 'NEUTRAL' | 'UNASSESSED';

export type EvidenceType =
  | 'METADATA'
  | 'ABSTRACT_EXCERPT'
  | 'EXPERIMENT_RESULT'
  | 'MODEL_REVIEW';

export type HypothesisStatus =
  | 'PROPOSED'
  | 'REVIEWED'
  | 'READY_FOR_TESTING'
  | 'TESTING'
  | 'SUPPORTED'
  | 'NOT_SUPPORTED'
  | 'INCONCLUSIVE'
  | 'REJECTED';

export type VariableRole = 'INDEPENDENT' | 'DEPENDENT' | 'CONTROL' | 'CONFOUNDER';

export type ExperimentStatus =
  | 'PROPOSED'
  | 'APPROVED'
  | 'REJECTED'
  | 'RUNNING'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED';

export type ExperimentRunStatus = 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';

export type AuditResult = 'PASS' | 'FAIL' | 'WARNING' | 'INFO';

export type AuditSeverity = 'INFO' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export type AuditStatus = 'PASSED' | 'PASSED_WITH_WARNINGS' | 'FAILED';

export type ReportStatus = 'DRAFT' | 'FINAL' | 'FAILED';

export type ContentOrigin =
  | 'SOURCE_BASED'
  | 'MODEL_GENERATED'
  | 'EXPERIMENT_OBSERVED'
  | 'STATISTICAL_RESULT'
  | 'SYSTEM_GENERATED'
  | 'MIXED';

export type KnowledgeNodeType =
  | 'RESEARCH_QUESTION'
  | 'HYPOTHESIS'
  | 'SOURCE'
  | 'CLAIM'
  | 'EXPERIMENT'
  | 'RESULT'
  | 'CONCLUSION'
  | 'DATASET';

export type ProviderId = 'deepseek' | 'mock';

/* ------------------------------------------------------------------ */
/* Projects & research                                                 */
/* ------------------------------------------------------------------ */

export interface ProjectRead {
  id: string;
  title: string;
  description: string | null;
  status: ProjectStatus;
  created_at: ISODateString;
  updated_at: ISODateString;
  research_count: number;
}

export interface ProjectCreate {
  title: string;
  description?: string | null;
}

export interface ProjectUpdate {
  title?: string;
  description?: string | null;
  status?: ProjectStatus;
}

export interface ResearchRead {
  id: string;
  project_id: string;
  title: string;
  status: ResearchStatus;
  stage: ResearchStage;
  question: string;
  objectives: string[];
  pause_requested: boolean;
  cancel_requested: boolean;
  analysis_summary: string | null;
  error_message: string | null;
  provider_configuration_id: string | null;
  created_at: ISODateString;
  updated_at: ISODateString;
  started_at: ISODateString | null;
  completed_at: ISODateString | null;
}

export interface ResearchCreate {
  title?: string;
  question: string;
  objectives?: string[];
}

export interface ResearchTaskRead {
  id: string;
  task_key: string;
  stage: ResearchStage;
  title: string;
  description: string | null;
  order_index: number;
  status: TaskStatus;
  result: Record<string, unknown> | null;
  started_at: ISODateString | null;
  completed_at: ISODateString | null;
  created_at: ISODateString;
}

export interface ResearchEventRead {
  id: string;
  event_type: string;
  stage: string | null;
  actor: string;
  payload: Record<string, unknown> | null;
  created_at: ISODateString;
}

/**
 * SSE `research_event` payload from `GET /research/{id}/events/stream`: the
 * same fields as ResearchEventRead plus the research id. The REST timeline
 * omits `research_id`.
 */
export interface ResearchStreamEvent extends ResearchEventRead {
  research_id?: string;
}

export type WorkflowPhase = 'initial' | 'continue';

export type WorkflowJobStatus = 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED';

/** Durable workflow job record from `GET /research/{id}/jobs` (WorkflowJobRead). */
export interface WorkflowJobRead {
  id: string;
  research_id: string;
  phase: WorkflowPhase;
  status: WorkflowJobStatus;
  attempts: number;
  max_attempts: number;
  available_at: ISODateString;
  started_at: ISODateString | null;
  completed_at: ISODateString | null;
  lease_expires_at: ISODateString | null;
  worker_id: string | null;
  last_error: string | null;
  created_at: ISODateString;
  updated_at: ISODateString;
}

/* ------------------------------------------------------------------ */
/* Literature, claims, evidence                                        */
/* ------------------------------------------------------------------ */

export interface Author {
  name: string;
  orcid?: string | null;
}

export interface SourceRead {
  id: string;
  research_id: string;
  title: string;
  authors: Author[];
  publication_year: number | null;
  venue: string | null;
  abstract: string | null;
  doi: string | null;
  openalex_id: string | null;
  crossref_id: string | null;
  semantic_scholar_id: string | null;
  url: string | null;
  pdf_url: string | null;
  license: string | null;
  source_provider: string;
  verification_status: SourceVerificationStatus;
  verified_at: ISODateString | null;
  retrieved_at: ISODateString;
  source_metadata: Record<string, unknown>;
  created_at: ISODateString;
}

export interface SourceCitationRead {
  citation_id: string;
  claim_id: string;
  claim_statement: string;
  claim_origin: ClaimOrigin;
  claim_support_status: ClaimSupportStatus;
  citation_verification_status: CitationVerificationStatus;
  locator: string | null;
  verified_at: ISODateString | null;
  created_at: ISODateString;
}

export interface SourceDetail extends SourceRead {
  citations: SourceCitationRead[];
}

export interface ProviderFailure {
  provider: string;
  code: string;
  message: string;
}

export interface SourceSearchRequest {
  query: string;
  limit?: number;
  providers?: Array<'openalex' | 'crossref'>;
  year_from?: number | null;
  year_to?: number | null;
}

export interface SourceSearchResponse {
  query: string;
  providers_requested: string[];
  providers_succeeded: string[];
  providers_failed: ProviderFailure[];
  warnings: string[];
  cache_hits: number;
  new_sources: number;
  existing_sources: number;
  provider_totals: Record<string, number | null>;
  items: SourceRead[];
}

export interface ClaimRead {
  id: string;
  research_id: string;
  hypothesis_id: string | null;
  statement: string;
  claim_type: ClaimType;
  origin: ClaimOrigin;
  evidence_required: boolean;
  support_status: ClaimSupportStatus;
  citation_count: number;
  evidence_count: number;
  created_at: ISODateString;
  updated_at: ISODateString;
}

export interface CitationRead {
  id: string;
  source_id: string;
  source_title: string;
  source_verification_status: SourceVerificationStatus;
  locator: string | null;
  quoted_text: string | null;
  verification_status: CitationVerificationStatus;
  verification_method: VerificationMethod | null;
  verified_at: ISODateString | null;
  created_at: ISODateString;
}

export interface EvidenceRead {
  id: string;
  source_id: string | null;
  citation_id: string | null;
  experiment_run_id: string | null;
  evidence_type: EvidenceType;
  excerpt: string | null;
  direction: EvidenceDirection;
  verification_method: VerificationMethod;
  created_at: ISODateString;
}

export interface ClaimDetail extends ClaimRead {
  citations: CitationRead[];
  evidence: EvidenceRead[];
}

/* ----------------------- Evidence verification 2.0 ---------------------- */

export type SupportVerdict = 'SUPPORTS' | 'CONTRADICTS' | 'INCONCLUSIVE';

export type SupportReviewStatus = 'PROPOSED' | 'ACCEPTED' | 'REJECTED' | 'SUPERSEDED';

/** Source-level support assessment proposed by the evidence verifier, then human-reviewed. */
export interface SupportAssessmentRead {
  id: string;
  research_id: string;
  claim_id: string;
  citation_id: string | null;
  source_id: string | null;
  agent_run_id: string | null;
  verdict: SupportVerdict;
  /** 0..1, or null when the verifier did not provide one. */
  confidence: number | null;
  rationale: string;
  excerpt: string | null;
  /** True only when the excerpt occurs verbatim in the supplied source text. */
  excerpt_verified: boolean | null;
  review_status: SupportReviewStatus;
  verification_method: VerificationMethod;
  provider: string | null;
  model_id: string | null;
  reviewer_id: string | null;
  reviewed_at: ISODateString | null;
  review_note: string | null;
  created_at: ISODateString;
  updated_at: ISODateString;
}

/** Response of POST /claims/{id}/evidence-verification (201). */
export interface EvidenceVerificationResult {
  claim_id: string;
  agent_run_id: string;
  summary: string;
  assessments: SupportAssessmentRead[];
}

export interface SupportAssessmentReviewRequest {
  decision: 'ACCEPT' | 'REJECT';
  note?: string | null;
}

/* ------------------------------------------------------------------ */
/* Hypotheses                                                          */
/* ------------------------------------------------------------------ */

export interface HypothesisVariableRead {
  id: string;
  name: string;
  role: VariableRole;
  data_type: string | null;
  description: string | null;
  operationalization: string | null;
}

export interface HypothesisVariableInput {
  name: string;
  role: VariableRole;
  data_type?: string | null;
  description?: string | null;
  operationalization?: string | null;
}

export interface HypothesisSupportingSource {
  id: string;
  title: string;
  doi: string | null;
  url: string | null;
  publication_year: number | null;
  verification_status: SourceVerificationStatus;
}

export interface HypothesisRead {
  id: string;
  research_id: string;
  statement: string;
  assumptions: string[];
  expected_observations: string[];
  falsification_criteria: string[];
  proposed_experiment: string | null;
  status: HypothesisStatus;
  origin: string;
  variables: HypothesisVariableRead[];
  supporting_sources: HypothesisSupportingSource[];
  experiment_count: number;
  created_at: ISODateString;
  updated_at: ISODateString;
  reviewed_at: ISODateString | null;
}

export interface HypothesisCreate {
  statement: string;
  assumptions: string[];
  expected_observations: string[];
  falsification_criteria: string[];
  proposed_experiment?: string | null;
  variables: HypothesisVariableInput[];
  source_ids: string[];
}

/* ------------------------------------------------------------------ */
/* Experiments                                                         */
/* ------------------------------------------------------------------ */

export interface EvaluationCriterion {
  metric: string;
  operator: string;
  threshold: number | string;
  description?: string | null;
  [key: string]: unknown;
}

export interface ExperimentProtocol {
  design?: string | null;
  variables?: unknown[] | null;
  controls?: unknown[] | null;
  evaluation_criteria?: EvaluationCriterion[] | null;
  limitations?: string[] | null;
  [key: string]: unknown;
}

export interface ExperimentConfigurationRead {
  id: string;
  version: number;
  parameters: Record<string, unknown> | null;
  evaluation_criteria: EvaluationCriterion[] | null;
  checksum: string | null;
  created_at: ISODateString;
}

export interface ArtifactRead {
  id: string;
  kind: string;
  filename: string;
  content_type: string;
  size_bytes: number | null;
  sha256: string | null;
  created_at: ISODateString;
}

export interface ExperimentRead {
  id: string;
  research_id: string;
  hypothesis_id: string;
  title: string;
  objective: string;
  experiment_type: string;
  status: ExperimentStatus;
  protocol: ExperimentProtocol | null;
  dataset_id: string | null;
  configuration: ExperimentConfigurationRead | null;
  approved_by_id: string | null;
  approved_at: ISODateString | null;
  rejection_reason: string | null;
  run_count: number;
  created_at: ISODateString;
  updated_at: ISODateString;
}

export interface ExperimentRunRead {
  id: string;
  experiment_id: string;
  configuration_id: string | null;
  run_number: number;
  status: ExperimentRunStatus;
  seed: number | null;
  provider: string | null;
  model_id: string | null;
  prompt_template_versions: Record<string, unknown> | null;
  app_version: string | null;
  git_commit: string | null;
  environment: Record<string, unknown> | null;
  result: unknown;
  error: string | null;
  started_at: ISODateString | null;
  completed_at: ISODateString | null;
  created_at: ISODateString;
  artifacts: ArtifactRead[];
}

export interface MetricItem {
  name: string;
  version: number;
  value: number;
  numerator: number | null;
  denominator: number | null;
  sample_size: number | null;
  unit: string;
  higher_is_better: boolean | null;
  interpretation: string;
  limitations: string;
  details: Record<string, unknown>;
}

/** `GET /runs/{id}/metrics` — mirrors orion_evaluation.schemas.RunMetricsResponse. */
export interface MetricsResponse {
  run_id: string;
  evaluation_run_id: string | null;
  computed: boolean;
  items: MetricItem[];
}

/* ------------------------------------------------------------------ */
/* Audits                                                              */
/* ------------------------------------------------------------------ */

export interface AuditFindingRead {
  id: string;
  check_id: string;
  check_description: string;
  result: AuditResult;
  severity: AuditSeverity;
  evidence: unknown;
  verification_method: VerificationMethod;
  message: string;
  timestamp: ISODateString;
}

export interface AuditRecordRead {
  id: string;
  research_id: string;
  status: AuditStatus;
  audit_type: string;
  model_assisted: boolean;
  /** Structured summary produced by the auditor (shape varies by audit type). */
  summary: Record<string, unknown> | null;
  started_at: ISODateString | null;
  completed_at: ISODateString | null;
  created_at: ISODateString;
  findings: AuditFindingRead[];
}

/* ------------------------------------------------------------------ */
/* Reports                                                             */
/* ------------------------------------------------------------------ */

export interface ReportSectionRead {
  id: string;
  order_index: number;
  key: string;
  title: string;
  content_markdown: string;
  content_origin: ContentOrigin;
  evidence_refs: unknown[] | null;
  created_at: ISODateString;
}

export interface ReportRead {
  id: string;
  research_id: string;
  title: string;
  version: number;
  status: ReportStatus;
  audit_record_id: string | null;
  generated_at: ISODateString | null;
  created_at: ISODateString;
  section_count: number;
}

export interface ReportDetail extends ReportRead {
  sections: ReportSectionRead[];
}

export type ReportExportFormat = 'markdown' | 'html' | 'json' | 'pdf';

/* ------------------------------------------------------------------ */
/* Knowledge graph                                                     */
/* ------------------------------------------------------------------ */

export interface KnowledgeNode {
  id: string;
  type: KnowledgeNodeType;
  label: string;
  status?: string | null;
  metadata?: Record<string, unknown> | null;
}

export interface KnowledgeEdge {
  source: string;
  target: string;
  type: string;
}

export interface KnowledgeGraphSummary {
  node_count: number;
  edge_count: number;
  node_type_counts: Record<string, number>;
  weakly_connected_components: number;
  central_nodes: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

export interface KnowledgeGraphRead {
  research_id: string;
  nodes: KnowledgeNode[];
  edges: KnowledgeEdge[];
  summary: KnowledgeGraphSummary;
}

/* ------------------------------------------------------------------ */
/* Overview                                                            */
/* ------------------------------------------------------------------ */

export interface OverviewCounts {
  projects: number;
  active_researches: number;
  completed_researches: number;
  running_experiments: number;
  sources: number;
  hypotheses: number;
  experiments: number;
  audits: number;
  reports: number;
}

export interface OverviewActivity {
  id: string;
  research_id: string | null;
  research_title: string | null;
  event_type: string;
  stage: string | null;
  actor: string | null;
  payload: Record<string, unknown> | null;
  created_at: ISODateString;
}

export interface OverviewFinding {
  id: string;
  audit_record_id: string | null;
  research_id: string | null;
  research_title: string | null;
  check_id: string;
  result: AuditResult;
  severity: AuditSeverity;
  message: string;
  verification_method: VerificationMethod | null;
  timestamp: ISODateString;
}

export interface OverviewRead {
  counts: OverviewCounts;
  research_status_counts: Record<string, number>;
  recent_activity: OverviewActivity[];
  recent_findings: OverviewFinding[];
}

/* ------------------------------------------------------------------ */
/* Providers                                                           */
/* ------------------------------------------------------------------ */

/** Mirrors the API's ProviderRead. Credentials are never part of this shape. */
export interface ProviderRead {
  id: string;
  name: string;
  provider: ProviderId | string;
  model: string;
  base_url: string | null;
  parameters: Record<string, unknown>;
  is_default: boolean;
  deepseek_key_configured: boolean;
  created_at: ISODateString;
  updated_at: ISODateString;
}

export interface ProviderListResponse {
  items: ProviderRead[];
  deepseek_key_configured: boolean;
  /** Server-side allowance for paid provider calls (ORION_ALLOW_PAID_PROVIDER_CALLS). */
  paid_provider_calls_allowed: boolean;
}

/** Safe, non-secret provider settings accepted by `PUT /providers/default`. */
export interface ProviderDefaultUpdate {
  provider: ProviderId;
  model: string;
  /** Not editable in the UI; the existing value is preserved when the provider is unchanged. */
  base_url?: string | null;
  temperature?: number | null;
  max_tokens?: number | null;
  timeout_seconds?: number | null;
  max_retries?: number | null;
  thinking?: boolean | null;
}
