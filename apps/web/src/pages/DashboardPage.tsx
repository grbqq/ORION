import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  Archive,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  Clock,
  FileText,
  FlaskConical,
  Layers,
  Lightbulb,
  Microscope,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { lazy, Suspense, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import {
  AuditResultChip,
  ProjectStatusChip,
  ResearchStatusChip,
  SeverityChip,
  StageChip,
  VerificationMethodChip,
} from '@/components/common/badges';
import { JsonDisclosure } from '@/components/common/JsonBlock';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Dialog } from '@/components/ui/Dialog';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { PageHeader } from '@/components/ui/PageHeader';
import { Skeleton, SkeletonCard } from '@/components/ui/Skeleton';
import { Tabs, type TabItem } from '@/components/ui/Tabs';
import { StatCard } from '@/features/dashboard/StatCard';
import { NewProjectDialog } from '@/features/research/NewProjectDialog';
import { NewResearchDialog } from '@/features/research/NewResearchDialog';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import {
  invalidateCatalog,
  useOverview,
  useResearchCatalog,
  type CatalogResearch,
} from '@/hooks/queries';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { useToast } from '@/hooks/useToast';
import { isEndpointUnavailable } from '@/lib/errors';
import {
  formatDate,
  formatDateTime,
  formatNumber,
  formatRelativeTime,
  humanizeToken,
  pluralize,
} from '@/lib/format';
import { hasPayloadContent, summarizePayload } from '@/lib/payload';
import { RESEARCH_STATUS } from '@/lib/status';
import { deleteProject, updateProject } from '@/services/endpoints';
import type { ProjectRead, ProjectStatus, ResearchRead } from '@/types/api';

const ResearchStatusChart = lazy(() => import('@/features/dashboard/ResearchStatusChart'));

const STATUS_ORDER = [
  'DRAFT',
  'PLANNED',
  'RUNNING',
  'REVIEWING',
  'PAUSED',
  'COMPLETED',
  'FAILED',
  'CANCELLED',
] as const;

type ProjectFilter = 'ALL' | ProjectStatus;

type ConfirmAction = { kind: 'archive' | 'complete' | 'delete'; project: ProjectRead };

/**
 * Overview dashboard. Every number is read from `GET /overview` (with project
 * and research names from the live catalog); when the overview endpoint is not
 * available on the connected API, the page degrades to catalog-derived counts
 * and says so explicitly instead of inventing metrics.
 */
