import { useMutation, useQueryClient } from '@tanstack/react-query';
import { FileText, Info, Plus, ShieldCheck } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import { ReportStatusChip, ResearchStatusChip } from '@/components/common/badges';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { ResearchRequiredState } from '@/components/common/ResearchRequiredState';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { PageHeader } from '@/components/ui/PageHeader';
import { Skeleton, SkeletonText } from '@/components/ui/Skeleton';
import { AuditCard } from '@/features/reports/AuditCard';
import { ReportViewer } from '@/features/reports/ReportViewer';
import {
  buildReferenceIndex,
  emptyReferenceIndex,
} from '@/features/reports/references';
import { Pagination } from '@/components/common/Pagination';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useMediaQuery } from '@/hooks/useMediaQuery';
import {
  invalidateResearchQueries,
  useAudits,
  useClaims,
  useExperiments,
  useHypotheses,
  useReport,
  useReports,
  useResearch,
  useResearchSources,
} from '@/hooks/queries';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { useToast } from '@/hooks/useToast';
import { cn } from '@/lib/cn';
import {
  formatDateTime,
  formatRelativeTime,
  humanizeToken,
  pluralize,
} from '@/lib/format';
import { generateReport, runAudit } from '@/services/endpoints';
import { qk } from '@/services/queryKeys';

const REPORT_PAGE_SIZE = 10;

/**
 * Research reports: run audits and read their findings, generate structured
 * reports, read provenance-labelled sections with their references, and export
 * Markdown/HTML/JSON/PDF through authenticated blob downloads.
 */
export default function ReportsPage() {
  useDocumentTitle('Reports');
  const { selectedId } = useResearchSelection();

  if (!selectedId) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Reports"
          title="Research reports"
          description="Read structured reports with provenance-labelled sections and references, review audit findings, and export reports as Markdown, HTML, JSON, or PDF."
        />
        <ResearchRequiredState feature="research reports" />
      </div>
    );
  }

  return <ReportsExplorer key={selectedId} researchId={selectedId} />;
}

