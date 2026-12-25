import { ArrowRight, FlaskConical, Info, Lightbulb, Plus, RefreshCw } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import {
  ExperimentStatusChip,
  HypothesisStatusChip,
  ResearchStatusChip,
  SourceVerificationChip,
  VariableRoleChip,
} from '@/components/common/badges';
import { ExternalLink } from '@/components/common/ExternalLink';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { Pagination } from '@/components/common/Pagination';
import { ResearchRequiredState } from '@/components/common/ResearchRequiredState';
import { Button, buttonClass } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { PageHeader } from '@/components/ui/PageHeader';
import { Skeleton, SkeletonText } from '@/components/ui/Skeleton';
import { NewHypothesisDialog } from '@/features/hypotheses/NewHypothesisDialog';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useMediaQuery } from '@/hooks/useMediaQuery';
import {
  useHypotheses,
  useHypothesis,
  useHypothesisExperiments,
  useResearch,
} from '@/hooks/queries';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { formatDate, formatDateTime, formatRelativeTime, humanizeToken, pluralize } from '@/lib/format';
import { experimentTypeLabel } from '@/lib/status';
import { doiUrl } from '@/lib/url';
import type { HypothesisRead } from '@/types/api';

const PAGE_SIZE = 10;

const ORIGIN_NOTES: Record<string, string> = {
  user: 'Written by you in this workspace.',
};

/**
 * Hypothesis workspace: a paginated list of hypotheses for the selected
 * research and a detail view with statement, variables, assumptions, expected
 * observations, falsification criteria, supporting sources, linked experiments,
 * and status. Creation mirrors the API's validation contract.
 */
export default function HypothesesPage() {
  useDocumentTitle('Hypotheses');
  const { selectedId } = useResearchSelection();

  if (!selectedId) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Hypotheses"
          title="Hypothesis workspace"
          description="Write falsifiable hypotheses, link them to stored sources, and track how experiments test them."
        />
        <ResearchRequiredState feature="hypothesis workspace" />
      </div>
    );
  }

  return <HypothesisWorkspace key={selectedId} researchId={selectedId} />;
}

