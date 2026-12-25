import { useMutation } from '@tanstack/react-query';
import {
  Download,
  FileCode2,
  FileDown,
  FileJson,
  FileText,
  Info,
} from 'lucide-react';
import { useMemo, useState } from 'react';

import { OriginBadge, ReportStatusChip } from '@/components/common/badges';
import { Markdown } from '@/components/common/Markdown';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card';
import { ErrorState } from '@/components/ui/ErrorState';
import { useToast } from '@/hooks/useToast';
import { cn } from '@/lib/cn';
import {
  formatDate,
  formatDateTime,
  formatRelativeTime,
  pluralize,
  slugify,
  truncate,
} from '@/lib/format';
import { CONTENT_ORIGIN, contentOriginMeta } from '@/lib/status';
import { saveBlob } from '@/services/apiClient';
import { downloadReportExport } from '@/services/endpoints';
import type { ContentOrigin, ReportDetail, ReportExportFormat } from '@/types/api';

import {
  normalizeEvidenceRefs,
  resolveEvidenceRef,
  type ReferenceIndex,
  type ResolvedReference,
} from './references';

const EXPORT_FORMATS: Array<{
  format: ReportExportFormat;
  label: string;
  icon: typeof FileText;
  extension: string;
}> = [
  { format: 'markdown', label: 'Markdown', icon: FileText, extension: 'md' },
  { format: 'html', label: 'HTML', icon: FileCode2, extension: 'html' },
  { format: 'json', label: 'JSON', icon: FileJson, extension: 'json' },
  { format: 'pdf', label: 'PDF', icon: FileDown, extension: 'pdf' },
];

interface ReportViewerProps {
  report: ReportDetail;
  referenceIndex: ReferenceIndex;
}

/**
 * Structured report reader with provenance per section, evidence references,
 * safe Markdown rendering, and authenticated export downloads.
 */
