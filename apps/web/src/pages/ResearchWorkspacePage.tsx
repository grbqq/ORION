import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  Clock,
  FileText,
  FlaskConical,
  Info,
  Lightbulb,
  ListChecks,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';

import {
  ClaimOriginBadge,
  ClaimSupportChip,
  ExperimentStatusChip,
  HypothesisStatusChip,
  SourceProviderChip,
  SourceVerificationChip,
  StageChip,
  TaskStatusChip,
} from '@/components/common/badges';
import { ExternalLink } from '@/components/common/ExternalLink';
import { LiveStatusChip } from '@/components/common/LiveStatusChip';
import { ClaimDetailDialog } from '@/features/claims/ClaimDetailDialog';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { JsonDisclosure } from '@/components/common/JsonBlock';
import { Button, buttonClass } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { PageHeader } from '@/components/ui/PageHeader';
import { PageSkeleton, Skeleton } from '@/components/ui/Skeleton';
import { Tabs, type TabItem } from '@/components/ui/Tabs';
import { WorkflowJobsCard } from '@/features/workspace/WorkflowJobsCard';
import { WorkflowStatusCard } from '@/features/workspace/WorkflowStatusCard';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import {
  useClaims,
  useExperiments,
  useHypotheses,
  useProject,
  useResearch,
  useResearchSources,
  useResearchTasks,
  invalidateForLiveEvents,
} from '@/hooks/queries';
import { useResearchEventStream } from '@/hooks/useResearchEventStream';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { isEndpointUnavailable } from '@/lib/errors';
import {
  formatAuthorList,
  formatDate,
  formatDateTime,
  formatNumber,
  formatRelativeTime,
  humanizeToken,
  pluralize,
  truncate,
} from '@/lib/format';
import { hasPayloadContent, summarizePayload } from '@/lib/payload';
import { mergeResearchEvents, newestEventId, type LiveStreamStatus } from '@/lib/liveStream';
import { experimentTypeLabel, isTerminalResearchStatus, researchPollInterval } from '@/lib/status';
import { doiUrl } from '@/lib/url';
import { getResearchEvents } from '@/services/endpoints';
import { qk } from '@/services/queryKeys';
import type { Page, ResearchEventRead, ResearchStreamEvent } from '@/types/api';

type EvidenceTab = 'sources' | 'hypotheses' | 'experiments' | 'conclusions';

const EVENT_TAIL_LIMIT = 100;
const SUMMARY_ITEMS = 5;
const VISIBLE_EVENTS = 10;

/** Newest events: the API returns events oldest-first, so fetch the tail using `total`. */
async function fetchEventTail(
  researchId: string,
  limit: number,
  signal?: AbortSignal,
): Promise<Page<ResearchEventRead>> {
  const first = await getResearchEvents(researchId, { limit, offset: 0 }, { signal });
  if (first.total <= limit) return first;
  return getResearchEvents(researchId, { limit, offset: Math.max(0, first.total - limit) }, { signal });
}

function RowsSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div role="status" aria-live="polite" className="space-y-2.5">
      <span className="sr-only">Loading…</span>
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="rounded-lg border border-line p-3.5">
          <Skeleton className="h-3.5 w-2/3" />
          <Skeleton className="mt-2.5 h-3 w-1/3" />
        </div>
      ))}
    </div>
  );
}

function PanelLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      className="mt-3 inline-flex items-center gap-1.5 text-[13px] font-medium text-accent underline-offset-4 hover:underline"
    >
      {children}
      <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
    </Link>
  );
}

/**
 * Research workspace: question, workflow status and controls, tasks, event
 * timeline, and a live summary of sources, hypotheses, experiments, and
 * conclusions. Read endpoints are live; lifecycle controls degrade gracefully
 * when the connected API does not expose them yet.
 */
