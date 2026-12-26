import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  ArrowRight,
  Check,
  ChevronRight,
  FlaskConical,
  Info,
  Play,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import {
  ExperimentStatusChip,
  HypothesisStatusChip,
  ResearchStatusChip,
  RunStatusChip,
} from '@/components/common/badges';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { JsonDisclosure } from '@/components/common/JsonBlock';
import { ResearchRequiredState } from '@/components/common/ResearchRequiredState';
import { Button, buttonClass } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Dialog } from '@/components/ui/Dialog';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { PageHeader } from '@/components/ui/PageHeader';
import { Skeleton, SkeletonText } from '@/components/ui/Skeleton';
import { Textarea } from '@/components/ui/Textarea';
import { RunDetailDialog } from '@/features/experiments/RunDetailDialog';
import {
  ArtifactRow,
  LogArtifactBlock,
  isLogArtifact,
} from '@/features/experiments/RunArtifacts';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useMediaQuery } from '@/hooks/useMediaQuery';
import {
  invalidateExperimentQueries,
  useExperiment,
  useExperimentRuns,
  useExperiments,
  useHypotheses,
  useResearch,
} from '@/hooks/queries';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { useToast } from '@/hooks/useToast';
import { cn } from '@/lib/cn';
import {
  formatDate,
  formatDateTime,
  formatMetricValue,
  formatRelativeTime,
  humanizeToken,
  pluralize,
  truncate,
} from '@/lib/format';
import { experimentTypeLabel } from '@/lib/status';
import {
  approveExperiment,
  rejectExperiment,
  runExperiment,
} from '@/services/endpoints';
import type {
  EvaluationCriterion,
  ExperimentRead,
  ExperimentRunRead,
  HypothesisRead,
} from '@/types/api';
import { formatDuration } from '@/lib/format';

/**
 * Experiment center: review proposed experiments, approve or reject them, run
 * approved experiments, and inspect protocol, configuration, runs, metrics,
 * reproducibility metadata, and artifacts. Live while an experiment or run is
 * RUNNING/QUEUED.
 */
export default function ExperimentsPage() {
  useDocumentTitle('Experiments');
  const { selectedId } = useResearchSelection();

  if (!selectedId) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Experiments"
          title="Experiment center"
          description="Review proposed experiments, approve or reject them, run approved experiments, and inspect metrics, reproducibility metadata, and artifacts."
        />
        <ResearchRequiredState feature="experiment center" />
      </div>
    );
  }

  return <ExperimentCenter key={selectedId} researchId={selectedId} />;
}

function protocolItemLabel(item: unknown): string {
  if (typeof item === 'string') return item;
  if (item && typeof item === 'object') {
    const record = item as Record<string, unknown>;
    if (typeof record.name === 'string') {
      const extras = [record.role, record.description].filter(
        (value): value is string => typeof value === 'string' && value.length > 0,
      );
      return extras.length > 0 ? `${record.name} (${extras.join(' · ')})` : record.name;
    }
    try {
      return JSON.stringify(item);
    } catch {
      return String(item);
    }
  }
  return String(item ?? '');
}