export function ReportViewer({ report, referenceIndex }: ReportViewerProps) {
  const toast = useToast();
  const [exportError, setExportError] = useState<unknown>(null);

  const sections = useMemo(
    () => [...report.sections].sort((a, b) => a.order_index - b.order_index),
    [report.sections],
  );

  const exportMutation = useMutation({
    mutationFn: (format: ReportExportFormat) => downloadReportExport(report.id, format),
    onMutate: () => setExportError(null),
    onSuccess: (download, format) => {
      const extension = EXPORT_FORMATS.find((item) => item.format === format)?.extension ?? 'dat';
      const filename =
        download.filename ?? `${slugify(report.title)}-v${report.version}.${extension}`;
      saveBlob(download.blob, filename);
      toast.success('Download started', filename);
    },
    onError: (error) => setExportError(error),
  });

  const downloadingFormat = exportMutation.isPending ? exportMutation.variables : null;

  const allReferences = useMemo(() => {
    const seen = new Set<string>();
    const list: ResolvedReference[] = [];
    for (const section of sections) {
      for (const raw of normalizeEvidenceRefs(section.evidence_refs)) {
        const resolved = resolveEvidenceRef(raw, referenceIndex);
        const dedupeKey = `${resolved.type}:${resolved.key}`;
        if (seen.has(dedupeKey)) continue;
        seen.add(dedupeKey);
        list.push(resolved);
      }
    }
    return list;
  }, [sections, referenceIndex]);

  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <div className="min-w-0">
          <p className="eyebrow">Report</p>
          <CardTitle className="mt-1.5 font-serif text-xl leading-snug">{report.title}</CardTitle>
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            <Badge tone="outline" className="font-mono">
              v{report.version}
            </Badge>
            <ReportStatusChip status={report.status} />
            <span className="meta-mono">
              {formatDate(report.generated_at ?? report.created_at)}
            </span>
            <span className="meta-mono">
              {sections.length} {pluralize(sections.length, 'section')}
            </span>
            {report.audit_record_id ? (
              <span className="meta-mono" title={`Audit record ${report.audit_record_id}`}>
                audit {report.audit_record_id.slice(0, 8)}…
              </span>
            ) : (
              <span className="meta-mono">no audit linked</span>
            )}
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-5 pt-4">
        {/* Export controls */}
        <div className="rounded-lg border border-line bg-surface-subtle/50 p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="flex items-center gap-1.5 text-[13px] font-medium text-ink">
                <Download aria-hidden="true" className="h-4 w-4 text-muted" />
                Export this report
              </p>
              <p className="mt-0.5 text-[11.5px] leading-5 text-muted">
                Downloads use your authenticated session and keep the provenance labels. PDF is
                generated server-side.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {EXPORT_FORMATS.map(({ format, label, icon: Icon }) => (
                <Button
                  key={format}
                  variant="secondary"
                  size="sm"
                  leftIcon={<Icon />}
                  loading={downloadingFormat === format}
                  disabled={exportMutation.isPending}
                  onClick={() => exportMutation.mutate(format)}
                  aria-label={`Export report as ${label}`}
                >
                  {downloadingFormat === format ? 'Preparing…' : label}
                </Button>
              ))}
            </div>
          </div>
          {exportError ? <ErrorState error={exportError} compact className="mt-3" /> : null}
        </div>

        {/* Provenance legend */}
        <details className="group rounded-lg border border-line bg-surface">
          <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg px-3.5 py-2.5 text-[12.5px] font-medium text-ink-soft transition-colors hover:text-ink [&::-webkit-details-marker]:hidden">
            <Info aria-hidden="true" className="h-3.5 w-3.5 text-muted" />
            How to read provenance labels
            <span aria-hidden="true" className="ml-auto text-[10px] text-muted transition-transform group-open:rotate-90">
              ▶
            </span>
          </summary>
          <ul className="space-y-2.5 border-t border-line px-3.5 py-3.5">
            {(Object.keys(CONTENT_ORIGIN) as ContentOrigin[]).map((origin) => (
              <li key={origin} className="flex flex-col gap-1 sm:flex-row sm:items-start sm:gap-3">
                <span className="shrink-0">
                  <OriginBadge origin={origin} />
                </span>
                <span className="text-[12.5px] leading-5 text-muted">
                  {CONTENT_ORIGIN[origin].description}
                </span>
              </li>
            ))}
          </ul>
        </details>

        {/* Sections */}
        {sections.length === 0 ? (
          <div className="rounded-lg border border-dashed border-line px-3.5 py-6 text-center text-[13px] text-muted">
            This report contains no sections.
          </div>
        ) : (
          <div className="space-y-7">
            {sections.map((section, index) => {
              const refs = normalizeEvidenceRefs(section.evidence_refs);
              const origin = contentOriginMeta(section.content_origin);
              const isModelGenerated = section.content_origin === 'MODEL_GENERATED';
              return (
                <section key={section.id} aria-label={section.title} className="scroll-mt-20">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-2.5">
                    <div className="flex min-w-0 items-start gap-3">
                      <span className="mt-0.5 shrink-0 font-mono text-[11px] text-muted">
                        {String(index + 1).padStart(2, '0')}
                      </span>
                      <div className="min-w-0">
                        <h3 className="font-serif text-lg font-semibold leading-snug tracking-tight text-ink">
                          {section.title}
                        </h3>
                        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                          <OriginBadge origin={section.content_origin} />
                          <span className="meta-mono" title={section.key}>
                            {section.key}
                          </span>
                        </div>
                      </div>
                    </div>
                    <span className="meta-mono shrink-0" title={formatDateTime(section.created_at)}>
                      {formatRelativeTime(section.created_at)}
                    </span>
                  </div>

                  {isModelGenerated ? (
                    <p
                      className={cn(
                        'mt-3 flex items-start gap-2 rounded-lg border border-dashed border-warning/40 bg-warning-soft/40 px-3.5 py-2.5 text-[12.5px] leading-5 text-ink-soft',
                      )}
                    >
                      <Info aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" />
                      <span>
                        Model-generated narrative — not independently verified. Treat it as a draft to
                        check against the cited sources and experiment results.
                      </span>
                    </p>
                  ) : (
                    <p className="mt-2.5 text-[11.5px] leading-5 text-muted">{origin.description}</p>
                  )}

                  <div className="mt-3.5">
                    {section.content_markdown?.trim() ? (
                      <Markdown content={section.content_markdown} />
                    ) : (
                      <p className="text-[13px] italic text-muted">This section has no content.</p>
                    )}
                  </div>

                  {refs.length > 0 ? (
                    <div className="mt-4 rounded-lg border border-line bg-surface-subtle/40 p-3.5">
                      <p className="eyebrow">
                        Evidence references ({refs.length})
                      </p>
                      <ul className="mt-2 space-y-1.5">
                        {refs.map((ref, refIndex) => (
                          <li key={`${ref.type}-${ref.id}-${refIndex}`}>
                            <ResolvedReferenceRow reference={resolveEvidenceRef(ref, referenceIndex)} />
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </section>
              );
            })}
          </div>
        )}

        {/* Aggregate references */}
        {allReferences.length > 0 ? (
          <details className="group rounded-xl border border-line bg-surface-subtle/40">
            <summary className="flex cursor-pointer list-none items-center gap-2 rounded-xl px-4 py-3 text-[13px] font-medium text-ink transition-colors hover:text-accent [&::-webkit-details-marker]:hidden">
              <span aria-hidden="true" className="text-[10px] text-muted transition-transform group-open:rotate-90">
                ▶
              </span>
              References in this report
              <span className="meta-mono">{allReferences.length}</span>
            </summary>
            <ul className="space-y-1.5 border-t border-line px-4 py-3.5">
              {allReferences.map((reference) => (
                <li key={`${reference.type}-${reference.key}`}>
                  <ResolvedReferenceRow reference={reference} />
                </li>
              ))}
            </ul>
            <p className="border-t border-line px-4 py-3 text-[11.5px] leading-5 text-muted">
              References are collected from each section&apos;s evidence_refs. Unresolved references
              are shown by type and short ID; nothing is guessed.
            </p>
          </details>
        ) : (
          <p className="rounded-lg border border-dashed border-line px-3.5 py-3 text-[12.5px] leading-5 text-muted">
            This report has no evidence references recorded. Generate it after evidence has been
            collected, or check the audit findings for missing links.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function ResolvedReferenceRow({ reference }: { reference: ResolvedReference }) {
  return (
    <div className="flex flex-wrap items-start gap-x-2 gap-y-1.5">
      <Badge tone="outline" className="shrink-0 text-[10.5px]">
        {reference.typeLabel}
      </Badge>
      <span className="min-w-0 flex-1 text-[12.5px] leading-5 text-ink-soft">
        {truncate(reference.label, 180)}
        {reference.meta ? <span className="text-muted"> · {reference.meta}</span> : null}
      </span>
      {reference.statusLabel ? (
        <Badge tone={reference.statusTone ?? 'neutral'} dot className="shrink-0 text-[10.5px]">
          {reference.statusLabel}
        </Badge>
      ) : null}
    </div>
  );
}
