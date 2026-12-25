import {
  AuditResultChip,
  AuditStatusChip,
  SeverityChip,
  VerificationMethodChip,
} from '@/components/common/badges';
import { Badge } from '@/components/ui/Badge';
import { JsonDisclosure } from '@/components/common/JsonBlock';
import { formatRelativeTime, pluralize } from '@/lib/format';
import { humanizeToken } from '@/lib/format';
import type { AuditRecordRead } from '@/types/api';

interface AuditCardProps {
  audit: AuditRecordRead;
  /** Open the first (most recent) audit by default. */
  defaultOpen?: boolean;
}

/**
 * One audit record: status, model-assistance flag, structured summary, and
 * every finding with its result, severity, verification method, message, and
 * evidence. Findings are rendered from the API; model review is labelled as
 * assistive, never as independent verification.
 */
export function AuditCard({ audit, defaultOpen = false }: AuditCardProps) {
  const findings = audit.findings;
  const failed = findings.filter((finding) => finding.result === 'FAIL').length;
  const warnings = findings.filter((finding) => finding.result === 'WARNING').length;
  const summaryEntries = audit.summary ? Object.entries(audit.summary) : [];
  const scalarFacts = summaryEntries.filter(
    ([, value]) => typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean',
  );

  return (
    <details
      open={defaultOpen}
      className="group rounded-xl border border-line bg-surface shadow-card"
    >
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 rounded-xl px-4 py-3 transition-colors hover:bg-surface-subtle [&::-webkit-details-marker]:hidden">
        <span
          aria-hidden="true"
          className="text-[10px] text-muted transition-transform group-open:rotate-90"
        >
          ▶
        </span>
        <AuditStatusChip status={audit.status} />
        <span className="text-[13px] font-medium text-ink">{humanizeToken(audit.audit_type)} audit</span>
        <span
          className={
            audit.model_assisted
              ? 'inline-flex items-center rounded-md border border-warning/25 bg-warning-soft px-2 py-0.5 text-[10.5px] font-medium text-warning'
              : 'inline-flex items-center rounded-md border border-info/25 bg-info-soft px-2 py-0.5 text-[10.5px] font-medium text-info'
          }
          title={
            audit.model_assisted
              ? 'Includes an explicitly labelled model-review step. Model review is assistive, not independent verification.'
              : 'Deterministic checks and metadata lookups only.'
          }
        >
          {audit.model_assisted ? 'Model-assisted' : 'Deterministic'}
        </span>
        <span className="text-[11.5px] text-muted">
          {findings.length} {pluralize(findings.length, 'finding')}
          {failed > 0 ? ` · ${failed} fail` : ''}
          {warnings > 0 ? ` · ${warnings} warning${warnings === 1 ? '' : 's'}` : ''}
        </span>
        <span className="ml-auto flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted">
          {audit.completed_at ? (
            <span title={audit.completed_at}>Completed {formatRelativeTime(audit.completed_at)}</span>
          ) : (
            <span>Not completed</span>
          )}
          <span title={audit.created_at}>Created {formatRelativeTime(audit.created_at)}</span>
        </span>
      </summary>

      <div className="space-y-4 border-t border-line px-4 py-4">
        <div>
          <h4 className="eyebrow">Summary</h4>
          {summaryEntries.length === 0 ? (
            <p className="mt-1.5 text-[13px] text-muted">No structured summary was recorded.</p>
          ) : (
            <>
              {scalarFacts.length > 0 ? (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {scalarFacts.map(([key, value]) => (
                    <Badge key={key} tone="outline" className="font-normal">
                      <span className="font-mono text-[10.5px] text-muted">{humanizeToken(key)}:</span>{' '}
                      {String(value)}
                    </Badge>
                  ))}
                </div>
              ) : null}
              <JsonDisclosure
                summary="Audit summary (raw JSON)"
                value={audit.summary}
                className="mt-2.5"
              />
            </>
          )}
        </div>

        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="eyebrow">Findings</h4>
            <span className="meta-mono">
              {findings.length} {pluralize(findings.length, 'finding')}
            </span>
          </div>
          {findings.length === 0 ? (
            <p className="mt-2 rounded-lg border border-dashed border-line px-3.5 py-3 text-[13px] leading-5 text-muted">
              This audit recorded no findings.
            </p>
          ) : (
            <ul className="mt-2.5 space-y-2.5">
              {findings.map((finding) => {
                const hasEvidence =
                  finding.evidence !== null &&
                  finding.evidence !== undefined &&
                  (typeof finding.evidence !== 'object' ||
                    Object.keys(finding.evidence as Record<string, unknown>).length > 0);
                return (
                  <li
                    key={finding.id}
                    className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                  >
                    <div className="flex flex-wrap items-center gap-1.5">
                      <AuditResultChip result={finding.result} />
                      <SeverityChip severity={finding.severity} />
                      <span className="meta-mono">{finding.check_id}</span>
                      <span
                        className="ml-auto text-[11px] text-muted"
                        title={finding.timestamp}
                      >
                        {formatRelativeTime(finding.timestamp)}
                      </span>
                    </div>
                    <p className="mt-2 text-[13px] font-medium leading-5 text-ink">
                      {finding.check_description}
                    </p>
                    <p className="mt-1 text-[13px] leading-5 text-ink-soft">{finding.message}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] text-muted">Verification:</span>
                      <VerificationMethodChip method={finding.verification_method} />
                    </div>
                    {hasEvidence ? (
                      <JsonDisclosure summary="Finding evidence" value={finding.evidence} className="mt-2" />
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <p className="text-[11.5px] leading-5 text-muted">
          A PASS means a check did not find a problem within its scope; it is not a guarantee that
          every claim is true. Metadata verification confirms that a record exists, not that its
          conclusions are correct.
        </p>
      </div>
    </details>
  );
}
