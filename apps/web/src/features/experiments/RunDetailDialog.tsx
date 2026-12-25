import { useMutation } from '@tanstack/react-query';
import { Download, FileText } from 'lucide-react';

import { RunStatusChip } from '@/components/common/badges';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { JsonDisclosure } from '@/components/common/JsonBlock';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { Skeleton, SkeletonText } from '@/components/ui/Skeleton';
import { useRun, useRunMetrics } from '@/hooks/queries';
import { useToast } from '@/hooks/useToast';
import { saveBlob } from '@/services/apiClient';
import {
  formatBytes,
  formatDateTime,
  formatDuration,
  formatMetricValue,
  formatNumber,
  formatRelativeTime,
  humanizeToken,
  pluralize,
} from '@/lib/format';
import { downloadArtifact } from '@/services/endpoints';
import type { ArtifactRead, ExperimentRunRead, MetricItem } from '@/types/api';

interface RunDetailDialogProps {
  runId: string | null;
  onClose: () => void;
  /** Shown under the dialog title so the run is identifiable in context. */
  experimentTitle?: string;
}

/**
 * Run inspector: reproducibility metadata, computed metrics, raw result, and
 * downloadable artifacts (result JSON, log text, predictions CSV). Metrics are
 * fetched only while the dialog is open, and never synthesized client-side.
 */
export function RunDetailDialog({ runId, onClose, experimentTitle }: RunDetailDialogProps) {
  const runQuery = useRun(runId, Boolean(runId));
  const metricsQuery = useRunMetrics(runId, Boolean(runId));
  const run = runQuery.data;

  return (
    <Dialog
      open={Boolean(runId)}
      onClose={onClose}
      title={run ? `Run #${run.run_number}` : 'Run details'}
      description={
        experimentTitle
          ? `${experimentTitle} — reproducibility metadata, metrics, logs, and artifacts.`
          : 'Reproducibility metadata, metrics, logs, and artifacts for this run.'
      }
      size="xl"
      footer={
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      }
    >
      {runQuery.isPending && runId ? (
        <div role="status" aria-live="polite" className="space-y-4">
          <span className="sr-only">Loading run…</span>
          <Skeleton className="h-5 w-40" />
          <SkeletonText lines={3} />
          <Skeleton className="h-28 w-full" />
        </div>
      ) : runQuery.isError ? (
        <ErrorState error={runQuery.error} onRetry={() => void runQuery.refetch()} />
      ) : run ? (
        <RunDetailBody run={run} metricsQuery={metricsQuery} />
      ) : (
        <p className="text-sm text-muted">Select a run to inspect it.</p>
      )}
    </Dialog>
  );
}

interface RunDetailBodyProps {
  run: ExperimentRunRead;
  metricsQuery: ReturnType<typeof useRunMetrics>;
}

