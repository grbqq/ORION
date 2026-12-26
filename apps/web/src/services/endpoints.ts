/**
 * Endpoint functions for the ORION API.
 *
 * Implemented endpoints follow docs/api/API_REFERENCE.md. Functions for
 * planned endpoints are included because the UI wires them as soon as the
 * connected backend exposes them: the pages translate a 404/405 into a
 * "not available on this API version yet" state instead of failing hard.
 */

import type {
  AuditRecordRead,
  ClaimDetail,
  ClaimRead,
  ExperimentRead,
  ExperimentRunRead,
  HealthResponse,
  HypothesisCreate,
  HypothesisRead,
  KnowledgeGraphRead,
  MetricsResponse,
  OverviewRead,
  Page,
  ProjectCreate,
  ProjectRead,
  ProjectStatus,
  ProjectUpdate,
  ProviderRead,
  ProviderDefaultUpdate,
  ProviderListResponse,
  ReportDetail,
  ReportExportFormat,
  ReportRead,
  ResearchCreate,
  SupportAssessmentRead,
  SupportAssessmentReviewRequest,
  EvidenceVerificationResult,
  ResearchEventRead,
  ResearchRead,
  ResearchTaskRead,
  SourceDetail,
  SourceRead,
  SourceSearchRequest,
  SourceSearchResponse,
  WorkspaceRead,
  WorkflowJobRead,
} from '@/types/api';

import { apiDownload, apiRequest, fetchHealth, openEventStream } from './apiClient';
import type { BlobDownload } from './apiClient';

type SignalOption = { signal?: AbortSignal };
type ListOptions = { limit?: number; offset?: number };
type QueryListOptions = ListOptions & { q?: string };

const enc = (value: string): string => encodeURIComponent(value);

/* ------------------------------ Operations ------------------------------ */

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return fetchHealth(signal);
}

export function getWorkspace(options?: SignalOption): Promise<WorkspaceRead> {
  return apiRequest<WorkspaceRead>('/workspace', options);
}

export function getOverview(options?: SignalOption): Promise<OverviewRead> {
  return apiRequest<OverviewRead>('/overview', options);
}

/* ------------------------------- Projects ------------------------------- */

export interface ProjectListParams extends ListOptions {
  status?: ProjectStatus | null;
}

export function listProjects(
  params: ProjectListParams = {},
  options?: SignalOption,
): Promise<Page<ProjectRead>> {
  return apiRequest<Page<ProjectRead>>('/projects', {
    query: { limit: params.limit, offset: params.offset, status: params.status ?? undefined },
    ...options,
  });
}

export function getProject(projectId: string, options?: SignalOption): Promise<ProjectRead> {
  return apiRequest<ProjectRead>(`/projects/${enc(projectId)}`, options);
}

export function createProject(payload: ProjectCreate): Promise<ProjectRead> {
  return apiRequest<ProjectRead>('/projects', { method: 'POST', body: payload });
}

export function updateProject(projectId: string, payload: ProjectUpdate): Promise<ProjectRead> {
  return apiRequest<ProjectRead>(`/projects/${enc(projectId)}`, { method: 'PATCH', body: payload });
}

export function deleteProject(projectId: string): Promise<void> {
  return apiRequest<void>(`/projects/${enc(projectId)}`, { method: 'DELETE' });
}

/* ------------------------------- Research ------------------------------- */