export default function DashboardPage() {
  useDocumentTitle('Overview');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();
  const { selectResearch } = useResearchSelection();
  const overview = useOverview();
  const catalog = useResearchCatalog();

  const [filter, setFilter] = useState<ProjectFilter>('ALL');
  const [projectDialogOpen, setProjectDialogOpen] = useState(false);
  const [researchDialog, setResearchDialog] = useState<{ open: boolean; projectId?: string }>({ open: false });
  const [confirm, setConfirm] = useState<ConfirmAction | null>(null);

  const statusMutation = useMutation({
    mutationFn: ({ projectId, status }: { projectId: string; status: 'ARCHIVED' | 'COMPLETED' }) =>
      updateProject(projectId, { status }),
    onSuccess: (project, variables) => {
      void invalidateCatalog(queryClient);
      setConfirm(null);
      toast.success(
        variables.status === 'ARCHIVED' ? 'Project archived' : 'Project marked complete',
        project.title,
      );
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (projectId: string) => deleteProject(projectId),
    onSuccess: () => {
      void invalidateCatalog(queryClient);
      setConfirm(null);
      toast.success('Project deleted', 'The empty project was removed.');
    },
  });

  const openConfirm = (kind: ConfirmAction['kind'], project: ProjectRead) => {
    statusMutation.reset();
    deleteMutation.reset();
    setConfirm({ kind, project });
  };

  const handleResearchCreated = (research: ResearchRead) => {
    selectResearch(research.id);
    setResearchDialog({ open: false });
    navigate(`/research/${research.id}`);
  };

  const projects = catalog.projects;
  const filteredProjects = useMemo(
    () => (filter === 'ALL' ? projects : projects.filter((project) => project.status === filter)),
    [projects, filter],
  );

  const researchesByProject = useMemo(() => {
    const map = new Map<string, CatalogResearch[]>();
    for (const research of catalog.researches) {
      const list = map.get(research.project_id) ?? [];
      list.push(research);
      map.set(research.project_id, list);
    }
    return map;
  }, [catalog.researches]);

  const projectCounts = useMemo(
    () => ({
      ALL: projects.length,
      DRAFT: projects.filter((project) => project.status === 'DRAFT').length,
      ACTIVE: projects.filter((project) => project.status === 'ACTIVE').length,
      COMPLETED: projects.filter((project) => project.status === 'COMPLETED').length,
      ARCHIVED: projects.filter((project) => project.status === 'ARCHIVED').length,
    }),
    [projects],
  );

  const projectTabs: Array<TabItem<ProjectFilter>> = [
    { value: 'ALL', label: 'All', count: projectCounts.ALL },
    { value: 'ACTIVE', label: 'Active', count: projectCounts.ACTIVE },
    { value: 'DRAFT', label: 'Draft', count: projectCounts.DRAFT },
    { value: 'COMPLETED', label: 'Completed', count: projectCounts.COMPLETED },
    { value: 'ARCHIVED', label: 'Archived', count: projectCounts.ARCHIVED },
  ];

  const data = overview.data;
  const overviewMissing = overview.isError && isEndpointUnavailable(overview.error);
  const counts = data?.counts;

  const derived = useMemo(
    () => ({
      researches: catalog.researches.length,
      live: catalog.researches.filter((research) =>
        ['PLANNED', 'RUNNING', 'REVIEWING'].includes(research.status),
      ).length,
      completed: catalog.researches.filter((research) => research.status === 'COMPLETED').length,
    }),
    [catalog.researches],
  );

  const statusRows = useMemo(() => {
    const raw = data?.research_status_counts ?? {};
    const known = STATUS_ORDER.filter((status) => (raw[status] ?? 0) > 0).map((status) => ({
      status,
      label: RESEARCH_STATUS[status].label,
      count: raw[status] ?? 0,
    }));
    const extras = Object.entries(raw)
      .filter(([status, count]) => !(STATUS_ORDER as readonly string[]).includes(status) && count > 0)
      .map(([status, count]) => ({ status, label: humanizeToken(status), count }));
    return [...known, ...extras];
  }, [data]);

  const activity = (data?.recent_activity ?? []).slice(0, 8);
  const findings = (data?.recent_findings ?? []).slice(0, 6);

  const canRenderOverviewSections = Boolean(data);

  const confirmTitle =
    confirm?.kind === 'archive'
      ? 'Archive project?'
      : confirm?.kind === 'complete'
        ? 'Mark project complete?'
        : 'Delete project?';
  const confirmBody =
    confirm?.kind === 'archive'
      ? 'Archived projects are read-only and keep their research history. Archiving is refused while non-terminal research exists — finish or cancel it first.'
      : confirm?.kind === 'complete'
        ? 'A completed project is read-only and can be archived later. All research in the project must be finished or cancelled first.'
        : 'This permanently removes the project. It is only possible because the project contains no research. This cannot be undone.';
  const confirmPending = statusMutation.isPending || deleteMutation.isPending;
  const confirmError = confirm?.kind === 'delete' ? deleteMutation.error : statusMutation.error;

  return (
    <div className="space-y-7">
      <PageHeader
        eyebrow="Overview"
        title="Research overview"
        description="Where your investigations stand right now — evidence collected, hypotheses under test, experiments approved, and audit findings raised."
        actions={
          <>
            <Button variant="secondary" leftIcon={<Plus />} onClick={() => setProjectDialogOpen(true)}>
              New project
            </Button>
            <Button
              variant="primary"
              leftIcon={<Plus />}
              onClick={() => setResearchDialog({ open: true })}
            >
              New research
            </Button>
          </>
        }
      />

      {/* ------------------------------ Statistics ----------------------------- */}
      <section aria-label="Research statistics" className="space-y-4">
        {overview.isPending ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 4 }, (_, index) => (
              <SkeletonCard key={index} />
            ))}
          </div>
        ) : overview.isError && !overviewMissing ? (
          <ErrorState error={overview.error} onRetry={() => void overview.refetch()} />
        ) : overviewMissing ? (
          <>
            <div
              role="status"
              className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-dashed border-line-strong bg-surface-subtle/60 px-4 py-3"
            >
              <div className="flex min-w-0 items-start gap-2.5">
                <Layers aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                <p className="text-[13px] leading-5 text-ink-soft">
                  Workspace-wide metrics come from{' '}
                  <code className="font-mono text-[12px]">GET /api/v1/overview</code>, which this API
                  version does not expose yet. The counts below are derived from your live project
                  list and are limited to what that list contains.
                </p>
              </div>
              <Button
                variant="ghost"
                size="sm"
                leftIcon={<RefreshCw />}
                onClick={() => void overview.refetch()}
              >
                Check again
              </Button>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard
                label="Projects"
                value={catalog.isError ? undefined : projects.length}
                hint={`${formatNumber(projectCounts.ACTIVE)} active · ${formatNumber(projectCounts.COMPLETED)} completed`}
                icon={Layers}
                tone="neutral"
              />
              <StatCard
                label="Research investigations"
                value={catalog.isError ? undefined : derived.researches}
                hint="From the project→research catalog"
                icon={Microscope}
                tone="accent"
                to="/research"
                linkDescription="Open all research investigations"
              />
              <StatCard
                label="Live research"
                value={catalog.isError ? undefined : derived.live}
                hint="Planned, running, or reviewing"
                icon={Activity}
                tone="info"
              />
              <StatCard
                label="Completed research"
                value={catalog.isError ? undefined : derived.completed}
                hint="Research that reached a completed state"
                icon={CheckCircle2}
                tone="success"
              />
            </div>
            <p className="text-xs text-muted">
              Running-experiment, source, hypothesis, audit, and report totals need the overview
              endpoint. Progress is still visible on the research workspace.
            </p>
          </>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Projects"
              value={counts?.projects}
              hint={`${formatNumber(projectCounts.ACTIVE)} active · ${formatNumber(projectCounts.COMPLETED)} completed in catalog`}
              icon={Layers}
              tone="neutral"
            />
            <StatCard
              label="Active research"
              value={counts?.active_researches}
              hint={`${formatNumber(counts?.completed_researches)} completed`}
              icon={Microscope}
              tone="accent"
              to="/research"
              linkDescription="Open research investigations"
            />
            <StatCard
              label="Running experiments"
              value={counts?.running_experiments}
              hint={`${formatNumber(counts?.experiments)} experiments in total`}
              icon={FlaskConical}
              tone="warning"
              to="/experiments"
              linkDescription="Open experiment center"
            />
            <StatCard
              label="Sources"
              value={counts?.sources}
              hint="Stored bibliographic records"
              icon={BookOpen}
              tone="info"
              to="/literature"
              linkDescription="Open literature explorer"
            />
            <StatCard
              label="Hypotheses"
              value={counts?.hypotheses}
              hint="Proposed for testing"
              icon={Lightbulb}
              tone="violet"
              to="/hypotheses"
              linkDescription="Open hypothesis workspace"
            />
            <StatCard
              label="Audits"
              value={counts?.audits}
              hint="Audit records with findings"
              icon={ShieldCheck}
              tone="success"
              to="/reports"
              linkDescription="Open reports and audits"
            />
            <StatCard
              label="Reports"
              value={counts?.reports}
              hint="Generated research reports"
              icon={FileText}
              tone="accent"
              to="/reports"
              linkDescription="Open research reports"
            />
            <StatCard
              label="Completed research"
              value={counts?.completed_researches}
              hint="Finished investigations"
              icon={CheckCircle2}
              tone="success"
            />
          </div>
        )}
      </section>

      {/* ------------------------ Status chart + activity ---------------------- */}
      {canRenderOverviewSections && data ? (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Research status</CardTitle>
                <CardDescription>Investigations by lifecycle status.</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="pt-4">
              {statusRows.length === 0 ? (
                <EmptyState
                  compact
                  icon={Microscope}
                  title="No research yet"
                  description="Create a research investigation and its status will appear here."
                />
              ) : (
                <Suspense fallback={<Skeleton className="h-[260px] w-full" />}>
                  <ResearchStatusChart rows={statusRows} />
                </Suspense>
              )}
            </CardContent>
          </Card>

          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Recent activity</CardTitle>
                <CardDescription>The latest workflow events across your workspace.</CardDescription>
              </div>
              <Clock aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
            </CardHeader>
            <CardContent className="pt-4">
              {activity.length === 0 ? (
                <EmptyState
                  compact
                  icon={Activity}
                  title="No activity recorded yet"
                  description="Events appear here as soon as a research is created or its workflow starts running."
                />
              ) : (
                <>
                  <ol className="relative ml-1.5 space-y-4 border-l border-line pl-5">
                    {activity.map((event) => {
                      const summary = summarizePayload(event.payload);
                      return (
                        <li key={event.id} className="relative">
                          <span
                            aria-hidden="true"
                            className="absolute -left-[25px] top-1.5 h-2 w-2 rounded-full bg-accent ring-4 ring-surface"
                          />
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                            <p className="text-[13px] font-medium leading-5 text-ink">
                              {humanizeToken(event.event_type)}
                            </p>
                            {event.stage ? <StageChip stage={event.stage} /> : null}
                            <time
                              dateTime={event.created_at}
                              title={formatDateTime(event.created_at)}
                              className="ml-auto shrink-0 text-[11px] text-muted"
                            >
                              {formatRelativeTime(event.created_at)}
                            </time>
                          </div>
                          <p className="mt-0.5 text-xs leading-5 text-muted">
                            {event.research_id ? (
                              <Link
                                to={`/research/${event.research_id}`}
                                onClick={() => event.research_id && selectResearch(event.research_id)}
                                className="link"
                              >
                                {event.research_title ?? 'Research'}
                              </Link>
                            ) : (
                              <span>{event.research_title ?? 'Workspace'}</span>
                            )}
                            {event.actor ? (
                              <>
                                {' · '}by <span className="font-medium text-ink-soft">{humanizeToken(event.actor)}</span>
                              </>
                            ) : null}
                          </p>
                          {summary ? (
                            <p className="mt-1 line-clamp-2 text-xs leading-5 text-ink-soft">{summary}</p>
                          ) : null}
                          {hasPayloadContent(event.payload) ? (
                            <JsonDisclosure
                              summary="Event payload"
                              value={event.payload}
                              className="mt-1.5 bg-surface"
                            />
                          ) : null}
                        </li>
                      );
                    })}
                  </ol>
                  {(data.recent_activity.length ?? 0) > activity.length ? (
                    <p className="mt-4 text-xs text-muted">
                      Showing the latest {activity.length} of {formatNumber(data.recent_activity.length)} events.
                    </p>
                  ) : null}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* --------------------------- Projects & research ----------------------- */}
      <Card className="overflow-hidden" id="projects">
        <CardHeader>
          <div>
            <CardTitle>Projects &amp; research</CardTitle>
            <CardDescription>
              Open an investigation to see its question, workflow, tasks, and evidence trail.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button variant="secondary" size="sm" leftIcon={<Plus />} onClick={() => setProjectDialogOpen(true)}>
              New project
            </Button>
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<Plus />}
              onClick={() => setResearchDialog({ open: true })}
            >
              New research
            </Button>
          </div>
        </CardHeader>

        {catalog.isLoading ? (
          <CardContent>
            <div role="status" aria-live="polite" className="grid gap-4 xl:grid-cols-2">
              <span className="sr-only">Loading projects and research…</span>
              {Array.from({ length: 2 }, (_, index) => (
                <SkeletonCard key={index} />
              ))}
            </div>
          </CardContent>
        ) : catalog.isError ? (
          <CardContent>
            <ErrorState error={catalog.error} onRetry={catalog.refetch} />
          </CardContent>
        ) : projects.length === 0 ? (
          <CardContent>
            <EmptyState
              icon={Microscope}
              title="Start with a research question"
              description={
                <div className="text-left">
                  <p>ORION works best on a focused, answerable question. Here is how an investigation moves:</p>
                  <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-left marker:font-medium marker:text-accent">
                    <li>Create a project and a research question.</li>
                    <li>Start the workflow — literature search, source analysis, hypotheses, and experiment design run in the background.</li>
                    <li>Review and approve experiments, then continue to execution, audit, and a structured report.</li>
                  </ol>
                  <p className="mt-3">You can also browse literature and add sources before starting.</p>
                </div>
              }
              action={
                <Button variant="primary" leftIcon={<Plus />} onClick={() => setProjectDialogOpen(true)}>
                  Create your first project
                </Button>
              }
            />
          </CardContent>
        ) : (
          <>
            <div className="px-5 pt-4">
              <Tabs
                items={projectTabs}
                value={filter}
                onValueChange={setFilter}
                ariaLabel="Filter projects by status"
              />
            </div>
            <CardContent className="space-y-4">
              {catalog.projectsTotal > projects.length ? (
                <p className="rounded-lg border border-dashed border-line px-3 py-2 text-xs leading-5 text-muted">
                  Showing {projects.length} of {formatNumber(catalog.projectsTotal)} projects. Pagination
                  for projects arrives with the next API update.
                </p>
              ) : null}
              {filteredProjects.length === 0 ? (
                <EmptyState
                  compact
                  icon={Layers}
                  title={`No ${filter === 'ALL' ? '' : humanizeToken(filter).toLowerCase()} projects`}
                  description="No project matches this status filter. Switch to “All” to see every project."
                  action={
                    <Button variant="secondary" size="sm" onClick={() => setFilter('ALL')}>
                      Show all projects
                    </Button>
                  }
                />
              ) : (
                <div className="grid gap-4 xl:grid-cols-2">
                  {filteredProjects.map((project) => {
                    const projectResearch = researchesByProject.get(project.id) ?? [];
                    const canCreateResearch = project.status === 'DRAFT' || project.status === 'ACTIVE';
                    const canArchive = project.status !== 'ARCHIVED';
                    const canComplete = project.status === 'ACTIVE';
                    const canDelete = project.research_count === 0 && project.status !== 'ARCHIVED';
                    const totalResearch = catalog.researchTotals[project.id] ?? project.research_count;
                    return (
                      <article
                        key={project.id}
                        className="flex flex-col rounded-xl border border-line bg-surface p-5 shadow-card transition-colors hover:border-line-strong/70"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-2">
                              <h3 className="font-serif text-lg font-semibold leading-snug tracking-tight text-ink">
                                {project.title}
                              </h3>
                              <ProjectStatusChip status={project.status} />
                            </div>
                            {project.description ? (
                              <p className="mt-1.5 line-clamp-2 max-w-2xl text-[13px] leading-5 text-muted">
                                {project.description}
                              </p>
                            ) : (
                              <p className="mt-1.5 text-[13px] italic leading-5 text-muted/80">No description</p>
                            )}
                          </div>
                          <span className="shrink-0 rounded-md border border-line bg-surface-subtle px-2 py-1 font-mono text-[10.5px] text-muted">
                            {formatNumber(project.research_count)} {pluralize(project.research_count, 'research', 'research')}
                          </span>
                        </div>

                        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11.5px] text-muted">
                          <span>Created {formatDate(project.created_at)}</span>
                          <span title={formatDateTime(project.updated_at)}>
                            Updated {formatRelativeTime(project.updated_at)}
                          </span>
                        </div>

                        <div className="mt-4 flex-1 border-t border-line pt-3.5">
                          {projectResearch.length === 0 ? (
                            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-dashed border-line px-3 py-3">
                              <p className="text-[13px] leading-5 text-muted">
                                {canCreateResearch
                                  ? 'No research in this project yet.'
                                  : 'No research in this project. It is read-only.'}
                              </p>
                              {canCreateResearch ? (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  leftIcon={<Plus />}
                                  onClick={() => setResearchDialog({ open: true, projectId: project.id })}
                                >
                                  New research
                                </Button>
                              ) : null}
                            </div>
                          ) : (
                            <>
                              <ul className="space-y-1">
                                {projectResearch.map((research) => (
                                  <li key={research.id}>
                                    <Link
                                      to={`/research/${research.id}`}
                                      onClick={() => selectResearch(research.id)}
                                      className="group flex items-start justify-between gap-3 rounded-lg border border-transparent px-2.5 py-2 text-left transition-colors hover:border-line hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50"
                                      aria-label={`Open research workspace: ${research.title}`}
                                    >
                                      <span className="min-w-0 flex-1">
                                        <span className="flex flex-wrap items-center gap-2">
                                          <span className="text-[13.5px] font-medium leading-5 text-ink group-hover:text-accent">
                                            {research.title}
                                          </span>
                                          <ResearchStatusChip status={research.status} />
                                        </span>
                                        <span className="mt-0.5 line-clamp-1 block text-xs leading-5 text-muted">
                                          {research.question}
                                        </span>
                                      </span>
                                      <span className="mt-0.5 flex shrink-0 items-center gap-1 whitespace-nowrap text-[11px] text-muted">
                                        {formatRelativeTime(research.updated_at)}
                                        <ChevronRight aria-hidden="true" className="h-3.5 w-3.5" />
                                      </span>
                                    </Link>
                                  </li>
                                ))}
                              </ul>
                              {totalResearch > projectResearch.length ? (
                                <p className="mt-1.5 px-2.5 text-[11px] text-muted">
                                  Showing {projectResearch.length} of {formatNumber(totalResearch)} research
                                  in this project.
                                </p>
                              ) : null}
                              {canCreateResearch ? (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  className="mt-1.5"
                                  leftIcon={<Plus />}
                                  onClick={() => setResearchDialog({ open: true, projectId: project.id })}
                                >
                                  New research
                                </Button>
                              ) : null}
                            </>
                          )}
                        </div>

                        {canComplete || canArchive || canDelete ? (
                          <div className="mt-4 flex flex-wrap items-center gap-1 border-t border-line pt-3">
                            {canComplete ? (
                              <Button
                                variant="ghost"
                                size="sm"
                                leftIcon={<CheckCircle2 />}
                                onClick={() => openConfirm('complete', project)}
                              >
                                Mark complete
                              </Button>
                            ) : null}
                            {canArchive ? (
                              <Button
                                variant="ghost"
                                size="sm"
                                leftIcon={<Archive />}
                                onClick={() => openConfirm('archive', project)}
                              >
                                Archive
                              </Button>
                            ) : null}
                            {canDelete ? (
                              <Button
                                variant="ghost"
                                size="sm"
                                className="text-danger hover:bg-danger-soft hover:text-danger"
                                leftIcon={<Trash2 />}
                                onClick={() => openConfirm('delete', project)}
                              >
                                Delete
                              </Button>
                            ) : null}
                          </div>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
              )}
              {catalog.researches.length === 0 ? (
                <p className="text-xs leading-5 text-muted">
                  Projects exist but no research has been created. Use <span className="font-medium text-ink-soft">New research</span> on
                  a project card to add a question and start the workflow.
                </p>
              ) : null}
            </CardContent>
          </>
        )}
      </Card>

      {/* --------------------------- Recent findings --------------------------- */}
      {canRenderOverviewSections && data ? (
        <Card className="overflow-hidden">
          <CardHeader>
            <div>
              <CardTitle>Recent audit findings</CardTitle>
              <CardDescription>
                Checks raised by ORION&rsquo;s audit passes. Verification method shows whether a
                finding is deterministic, metadata-based, human, or a model review.
              </CardDescription>
            </div>
            <ShieldCheck aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
          </CardHeader>
          <CardContent className="pt-4">
            {findings.length === 0 ? (
              <EmptyState
                compact
                icon={ShieldCheck}
                title="No audit findings yet"
                description="Audits run after experiments are executed. Findings will appear here with their severity, evidence, and verification method."
              />
            ) : (
              <>
                <ul className="grid gap-3 lg:grid-cols-2">
                  {findings.map((finding) => (
                    <li
                      key={finding.id}
                      className="flex flex-col gap-2 rounded-lg border border-line bg-surface-subtle/40 p-3.5"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <AuditResultChip result={finding.result} />
                        <SeverityChip severity={finding.severity} />
                        <span className="meta-mono">{finding.check_id}</span>
                        <time
                          dateTime={finding.timestamp}
                          title={formatDateTime(finding.timestamp)}
                          className="ml-auto shrink-0 text-[11px] text-muted"
                        >
                          {formatRelativeTime(finding.timestamp)}
                        </time>
                      </div>
                      <p className="text-[13px] leading-5 text-ink-soft">{finding.message}</p>
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[11px] text-muted">
                        {finding.research_id ? (
                          <Link
                            to={`/research/${finding.research_id}`}
                            onClick={() => finding.research_id && selectResearch(finding.research_id)}
                            className="link"
                          >
                            {finding.research_title ?? 'Open research'}
                          </Link>
                        ) : (
                          <span>{finding.research_title ?? 'Workspace audit'}</span>
                        )}
                        {finding.verification_method ? (
                          <VerificationMethodChip method={finding.verification_method} />
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ul>
                {data.recent_findings.length > findings.length ? (
                  <p className="mt-4 text-xs text-muted">
                    Showing the latest {findings.length} of {formatNumber(data.recent_findings.length)} findings.
                    Open Reports for the complete audit history.
                  </p>
                ) : null}
              </>
            )}
          </CardContent>
        </Card>
      ) : null}

      {/* --------------------------------- Dialogs ----------------------------- */}
      <NewProjectDialog
        open={projectDialogOpen}
        onClose={() => setProjectDialogOpen(false)}
        onCreated={(project) => {
          setProjectDialogOpen(false);
          setResearchDialog({ open: true, projectId: project.id });
        }}
      />
      <NewResearchDialog
        open={researchDialog.open}
        initialProjectId={researchDialog.projectId}
        onClose={() => setResearchDialog({ open: false })}
        onCreated={handleResearchCreated}
        onRequestProject={() => {
          setResearchDialog({ open: false });
          setProjectDialogOpen(true);
        }}
      />

      <Dialog
        open={confirm !== null}
        onClose={() => {
          if (!confirmPending) setConfirm(null);
        }}
        preventClose={confirmPending}
        title={confirmTitle}
        description={confirm ? `“${confirm.project.title}”` : undefined}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirm(null)} disabled={confirmPending}>
              Cancel
            </Button>
            <Button
              variant={confirm?.kind === 'delete' ? 'danger' : 'primary'}
              loading={confirmPending}
              onClick={() => {
                if (!confirm) return;
                if (confirm.kind === 'delete') {
                  deleteMutation.mutate(confirm.project.id);
                } else {
                  statusMutation.mutate({
                    projectId: confirm.project.id,
                    status: confirm.kind === 'archive' ? 'ARCHIVED' : 'COMPLETED',
                  });
                }
              }}
            >
              {confirm?.kind === 'archive' ? 'Archive project' : confirm?.kind === 'complete' ? 'Mark complete' : 'Delete project'}
            </Button>
          </>
        }
      >
        {confirmError ? (
          <ErrorState error={confirmError} compact />
        ) : (
          <p className="text-sm leading-6 text-ink-soft">{confirmBody}</p>
        )}
      </Dialog>
    </div>
  );
}