function HypothesisWorkspace({ researchId }: { researchId: string }) {
  const researchQuery = useResearch(researchId);
  const research = researchQuery.data;

  const [offset, setOffset] = useState(0);
  const [detailId, setDetailId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const isDesktop = useMediaQuery('(min-width: 1280px)');
  const detailRef = useRef<HTMLDivElement>(null);

  const hypothesesQuery = useHypotheses(researchId, { limit: PAGE_SIZE, offset });
  const items = useMemo(() => hypothesesQuery.data?.items ?? [], [hypothesesQuery.data]);

  // Keep a valid selection in sync with the current page, but wait for in-flight
  // page/refresh fetches so a freshly created hypothesis is not deselected.
  useEffect(() => {
    if (hypothesesQuery.isFetching) return;
    if (items.length === 0) {
      if (detailId !== null) setDetailId(null);
      return;
    }
    if (!detailId || !items.some((hypothesis) => hypothesis.id === detailId)) {
      setDetailId(items[0]?.id ?? null);
    }
  }, [items, detailId, hypothesesQuery.isFetching]);

  const hypothesisQuery = useHypothesis(detailId, Boolean(detailId));
  const detail = hypothesisQuery.data ?? items.find((item) => item.id === detailId) ?? null;
  const experimentsQuery = useHypothesisExperiments(detailId, Boolean(detailId));
  const experiments = experimentsQuery.data?.items ?? [];

  const openDetail = (hypothesis: HypothesisRead) => {
    setDetailId(hypothesis.id);
    if (!isDesktop) {
      // On narrow screens the detail panel sits below the list; bring it into view.
      window.requestAnimationFrame(() => {
        detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  };

  const handleCreated = (hypothesis: HypothesisRead) => {
    setCreateOpen(false);
    setOffset(0);
    setDetailId(hypothesis.id);
  };

  const originNote = useMemo(() => {
    if (!detail) return null;
    const key = detail.origin?.toLowerCase() ?? '';
    if (ORIGIN_NOTES[key]) return null;
    if (key.includes('user') || key.includes('human') || key.includes('manual')) return null;
    return 'This hypothesis was produced by the workflow rather than written manually. Review its assumptions and falsification criteria critically before acting on it.';
  }, [detail]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Hypotheses"
        title="Hypothesis workspace"
        description="Falsifiable statements with variables, assumptions, expected observations, and the criteria that would refute them. Status changes are driven by review and experiments."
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
          <Button variant="primary" leftIcon={<Plus />} onClick={() => setCreateOpen(true)}>
            New hypothesis
          </Button>
        }
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-line bg-surface-subtle/70 px-4 py-3 text-[13px] leading-5 text-ink-soft">
        <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p>
          Creating a hypothesis requires at least one stored source, one variable, one expected
          observation, and one falsification criterion. A linked source is evidence <em>context</em> —
          check the verification status before treating it as support.
        </p>
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,400px)_minmax(0,1fr)]">
        {/* ------------------------------- List ------------------------------- */}
        <section aria-label="Hypotheses" className="min-w-0">
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Hypotheses</CardTitle>
                <CardDescription>Select one to inspect its full test design.</CardDescription>
              </div>
              {hypothesesQuery.data ? (
                <span className="shrink-0 rounded-md border border-line bg-surface-subtle px-2 py-1 font-mono text-[10.5px] text-muted">
                  {hypothesesQuery.data.total} total
                </span>
              ) : null}
            </CardHeader>
            <CardContent className="pt-4">
              {hypothesesQuery.isPending ? (
                <div role="status" aria-live="polite" className="space-y-3">
                  <span className="sr-only">Loading hypotheses…</span>
                  {Array.from({ length: 3 }, (_, index) => (
                    <div key={index} className="rounded-lg border border-line p-3.5">
                      <SkeletonText lines={2} />
                      <Skeleton className="mt-3 h-5 w-24" />
                    </div>
                  ))}
                </div>
              ) : hypothesesQuery.isError ? (
                <FeatureUnavailable
                  feature="Hypotheses"
                  error={hypothesesQuery.error}
                  onRetry={() => void hypothesesQuery.refetch()}
                />
              ) : items.length === 0 ? (
                <EmptyState
                  icon={Lightbulb}
                  title="No hypotheses yet"
                  description="Write the first falsifiable hypothesis, or start the research workflow so the hypothesis stage can propose candidates."
                  action={
                    <Button variant="primary" leftIcon={<Plus />} onClick={() => setCreateOpen(true)}>
                      New hypothesis
                    </Button>
                  }
                />
              ) : (
                <>
                  <ul className="space-y-2.5">
                    {items.map((hypothesis) => {
                      const active = hypothesis.id === detailId;
                      return (
                        <li key={hypothesis.id}>
                          <button
                            type="button"
                            onClick={() => openDetail(hypothesis)}
                            aria-current={active ? 'true' : undefined}
                            className={[
                              'w-full rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50',
                              active
                                ? 'border-accent/40 bg-accent-soft/40'
                                : 'border-line bg-surface hover:border-line-strong hover:bg-surface-subtle',
                            ].join(' ')}
                          >
                            <span className="flex flex-wrap items-center gap-2">
                              <HypothesisStatusChip status={hypothesis.status} />
                              <span className="meta-mono">Origin: {humanizeToken(hypothesis.origin)}</span>
                              <span className="ml-auto text-[11px] text-muted">
                                {formatRelativeTime(hypothesis.updated_at)}
                              </span>
                            </span>
                            <span className="mt-2 line-clamp-3 block text-[13.5px] leading-5 text-ink">
                              {hypothesis.statement}
                            </span>
                            <span className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-muted">
                              <span>
                                {hypothesis.supporting_sources.length}{' '}
                                {pluralize(hypothesis.supporting_sources.length, 'source')}
                              </span>
                              <span>
                                {hypothesis.variables.length}{' '}
                                {pluralize(hypothesis.variables.length, 'variable')}
                              </span>
                              <span>
                                {hypothesis.experiment_count}{' '}
                                {pluralize(hypothesis.experiment_count, 'experiment')}
                              </span>
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                  <Pagination
                    className="mt-4"
                    total={hypothesesQuery.data?.total ?? 0}
                    limit={hypothesesQuery.data?.limit ?? PAGE_SIZE}
                    offset={hypothesesQuery.data?.offset ?? offset}
                    onOffsetChange={(next) => setOffset(next)}
                    itemLabel="hypotheses"
                  />
                </>
              )}
            </CardContent>
          </Card>
        </section>

        {/* ------------------------------ Detail ------------------------------ */}
        <section aria-label="Hypothesis detail" className="min-w-0" ref={detailRef}>
          {hypothesesQuery.isPending ? (
            <Card className="p-5">
              <Skeleton className="h-4 w-28" />
              <Skeleton className="mt-4 h-6 w-3/4" />
              <SkeletonText className="mt-4" lines={4} />
            </Card>
          ) : hypothesesQuery.isError ? (
            <Card className="p-5">
              <p className="text-sm text-muted">Select a hypothesis once the list loads.</p>
            </Card>
          ) : !detail ? (
            <Card className="p-5">
              <EmptyState
                compact
                icon={Lightbulb}
                title="Nothing selected"
                description="Create a hypothesis or pick one from the list to see its full test design."
              />
            </Card>
          ) : hypothesisQuery.isError ? (
            <Card className="p-5">
              <ErrorState
                error={hypothesisQuery.error}
                onRetry={() => void hypothesisQuery.refetch()}
              />
            </Card>
          ) : (
            <Card className="overflow-hidden">
              <CardHeader>
                <div className="min-w-0">
                  <p className="eyebrow">Hypothesis</p>
                  <CardTitle className="mt-1.5 font-serif text-xl leading-snug">
                    {detail.statement}
                  </CardTitle>
                  <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                    <HypothesisStatusChip status={detail.status} />
                    <span className="meta-mono">Origin: {humanizeToken(detail.origin)}</span>
                    <span className="meta-mono">Updated {formatRelativeTime(detail.updated_at)}</span>
                    {hypothesisQuery.isFetching ? (
                      <span className="inline-flex items-center gap-1 text-[11px] text-muted">
                        <RefreshCw aria-hidden="true" className="h-3 w-3 animate-spin" />
                        Refreshing
                      </span>
                    ) : null}
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-6 pt-4">
                {originNote ? (
                  <div className="flex items-start gap-2.5 rounded-lg border border-warning/30 bg-warning-soft/60 px-3.5 py-3 text-[12.5px] leading-5 text-ink-soft">
                    <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                    <p>{originNote}</p>
                  </div>
                ) : null}

                {/* Variables */}
                <section aria-label="Variables">
                  <h3 className="eyebrow">Variables</h3>
                  {detail.variables.length === 0 ? (
                    <p className="mt-2 text-[13px] text-muted">No variables recorded.</p>
                  ) : (
                    <div className="mt-2 overflow-x-auto rounded-lg border border-line">
                      <table className="w-full min-w-[560px] border-collapse text-left text-[13px]">
                        <thead>
                          <tr className="border-b border-line bg-surface-subtle">
                            <th scope="col" className="px-3 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                              Name
                            </th>
                            <th scope="col" className="px-3 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                              Role
                            </th>
                            <th scope="col" className="px-3 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                              Data type
                            </th>
                            <th scope="col" className="px-3 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                              Description / operationalization
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {detail.variables.map((variable) => (
                            <tr key={variable.id} className="border-b border-line last:border-b-0 align-top">
                              <td className="px-3 py-2.5 font-medium text-ink">{variable.name}</td>
                              <td className="px-3 py-2.5">
                                <VariableRoleChip role={variable.role} />
                              </td>
                              <td className="px-3 py-2.5 font-mono text-[12px] text-ink-soft">
                                {variable.data_type ?? 'unknown'}
                              </td>
                              <td className="px-3 py-2.5 text-ink-soft">
                                {variable.description ? <p>{variable.description}</p> : null}
                                {variable.operationalization ? (
                                  <p className={variable.description ? 'mt-1 text-muted' : 'text-muted'}>
                                    {variable.operationalization}
                                  </p>
                                ) : null}
                                {!variable.description && !variable.operationalization ? (
                                  <span className="text-muted">Not specified</span>
                                ) : null}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>

                {/* Falsification + expected observations */}
                <div className="grid gap-6 lg:grid-cols-2">
                  <section aria-label="Falsification criteria">
                    <h3 className="eyebrow">Falsification criteria</h3>
                    <p className="mt-1 text-xs leading-5 text-muted">
                      Results that would count against this hypothesis.
                    </p>
                    <ul className="mt-2.5 space-y-2">
                      {detail.falsification_criteria.map((criterion, index) => (
                        <li key={index} className="flex items-start gap-2 text-[13px] leading-5 text-ink-soft">
                          <span
                            aria-hidden="true"
                            className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-line bg-surface font-mono text-[9px] text-muted"
                          >
                            {index + 1}
                          </span>
                          <span>{criterion}</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                  <section aria-label="Expected observations">
                    <h3 className="eyebrow">Expected observations</h3>
                    <p className="mt-1 text-xs leading-5 text-muted">
                      What should be seen if the hypothesis holds.
                    </p>
                    <ul className="mt-2.5 space-y-2">
                      {detail.expected_observations.map((observation, index) => (
                        <li key={index} className="flex items-start gap-2 text-[13px] leading-5 text-ink-soft">
                          <span
                            aria-hidden="true"
                            className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-line bg-surface font-mono text-[9px] text-muted"
                          >
                            {index + 1}
                          </span>
                          <span>{observation}</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                </div>

                <div className="grid gap-6 lg:grid-cols-2">
                  <section aria-label="Assumptions">
                    <h3 className="eyebrow">Assumptions</h3>
                    {detail.assumptions.length === 0 ? (
                      <p className="mt-2 text-[13px] leading-5 text-muted">No assumptions recorded.</p>
                    ) : (
                      <ul className="mt-2 list-disc space-y-1.5 pl-5 text-[13px] leading-5 text-ink-soft marker:text-muted">
                        {detail.assumptions.map((assumption, index) => (
                          <li key={index}>{assumption}</li>
                        ))}
                      </ul>
                    )}
                  </section>
                  <section aria-label="Proposed experiment">
                    <h3 className="eyebrow">Proposed experiment</h3>
                    {detail.proposed_experiment ? (
                      <p className="mt-2 whitespace-pre-line text-[13px] leading-6 text-ink-soft">
                        {detail.proposed_experiment}
                      </p>
                    ) : (
                      <p className="mt-2 text-[13px] leading-5 text-muted">No proposed experiment recorded.</p>
                    )}
                  </section>
                </div>

                {/* Supporting sources */}
                <section aria-label="Supporting sources">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="eyebrow">Supporting sources</h3>
                    <span className="meta-mono">
                      {detail.supporting_sources.length}{' '}
                      {pluralize(detail.supporting_sources.length, 'source')}
                    </span>
                  </div>
                  {detail.supporting_sources.length === 0 ? (
                    <p className="mt-2 text-[13px] leading-5 text-muted">
                      No supporting sources are linked to this hypothesis.
                    </p>
                  ) : (
                    <ul className="mt-2.5 space-y-2">
                      {detail.supporting_sources.map((source) => (
                        <li
                          key={source.id}
                          className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                        >
                          <p className="text-[13px] font-medium leading-5 text-ink">{source.title}</p>
                          <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                            {source.publication_year ? <span>{source.publication_year}</span> : null}
                            <SourceVerificationChip status={source.verification_status} />
                            {source.doi ? (
                              <ExternalLink href={doiUrl(source.doi)} className="text-[11.5px]">
                                {source.doi}
                              </ExternalLink>
                            ) : null}
                            {source.url && !source.doi ? (
                              <ExternalLink href={source.url} className="text-[11.5px]">
                                View source
                              </ExternalLink>
                            ) : null}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                {/* Linked experiments */}
                <section aria-label="Linked experiments">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="eyebrow">Linked experiments</h3>
                    {experimentsQuery.data ? (
                      <span className="meta-mono">
                        {experimentsQuery.data.total}{' '}
                        {pluralize(experimentsQuery.data.total, 'experiment')}
                      </span>
                    ) : null}
                  </div>
                  {experimentsQuery.isPending ? (
                    <div role="status" aria-live="polite" className="mt-2 space-y-2">
                      <span className="sr-only">Loading linked experiments…</span>
                      <Skeleton className="h-12 w-full" />
                      <Skeleton className="h-12 w-full" />
                    </div>
                  ) : experimentsQuery.isError ? (
                    <FeatureUnavailable
                      compact
                      className="mt-2"
                      feature="Linked experiments"
                      error={experimentsQuery.error}
                      onRetry={() => void experimentsQuery.refetch()}
                    />
                  ) : experiments.length === 0 ? (
                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-dashed border-line px-3.5 py-3">
                      <p className="text-[13px] leading-5 text-muted">
                        No experiments are linked to this hypothesis yet. The workflow proposes
                        experiments during its experiment-design stage.
                      </p>
                      <Link to="/experiments" className={buttonClass({ variant: 'ghost', size: 'sm' })}>
                        <FlaskConical aria-hidden="true" className="h-4 w-4" />
                        Experiment center
                      </Link>
                    </div>
                  ) : (
                    <>
                      <ul className="mt-2.5 space-y-2">
                        {experiments.map((experiment) => (
                          <li
                            key={experiment.id}
                            className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <p className="min-w-0 flex-1 text-[13px] font-medium leading-5 text-ink">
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
                      <Link
                        to="/experiments"
                        className="mt-2.5 inline-flex items-center gap-1.5 text-[13px] font-medium text-accent underline-offset-4 hover:underline"
                      >
                        Open experiment center
                        <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
                      </Link>
                    </>
                  )}
                </section>

                {/* Provenance/timestamps */}
                <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-t border-line pt-4 sm:grid-cols-3">
                  <div>
                    <dt className="eyebrow">Created</dt>
                    <dd className="mt-0.5 text-[12.5px] leading-5 text-ink-soft">
                      {formatDate(detail.created_at)}
                    </dd>
                  </div>
                  <div>
                    <dt className="eyebrow">Last reviewed</dt>
                    <dd className="mt-0.5 text-[12.5px] leading-5 text-ink-soft">
                      {detail.reviewed_at ? formatDateTime(detail.reviewed_at) : 'Not reviewed'}
                    </dd>
                  </div>
                  <div className="col-span-2 sm:col-span-1">
                    <dt className="eyebrow">Hypothesis ID</dt>
                    <dd className="mt-0.5 break-all font-mono text-[11px] leading-5 text-ink-soft">
                      {detail.id}
                    </dd>
                  </div>
                </dl>
              </CardContent>
            </Card>
          )}
        </section>
      </div>

      <NewHypothesisDialog
        open={createOpen}
        researchId={researchId}
        onClose={() => setCreateOpen(false)}
        onCreated={handleCreated}
      />
    </div>
  );
}
