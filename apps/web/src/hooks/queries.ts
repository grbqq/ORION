/**
 * TanStack Query hooks for every ORION read path. Query keys come from
 * `services/queryKeys.ts`; invalidation helpers live at the bottom.
 *
 * Planned endpoints (hypotheses, experiments, audits, reports, graph,
 * overview, providers, workspace, cross-research sources) may return 404 on an
 * older backend. Hooks do not hide that: pages decide how to present the
 * "not available on this API version yet" state.
 */

import {
  keepPreviousData,
  useQueries,
  useQuery,
  type QueryClient,
  type UseQueryResult,
} from '@tanstack/react-query';
import { useMemo } from 'react';

import { liveInvalidationScopes, type LiveInvalidationScopes } from '@/lib/liveStream';
import { isActiveJobStatus, researchPollInterval } from '@/lib/status';
import {
  getClaim,
  getExperiment,
  getHealth,
  getHypothesis,
  getKnowledgeGraph,
  getOverview,
  getProject,
  getProviders,
  getReport,
  getResearch,
  getRun,
  getResearchEvents,
  getResearchTasks,
  getRunMetrics,
  getSource,
  getWorkspace,
  listAudits,
  listClaims,
  listExperimentRuns,
  listExperiments,
  listHypotheses,
  listHypothesisExperiments,
  listProjectResearch,
  listResearchJobs,
  listSupportAssessments,
  listProjects,
  listReports,
  listResearchSources,
  listSources,
} from '@/services/endpoints';
import { qk } from '@/services/queryKeys';
import type {
  AuditRecordRead,
  ClaimDetail,
  ClaimRead,
  ExperimentRead,
  ExperimentRunRead,
  HealthResponse,
  HypothesisRead,
  KnowledgeGraphRead,
  MetricsResponse,
  OverviewRead,
  Page,
  ProjectRead,
  ProviderListResponse,
  ReportDetail,
  ReportRead,
  ResearchEventRead,
  ResearchRead,
  ResearchTaskRead,
  SourceDetail,
  SourceRead,
  SupportAssessmentRead,
  WorkflowJobRead,
  WorkspaceRead,
} from '@/types/api';

/* ------------------------------ Shared options ------------------------------ */

export interface WatchOptions<T> {
  enabled?: boolean;
  /** Keep polling every `pollMs` while this predicate returns true for the latest data. */
  poll?: (data: T | undefined) => boolean;
  pollMs?: number;
}

interface IntervalQuery<T> {
  state: { data: T | undefined };
}

function pollInterval<T>(options?: WatchOptions<T>): ((query: IntervalQuery<T>) => number | false) | undefined {
  const poll = options?.poll;
  if (!poll) return undefined;
  const interval = options?.pollMs ?? 2000;
  return (query) => (poll(query.state.data) ? interval : false);
}

const PAGE_LIMIT = 20;

/* -------------------------------- Operations ------------------------------- */

export function useHealth(): UseQueryResult<HealthResponse> {
  return useQuery({
    queryKey: qk.health(),
    queryFn: ({ signal }) => getHealth(signal),
    staleTime: 30_000,
    retry: 1,
    refetchInterval: 60_000,
  });
}

export function useWorkspace(enabled = true): UseQueryResult<WorkspaceRead> {
  return useQuery({
    queryKey: qk.workspace(),
    queryFn: ({ signal }) => getWorkspace({ signal }),
    enabled,
    staleTime: 5 * 60_000,
  });
}

export function useOverview(): UseQueryResult<OverviewRead> {
  return useQuery({
    queryKey: qk.overview(),
    queryFn: ({ signal }) => getOverview({ signal }),
    staleTime: 15_000,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      const liveResearches =
        (data.research_status_counts?.PLANNED ?? 0) +
        (data.research_status_counts?.RUNNING ?? 0) +
        (data.research_status_counts?.REVIEWING ?? 0);
      const liveExperiments = data.counts?.running_experiments ?? 0;
      return liveResearches + liveExperiments > 0 ? 5000 : false;
    },
  });
}

export function useProviders(enabled = true): UseQueryResult<ProviderListResponse> {
  return useQuery({
    queryKey: qk.providers(),
    queryFn: ({ signal }) => getProviders({ signal }),
    enabled,
    staleTime: 10_000,
  });
}