export function listProjectResearch(
  projectId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<ResearchRead>> {
  return apiRequest<Page<ResearchRead>>(`/projects/${enc(projectId)}/research`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function createResearch(projectId: string, payload: ResearchCreate): Promise<ResearchRead> {
  return apiRequest<ResearchRead>(`/projects/${enc(projectId)}/research`, {
    method: 'POST',
    body: payload,
  });
}

export function getResearch(researchId: string, options?: SignalOption): Promise<ResearchRead> {
  return apiRequest<ResearchRead>(`/research/${enc(researchId)}`, options);
}

/** Lifecycle controls. Success is 202 with the updated research record. */
export type ResearchLifecycleAction = 'start' | 'pause' | 'resume' | 'cancel' | 'continue';

export function sendResearchAction(
  researchId: string,
  action: ResearchLifecycleAction,
): Promise<ResearchRead> {
  return apiRequest<ResearchRead>(`/research/${enc(researchId)}/${action}`, { method: 'POST' });
}

export function getResearchTasks(
  researchId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<ResearchTaskRead>> {
  return apiRequest<Page<ResearchTaskRead>>(`/research/${enc(researchId)}/tasks`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function getResearchEvents(
  researchId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<ResearchEventRead>> {
  return apiRequest<Page<ResearchEventRead>>(`/research/${enc(researchId)}/events`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

/**
 * Open the authenticated SSE stream of new research events.
 *
 * `after` is the last received event id; omit it to start at the current tail.
 * EventSource cannot attach a bearer token, so this returns a fetch Response
 * whose body the caller reads incrementally.
 */
export function streamResearchEvents(
  researchId: string,
  after?: string | null,
  signal?: AbortSignal,
): Promise<Response> {
  return openEventStream(`/research/${enc(researchId)}/events/stream`, {
    query: { after: after ?? undefined },
    signal,
  });
}

/** Durable workflow jobs for a research (`GET /research/{id}/jobs`). */
export function listResearchJobs(
  researchId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<WorkflowJobRead>> {
  return apiRequest<Page<WorkflowJobRead>>(`/research/${enc(researchId)}/jobs`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

/* ------------------------------ Literature ------------------------------ */

export function searchSources(
  researchId: string,
  payload: SourceSearchRequest,
): Promise<SourceSearchResponse> {
  return apiRequest<SourceSearchResponse>(`/research/${enc(researchId)}/sources/search`, {
    method: 'POST',
    body: payload,
  });
}

export function listResearchSources(
  researchId: string,
  params: QueryListOptions = {},
  options?: SignalOption,
): Promise<Page<SourceRead>> {
  return apiRequest<Page<SourceRead>>(`/research/${enc(researchId)}/sources`, {
    query: { q: params.q || undefined, limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function getSource(sourceId: string, options?: SignalOption): Promise<SourceDetail> {
  return apiRequest<SourceDetail>(`/sources/${enc(sourceId)}`, options);
}

export interface CrossResearchSourceParams extends QueryListOptions {
  research_id?: string | null;
}

/** Planned cross-research source browser (`GET /sources`). */
export function listSources(
  params: CrossResearchSourceParams = {},
  options?: SignalOption,
): Promise<Page<SourceRead>> {
  return apiRequest<Page<SourceRead>>('/sources', {
    query: {
      research_id: params.research_id || undefined,
      q: params.q || undefined,
      limit: params.limit,
      offset: params.offset,
    },
    ...options,
  });
}

export function listClaims(
  researchId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<ClaimRead>> {
  return apiRequest<Page<ClaimRead>>(`/research/${enc(researchId)}/claims`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function getClaim(claimId: string, options?: SignalOption): Promise<ClaimDetail> {
  return apiRequest<ClaimDetail>(`/claims/${enc(claimId)}`, options);
}

/** Support assessments for a claim (Evidence Verification 2.0). */
export function listSupportAssessments(
  claimId: string,
  params: { includeSuperseded?: boolean; limit?: number; offset?: number } = {},
  options?: SignalOption,
): Promise<Page<SupportAssessmentRead>> {
  return apiRequest<Page<SupportAssessmentRead>>(`/claims/${enc(claimId)}/support-assessments`, {
    query: {
      include_superseded: params.includeSuperseded ?? false,
      limit: params.limit,
      offset: params.offset,
    },
    ...options,
  });
}

/**
 * Ask the EVIDENCE_VERIFIER agent to assess source support for a claim. This
 * can take a while (one model call per cited source) and stores PROPOSED,
 * advisory assessments; it never changes the claim's support status.
 */
export function verifyClaimEvidence(claimId: string): Promise<EvidenceVerificationResult> {
  return apiRequest<EvidenceVerificationResult>(`/claims/${enc(claimId)}/evidence-verification`, {
    method: 'POST',
  });
}

/** Record a human ACCEPT/REJECT decision on a PROPOSED support assessment. */
export function reviewSupportAssessment(
  assessmentId: string,
  payload: SupportAssessmentReviewRequest,
): Promise<SupportAssessmentRead> {
  return apiRequest<SupportAssessmentRead>(
    `/support-assessments/${enc(assessmentId)}/review`,
    { method: 'POST', body: payload },
  );
}

/* ------------------------------ Hypotheses ------------------------------ */

export function listHypotheses(
  researchId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<HypothesisRead>> {
  return apiRequest<Page<HypothesisRead>>(`/research/${enc(researchId)}/hypotheses`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function getHypothesis(hypothesisId: string, options?: SignalOption): Promise<HypothesisRead> {
  return apiRequest<HypothesisRead>(`/hypotheses/${enc(hypothesisId)}`, options);
}

export function createHypothesis(
  researchId: string,
  payload: HypothesisCreate,
): Promise<HypothesisRead> {
  return apiRequest<HypothesisRead>(`/research/${enc(researchId)}/hypotheses`, {
    method: 'POST',
    body: payload,
  });
}

/** Planned: experiments attached to one hypothesis. */
export function listHypothesisExperiments(
  hypothesisId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<ExperimentRead>> {
  return apiRequest<Page<ExperimentRead>>(`/hypotheses/${enc(hypothesisId)}/experiments`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

/* ------------------------------ Experiments ----------------------------- */

export function listExperiments(
  researchId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<ExperimentRead>> {
  return apiRequest<Page<ExperimentRead>>(`/research/${enc(researchId)}/experiments`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function getExperiment(experimentId: string, options?: SignalOption): Promise<ExperimentRead> {
  return apiRequest<ExperimentRead>(`/experiments/${enc(experimentId)}`, options);
}

export function approveExperiment(experimentId: string): Promise<ExperimentRead> {
  return apiRequest<ExperimentRead>(`/experiments/${enc(experimentId)}/approve`, { method: 'POST' });
}

export function rejectExperiment(experimentId: string, reason?: string): Promise<ExperimentRead> {
  const trimmed = reason?.trim();
  return apiRequest<ExperimentRead>(`/experiments/${enc(experimentId)}/reject`, {
    method: 'POST',
    body: trimmed ? { reason: trimmed } : {},
  });
}

/** Request an asynchronous run. The API may take a while to create the run record. */
export function runExperiment(experimentId: string): Promise<ExperimentRunRead> {
  return apiRequest<ExperimentRunRead>(`/experiments/${enc(experimentId)}/runs`, { method: 'POST' });
}

export function listExperimentRuns(
  experimentId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<ExperimentRunRead>> {
  return apiRequest<Page<ExperimentRunRead>>(`/experiments/${enc(experimentId)}/runs`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function getRun(runId: string, options?: SignalOption): Promise<ExperimentRunRead> {
  return apiRequest<ExperimentRunRead>(`/runs/${enc(runId)}`, options);
}

export function getRunMetrics(runId: string, options?: SignalOption): Promise<MetricsResponse> {
  return apiRequest<MetricsResponse>(`/runs/${enc(runId)}/metrics`, options);
}

export function downloadArtifact(artifactId: string): Promise<BlobDownload> {
  return apiDownload(`/artifacts/${enc(artifactId)}`, { accept: '*/*' });
}

/* -------------------------------- Audits -------------------------------- */

export function listAudits(
  researchId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<AuditRecordRead>> {
  return apiRequest<Page<AuditRecordRead>>(`/research/${enc(researchId)}/audits`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function runAudit(researchId: string): Promise<AuditRecordRead> {
  return apiRequest<AuditRecordRead>(`/research/${enc(researchId)}/audit`, { method: 'POST' });
}

/* -------------------------------- Reports ------------------------------- */

export function listReports(
  researchId: string,
  params: ListOptions = {},
  options?: SignalOption,
): Promise<Page<ReportRead>> {
  return apiRequest<Page<ReportRead>>(`/research/${enc(researchId)}/reports`, {
    query: { limit: params.limit, offset: params.offset },
    ...options,
  });
}

export function getReport(reportId: string, options?: SignalOption): Promise<ReportDetail> {
  return apiRequest<ReportDetail>(`/reports/${enc(reportId)}`, options);
}

/** Returns the full ReportDetail (the API creates the report and its sections in one call). */
export function generateReport(researchId: string): Promise<ReportDetail> {
  return apiRequest<ReportDetail>(`/research/${enc(researchId)}/reports`, { method: 'POST' });
}

const EXPORT_ACCEPT: Record<ReportExportFormat, string> = {
  markdown: 'text/markdown, text/plain;q=0.9, */*;q=0.5',
  html: 'text/html, */*;q=0.5',
  json: 'application/json, */*;q=0.5',
  pdf: 'application/pdf, */*;q=0.5',
};

export function downloadReportExport(reportId: string, format: ReportExportFormat): Promise<BlobDownload> {
  return apiDownload(`/reports/${enc(reportId)}/export`, {
    query: { format },
    accept: EXPORT_ACCEPT[format],
  });
}

/* ---------------------------- Knowledge graph --------------------------- */

export function getKnowledgeGraph(
  researchId: string,
  options?: SignalOption,
): Promise<KnowledgeGraphRead> {
  return apiRequest<KnowledgeGraphRead>(`/research/${enc(researchId)}/knowledge-graph`, options);
}

/* ------------------------------- Providers ------------------------------ */

export function getProviders(options?: SignalOption): Promise<ProviderListResponse> {
  return apiRequest<ProviderListResponse>('/providers', options);
}

export function setDefaultProvider(payload: ProviderDefaultUpdate): Promise<ProviderRead> {
  return apiRequest<ProviderRead>('/providers/default', { method: 'PUT', body: payload });
}

/* ------------------------------ Convenience ----------------------------- */

/** Validate a token before it is stored. Falls back to `/projects` on older APIs. */
export async function verifyToken(token: string): Promise<WorkspaceRead | null> {
  try {
    return await apiRequest<WorkspaceRead>('/workspace', {
      token,
      suppressUnauthorizedHandling: true,
    });
  } catch (error) {
    const status = (error as { status?: number }).status;
    if (status === 404 || status === 405) {
      await apiRequest<Page<ProjectRead>>('/projects', {
        query: { limit: 1 },
        token,
        suppressUnauthorizedHandling: true,
      });
      return null;
    }
    throw error;
  }
}