function ExperimentCenter({ researchId }: { researchId: string }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const isDesktop = useMediaQuery('(min-width: 1280px)');
  const detailRef = useRef<HTMLDivElement>(null);

  const [detailId, setDetailId] = useState<string | null>(null);
  const [openRunId, setOpenRunId] = useState<string | null>(null);
  const [rejectTarget, setRejectTarget] = useState<ExperimentRead | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [actionError, setActionError] = useState<{ experimentId: string; error: unknown } | null>(null);

  const researchQuery = useResearch(researchId);
  const research = researchQuery.data;

  const experimentsQuery = useExperiments(
    researchId,
    { limit: 100, offset: 0 },
    {
      poll: (data) => data?.items.some((experiment) => experiment.status === 'RUNNING') ?? false,
      pollMs: 2500,
    },
  );
  const experiments = useMemo(() => experimentsQuery.data?.items ?? [], [experimentsQuery.data]);
  const proposedExperiments = experiments.filter((experiment) => experiment.status === 'PROPOSED');

  const hypothesesQuery = useHypotheses(researchId, { limit: 100, offset: 0 });
  const hypothesisById = useMemo(() => {
    const map = new Map<string, HypothesisRead>();
    for (const hypothesis of hypothesesQuery.data?.items ?? []) map.set(hypothesis.id, hypothesis);
    return map;
  }, [hypothesesQuery.data]);

  // Keep a valid selection in sync with the list; wait for in-flight refreshes.
  useEffect(() => {
    if (experimentsQuery.isFetching) return;
    if (experiments.length === 0) {
      if (detailId !== null) setDetailId(null);
      return;
    }
    if (!detailId || !experiments.some((experiment) => experiment.id === detailId)) {
      setDetailId(experiments[0]?.id ?? null);
    }
  }, [experiments, detailId, experimentsQuery.isFetching]);

  useEffect(() => {
    setActionError(null);
  }, [detailId]);

  const experimentQuery = useExperiment(detailId, {
    poll: (data) => data?.status === 'RUNNING',
    pollMs: 2000,
  });
  const selectedExperiment = experimentQuery.data ?? experiments.find((experiment) => experiment.id === detailId) ?? null;

  const runsQuery = useExperimentRuns(
    detailId,
    { limit: 50, offset: 0 },
    {
      poll: (data) =>
        data?.items.some((run) => run.status === 'QUEUED' || run.status === 'RUNNING') ?? false,
      pollMs: 2000,
    },
  );

  const approveMutation = useMutation({
    mutationFn: ({ experimentId }: { experimentId: string }) => approveExperiment(experimentId),
    onSuccess: () => {
      void invalidateExperimentQueries(queryClient, researchId);
      setActionError(null);
      toast.success(
        'Experiment approved',
        'Run it here, or continue the research workflow from the workspace to execute approved experiments.',
      );
    },
    onError: (error, variables) => setActionError({ experimentId: variables.experimentId, error }),
  });

  const rejectMutation = useMutation({
    mutationFn: ({ experimentId, reason }: { experimentId: string; reason?: string }) =>
      rejectExperiment(experimentId, reason),
    onSuccess: (_updated, variables) => {
      void invalidateExperimentQueries(queryClient, researchId);
      setRejectTarget(null);
      setRejectReason('');
      if (variables.experimentId === detailId) setActionError(null);
      toast.success('Experiment rejected', 'It will not be executed. The hypothesis status may change if no experiments remain.');
    },
  });

  const runMutation = useMutation({
    mutationFn: ({ experimentId }: { experimentId: string }) => runExperiment(experimentId),
    onSuccess: (run) => {
      void invalidateExperimentQueries(queryClient, researchId);
      setActionError(null);
      if (run.status === 'COMPLETED') {
        toast.success('Run completed', `Run #${run.run_number} finished. Inspect its metrics and artifacts.`);
      } else if (run.status === 'FAILED') {
        toast.error('Run failed', run.error ?? 'Open the run details for the recorded error.');
      } else {
        toast.info(`Run #${run.run_number}: ${humanizeToken(run.status)}`, 'The run record is available in the run details.');
      }
      setOpenRunId(run.id);
    },
    onError: (error, variables) => setActionError({ experimentId: variables.experimentId, error }),
  });

  const openDetail = (experiment: ExperimentRead) => {
    setDetailId(experiment.id);
    if (!isDesktop) {
      window.requestAnimationFrame(() => {
        detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  };

  const openRejectDialog = (experiment: ExperimentRead) => {
    rejectMutation.reset();
    setRejectReason('');
    setRejectTarget(experiment);
  };

  const selectedIdForPending = selectedExperiment?.id ?? null;
  const approvingThis = approveMutation.isPending && approveMutation.variables?.experimentId === selectedIdForPending;
  const rejectingOther = rejectMutation.isPending;
  const runningThis = runMutation.isPending && runMutation.variables?.experimentId === selectedIdForPending;
  const currentActionError =
    actionError && actionError.experimentId === selectedIdForPending ? actionError.error : null;

  const runs = useMemo(() => runsQuery.data?.items ?? [], [runsQuery.data]);
  const artifactsByRun = useMemo(
    () => runs.flatMap((run) => run.artifacts.map((artifact) => ({ run, artifact }))),
    [runs],
  );
  const logArtifactsByRun = artifactsByRun.filter(({ artifact }) => isLogArtifact(artifact));
  const otherArtifactsByRun = artifactsByRun.filter(({ artifact }) => !isLogArtifact(artifact));

  const selectedHypothesis = selectedExperiment
    ? hypothesisById.get(selectedExperiment.hypothesis_id)
    : undefined;

  const renderProtocol = (experiment: ExperimentRead) => {
    const protocol = experiment.protocol ?? {};
    const design = typeof protocol.design === 'string' ? protocol.design : '';
    const variables = Array.isArray(protocol.variables) ? protocol.variables : [];
    const controls = Array.isArray(protocol.controls) ? protocol.controls : [];
    const criteria: EvaluationCriterion[] = Array.isArray(protocol.evaluation_criteria)
      ? protocol.evaluation_criteria
      : [];
    const limitations = Array.isArray(protocol.limitations)
      ? protocol.limitations.filter((item): item is string => typeof item === 'string')
      : [];

    return (
      <div className="space-y-4">
        <div>
          <h4 className="eyebrow">Design</h4>
          <p className="mt-1.5 whitespace-pre-line text-[13px] leading-6 text-ink-soft">
            {design || 'No design description was recorded.'}
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <h4 className="eyebrow">Variables</h4>
            {variables.length === 0 ? (
              <p className="mt-1.5 text-[13px] text-muted">No variables recorded.</p>
            ) : (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] leading-5 text-ink-soft marker:text-muted">
                {variables.map((variable, index) => (
                  <li key={index}>{protocolItemLabel(variable)}</li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <h4 className="eyebrow">Controls</h4>
            {controls.length === 0 ? (
              <p className="mt-1.5 text-[13px] text-muted">No controls recorded.</p>
            ) : (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] leading-5 text-ink-soft marker:text-muted">
                {controls.map((control, index) => (
                  <li key={index}>{protocolItemLabel(control)}</li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div>
          <h4 className="eyebrow">Evaluation criteria</h4>
          {criteria.length === 0 ? (
            <p className="mt-1.5 text-[13px] text-muted">No evaluation criteria recorded.</p>
          ) : (
            <div className="mt-2 overflow-x-auto rounded-lg border border-line">
              <table className="w-full min-w-[420px] border-collapse text-left text-[13px]">
                <thead>
                  <tr className="border-b border-line bg-surface-subtle">
                    <th scope="col" className="px-3 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                      Metric
                    </th>
                    <th scope="col" className="px-3 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                      Condition
                    </th>
                    <th scope="col" className="px-3 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                      Notes
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {criteria.map((criterion, index) => (
                    <tr key={index} className="border-b border-line align-top last:border-b-0">
                      <td className="px-3 py-2.5 font-medium text-ink">{criterion.metric ?? 'Metric'}</td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono text-[12px] text-ink">
                        {criterion.operator ?? '?'} {formatMetricValue(criterion.threshold)}
                      </td>
                      <td className="px-3 py-2.5 text-ink-soft">{criterion.description ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div>
          <h4 className="eyebrow">Limitations</h4>
          {limitations.length === 0 ? (
            <p className="mt-1.5 text-[13px] text-muted">No limitations recorded.</p>
          ) : (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] leading-5 text-ink-soft marker:text-muted">
              {limitations.map((limitation, index) => (
                <li key={index}>{limitation}</li>
              ))}
            </ul>
          )}
        </div>

        <JsonDisclosure summary="Full protocol (raw JSON)" value={experiment.protocol ?? {}} />
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Experiments"
        title="Experiment center"
        description="Review proposed experiments, approve or reject them, run approved experiments, and inspect protocol, configuration, runs, metrics, reproducibility metadata, and artifacts."
        meta={
          <>
            <span className="text-xs text-muted">Research</span>
            <Link to={`/research/${researchId}`} className="link text-[13px]">
              {research?.title ?? 'Open research workspace'}
            </Link>
            {research ? <ResearchStatusChip status={research.status} /> : null}
          </>
        }
        actions={
          <Link to={`/research/${researchId}`} className={buttonClass({ variant: 'secondary', size: 'sm' })}>
            Research workspace
            <ArrowRight aria-hidden="true" className="h-4 w-4" />
          </Link>
        }
      />

      {/* Review gate callout */}
      {experimentsQuery.data && proposedExperiments.length > 0 ? (
        <div className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-warning/30 bg-warning-soft/60 px-4 py-3">
          <div className="flex min-w-0 items-start gap-2.5">
            <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
            <p className="text-[13px] leading-5 text-ink-soft">
              <span className="font-medium text-ink">
                {proposedExperiments.length} proposed{' '}
                {pluralize(proposedExperiments.length, 'experiment')} await your review.
              </span>{' '}
              Approve or reject each one. Approving unlocks execution; nothing runs until you start a
              run here or continue the research workflow.
            </p>
          </div>
          <Link to={`/research/${researchId}`} className={buttonClass({ variant: 'secondary', size: 'sm' })}>
            Open workspace
          </Link>
        </div>
      ) : experimentsQuery.data && research?.status === 'REVIEWING' ? (
        <div className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-line bg-surface-subtle/70 px-4 py-3">
          <div className="flex min-w-0 items-start gap-2.5">
            <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
            <p className="text-[13px] leading-5 text-ink-soft">
              The research is waiting at the review gate. No proposed experiments remain, so you can
              run approved experiments here or continue the research workflow from the workspace.
            </p>
          </div>
          <Link to={`/research/${researchId}`} className={buttonClass({ variant: 'secondary', size: 'sm' })}>
            Open workspace
          </Link>
        </div>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,400px)_minmax(0,1fr)]">
        {/* ------------------------------- List ------------------------------- */}
        <section aria-label="Experiments" className="min-w-0">
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Experiments</CardTitle>
                <CardDescription>Select one to inspect its protocol, configuration, and runs.</CardDescription>
              </div>
              {experimentsQuery.data ? (
                <span className="shrink-0 rounded-md border border-line bg-surface-subtle px-2 py-1 font-mono text-[10.5px] text-muted">
                  {experimentsQuery.data.total} total
                </span>
              ) : null}
            </CardHeader>
            <CardContent className="pt-4">
              {experimentsQuery.isPending ? (
                <div role="status" aria-live="polite" className="space-y-3">
                  <span className="sr-only">Loading experiments…</span>
                  {Array.from({ length: 3 }, (_, index) => (
                    <div key={index} className="rounded-lg border border-line p-3.5">
                      <SkeletonText lines={2} />
                      <Skeleton className="mt-3 h-5 w-24" />
                    </div>
                  ))}
                </div>
              ) : experimentsQuery.isError ? (
                <FeatureUnavailable
                  feature="Experiments"
                  error={experimentsQuery.error}
                  onRetry={() => void experimentsQuery.refetch()}
                />
              ) : experiments.length === 0 ? (
                <EmptyState
                  icon={FlaskConical}
                  title="No experiments yet"
                  description="Experiments are proposed from hypotheses during the workflow's experiment-design stage. Once proposed, they appear here for your approval before anything runs."
                  action={
                    <Link to="/hypotheses" className={buttonClass({ variant: 'secondary' })}>
                      Open hypothesis workspace
                    </Link>
                  }
                />
              ) : (
                <>
                  <ul className="space-y-2.5">
                    {experiments.map((experiment) => {
                      const active = experiment.id === detailId;
                      const hypothesis = hypothesisById.get(experiment.hypothesis_id);
                      return (
                        <li key={experiment.id}>
                          <button
                            type="button"
                            onClick={() => openDetail(experiment)}
                            aria-current={active ? 'true' : undefined}
                            className={cn(
                              'w-full rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50',
                              active
                                ? 'border-accent/40 bg-accent-soft/40'
                                : 'border-line bg-surface hover:border-line-strong hover:bg-surface-subtle',
                            )}
                          >
                            <span className="flex flex-wrap items-center gap-2">
                              <ExperimentStatusChip status={experiment.status} />
                              <span className="text-[11px] font-medium text-muted">
                                {experimentTypeLabel(experiment.experiment_type)}
                              </span>
                              <span className="ml-auto text-[11px] text-muted">
                                {formatRelativeTime(experiment.updated_at)}
                              </span>
                            </span>
                            <span className="mt-2 block text-[13.5px] font-medium leading-5 text-ink">
                              {experiment.title}
                            </span>
                            <span className="mt-1 line-clamp-2 block text-xs leading-5 text-muted">
                              {experiment.objective}
                            </span>
                            {hypothesis ? (
                              <span className="mt-1.5 line-clamp-1 block text-[11.5px] text-muted">
                                Hypothesis: {hypothesis.statement}
                              </span>
                            ) : null}
                            <span className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-muted">
                              <span>
                                {experiment.run_count} {pluralize(experiment.run_count, 'run')}
                              </span>
                              <span>Created {formatDate(experiment.created_at)}</span>
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                  {experimentsQuery.data && experimentsQuery.data.total > experiments.length ? (
                    <p className="mt-3 text-xs leading-5 text-muted">
                      Showing the first {experiments.length} of {experimentsQuery.data.total}{' '}
                      experiments. This view does not paginate experiments yet.
                    </p>
                  ) : null}
                </>
              )}
            </CardContent>
          </Card>
        </section>

        {/* ------------------------------ Detail ------------------------------ */}
        <section aria-label="Experiment detail" className="min-w-0" ref={detailRef}>
          {experimentsQuery.isPending ? (
            <Card className="p-5">
              <Skeleton className="h-4 w-28" />
              <Skeleton className="mt-4 h-6 w-3/4" />
              <SkeletonText className="mt-4" lines={4} />
            </Card>
          ) : !selectedExperiment ? (
            <Card className="p-5">
              <EmptyState
                compact
                icon={FlaskConical}
                title={experimentsQuery.isError ? 'Experiments unavailable' : 'Nothing selected'}
                description="Once an experiment exists, pick one from the list to see its protocol, configuration, runs, and metrics."
              />
            </Card>
          ) : experimentQuery.isError ? (
            <Card className="p-5">
              <ErrorState error={experimentQuery.error} onRetry={() => void experimentQuery.refetch()} />
            </Card>
          ) : (
            <Card className="overflow-hidden">
              <CardHeader>
                <div className="min-w-0">
                  <p className="eyebrow">Experiment · {experimentTypeLabel(selectedExperiment.experiment_type)}</p>
                  <CardTitle className="mt-1.5 font-serif text-xl leading-snug">
                    {selectedExperiment.title}
                  </CardTitle>
                  <p className="mt-2 text-[13.5px] leading-6 text-ink-soft">{selectedExperiment.objective}</p>
                  <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                    <ExperimentStatusChip status={selectedExperiment.status} />
                    <span className="meta-mono">
                      Updated {formatRelativeTime(selectedExperiment.updated_at)}
                    </span>
                    {experimentQuery.isFetching ? (
                      <span className="text-[11px] text-muted">Refreshing…</span>
                    ) : null}
                  </div>
                </div>
              </CardHeader>

              <CardContent className="space-y-6 pt-4">
                {/* Action error / pending */}
                {currentActionError ? <ErrorState error={currentActionError} compact /> : null}

                {runningThis ? (
                  <div
                    role="status"
                    aria-live="polite"
                    className="flex items-start gap-2.5 rounded-lg border border-line bg-surface-subtle px-3.5 py-3 text-[13px] leading-5 text-ink-soft"
                  >
                    <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 animate-pulse rounded-full bg-accent" />
                    <p>
                      Running experiment — the API executes the run synchronously and may take a while.
                      Keep this tab open; the run, its metrics, and artifacts will appear here when it
                      finishes.
                    </p>
                  </div>
                ) : null}

                {selectedExperiment.status === 'PROPOSED' ? (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        variant="primary"
                        leftIcon={<Check />}
                        loading={approvingThis}
                        disabled={approveMutation.isPending || rejectingOther || runMutation.isPending}
                        onClick={() => approveMutation.mutate({ experimentId: selectedExperiment.id })}
                      >
                        {approvingThis ? 'Approving…' : 'Approve experiment'}
                      </Button>
                      <Button
                        variant="secondary"
                        className="text-danger hover:border-danger/40 hover:bg-danger-soft hover:text-danger"
                        leftIcon={<X />}
                        disabled={approveMutation.isPending || rejectingOther || runMutation.isPending}
                        onClick={() => openRejectDialog(selectedExperiment)}
                      >
                        Reject
                      </Button>
                    </div>
                    <p className="text-xs leading-5 text-muted">
                      Approving unlocks execution but does not run the experiment. You can then run it
                      here, or continue the research workflow to execute approved experiments.
                    </p>
                  </div>
                ) : null}

                {selectedExperiment.status === 'APPROVED' ? (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        variant="primary"
                        leftIcon={<Play />}
                        loading={runningThis}
                        disabled={runMutation.isPending || approveMutation.isPending}
                        onClick={() => runMutation.mutate({ experimentId: selectedExperiment.id })}
                      >
                        {runningThis ? 'Running experiment…' : 'Run experiment'}
                      </Button>
                    </div>
                    <p className="text-xs leading-5 text-muted">
                      Approved. A run uses the saved configuration snapshot; the API executes it
                      synchronously and returns a run record with status, metrics, logs, and artifacts.
                    </p>
                  </div>
                ) : null}

                {selectedExperiment.status === 'FAILED' ? (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        variant="primary"
                        leftIcon={<Check />}
                        loading={approvingThis}
                        disabled={approveMutation.isPending || rejectingOther || runMutation.isPending}
                        onClick={() => approveMutation.mutate({ experimentId: selectedExperiment.id })}
                      >
                        {approvingThis ? 'Approving…' : 'Approve for retry'}
                      </Button>
                    </div>
                    <p className="text-xs leading-5 text-muted">
                      The last run failed. Approving again allows a new run with the same configuration;
                      previous runs and their errors are kept in the run history.
                    </p>
                  </div>
                ) : null}

                {selectedExperiment.status === 'RUNNING' ? (
                  <p className="flex items-start gap-2 rounded-lg border border-line bg-surface-subtle px-3.5 py-3 text-[13px] leading-5 text-ink-soft">
                    <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 animate-pulse rounded-full bg-accent" />
                    This experiment is currently running. Runs and status refresh automatically.
                  </p>
                ) : null}

                {selectedExperiment.status === 'REJECTED' ? (
                  <div className="rounded-lg border border-line bg-surface-subtle/60 px-3.5 py-3 text-[13px] leading-5 text-ink-soft">
                    <p className="font-medium text-ink">Rejected — this experiment will not be run.</p>
                    {selectedExperiment.rejection_reason ? (
                      <p className="mt-1">Reason: {selectedExperiment.rejection_reason}</p>
                    ) : (
                      <p className="mt-1">No reason was recorded.</p>
                    )}
                  </div>
                ) : null}

                {selectedExperiment.status === 'COMPLETED' ? (
                  <div className="rounded-lg border border-line bg-surface-subtle/60 px-3.5 py-3 text-[13px] leading-5 text-ink-soft">
                    <p className="font-medium text-ink">Completed.</p>
                    <p className="mt-1">
                      Inspect each run below for its metrics, raw result, logs, and artifacts.
                    </p>
                  </div>
                ) : null}

                {selectedExperiment.status === 'CANCELLED' ? (
                  <div className="rounded-lg border border-line bg-surface-subtle/60 px-3.5 py-3 text-[13px] leading-5 text-ink-soft">
                    This experiment was cancelled. Existing runs remain available below.
                  </div>
                ) : null}

                {/* Hypothesis */}
                <section aria-label="Hypothesis">
                  <h3 className="eyebrow">Hypothesis under test</h3>
                  {selectedHypothesis ? (
                    <div className="mt-2 rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3">
                      <p className="text-[13px] leading-5 text-ink">{selectedHypothesis.statement}</p>
                      <div className="mt-2 flex flex-wrap items-center gap-1.5">
                        <HypothesisStatusChip status={selectedHypothesis.status} />
                        <span className="meta-mono">Origin: {humanizeToken(selectedHypothesis.origin)}</span>
                        <Link to="/hypotheses" className="link ml-auto text-[11.5px]">
                          Open hypotheses
                        </Link>
                      </div>
                    </div>
                  ) : (
                    <p className="mt-2 break-all font-mono text-[11.5px] leading-5 text-muted">
                      Hypothesis ID: {selectedExperiment.hypothesis_id}
                    </p>
                  )}
                </section>

                {/* Protocol */}
                <section aria-label="Protocol">
                  <h3 className="eyebrow">Protocol</h3>
                  <div className="mt-2.5">{renderProtocol(selectedExperiment)}</div>
                </section>

                {/* Configuration snapshot */}
                <section aria-label="Configuration snapshot">
                  <h3 className="eyebrow">Configuration snapshot</h3>
                  {selectedExperiment.configuration ? (
                    <>
                      <dl className="mt-2.5 grid grid-cols-1 gap-x-6 gap-y-3 text-xs sm:grid-cols-2">
                        <div>
                          <dt className="eyebrow">Configuration version</dt>
                          <dd className="mt-0.5 font-mono text-[11.5px] text-ink-soft">
                            v{selectedExperiment.configuration.version}
                          </dd>
                        </div>
                        <div>
                          <dt className="eyebrow">Created</dt>
                          <dd className="mt-0.5 text-ink-soft">
                            {formatDateTime(selectedExperiment.configuration.created_at)}
                          </dd>
                        </div>
                        <div className="sm:col-span-2">
                          <dt className="eyebrow">Checksum</dt>
                          <dd
                            className="mt-0.5 break-all font-mono text-[11px] text-ink-soft"
                            title={selectedExperiment.configuration.checksum ?? undefined}
                          >
                            {selectedExperiment.configuration.checksum ?? 'Not recorded'}
                          </dd>
                        </div>
                        {selectedExperiment.dataset_id ? (
                          <div className="sm:col-span-2">
                            <dt className="eyebrow">Dataset ID</dt>
                            <dd className="mt-0.5 break-all font-mono text-[11px] text-ink-soft">
                              {selectedExperiment.dataset_id}
                            </dd>
                          </div>
                        ) : null}
                      </dl>
                      {selectedExperiment.configuration.parameters &&
                      Object.keys(selectedExperiment.configuration.parameters).length > 0 ? (
                        <JsonDisclosure
                          summary="Parameters (raw JSON)"
                          value={selectedExperiment.configuration.parameters}
                          className="mt-3"
                        />
                      ) : (
                        <p className="mt-3 text-[13px] text-muted">No parameters were recorded.</p>
                      )}
                    </>
                  ) : (
                    <p className="mt-2 text-[13px] leading-5 text-muted">
                      No configuration snapshot was recorded for this experiment. It cannot be run
                      until a configuration exists.
                    </p>
                  )}
                </section>

                {/* Runs */}
                <section aria-label="Runs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="eyebrow">Runs</h3>
                    {runsQuery.data ? (
                      <span className="meta-mono">
                        {runsQuery.data.total} {pluralize(runsQuery.data.total, 'run')}
                      </span>
                    ) : null}
                  </div>
                  {runsQuery.isPending ? (
                    <div role="status" aria-live="polite" className="mt-2.5 space-y-2">
                      <span className="sr-only">Loading runs…</span>
                      <Skeleton className="h-16 w-full" />
                      <Skeleton className="h-16 w-full" />
                    </div>
                  ) : runsQuery.isError ? (
                    <FeatureUnavailable
                      compact
                      className="mt-2.5"
                      feature="Experiment runs"
                      error={runsQuery.error}
                      onRetry={() => void runsQuery.refetch()}
                    />
                  ) : runs.length === 0 ? (
                    <div className="mt-2.5 rounded-lg border border-dashed border-line px-3.5 py-4 text-[13px] leading-5 text-muted">
                      {selectedExperiment.status === 'PROPOSED'
                        ? 'No runs yet. Approve the experiment first, then run it.'
                        : selectedExperiment.status === 'APPROVED'
                          ? 'No runs yet. Run the experiment with the button above, or continue the workflow to execute approved experiments.'
                          : 'No runs have been recorded for this experiment.'}
                    </div>
                  ) : (
                    <>
                      <ul className="mt-2.5 space-y-2">
                        {runs.map((run) => (
                          <RunCard key={run.id} run={run} onOpen={() => setOpenRunId(run.id)} />
                        ))}
                      </ul>
                      {runsQuery.data && runsQuery.data.total > runs.length ? (
                        <p className="mt-2 text-xs text-muted">
                          Showing the {runs.length} most recent runs of {runsQuery.data.total}.
                        </p>
                      ) : null}

                      {artifactsByRun.length > 0 ? (
                        <details className="group mt-3 rounded-lg border border-line bg-surface-subtle/40">
                          <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 rounded-lg px-3.5 py-3 text-[13px] font-medium text-ink transition-colors hover:text-accent [&::-webkit-details-marker]:hidden">
                            <span
                              aria-hidden="true"
                              className="text-[10px] text-muted transition-transform group-open:rotate-90"
                            >
                              ▶
                            </span>
                            Logs &amp; artifacts across runs
                            <span className="meta-mono">{artifactsByRun.length}</span>
                            <span className="ml-auto text-[11px] font-normal text-muted">
                              Read logs inline or download
                            </span>
                          </summary>
                          <div className="space-y-4 border-t border-line p-3.5">
                            {logArtifactsByRun.length > 0 ? (
                              <div>
                                <h4 className="eyebrow mb-2">Logs</h4>
                                <ul className="space-y-2">
                                  {logArtifactsByRun.map(({ run, artifact }) => (
                                    <li key={artifact.id}>
                                      <LogArtifactBlock
                                        artifact={artifact}
                                        contextLabel={`Run #${run.run_number}`}
                                      />
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            ) : null}
                            {otherArtifactsByRun.length > 0 ? (
                              <div>
                                <h4 className="eyebrow mb-2">Other artifacts</h4>
                                <ul className="space-y-2">
                                  {otherArtifactsByRun.map(({ run, artifact }) => (
                                    <li key={artifact.id}>
                                      <ArtifactRow
                                        artifact={artifact}
                                        contextLabel={`Run #${run.run_number}`}
                                      />
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            ) : null}
                          </div>
                        </details>
                      ) : null}
                    </>
                  )}
                </section>

                {/* Timestamps */}
                <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-t border-line pt-4 sm:grid-cols-3">
                  <div>
                    <dt className="eyebrow">Created</dt>
                    <dd className="mt-0.5 text-[12.5px] leading-5 text-ink-soft">
                      {formatDateTime(selectedExperiment.created_at)}
                    </dd>
                  </div>
                  <div>
                    <dt className="eyebrow">Approved</dt>
                    <dd className="mt-0.5 text-[12.5px] leading-5 text-ink-soft">
                      {selectedExperiment.approved_at ? formatDateTime(selectedExperiment.approved_at) : 'Not approved'}
                    </dd>
                  </div>
                  <div className="col-span-2 sm:col-span-1">
                    <dt className="eyebrow">Experiment ID</dt>
                    <dd className="mt-0.5 break-all font-mono text-[11px] leading-5 text-ink-soft">
                      {selectedExperiment.id}
                    </dd>
                  </div>
                </dl>
              </CardContent>
            </Card>
          )}
        </section>
      </div>

      {/* Run details */}
      <RunDetailDialog
        runId={openRunId}
        onClose={() => setOpenRunId(null)}
        experimentTitle={selectedExperiment?.title}
      />

      {/* Reject dialog */}
      <Dialog
        open={rejectTarget !== null}
        onClose={() => {
          if (!rejectMutation.isPending) {
            setRejectTarget(null);
            rejectMutation.reset();
          }
        }}
        preventClose={rejectMutation.isPending}
        title="Reject experiment"
        description={rejectTarget ? `“${truncate(rejectTarget.title, 100)}”` : undefined}
        size="md"
        footer={
          <>
            <Button
              variant="ghost"
              onClick={() => {
                setRejectTarget(null);
                rejectMutation.reset();
              }}
              disabled={rejectMutation.isPending}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={rejectMutation.isPending}
              onClick={() => {
                if (rejectTarget) {
                  rejectMutation.mutate({
                    experimentId: rejectTarget.id,
                    reason: rejectReason.trim() || undefined,
                  });
                }
              }}
            >
              Reject experiment
            </Button>
          </>
        }
      >
        {rejectMutation.isError ? <ErrorState error={rejectMutation.error} compact /> : null}
        <p className="text-sm leading-6 text-ink-soft">
          Rejecting marks the experiment as not executable and removes it from the review gate. The
          hypothesis may move to a rejected state if no other experiments remain.
        </p>
        <Textarea
          label="Reason"
          optional
          value={rejectReason}
          onChange={(event) => setRejectReason(event.target.value)}
          placeholder="Why is this experiment not worth running as designed?"
          rows={3}
          maxLength={1000}
          hint={`${rejectReason.trim().length.toLocaleString()} / 1,000 characters. Stored with the experiment and shown in its run history.`}
          containerClassName="mt-4"
        />
      </Dialog>
    </div>
  );
}

function RunCard({ run, onOpen }: { run: ExperimentRunRead; onOpen: () => void }) {
  return (
    <li className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[13px] font-medium text-ink">Run #{run.run_number}</span>
          <RunStatusChip status={run.status} />
        </div>
        <Button variant="secondary" size="sm" rightIcon={<ChevronRight />} onClick={onOpen}>
          View run
        </Button>
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-muted">
        <span title={formatDateTime(run.created_at)}>{formatRelativeTime(run.created_at)}</span>
        {run.provider ? <span>{humanizeToken(run.provider)}</span> : null}
        {run.model_id ? <span className="font-mono">{run.model_id}</span> : null}
        {run.seed !== null && run.seed !== undefined ? <span>seed {run.seed}</span> : null}
        {run.started_at && run.completed_at ? (
          <span>took {formatDuration(run.started_at, run.completed_at)}</span>
        ) : null}
        <span>
          {run.artifacts.length} {pluralize(run.artifacts.length, 'artifact')}
          {run.artifacts.some(isLogArtifact) ? ' · log available' : ''}
        </span>
      </div>
      {run.error ? (
        <p className="mt-1.5 line-clamp-2 text-xs leading-5 text-danger">{run.error}</p>
      ) : null}
    </li>
  );
}