/* ------------------------------ Catalog & projects -------------------------- */

export function useProjects(limit = 100, enabled = true): UseQueryResult<Page<ProjectRead>> {
  return useQuery({
    queryKey: qk.projects(limit),
    queryFn: ({ signal }) => listProjects({ limit }, { signal }),
    enabled,
    staleTime: 20_000,
  });
}

export function useProject(
  projectId: string | null | undefined,
  enabled = true,
): UseQueryResult<ProjectRead> {
  return useQuery({
    queryKey: qk.project(projectId ?? 'none'),
    queryFn: ({ signal }) => getProject(projectId as string, { signal }),
    enabled: Boolean(projectId) && enabled,
    staleTime: 30_000,
  });
}

export interface CatalogResearch extends ResearchRead {
  project_title: string;
}

export interface ResearchCatalog {
  projects: ProjectRead[];
  projectsTotal: number;
  researches: CatalogResearch[];
  isLoading: boolean;
  isFetching: boolean;
  isError: boolean;
  error: unknown;
  refetch: () => void;
  researchTotals: Record<string, number>;
}

/**
 * The backend has no "list all research in the workspace" endpoint yet, so the
 * catalog is assembled from `/projects` plus each project's `/research` page.
 * Cached per project so switching pages does not re-fetch the tree.
 */