function RunDetailBody({ run, metricsQuery }: RunDetailBodyProps) {
  const metrics = metricsQuery.data;
  const metricsPending = metricsQuery.isPending;

  return (
    <div className="space-y-6">
      {/* Summary */}
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <RunStatusChip status={run.status} />
          <span className="meta-mono">Run {run.run_number}</span>
          {run.started_at ? (
            <span className="text-[11.5px] text-muted" title={formatDateTime(run.started_at)}>
              Started {formatRelativeTime(run.started_at)}
            </span>
          ) : null}
          {run.started_at && run.completed_at ? (
            <span className="text-[11.5px] text-muted">
              · took {formatDuration(run.started_at, run.completed_at)}
            </span>
          ) : null}
        </div>
        {run.error ? (
          <div role="alert" className="rounded-lg border border-danger/30 bg-danger-soft/60 px-3.5 py-3">
            <p className="text-[12px] font-semibold uppercase tracking-[0.1em] text-danger">Run error</p>
            <p className="mt-1 break-words text-[13px] leading-5 text-ink-soft">{run.error}</p>
          </div>
        ) : null}
      </div>

      {/* Reproducibility */}
      <section aria-label="Reproducibility metadata">
        <h3 className="eyebrow">Reproducibility metadata</h3>
        <dl className="mt-2.5 grid grid-cols-1 gap-x-6 gap-y-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
          <Fact label="Provider" value={run.provider ? humanizeToken(run.provider) : 'Not recorded'} />
          <Fact label="Model" value={run.model_id ?? 'Not recorded'} mono />
          <Fact label="Seed" value={run.seed !== null && run.seed !== undefined ? String(run.seed) : 'Not recorded'} mono />
          <Fact label="App version" value={run.app_version ?? 'Not recorded'} mono />
          <Fact label="Git commit" value={run.git_commit ?? 'Not recorded'} mono />
          <Fact label="Configuration ID" value={run.configuration_id ?? 'Not recorded'} mono />
          <Fact label="Run ID" value={run.id} mono />
          <Fact label="Created" value={formatDateTime(run.created_at)} />
          <Fact label="Completed" value={run.completed_at ? formatDateTime(run.completed_at) : 'Not completed'} />
        </dl>
        {run.environment && Object.keys(run.environment).length > 0 ? (
          <JsonDisclosure summary="Environment (raw)" value={run.environment} className="mt-3" />
        ) : null}
        {run.prompt_template_versions && Object.keys(run.prompt_template_versions).length > 0 ? (
          <JsonDisclosure
            summary="Prompt template versions (raw)"
            value={run.prompt_template_versions}
            className="mt-2"
          />
        ) : null}
      </section>

      {/* Metrics */}
      <section aria-label="Metrics">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="eyebrow">Metrics</h3>
          {metrics ? (
            <span className="meta-mono">
              {metrics.computed
                ? `${metrics.items.length} ${pluralize(metrics.items.length, 'metric')}`
                : 'Not computed'}
            </span>
          ) : null}
        </div>
        {metricsPending ? (
          <div role="status" aria-live="polite" className="mt-2.5 space-y-2">
            <span className="sr-only">Loading metrics…</span>
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : metricsQuery.isError ? (
          <FeatureUnavailable
            compact
            className="mt-2.5"
            feature="Run metrics"
            error={metricsQuery.error}
            onRetry={() => void metricsQuery.refetch()}
          />
        ) : metrics && !metrics.computed ? (
          <div className="mt-2.5 rounded-lg border border-dashed border-line px-3.5 py-4 text-[13px] leading-5 text-muted">
            No evaluation has been computed for this run yet. Metrics appear after the evaluation
            stage completes; nothing is calculated in the browser.
          </div>
        ) : metrics && metrics.items.length === 0 ? (
          <div className="mt-2.5 rounded-lg border border-dashed border-line px-3.5 py-4 text-[13px] leading-5 text-muted">
            The evaluation completed without producing any metric results.
          </div>
        ) : (
          <ul className="mt-2.5 space-y-2.5">
            {metrics?.items.map((metric) => (
              <li key={`${metric.name}-${metric.version}`} className="rounded-lg border border-line bg-surface-subtle/40 p-3.5">
                <MetricCard metric={metric} />
              </li>
            ))}
          </ul>
        )}
        <p className="mt-2 text-[11.5px] leading-5 text-muted">
          Metrics are computed by the ORION evaluation pipeline and stored with the run. They are
          statistical results, not claims of truth; read each interpretation and limitation.
        </p>
      </section>

      {/* Result */}
      <section aria-label="Run result">
        <h3 className="eyebrow">Result</h3>
        {run.result !== null && run.result !== undefined ? (
          <JsonDisclosure summary="Run result (raw JSON)" value={run.result} defaultOpen className="mt-2.5" />
        ) : (
          <p className="mt-2 text-[13px] leading-5 text-muted">
            No result payload was recorded for this run.
          </p>
        )}
      </section>

      {/* Artifacts */}
      <section aria-label="Artifacts">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="eyebrow">Artifacts &amp; logs</h3>
          <span className="meta-mono">
            {run.artifacts.length} {pluralize(run.artifacts.length, 'artifact')}
          </span>
        </div>
        {run.artifacts.length === 0 ? (
          <EmptyState
            compact
            icon={FileText}
            title="No artifacts recorded"
            description="Completed runs store their result JSON, log text, and (for classification experiments) predictions as downloadable artifacts."
            className="mt-2.5"
          />
        ) : (
          <ul className="mt-2.5 space-y-2">
            {run.artifacts.map((artifact) => (
              <li key={artifact.id}>
                <ArtifactRow artifact={artifact} />
              </li>
            ))}
          </ul>
        )}
        <p className="mt-2 text-[11.5px] leading-5 text-muted">
          Logs are stored as the <span className="font-mono">run_log</span> artifact (plain text).
          Downloads are authenticated and saved from a blob; files are content-addressed with SHA-256.
        </p>
      </section>
    </div>
  );
}

function MetricCard({ metric }: { metric: MetricItem }) {
  const unit = metric.unit?.trim();
  const displayValue =
    unit === '%'
      ? `${formatMetricValue(metric.value)}%`
      : unit
        ? `${formatMetricValue(metric.value)} ${unit}`
        : formatMetricValue(metric.value);

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[13px] font-medium leading-5 text-ink">{metric.name}</p>
          <p className="meta-mono mt-0.5">version {metric.version}</p>
        </div>
        <p className="shrink-0 font-serif text-[22px] font-semibold leading-none tracking-tight text-ink">
          {displayValue}
        </p>
      </div>
      <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-muted">
        {metric.numerator !== null || metric.denominator !== null ? (
          <span>
            Ratio: {metric.numerator !== null ? formatMetricValue(metric.numerator) : '—'} /{' '}
            {metric.denominator !== null ? formatMetricValue(metric.denominator) : '—'}
          </span>
        ) : null}
        {metric.sample_size !== null ? <span>n = {formatNumber(metric.sample_size)}</span> : null}
        {metric.higher_is_better === true ? <span>Higher is better</span> : null}
        {metric.higher_is_better === false ? <span>Lower is better</span> : null}
      </div>
      {metric.interpretation ? (
        <p className="mt-2 text-[12.5px] leading-5 text-ink-soft">{metric.interpretation}</p>
      ) : null}
      {metric.limitations ? (
        <p className="mt-1.5 text-[11.5px] leading-5 text-muted">
          <span className="font-medium">Limitations:</span> {metric.limitations}
        </p>
      ) : null}
      {metric.details && Object.keys(metric.details).length > 0 ? (
        <JsonDisclosure summary="Metric details" value={metric.details} className="mt-2" />
      ) : null}
    </>
  );
}