function ReportsExplorer({ researchId }: { researchId: string }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const isDesktop = useMediaQuery('(min-width: 1280px)');
  const detailRef = useRef<HTMLDivElement>(null);

  const researchQuery = useResearch(researchId);
  const research = researchQuery.data;

  const [reportOffset, setReportOffset] = useState(0);
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);

  const reportsQuery = useReports(researchId, { limit: REPORT_PAGE_SIZE, offset: reportOffset });
  const reports = useMemo(() => reportsQuery.data?.items ?? [], [reportsQuery.data]);
  const auditsQuery = useAudits(researchId, { limit: 100, offset: 0 });
  const audits = useMemo(() => auditsQuery.data?.items ?? [], [auditsQuery.data]);

  // Keep a valid report selected for the current page.
  useEffect(() => {
    if (reportsQuery.isFetching) return;
    if (reports.length === 0) {
      if (selectedReportId !== null) setSelectedReportId(null);
      return;
    }
    if (!selectedReportId || !reports.some((report) => report.id === selectedReportId)) {
      setSelectedReportId(reports[0]?.id ?? null);
    }
  }, [reports, selectedReportId, reportsQuery.isFetching]);

  // If pagination lands past the end, return to the first page.
  useEffect(() => {
    if (reportsQuery.data && reports.length === 0 && reportOffset > 0) setReportOffset(0);
  }, [reportsQuery.data, reports.length, reportOffset]);

  const reportDetailQuery = useReport(selectedReportId, Boolean(selectedReportId));
  const reportDetail = reportDetailQuery.data;
  const hasReport = Boolean(reportDetail);

  // Records used to resolve evidence_refs and build the provenance index.
  const sourcesQuery = useResearchSources(
    researchId,
    { limit: 100, offset: 0 },
    { enabled: hasReport },
  );
  const claimsQuery = useClaims(
    researchId,
    { limit: 100, offset: 0 },
    { enabled: hasReport },
  );
  const hypothesesQuery = useHypotheses(researchId, { limit: 100, offset: 0 });
  const experimentsQuery = useExperiments(
    researchId,
    { limit: 100, offset: 0 },
    { enabled: hasReport },
  );

  const referenceIndex = useMemo(
    () =>
      hasReport
        ? buildReferenceIndex({
            sources: sourcesQuery.data?.items,
            claims: claimsQuery.data?.items,
            hypotheses: hypothesesQuery.data?.items,
            experiments: experimentsQuery.data?.items,
            audits,
          })
        : emptyReferenceIndex(),
    [hasReport, sourcesQuery.data, claimsQuery.data, hypothesesQuery.data, experimentsQuery.data, audits],
  );

  const generateMutation = useMutation({
    mutationFn: () => generateReport(researchId),
    onSuccess: (detail) => {
      queryClient.setQueryData(qk.report(detail.id), detail);
      void invalidateResearchQueries(queryClient, researchId);
      setReportOffset(0);
      setSelectedReportId(detail.id);
      toast.success(
        'Report generated',
        `${detail.title} · v${detail.version} · ${detail.section_count} ${pluralize(detail.section_count, 'section')}.`,
      );
    },
  });

  const auditMutation = useMutation({
    mutationFn: () => runAudit(researchId),
    onSuccess: (audit) => {
      void invalidateResearchQueries(queryClient, researchId);
      toast.success(
        'Audit completed',
        `${humanizeToken(audit.status)} · ${audit.findings.length} ${pluralize(audit.findings.length, 'finding')}.`,
      );
    },
  });

  const selectReport = (reportId: string) => {
    setSelectedReportId(reportId);
    if (!isDesktop) {
      window.requestAnimationFrame(() => {
        detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  };

  const busy = generateMutation.isPending || auditMutation.isPending;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Reports"
        title="Research reports"
        description="Read structured reports with provenance-labelled sections and references, review audit findings, and export reports as Markdown, HTML, JSON, or PDF."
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
          <>
            <Button
              variant="secondary"
              leftIcon={<ShieldCheck />}
              loading={auditMutation.isPending}
              disabled={generateMutation.isPending}
              onClick={() => auditMutation.mutate()}
            >
              {auditMutation.isPending ? 'Running audit…' : 'Run audit'}
            </Button>
            <Button
              variant="primary"
              leftIcon={<Plus />}
              loading={generateMutation.isPending}
              disabled={auditMutation.isPending}
              onClick={() => generateMutation.mutate()}
            >
              {generateMutation.isPending ? 'Generating report…' : 'Generate report'}
            </Button>
          </>
        }
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-line bg-surface-subtle/70 px-4 py-3 text-[13px] leading-5 text-ink-soft">
        <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p>
          Reports are assembled deterministically from recorded sources, claims, hypotheses,
          experiments, runs, metrics, and the latest audit. Each section carries a provenance label;
          model-written narrative is labelled <span className="font-medium text-ink">model-generated</span>{' '}
          and is not verified evidence. A new report gets the next version number.
        </p>
      </div>

      {generateMutation.isError ? (
        <ErrorState
          error={generateMutation.error}
          compact
          onRetry={() => generateMutation.mutate()}
        />
      ) : null}

      {/* Reports: list + reader */}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
        <section aria-label="Reports" className="min-w-0">
          <Card className="overflow-hidden">
            <CardHeader>
              <div>
                <CardTitle>Reports</CardTitle>
                <CardDescription>Versions of the report, newest first.</CardDescription>
              </div>
              {reportsQuery.data ? (
                <span className="shrink-0 rounded-md border border-line bg-surface-subtle px-2 py-1 font-mono text-[10.5px] text-muted">
                  {reportsQuery.data.total} total
                </span>
              ) : null}
            </CardHeader>
            <CardContent className="pt-4">
              {reportsQuery.isPending ? (
                <div role="status" aria-live="polite" className="space-y-3">
                  <span className="sr-only">Loading reports…</span>
                  {Array.from({ length: 3 }, (_, index) => (
                    <div key={index} className="rounded-lg border border-line p-3.5">
                      <SkeletonText lines={2} />
                      <Skeleton className="mt-3 h-5 w-24" />
                    </div>
                  ))}
                </div>
              ) : reportsQuery.isError ? (
                <FeatureUnavailable
                  feature="Research reports"
                  error={reportsQuery.error}
                  onRetry={() => void reportsQuery.refetch()}
                />
              ) : reports.length === 0 ? (
                <EmptyState
                  icon={FileText}
                  title="No reports yet"
                  description="Generate a report from the evidence collected so far, or let the workflow's reporting stage create one. You can generate updated versions at any time."
                  action={
                    <Button
                      variant="primary"
                      leftIcon={<Plus />}
                      loading={generateMutation.isPending}
                      disabled={busy && !generateMutation.isPending}
                      onClick={() => generateMutation.mutate()}
                    >
                      Generate report
                    </Button>
                  }
                />
              ) : (
                <>
                  <ul className="space-y-2.5">
                    {reports.map((report) => {
                      const active = report.id === selectedReportId;
                      return (
                        <li key={report.id}>
                          <button
                            type="button"
                            onClick={() => selectReport(report.id)}
                            aria-current={active ? 'true' : undefined}
                            className={cn(
                              'w-full rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50',
                              active
                                ? 'border-accent/40 bg-accent-soft/40'
                                : 'border-line bg-surface hover:border-line-strong hover:bg-surface-subtle',
                            )}
                          >
                            <span className="flex flex-wrap items-center gap-1.5">
                              <Badge tone="outline" className="font-mono">
                                v{report.version}
                              </Badge>
                              <ReportStatusChip status={report.status} />
                              <span
                                className="ml-auto text-[11px] text-muted"
                                title={formatDateTime(report.generated_at ?? report.created_at)}
                              >
                                {formatRelativeTime(report.generated_at ?? report.created_at)}
                              </span>
                            </span>
                            <span className="mt-2 block text-[13.5px] font-medium leading-5 text-ink">
                              {report.title}
                            </span>
                            <span className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-muted">
                              <span>
                                {report.section_count} {pluralize(report.section_count, 'section')}
                              </span>
                              <span>
                                {report.audit_record_id ? 'audit linked' : 'no audit linked'}
                              </span>
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                  <Pagination
                    className="mt-4"
                    total={reportsQuery.data?.total ?? 0}
                    limit={reportsQuery.data?.limit ?? REPORT_PAGE_SIZE}
                    offset={reportsQuery.data?.offset ?? reportOffset}
                    onOffsetChange={setReportOffset}
                    itemLabel="reports"
                  />
                </>
              )}
            </CardContent>
          </Card>
        </section>

        <section aria-label="Report detail" className="min-w-0 scroll-mt-20" ref={detailRef}>
          {!selectedReportId ? (
            <Card className="p-5">
              <EmptyState
                compact
                icon={FileText}
                title={reports.length === 0 ? 'No report selected' : 'Select a report'}
                description="Reports appear here with each section's provenance, evidence references, and export controls."
              />
            </Card>
          ) : reportDetailQuery.isPending ? (
            <Card className="p-5" role="status" aria-live="polite">
              <span className="sr-only">Loading report…</span>
              <Skeleton className="h-4 w-24" />
              <Skeleton className="mt-3 h-6 w-3/4" />
              <SkeletonText className="mt-4" lines={5} />
              <Skeleton className="mt-6 h-24 w-full" />
            </Card>
          ) : reportDetailQuery.isError ? (
            <Card className="p-5">
              <ErrorState
                error={reportDetailQuery.error}
                onRetry={() => void reportDetailQuery.refetch()}
              />
            </Card>
          ) : reportDetail ? (
            <ReportViewer report={reportDetail} referenceIndex={referenceIndex} />
          ) : null}
        </section>
      </div>

      {/* Audits */}
      <Card className="overflow-hidden" id="audits">
        <CardHeader>
          <div>
            <CardTitle>Audit findings</CardTitle>
            <CardDescription>
              Deterministic checks on citations, evidence, and experiment completion, plus optional
              metadata verification against OpenAlex/Crossref. Model review, when present, is
              labelled as assistive.
            </CardDescription>
          </div>
          <Button
            variant="secondary"
            size="sm"
            leftIcon={<ShieldCheck />}
            loading={auditMutation.isPending}
            disabled={generateMutation.isPending}
            onClick={() => auditMutation.mutate()}
          >
            {auditMutation.isPending ? 'Running audit…' : 'Run audit'}
          </Button>
        </CardHeader>
        <CardContent className="space-y-3 pt-4">
          {auditMutation.isPending ? (
            <div
              role="status"
              aria-live="polite"
              className="flex items-start gap-2.5 rounded-lg border border-line bg-surface-subtle px-3.5 py-3 text-[13px] leading-5 text-ink-soft"
            >
              <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 animate-pulse rounded-full bg-accent" />
              <p>
                Running audit — sources with a DOI are verified against the configured scholarly
                metadata providers, so this can take a few seconds.
              </p>
            </div>
          ) : null}

          {auditMutation.isError ? (
            <ErrorState
              error={auditMutation.error}
              compact
              onRetry={() => auditMutation.mutate()}
            />
          ) : null}

          {auditsQuery.isPending ? (
            <div role="status" aria-live="polite" className="space-y-3">
              <span className="sr-only">Loading audits…</span>
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : auditsQuery.isError ? (
            <FeatureUnavailable
              feature="Audits"
              error={auditsQuery.error}
              onRetry={() => void auditsQuery.refetch()}
            />
          ) : audits.length === 0 ? (
            <EmptyState
              compact
              icon={ShieldCheck}
              title="No audits yet"
              description="Run an audit to check source metadata and citation links, evidence coverage, and whether experiments completed. Findings appear here with severity, verification method, and evidence."
              action={
                <Button
                  variant="primary"
                  size="sm"
                  leftIcon={<ShieldCheck />}
                  loading={auditMutation.isPending}
                  disabled={generateMutation.isPending}
                  onClick={() => auditMutation.mutate()}
                >
                  Run audit
                </Button>
              }
            />
          ) : (
            <>
              <ul className="space-y-2.5">
                {audits.map((audit, index) => (
                  <li key={audit.id}>
                    <AuditCard audit={audit} defaultOpen={index === 0} />
                  </li>
                ))}
              </ul>
              {auditsQuery.data && auditsQuery.data.total > audits.length ? (
                <p className="text-xs leading-5 text-muted">
                  Showing the {audits.length} most recent audits of {auditsQuery.data.total}. Older
                  audits are available through the API.
                </p>
              ) : null}
              <p className="text-xs leading-5 text-muted">
                Each audit is stored with its findings. Re-running an audit adds a new record; earlier
                audits stay available as history.
              </p>
            </>
          )}
        </CardContent>
      </Card>

      <p className="text-xs leading-5 text-muted">
        Need the evidence behind a report?{' '}
        <Link to={`/research/${researchId}`} className="link">
          Open the research workspace
        </Link>{' '}
        for sources, hypotheses, experiments, and the event timeline.
      </p>
    </div>
  );
}