export function useResearchCatalog(): ResearchCatalog {
  const projectsQuery = useProjects(100);
  const projects = projectsQuery.data?.items ?? [];

  const researchQueries = useQueries({
    queries: projects.map((project) => ({
      queryKey: qk.projectResearch(project.id),
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        listProjectResearch(project.id, { limit: 100 }, { signal }),
      enabled: projectsQuery.isSuccess,
      staleTime: 20_000,
    })),
  });

  const projectSignature = projects.map((project) => project.id).join('|');
  const researchSignature = researchQueries.map((query) => query.dataUpdatedAt).join('|');

  const { researches, researchTotals } = useMemo(() => {
    const flat: CatalogResearch[] = [];
    const totals: Record<string, number> = {};
    projects.forEach((project, index) => {
      const page = researchQueries[index]?.data;
      if (!page) return;
      totals[project.id] = page.total;
      for (const research of page.items) {
        flat.push({ ...research, project_title: project.title });
      }
    });
    return { researches: flat, researchTotals: totals };
    // The signatures capture project identity and fetched research pages.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectSignature, researchSignature]);

  const isLoading =
    projectsQuery.isPending || researchQueries.some((query) => query.isPending && query.fetchStatus !== 'idle');
  const isFetching = projectsQuery.isFetching || researchQueries.some((query) => query.isFetching);

  return {
    projects,
    projectsTotal: projectsQuery.data?.total ?? 0,
    researches,
    isLoading,
    isFetching,
    isError: projectsQuery.isError,
    error: projectsQuery.error,
    refetch: () => {
      void projectsQuery.refetch();
      for (const query of researchQueries) void query.refetch();
    },
    researchTotals,
  };
}

/* --------------------------------- Research -------------------------------- */

export function useResearch(
  researchId: string | null | undefined,
  options?: { enabled?: boolean; poll?: boolean },
): UseQueryResult<ResearchRead> {
  return useQuery({
    queryKey: qk.research(researchId ?? 'none'),
    queryFn: ({ signal }) => getResearch(researchId as string, { signal }),
    enabled: Boolean(researchId) && (options?.enabled ?? true),
    refetchInterval:
      options?.poll === false
        ? false
        : (query) => researchPollInterval(query.state.data),
  });
}

export function useResearchTasks(
  researchId: string | null | undefined,
  limit = 100,
  refetchIntervalMs?: number | false,
): UseQueryResult<Page<ResearchTaskRead>> {
  return useQuery({
    queryKey: [...qk.tasks(researchId ?? 'none'), { limit }],
    queryFn: ({ signal }) => getResearchTasks(researchId as string, { limit, offset: 0 }, { signal }),
    enabled: Boolean(researchId),
    placeholderData: keepPreviousData,
    refetchInterval: refetchIntervalMs ?? false,
  });
}

export function useResearchEvents(
  researchId: string | null | undefined,
  limit = 100,
  refetchIntervalMs?: number | false,
): UseQueryResult<Page<ResearchEventRead>> {
  return useQuery({
    queryKey: [...qk.events(researchId ?? 'none'), { limit }],
    queryFn: ({ signal }) => getResearchEvents(researchId as string, { limit, offset: 0 }, { signal }),
    enabled: Boolean(researchId),
    placeholderData: keepPreviousData,
    refetchInterval: refetchIntervalMs ?? false,
  });
}

/**
 * Durable workflow jobs for a research. Polls every 2 s while any job is
 * QUEUED or RUNNING and stops once every known job is terminal; live job
 * events also invalidate this query.
 */
export function useResearchJobs(
  researchId: string | null | undefined,
  params: { limit?: number; offset?: number } = {},
): UseQueryResult<Page<WorkflowJobRead>> {
  const limit = params.limit ?? 20;
  const offset = params.offset ?? 0;
  return useQuery({
    queryKey: [...qk.jobs(researchId ?? 'none'), { limit, offset }],
    queryFn: ({ signal }) => listResearchJobs(researchId as string, { limit, offset }, { signal }),
    enabled: Boolean(researchId),
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      query.state.data?.items.some((job) => isActiveJobStatus(job.status)) ? 2000 : false,
  });
}

export function useClaims(
  researchId: string | null | undefined,
  params: { limit?: number; offset?: number } = {},
  options?: { enabled?: boolean; refetchIntervalMs?: number | false },
): UseQueryResult<Page<ClaimRead>> {
  const limit = params.limit ?? PAGE_LIMIT;
  const offset = params.offset ?? 0;
  return useQuery({
    queryKey: [...qk.claims(researchId ?? 'none'), { limit, offset }],
    queryFn: ({ signal }) => listClaims(researchId as string, { limit, offset }, { signal }),
    enabled: Boolean(researchId) && (options?.enabled ?? true),
    placeholderData: keepPreviousData,
    refetchInterval: options?.refetchIntervalMs ?? false,
  });
}

export function useClaim(claimId: string | null | undefined, enabled = true): UseQueryResult<ClaimDetail> {
  return useQuery({
    queryKey: qk.claim(claimId ?? 'none'),
    queryFn: ({ signal }) => getClaim(claimId as string, { signal }),
    enabled: Boolean(claimId) && enabled,
  });
}

/** Claim-level support assessments (Evidence Verification 2.0). */
export function useSupportAssessments(
  claimId: string | null | undefined,
  options: { includeSuperseded?: boolean; limit?: number; offset?: number; enabled?: boolean } = {},
): UseQueryResult<Page<SupportAssessmentRead>> {
  const includeSuperseded = options.includeSuperseded ?? false;
  const limit = options.limit ?? 100;
  const offset = options.offset ?? 0;
  return useQuery({
    queryKey: [...qk.supportAssessments(claimId ?? 'none'), { includeSuperseded, limit, offset }],
    queryFn: ({ signal }) =>
      listSupportAssessments(
        claimId as string,
        { includeSuperseded, limit, offset },
        { signal },
      ),
    enabled: Boolean(claimId) && (options.enabled ?? true),
    placeholderData: keepPreviousData,
  });
}

/* --------------------------------- Sources --------------------------------- */

export interface SourceQueryParams {
  q?: string;
  limit?: number;
  offset?: number;
}

export function useResearchSources(
  researchId: string | null | undefined,
  params: SourceQueryParams = {},
  options?: { enabled?: boolean; refetchIntervalMs?: number | false },
): UseQueryResult<Page<SourceRead>> {
  const limit = params.limit ?? 12;
  const offset = params.offset ?? 0;
  const q = params.q?.trim() || '';
  return useQuery({
    queryKey: [...qk.sources(researchId ?? 'none'), { q, limit, offset }],
    queryFn: ({ signal }) =>
      listResearchSources(researchId as string, { q: q || undefined, limit, offset }, { signal }),
    enabled: Boolean(researchId) && (options?.enabled ?? true),
    placeholderData: keepPreviousData,
    refetchInterval: options?.refetchIntervalMs ?? false,
  });
}

/** Cross-research source browser (planned endpoint). */
export function useAllSources(
  params: SourceQueryParams = {},
  options?: { enabled?: boolean },
): UseQueryResult<Page<SourceRead>> {
  const limit = params.limit ?? 12;
  const offset = params.offset ?? 0;
  const q = params.q?.trim() || '';
  return useQuery({
    queryKey: [...qk.sourcesAll(), { q, limit, offset }],
    queryFn: ({ signal }) => listSources({ q: q || undefined, limit, offset }, { signal }),
    enabled: options?.enabled ?? true,
    placeholderData: keepPreviousData,
  });
}

export function useSource(
  sourceId: string | null | undefined,
  enabled = true,
): UseQueryResult<SourceDetail> {
  return useQuery({
    queryKey: qk.source(sourceId ?? 'none'),
    queryFn: ({ signal }) => getSource(sourceId as string, { signal }),
    enabled: Boolean(sourceId) && enabled,
  });
}

/* -------------------------------- Hypotheses -------------------------------- */

export function useHypotheses(
  researchId: string | null | undefined,
  params: { limit?: number; offset?: number } = {},
  options?: { refetchIntervalMs?: number | false },
): UseQueryResult<Page<HypothesisRead>> {
  const limit = params.limit ?? PAGE_LIMIT;
  const offset = params.offset ?? 0;
  return useQuery({
    queryKey: [...qk.hypotheses(researchId ?? 'none'), { limit, offset }],
    queryFn: ({ signal }) => listHypotheses(researchId as string, { limit, offset }, { signal }),
    enabled: Boolean(researchId),
    placeholderData: keepPreviousData,
    refetchInterval: options?.refetchIntervalMs ?? false,
  });
}

export function useHypothesis(
  hypothesisId: string | null | undefined,
  enabled = true,
): UseQueryResult<HypothesisRead> {
  return useQuery({
    queryKey: qk.hypothesis(hypothesisId ?? 'none'),
    queryFn: ({ signal }) => getHypothesis(hypothesisId as string, { signal }),
    enabled: Boolean(hypothesisId) && enabled,
  });
}

export function useHypothesisExperiments(
  hypothesisId: string | null | undefined,
  enabled = true,
): UseQueryResult<Page<ExperimentRead>> {
  return useQuery({
    queryKey: [...qk.hypothesisExperiments(hypothesisId ?? 'none'), { limit: 20, offset: 0 }],
    queryFn: ({ signal }) =>
      listHypothesisExperiments(hypothesisId as string, { limit: 20, offset: 0 }, { signal }),
    enabled: Boolean(hypothesisId) && enabled,
    refetchInterval: (query) =>
      query.state.data?.items.some((experiment) => experiment.status === 'RUNNING') ? 2500 : false,
  });
}

/* ------------------------------- Experiments -------------------------------- */

export function useExperiments(
  researchId: string | null | undefined,
  params: { limit?: number; offset?: number } = {},
  options?: WatchOptions<Page<ExperimentRead>>,
): UseQueryResult<Page<ExperimentRead>> {
  const limit = params.limit ?? PAGE_LIMIT;
  const offset = params.offset ?? 0;
  return useQuery({
    queryKey: [...qk.experiments(researchId ?? 'none'), { limit, offset }],
    queryFn: ({ signal }) => listExperiments(researchId as string, { limit, offset }, { signal }),
    enabled: Boolean(researchId) && (options?.enabled ?? true),
    placeholderData: keepPreviousData,
    refetchInterval: pollInterval(options),
  });
}

export function useExperiment(
  experimentId: string | null | undefined,
  options?: WatchOptions<ExperimentRead>,
): UseQueryResult<ExperimentRead> {
  return useQuery({
    queryKey: qk.experiment(experimentId ?? 'none'),
    queryFn: ({ signal }) => getExperiment(experimentId as string, { signal }),
    enabled: Boolean(experimentId) && (options?.enabled ?? true),
    refetchInterval: pollInterval(options),
  });
}

export function useExperimentRuns(
  experimentId: string | null | undefined,
  params: { limit?: number; offset?: number } = {},
  options?: WatchOptions<Page<ExperimentRunRead>>,
): UseQueryResult<Page<ExperimentRunRead>> {
  const limit = params.limit ?? 20;
  const offset = params.offset ?? 0;
  return useQuery({
    queryKey: [...qk.experimentRuns(experimentId ?? 'none'), { limit, offset }],
    queryFn: ({ signal }) =>
      listExperimentRuns(experimentId as string, { limit, offset }, { signal }),
    enabled: Boolean(experimentId) && (options?.enabled ?? true),
    placeholderData: keepPreviousData,
    refetchInterval: pollInterval(options),
  });
}

export function useRun(
  runId: string | null | undefined,
  enabled = true,
): UseQueryResult<ExperimentRunRead> {
  return useQuery({
    queryKey: qk.run(runId ?? 'none'),
    queryFn: ({ signal }) => getRun(runId as string, { signal }),
    enabled: Boolean(runId) && enabled,
  });
}

export function useRunMetrics(
  runId: string | null | undefined,
  enabled = true,
): UseQueryResult<MetricsResponse> {
  return useQuery({
    queryKey: qk.runMetrics(runId ?? 'none'),
    queryFn: ({ signal }) => getRunMetrics(runId as string, { signal }),
    enabled: Boolean(runId) && enabled,
  });
}

/* ---------------------------------- Audits ---------------------------------- */

export function useAudits(
  researchId: string | null | undefined,
  params: { limit?: number; offset?: number } = {},
): UseQueryResult<Page<AuditRecordRead>> {
  const limit = params.limit ?? PAGE_LIMIT;
  const offset = params.offset ?? 0;
  return useQuery({
    queryKey: [...qk.audits(researchId ?? 'none'), { limit, offset }],
    queryFn: ({ signal }) => listAudits(researchId as string, { limit, offset }, { signal }),
    enabled: Boolean(researchId),
    placeholderData: keepPreviousData,
  });
}

/* ---------------------------------- Reports --------------------------------- */

export function useReports(
  researchId: string | null | undefined,
  params: { limit?: number; offset?: number } = {},
): UseQueryResult<Page<ReportRead>> {
  const limit = params.limit ?? PAGE_LIMIT;
  const offset = params.offset ?? 0;
  return useQuery({
    queryKey: [...qk.reports(researchId ?? 'none'), { limit, offset }],
    queryFn: ({ signal }) => listReports(researchId as string, { limit, offset }, { signal }),
    enabled: Boolean(researchId),
    placeholderData: keepPreviousData,
  });
}

export function useReport(
  reportId: string | null | undefined,
  enabled = true,
): UseQueryResult<ReportDetail> {
  return useQuery({
    queryKey: qk.report(reportId ?? 'none'),
    queryFn: ({ signal }) => getReport(reportId as string, { signal }),
    enabled: Boolean(reportId) && enabled,
  });
}

/* ------------------------------ Knowledge graph ----------------------------- */

export function useKnowledgeGraph(
  researchId: string | null | undefined,
  enabled = true,
): UseQueryResult<KnowledgeGraphRead> {
  return useQuery({
    queryKey: qk.knowledgeGraph(researchId ?? 'none'),
    queryFn: ({ signal }) => getKnowledgeGraph(researchId as string, { signal }),
    enabled: Boolean(researchId) && enabled,
  });
}

/* -------------------------------- Invalidation ------------------------------ */

function invalidatePrefix(client: QueryClient, prefix: readonly unknown[]): void {
  void client.invalidateQueries({ queryKey: prefix });
}

/** Projects and the project -> research catalog. */
export function invalidateCatalog(client: QueryClient): void {
  invalidatePrefix(client, qk.projectsRoot());
  invalidatePrefix(client, qk.projectResearchRoot());
  invalidatePrefix(client, qk.overview());
}

/**
 * After a lifecycle action, task update, audit, or report: refresh everything
 * scoped to a research plus workspace-level summaries.
 */
export function invalidateResearchQueries(client: QueryClient, researchId: string): void {
  invalidatePrefix(client, ['research', researchId]);
  invalidatePrefix(client, ['research-tasks', researchId]);
  invalidatePrefix(client, ['research-events', researchId]);
  invalidatePrefix(client, ['research-jobs', researchId]);
  invalidatePrefix(client, ['sources', researchId]);
  invalidatePrefix(client, ['claims', researchId]);
  invalidatePrefix(client, ['hypotheses', researchId]);
  invalidatePrefix(client, ['experiments', researchId]);
  invalidatePrefix(client, ['audits', researchId]);
  invalidatePrefix(client, ['reports', researchId]);
  invalidatePrefix(client, ['knowledge-graph', researchId]);
  invalidatePrefix(client, ['source']);
  invalidatePrefix(client, ['claim']);
  invalidatePrefix(client, ['support-assessments']);
  invalidatePrefix(client, ['hypothesis']);
  invalidatePrefix(client, ['experiment']);
  invalidatePrefix(client, ['report']);
  invalidatePrefix(client, ['hypothesis-experiments']);
  invalidatePrefix(client, ['experiment-runs']);
  invalidatePrefix(client, ['run-metrics']);
  invalidatePrefix(client, qk.overview());
  invalidateCatalog(client);
}

/** Approving, rejecting, or running an experiment. */
export function invalidateExperimentQueries(client: QueryClient, researchId: string): void {
  invalidatePrefix(client, ['experiments', researchId]);
  invalidatePrefix(client, ['experiment']);
  invalidatePrefix(client, ['experiment-runs']);
  invalidatePrefix(client, ['run-metrics']);
  invalidatePrefix(client, ['hypothesis-experiments']);
  invalidatePrefix(client, ['hypotheses', researchId]);
  invalidatePrefix(client, ['research', researchId]);
  invalidatePrefix(client, ['audits', researchId]);
  invalidatePrefix(client, ['knowledge-graph', researchId]);
  invalidatePrefix(client, qk.overview());
  invalidateCatalog(client);
}

/** A literature search stored new sources. */
export function invalidateSourcesQueries(client: QueryClient, researchId: string): void {
  invalidatePrefix(client, ['sources', researchId]);
  invalidatePrefix(client, qk.sourcesAll());
  invalidatePrefix(client, ['source']);
  invalidatePrefix(client, ['research-tasks', researchId]);
  invalidatePrefix(client, ['research-events', researchId]);
  invalidatePrefix(client, ['knowledge-graph', researchId]);
  invalidatePrefix(client, qk.overview());
}

/**
 * Refresh only what a batch of live SSE events can affect. Mirrors the
 * workflow event vocabulary; job events do not refetch evidence collections.
 * The event timeline itself is always invalidated so REST pagination totals
 * stay in sync with the streamed rows.
 */
export function invalidateForLiveEvents(
  client: QueryClient,
  researchId: string,
  events: ReadonlyArray<Pick<ResearchEventRead, 'event_type'>>,
): LiveInvalidationScopes | null {
  if (events.length === 0) return null;
  const scopes = liveInvalidationScopes(events);
  const invalidate = (prefix: readonly unknown[]) => {
    void client.invalidateQueries({ queryKey: prefix });
  };

  if (scopes.events) invalidate(['research-events', researchId]);
  if (scopes.research) invalidate(['research', researchId]);
  if (scopes.tasks) invalidate(['research-tasks', researchId]);
  if (scopes.jobs) invalidate(['research-jobs', researchId]);
  if (scopes.sources) {
    invalidate(['sources', researchId]);
    invalidate(qk.sourcesAll());
    invalidate(['source']);
  }
  if (scopes.claims) {
    invalidate(['claims', researchId]);
    invalidate(['claim']);
    invalidate(['support-assessments']);
  }
  if (scopes.hypotheses) {
    invalidate(['hypotheses', researchId]);
    invalidate(['hypothesis']);
    invalidate(['hypothesis-experiments']);
  }
  if (scopes.experiments) {
    invalidate(['experiments', researchId]);
    invalidate(['experiment']);
    invalidate(['experiment-runs']);
    invalidate(['run']);
    invalidate(['run-metrics']);
  }
  if (scopes.audits) invalidate(['audits', researchId]);
  if (scopes.reports) {
    invalidate(['reports', researchId]);
    invalidate(['report']);
  }
  if (scopes.graph) invalidate(qk.knowledgeGraph(researchId));
  if (scopes.catalog) {
    invalidate(qk.projectsRoot());
    invalidate(qk.projectResearchRoot());
  }
  if (scopes.overview) invalidate(qk.overview());
  return scopes;
}