export default function ResearchWorkspacePage() {
  const { researchId } = useParams<{ researchId: string }>();
  const { selectedId, selectResearch } = useResearchSelection();
  const [tab, setTab] = useState<EvidenceTab>('sources');
  const [showAllEvents, setShowAllEvents] = useState(false);
  const [claimDetailId, setClaimDetailId] = useState<string | null>(null);

  useEffect(() => {
    if (researchId && selectedId !== researchId) selectResearch(researchId);
  }, [researchId, selectedId, selectResearch]);

  // A claim dialog is scoped to the research it was opened from.
  useEffect(() => {
    setClaimDetailId(null);
  }, [researchId]);

  const researchQuery = useResearch(researchId);
  const research = researchQuery.data;
  useDocumentTitle(research?.title ?? 'Research workspace');

  const queryClient = useQueryClient();
  const live = research ? researchPollInterval(research) !== false : false;
  const terminal = research ? isTerminalResearchStatus(research.status) : false;
  const childPollMs = live ? 3000 : false;

  // The live SSE feed is primary while work is active; the ref lets the
  // events query (declared before the stream so its cursor can seed it) pick a
  // polling interval from the current connection state. No placeholderData:
  // switching research must never show the previous research's timeline.
  const streamStatusRef = useRef<LiveStreamStatus>('idle');
  const tasksQuery = useResearchTasks(researchId, 100, childPollMs);
  const eventsQuery = useQuery({
    queryKey: [...qk.events(researchId ?? 'none'), { tail: EVENT_TAIL_LIMIT }],
    queryFn: ({ signal }) => fetchEventTail(researchId as string, EVENT_TAIL_LIMIT, signal),
    enabled: Boolean(researchId) && Boolean(research),
    refetchInterval: () => {
      if (!live) return false;
      // While the SSE stream is connected, a slower REST read is just a safety
      // net. When the stream is missing, dropped, or connecting, poll fast.
      return streamStatusRef.current === 'live' ? 15_000 : 2500;
    },
  });
  const sourcesQuery = useResearchSources(
    researchId,
    { limit: SUMMARY_ITEMS, offset: 0 },
    { enabled: Boolean(research), refetchIntervalMs: childPollMs },
  );
  const hypothesesQuery = useHypotheses(
    researchId,
    { limit: SUMMARY_ITEMS, offset: 0 },
    { refetchIntervalMs: childPollMs },
  );
  const experimentsQuery = useExperiments(
    researchId,
    { limit: 100, offset: 0 },
    { enabled: Boolean(research), poll: () => live, pollMs: 3000 },
  );
  const claimsQuery = useClaims(
    researchId,
    { limit: 100, offset: 0 },
    { enabled: Boolean(research), refetchIntervalMs: childPollMs },
  );
  const projectQuery = useProject(research?.project_id, Boolean(research));

  /* ------------------------------ Live events ------------------------------ */

  const pendingLiveEventsRef = useRef<ResearchStreamEvent[]>([]);
  const liveFlushTimerRef = useRef<number | null>(null);

  // Batch SSE invalidations briefly so a burst of frames causes one refetch.
  const handleLiveEvents = useCallback(
    (batch: ResearchStreamEvent[]) => {
      if (!researchId) return;
      const matching = batch.filter(
        (event) => !event.research_id || event.research_id === researchId,
      );
      if (matching.length === 0) return;
      pendingLiveEventsRef.current.push(...matching);
      if (liveFlushTimerRef.current !== null) return;
      liveFlushTimerRef.current = window.setTimeout(() => {
        liveFlushTimerRef.current = null;
        const queued = pendingLiveEventsRef.current;
        pendingLiveEventsRef.current = [];
        if (queued.length > 0) invalidateForLiveEvents(queryClient, researchId, queued);
      }, 350);
    },
    [queryClient, researchId],
  );

  // Drop a pending invalidation batch when switching research or unmounting.
  useEffect(
    () => () => {
      if (liveFlushTimerRef.current !== null) window.clearTimeout(liveFlushTimerRef.current);
      liveFlushTimerRef.current = null;
      pendingLiveEventsRef.current = [];
    },
    [researchId],
  );

  const restEvents = useMemo(() => eventsQuery.data?.items ?? [], [eventsQuery.data]);
  const initialCursor = useMemo(() => newestEventId(restEvents), [restEvents]);
  const eventsSettled = eventsQuery.isSuccess || eventsQuery.isError;

  const stream = useResearchEventStream({
    researchId: researchId ?? null,
    enabled: live,
    terminal,
    ready: eventsSettled,
    initialCursor,
    onEvents: handleLiveEvents,
  });
  const refetchEvents = eventsQuery.refetch;

  useEffect(() => {
    streamStatusRef.current = stream.status;
  }, [stream.status]);

  // Re-sync the REST tail on every meaningful connection change. On "live"
  // this closes the gap between the loaded timeline and opening the stream; on
  // a drop it catches up on events missed while disconnected.
  const previousStreamStatusRef = useRef<LiveStreamStatus | null>(null);
  useEffect(() => {
    const previous = previousStreamStatusRef.current;
    previousStreamStatusRef.current = stream.status;
    if (previous === stream.status) return;
    if (
      stream.status === 'live' ||
      stream.status === 'reconnecting' ||
      stream.status === 'fallback' ||
      stream.status === 'ended'
    ) {
      void refetchEvents();
    }
    if (
      researchId &&
      (stream.status === 'live' ||
        stream.status === 'reconnecting' ||
        stream.status === 'fallback' ||
        stream.status === 'ended')
    ) {
      // Workflow status and durable job state may have changed while the
      // stream was down (or right before it opened).
      void queryClient.invalidateQueries({ queryKey: ['research', researchId] });
      void queryClient.invalidateQueries({ queryKey: ['research-jobs', researchId] });
    }
  }, [stream.status, refetchEvents, queryClient, researchId]);

  const restEventIds = useMemo(() => new Set(restEvents.map((event) => event.id)), [restEvents]);
  const mergedEvents = useMemo(
    () => mergeResearchEvents(restEvents, stream.events),
    [restEvents, stream.events],
  );
  const liveBeyondRest = useMemo(
    () => stream.events.filter((event) => !restEventIds.has(event.id)).length,
    [stream.events, restEventIds],
  );
  // The REST total can lag behind live streamed events until the post-event
  // refetch lands. It is never inflated by adding live events, because a long
  // reconnect replay may include events the REST total already counts.
  const timelineTotal = eventsQuery.data?.total ?? 0;

  const tasks = tasksQuery.data?.items ?? [];
  const completedTasks = tasks.filter((task) => task.status === 'COMPLETED').length;
  const runningTasks = tasks.filter((task) => task.status === 'RUNNING').length;
  const orderedEvents = useMemo(() => [...mergedEvents].reverse(), [mergedEvents]);
  const shownEvents = showAllEvents ? orderedEvents : orderedEvents.slice(0, VISIBLE_EVENTS);

  const experiments = experimentsQuery.data?.items ?? [];
  const proposedExperiments = experiments.filter((experiment) => experiment.status === 'PROPOSED');
  const experimentsComplete =
    experimentsQuery.data !== undefined && experimentsQuery.data.total <= experimentsQuery.data.items.length;
  const proposedCount = experimentsQuery.data
    ? experimentsComplete
      ? proposedExperiments.length
      : null
    : null;

  const conclusionClaims = useMemo(
    () => (claimsQuery.data?.items ?? []).filter((claim) => claim.claim_type === 'CONCLUSION'),
    [claimsQuery.data],
  );

  const evidenceTabs: Array<TabItem<EvidenceTab>> = [
    { value: 'sources', label: 'Sources', count: sourcesQuery.data?.total },
    { value: 'hypotheses', label: 'Hypotheses', count: hypothesesQuery.data?.total },
    { value: 'experiments', label: 'Experiments', count: experimentsQuery.data?.total },
    {
      value: 'conclusions',
      label: 'Conclusions',
      count: claimsQuery.data ? conclusionClaims.length + (research?.analysis_summary ? 1 : 0) : undefined,
    },
  ];

  /* ------------------------------ Loading / error ----------------------------- */

  if (researchQuery.isPending) return <PageSkeleton />;

  if (researchQuery.isError || !research) {
    const notFound = isEndpointUnavailable(researchQuery.error);
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Research workspace"
          title={notFound ? 'Research not found' : 'Research workspace'}
          description={
            notFound
              ? 'This research could not be loaded. It may have been removed, or it belongs to a different workspace.'
              : 'This investigation could not be loaded.'
          }
          actions={
            <Link to="/research" className={buttonClass({ variant: 'secondary', size: 'sm' })}>
              <ArrowLeft aria-hidden="true" className="h-4 w-4" />
              All research
            </Link>
          }
        />
        <ErrorState
          error={researchQuery.error}
          title={notFound ? 'Research not found' : undefined}
          retryLabel="Try again"
          onRetry={() => void researchQuery.refetch()}
          action={
            <Link to="/" className={buttonClass({ variant: 'ghost', size: 'sm' })}>
              Back to overview
            </Link>
          }
        />
      </div>
    );
  }

  const project = projectQuery.data;

  /* --------------------------------- Render ---------------------------------- */

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={
          <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
            <span>Research workspace</span>
            {project ? (
              <>
                <span aria-hidden="true" className="text-line-strong">
                  /
                </span>
                <span className="normal-case tracking-normal text-ink-soft">{project.title}</span>
              </>
            ) : null}
          </span>
        }
        title={research.title}
        description={
          <div className="space-y-2">
            <p className="text-[15px] leading-6 text-ink-soft">{research.question}</p>
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
              <span title={formatDateTime(research.updated_at)}>
                Updated {formatRelativeTime(research.updated_at)}
              </span>
              <span aria-hidden="true">·</span>
              <span className="break-all font-mono text-[11px]">ID {research.id}</span>
            </p>
          </div>
        }
        meta={
          <>
            <StageChip stage={research.stage} />
            {research.pause_requested ? (
              <span className="text-xs font-medium text-warning">Pause requested</span>
            ) : null}
            {research.cancel_requested ? (
              <span className="text-xs font-medium text-warning">Cancellation requested</span>
            ) : null}
          </>
        }
        actions={
          <Link to="/reports" className={buttonClass({ variant: 'secondary', size: 'sm' })}>
            <FileText aria-hidden="true" className="h-4 w-4" />
            Reports
          </Link>
        }
      />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        {/* ------------------------------ Main column ------------------------- */}
        <div className="order-2 min-w-0 space-y-6 xl:order-1">
          {/* Evidence & testing */}
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Evidence &amp; testing</CardTitle>
                <CardDescription>
                  What the workflow has collected and produced so far. Provenance and verification
                  are shown on every item.
                </CardDescription>
              </div>
            </CardHeader>
            <div className="px-5 pt-4">
              <Tabs
                items={evidenceTabs}
                value={tab}
                onValueChange={setTab}
                ariaLabel="Evidence and testing summary"
              />
            </div>
            <CardContent className="pt-4">
              {tab === 'sources' ? (
                <div role="tabpanel" aria-label="Sources">
                  {sourcesQuery.isPending ? (
                    <RowsSkeleton />
                  ) : sourcesQuery.isError ? (
                    <FeatureUnavailable
                      compact
                      feature="Sources"
                      error={sourcesQuery.error}
                      onRetry={() => void sourcesQuery.refetch()}
                    />
                  ) : (sourcesQuery.data?.items.length ?? 0) === 0 ? (
                    <EmptyState
                      compact
                      icon={BookOpen}
                      title="No sources stored yet"
                      description="Search OpenAlex and Crossref from the Literature explorer, or start the workflow so the literature stage can collect sources."
                      action={
                        <Link to="/literature" className={buttonClass({ variant: 'primary', size: 'sm' })}>
                          Open literature explorer
                        </Link>
                      }
                    />
                  ) : (
                    <>
                      <ul className="space-y-2.5">
                        {sourcesQuery.data!.items.slice(0, SUMMARY_ITEMS).map((source) => (
                          <li
                            key={source.id}
                            className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <p className="min-w-0 flex-1 text-[13.5px] font-medium leading-5 text-ink">
                                {source.title}
                              </p>
                              <SourceVerificationChip status={source.verification_status} />
                            </div>
                            <p className="mt-1 text-xs leading-5 text-muted">
                              {formatAuthorList(source.authors, 3)}
                            </p>
                            <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                              {source.publication_year ? <span>{source.publication_year}</span> : null}
                              {source.venue ? <span className="line-clamp-1 max-w-full">{source.venue}</span> : null}
                              <SourceProviderChip provider={source.source_provider} />
                              {source.doi ? (
                                <ExternalLink href={doiUrl(source.doi)} className="text-[11.5px]">
                                  {source.doi}
                                </ExternalLink>
                              ) : null}
                            </div>
                          </li>
                        ))}
                      </ul>
                      <PanelLink to="/literature">
                        View all {formatNumber(sourcesQuery.data!.total)}{' '}
                        {pluralize(sourcesQuery.data!.total, 'source')} in Literature
                      </PanelLink>
                    </>
                  )}
                </div>
              ) : null}

              {tab === 'hypotheses' ? (
                <div role="tabpanel" aria-label="Hypotheses">
                  {hypothesesQuery.isPending ? (
                    <RowsSkeleton />
                  ) : hypothesesQuery.isError ? (
                    <FeatureUnavailable
                      compact
                      feature="Hypotheses"
                      error={hypothesesQuery.error}
                      onRetry={() => void hypothesesQuery.refetch()}
                    />
                  ) : (hypothesesQuery.data?.items.length ?? 0) === 0 ? (
                    <EmptyState
                      compact
                      icon={Lightbulb}
                      title="No hypotheses yet"
                      description="The workflow can propose hypotheses after the literature stage, or you can write a falsifiable hypothesis with its sources and variables in the Hypothesis workspace."
                      action={
                        <Link to="/hypotheses" className={buttonClass({ variant: 'primary', size: 'sm' })}>
                          Open hypothesis workspace
                        </Link>
                      }
                    />
                  ) : (
                    <>
                      <ul className="space-y-2.5">
                        {hypothesesQuery.data!.items.map((hypothesis) => (
                          <li
                            key={hypothesis.id}
                            className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <p className="min-w-0 flex-1 text-[13.5px] leading-5 text-ink">
                                {hypothesis.statement}
                              </p>
                              <HypothesisStatusChip status={hypothesis.status} />
                            </div>
                            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-muted">
                              <span>
                                {hypothesis.supporting_sources.length} supporting{' '}
                                {pluralize(hypothesis.supporting_sources.length, 'source')}
                              </span>
                              <span>
                                {hypothesis.experiment_count}{' '}
                                {pluralize(hypothesis.experiment_count, 'experiment')}
                              </span>
                              <span>Origin: {humanizeToken(hypothesis.origin)}</span>
                            </div>
                          </li>
                        ))}
                      </ul>
                      <PanelLink to="/hypotheses">
                        Open all {formatNumber(hypothesesQuery.data!.total)}{' '}
                        {pluralize(hypothesesQuery.data!.total, 'hypothesis', 'hypotheses')}
                      </PanelLink>
                    </>
                  )}
                </div>
              ) : null}

              {tab === 'experiments' ? (
                <div role="tabpanel" aria-label="Experiments">
                  {experimentsQuery.isPending ? (
                    <RowsSkeleton />
                  ) : experimentsQuery.isError ? (
                    <FeatureUnavailable
                      compact
                      feature="Experiments"
                      error={experimentsQuery.error}
                      onRetry={() => void experimentsQuery.refetch()}
                    />
                  ) : experiments.length === 0 ? (
                    <EmptyState
                      compact
                      icon={FlaskConical}
                      title="No experiments yet"
                      description="Experiments are proposed from hypotheses during the workflow. Proposed experiments wait for your approval before they can run."
                      action={
                        <Link to="/experiments" className={buttonClass({ variant: 'primary', size: 'sm' })}>
                          Open experiment center
                        </Link>
                      }
                    />
                  ) : (
                    <>
                      {proposedExperiments.length > 0 ? (
                        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/30 bg-warning-soft/60 px-3.5 py-2.5">
                          <p className="text-[13px] leading-5 text-ink-soft">
                            <span className="font-medium text-ink">
                              {proposedExperiments.length} proposed{' '}
                              {pluralize(proposedExperiments.length, 'experiment')}
                            </span>{' '}
                            need your decision before the workflow can continue.
                          </p>
                          <Link to="/experiments" className={buttonClass({ variant: 'secondary', size: 'sm' })}>
                            Review experiments
                          </Link>
                        </div>
                      ) : null}
                      <ul className="space-y-2.5">
                        {experiments.slice(0, SUMMARY_ITEMS).map((experiment) => (
                          <li
                            key={experiment.id}
                            className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <p className="min-w-0 flex-1 text-[13.5px] font-medium leading-5 text-ink">
                                {experiment.title}
                              </p>
                              <ExperimentStatusChip status={experiment.status} />
                            </div>
                            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-muted">
                              <span>{experimentTypeLabel(experiment.experiment_type)}</span>
                              <span>
                                {experiment.run_count} {pluralize(experiment.run_count, 'run')}
                              </span>
                              <span>Created {formatDate(experiment.created_at)}</span>
                            </div>
                          </li>
                        ))}
                      </ul>
                      <PanelLink to="/experiments">
                        Open all {formatNumber(experimentsQuery.data!.total)}{' '}
                        {pluralize(experimentsQuery.data!.total, 'experiment')}
                      </PanelLink>
                    </>
                  )}
                </div>
              ) : null}

              {tab === 'conclusions' ? (
                <div role="tabpanel" aria-label="Conclusions" className="space-y-3.5">
                  {research.analysis_summary ? (
                    <div className="rounded-lg border border-line bg-surface-subtle/50 p-3.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-[13px] font-semibold text-ink">Workflow analysis summary</h3>
                        <span className="rounded-md border border-line bg-surface px-2 py-0.5 text-[10.5px] font-medium text-muted">
                          Workflow output
                        </span>
                      </div>
                      <p className="mt-2 whitespace-pre-line text-[13px] leading-6 text-ink-soft">
                        {research.analysis_summary}
                      </p>
                      <p className="mt-2.5 flex items-start gap-1.5 text-[12px] leading-5 text-muted">
                        <Info aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        Generated by the research workflow. Check it against cited sources and
                        experiment results; it is not itself a verified finding.
                      </p>
                    </div>
                  ) : null}

                  {claimsQuery.isPending ? (
                    <RowsSkeleton rows={2} />
                  ) : claimsQuery.isError ? (
                    <FeatureUnavailable
                      compact
                      feature="Claims"
                      error={claimsQuery.error}
                      onRetry={() => void claimsQuery.refetch()}
                    />
                  ) : conclusionClaims.length === 0 ? (
                    research.analysis_summary ? null : (
                      <EmptyState
                        compact
                        icon={CheckCircle2}
                        title="No conclusions recorded yet"
                        description="Conclusions appear after the analysis stage, or when the workflow writes claims. Each one shows whether it came from a model, a source, or an experiment."
                      />
                    )
                  ) : (
                    <>
                      <ul className="space-y-2.5">
                        {conclusionClaims.slice(0, 8).map((claim) => (
                          <li
                            key={claim.id}
                            className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                          >
                            <p className="text-[13.5px] leading-5 text-ink">{claim.statement}</p>
                            <div className="mt-2 flex flex-wrap items-center gap-1.5">
                              <ClaimOriginBadge origin={claim.origin} />
                              <ClaimSupportChip status={claim.support_status} />
                              <span className="meta-mono">
                                {claim.citation_count} {pluralize(claim.citation_count, 'citation')} ·{' '}
                                {claim.evidence_count} {pluralize(claim.evidence_count, 'evidence record')}
                              </span>
                            </div>
                            <div className="mt-2">
                              <Button
                                variant="ghost"
                                size="sm"
                                rightIcon={<ArrowRight />}
                                onClick={() => setClaimDetailId(claim.id)}
                                aria-label={`Inspect claim and support evidence: ${truncate(claim.statement, 80)}`}
                              >
                                Inspect claim &amp; evidence
                              </Button>
                            </div>
                          </li>
                        ))}
                      </ul>
                      {conclusionClaims.length > 8 ? (
                        <p className="text-xs text-muted">
                          Showing 8 of {formatNumber(conclusionClaims.length)} conclusion claims in the
                          first 100 claims.
                        </p>
                      ) : null}
                      <p className="text-xs leading-5 text-muted">
                        Origin and support status are recorded per claim. “Evidence linked” means a
                        citation exists — it is not the same as “supported”. Open a claim to inspect its
                        citations and evidence, and to run or review advisory support verification.
                      </p>
                    </>
                  )}
                  {claimsQuery.data && claimsQuery.data.total > claimsQuery.data.items.length ? (
                    <p className="text-xs text-muted">
                      Conclusions are filtered from the first {claimsQuery.data.items.length} of{' '}
                      {formatNumber(claimsQuery.data.total)} claims.
                    </p>
                  ) : null}
                </div>
              ) : null}
            </CardContent>
          </Card>

          {/* Workflow tasks */}
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Workflow tasks</CardTitle>
                <CardDescription>Planned and completed steps for this investigation.</CardDescription>
              </div>
              {tasksQuery.data ? (
                <div className="flex shrink-0 flex-col items-end gap-1.5">
                  <span className="rounded-md border border-line bg-surface-subtle px-2 py-1 font-mono text-[10.5px] text-muted">
                    {completedTasks}/{tasksQuery.data.total} complete
                  </span>
                  <div
                    role="progressbar"
                    aria-label="Workflow task completion"
                    aria-valuemin={0}
                    aria-valuemax={tasksQuery.data.total}
                    aria-valuenow={completedTasks}
                    aria-valuetext={`${completedTasks} of ${tasksQuery.data.total} tasks complete`}
                    className="h-1.5 w-28 overflow-hidden rounded-full bg-line/70"
                  >
                    <div
                      className="h-full rounded-full bg-accent transition-[width] duration-500"
                      style={{
                        width: `${
                          tasksQuery.data.total > 0
                            ? Math.min(100, (completedTasks / tasksQuery.data.total) * 100)
                            : 0
                        }%`,
                      }}
                    />
                  </div>
                  {runningTasks > 0 ? (
                    <span className="text-[10.5px] text-muted">{runningTasks} running</span>
                  ) : null}
                </div>
              ) : null}
            </CardHeader>
            <CardContent className="pt-4">
              {tasksQuery.isPending ? (
                <RowsSkeleton rows={4} />
              ) : tasksQuery.isError ? (
                <FeatureUnavailable
                  compact
                  feature="Workflow tasks"
                  error={tasksQuery.error}
                  onRetry={() => void tasksQuery.refetch()}
                />
              ) : tasks.length === 0 ? (
                <EmptyState
                  compact
                  icon={ListChecks}
                  title="No workflow tasks yet"
                  description={
                    research.status === 'DRAFT'
                      ? 'Tasks are created when the workflow starts. Use “Start workflow” in the status panel.'
                      : 'No tasks have been recorded for this research yet. Tasks appear as the workflow plans its work.'
                  }
                />
              ) : (
                <>
                  <ol className="space-y-2.5">
                    {tasks.map((task, index) => (
                      <li
                        key={task.id}
                        className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                      >
                        <div className="flex items-start gap-3">
                          <span
                            aria-hidden="true"
                            className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-line bg-surface font-mono text-[10.5px] text-muted"
                          >
                            {task.order_index >= 0 ? task.order_index + 1 : index + 1}
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <p className="min-w-0 flex-1 text-[13.5px] font-medium leading-5 text-ink">
                                {task.title}
                              </p>
                              <TaskStatusChip status={task.status} />
                            </div>
                            {task.description ? (
                              <p className="mt-1 text-[13px] leading-5 text-muted">{task.description}</p>
                            ) : null}
                            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-muted">
                              <StageChip stage={task.stage} />
                              {task.started_at ? (
                                <span title={formatDateTime(task.started_at)}>
                                  Started {formatRelativeTime(task.started_at)}
                                </span>
                              ) : null}
                              {task.completed_at ? (
                                <span title={formatDateTime(task.completed_at)}>
                                  Completed {formatRelativeTime(task.completed_at)}
                                </span>
                              ) : null}
                            </div>
                            {hasPayloadContent(task.result) ? (
                              <JsonDisclosure summary="Task result" value={task.result} className="mt-2" />
                            ) : null}
                          </div>
                        </div>
                      </li>
                    ))}
                  </ol>
                  {tasksQuery.data && tasksQuery.data.total > tasks.length ? (
                    <p className="mt-3 text-xs text-muted">
                      Showing the first {tasks.length} of {formatNumber(tasksQuery.data.total)} tasks.
                    </p>
                  ) : null}
                </>
              )}
            </CardContent>
          </Card>

          {/* Event timeline */}
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Event timeline</CardTitle>
                <CardDescription>
                  Append-only record of what happened, newest first. While the workflow is active,
                  new events stream in live; payloads are shown raw.
                </CardDescription>
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1.5">
                {stream.status !== 'idle' ? (
                  <LiveStatusChip
                    status={stream.status}
                    attempts={stream.attempts}
                    retrying={stream.retrying}
                    lastEventAt={stream.lastEventAt}
                  />
                ) : (
                  <Clock aria-hidden="true" className="h-4 w-4 text-muted" />
                )}
                {stream.lastEventAt ? (
                  <span
                    className="text-[10.5px] text-muted"
                    title={formatDateTime(stream.lastEventAt)}
                  >
                    last event {formatRelativeTime(stream.lastEventAt)}
                  </span>
                ) : null}
              </div>
            </CardHeader>
            <CardContent className="pt-4">
              {eventsQuery.isPending ? (
                <RowsSkeleton rows={4} />
              ) : eventsQuery.isError && orderedEvents.length === 0 ? (
                <FeatureUnavailable
                  compact
                  feature="Event timeline"
                  error={eventsQuery.error}
                  onRetry={() => void eventsQuery.refetch()}
                />
              ) : orderedEvents.length === 0 ? (
                <EmptyState
                  compact
                  icon={Activity}
                  title="No events recorded"
                  description="Events appear here as soon as this research is created, its workflow performs an action, or it is started. While the workflow is active the timeline updates live."
                />
              ) : (
                <>
                  {eventsQuery.isError ? (
                    <p className="mb-3 flex items-start gap-2 rounded-lg border border-warning/30 bg-warning-soft/60 px-3.5 py-2.5 text-[12px] leading-5 text-ink-soft">
                      <Info aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" />
                      Event history could not be loaded from the REST timeline; showing only the live
                      events received over the stream.
                    </p>
                  ) : null}
                  <ol className="relative ml-1.5 space-y-4 border-l border-line pl-5">
                    {shownEvents.map((event) => {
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
                            by{' '}
                            <span className="font-medium text-ink-soft">
                              {humanizeToken(event.actor) || 'system'}
                            </span>
                            {' · '}
                            <span title={event.event_type}>{event.event_type}</span>
                          </p>
                          {summary ? (
                            <p className="mt-1 line-clamp-2 text-xs leading-5 text-ink-soft">{summary}</p>
                          ) : null}
                          {hasPayloadContent(event.payload) ? (
                            <JsonDisclosure summary="Event payload" value={event.payload} className="mt-1.5 bg-surface" />
                          ) : null}
                        </li>
                      );
                    })}
                  </ol>
                  {orderedEvents.length > VISIBLE_EVENTS ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="mt-2"
                      onClick={() => setShowAllEvents((current) => !current)}
                      rightIcon={<ChevronDown />}
                    >
                      {showAllEvents
                        ? 'Show fewer events'
                        : `Show all ${orderedEvents.length} events in this view`}
                    </Button>
                  ) : null}
                  {timelineTotal > orderedEvents.length ? (
                    <p className="mt-2 text-xs text-muted">
                      Newest {orderedEvents.length} of {formatNumber(timelineTotal)} events are shown.
                      Older events are available through the API.
                    </p>
                  ) : null}
                  {liveBeyondRest > 0 ? (
                    <p className="mt-1 text-[11px] text-muted">
                      {formatNumber(liveBeyondRest)} live{' '}
                      {liveBeyondRest === 1 ? 'event' : 'events'} received over the stream.
                    </p>
                  ) : null}
                </>
              )}
            </CardContent>
          </Card>
        </div>

        {/* -------------------------------- Sidebar --------------------------- */}
        <aside className="order-1 min-w-0 space-y-4 xl:order-2">
          <WorkflowStatusCard
            research={research}
            proposedExperimentCount={proposedCount}
            experimentsKnown={experimentsQuery.data !== undefined}
            feed={stream}
          />

          <WorkflowJobsCard
            key={research.id}
            researchId={research.id}
            researchStatus={research.status}
          />

          {/* Project overview */}
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Project overview</CardTitle>
                <CardDescription>The container, objectives, and identifiers for this work.</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-4 pt-4">
              {projectQuery.isPending ? (
                <div role="status" aria-live="polite" className="space-y-2">
                  <span className="sr-only">Loading project…</span>
                  <Skeleton className="h-4 w-2/3" />
                  <Skeleton className="h-3 w-1/2" />
                </div>
              ) : projectQuery.isError ? (
                <ErrorState error={projectQuery.error} compact onRetry={() => void projectQuery.refetch()} />
              ) : project ? (
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-serif text-base font-semibold leading-snug tracking-tight text-ink">
                      {project.title}
                    </h3>
                    <span className="rounded-md border border-line bg-surface-subtle px-2 py-0.5 text-[10.5px] font-medium capitalize text-muted">
                      {humanizeToken(project.status)}
                    </span>
                  </div>
                  {project.description ? (
                    <p className="mt-1.5 text-[13px] leading-5 text-muted">
                      {truncate(project.description, 280)}
                    </p>
                  ) : null}
                </div>
              ) : null}

              <div>
                <h3 className="eyebrow">Objectives</h3>
                {research.objectives.length > 0 ? (
                  <ul className="mt-2 space-y-1.5">
                    {research.objectives.map((objective, index) => (
                      <li key={index} className="flex items-start gap-2 text-[13px] leading-5 text-ink-soft">
                        <span
                          aria-hidden="true"
                          className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-line bg-surface font-mono text-[9px] text-muted"
                        >
                          {index + 1}
                        </span>
                        <span>{objective}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1.5 text-[13px] leading-5 text-muted">
                    No objectives were added to this research.
                  </p>
                )}
              </div>

              <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-t border-line pt-3.5">
                <div>
                  <dt className="eyebrow">Created</dt>
                  <dd className="mt-0.5 text-[12.5px] leading-5 text-ink-soft">
                    {formatDate(research.created_at)}
                  </dd>
                </div>
                <div>
                  <dt className="eyebrow">Started</dt>
                  <dd className="mt-0.5 text-[12.5px] leading-5 text-ink-soft">
                    {research.started_at ? formatDateTime(research.started_at) : 'Not started'}
                  </dd>
                </div>
                <div>
                  <dt className="eyebrow">Completed</dt>
                  <dd className="mt-0.5 text-[12.5px] leading-5 text-ink-soft">
                    {research.completed_at ? formatDateTime(research.completed_at) : 'Not completed'}
                  </dd>
                </div>
                <div>
                  <dt className="eyebrow">Provider configuration</dt>
                  <dd
                    className="mt-0.5 truncate font-mono text-[11.5px] leading-5 text-ink-soft"
                    title={research.provider_configuration_id ?? undefined}
                  >
                    {research.provider_configuration_id
                      ? `${research.provider_configuration_id.slice(0, 8)}…`
                      : 'Not recorded'}
                  </dd>
                </div>
              </dl>
            </CardContent>
          </Card>
        </aside>
      </div>

      <ClaimDetailDialog
        key={claimDetailId ?? 'closed'}
        claimId={claimDetailId}
        onClose={() => setClaimDetailId(null)}
      />
    </div>
  );
}