function Fact({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="eyebrow">{label}</dt>
      <dd className={`mt-0.5 break-words text-ink-soft ${mono ? 'font-mono text-[11px]' : ''}`}>{value}</dd>
    </div>
  );
}

function ArtifactRow({ artifact }: { artifact: ArtifactRead }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3">
      <div className="flex min-w-0 items-start gap-2.5">
        <FileText aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
        <div className="min-w-0">
          <p className="break-all text-[13px] font-medium leading-5 text-ink">{artifact.filename}</p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted">
            <span>{humanizeToken(artifact.kind)}</span>
            <span aria-hidden="true">·</span>
            <span>{formatBytes(artifact.size_bytes)}</span>
            <span aria-hidden="true">·</span>
            <span>{artifact.content_type}</span>
            <span aria-hidden="true">·</span>
            <span title={formatDateTime(artifact.created_at)}>{formatRelativeTime(artifact.created_at)}</span>
          </p>
          {artifact.sha256 ? (
            <p className="mt-0.5 break-all font-mono text-[10.5px] text-muted" title={artifact.sha256}>
              sha256: {artifact.sha256.slice(0, 25)}…
            </p>
          ) : null}
        </div>
      </div>
      <ArtifactDownloadButton artifact={artifact} />
    </div>
  );
}

function ArtifactDownloadButton({ artifact }: { artifact: ArtifactRead }) {
  const toast = useToast();
  const mutation = useMutation({
    mutationFn: () => downloadArtifact(artifact.id),
    onSuccess: (download) => {
      saveBlob(download.blob, download.filename ?? artifact.filename);
      toast.success('Download started', artifact.filename);
    },
    onError: (error) => toast.error(error),
  });

  return (
    <Button
      variant="secondary"
      size="sm"
      loading={mutation.isPending}
      leftIcon={<Download />}
      onClick={() => mutation.mutate()}
      aria-label={`Download ${artifact.filename}`}
    >
      Download
    </Button>
  );
}
