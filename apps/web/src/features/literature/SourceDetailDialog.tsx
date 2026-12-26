import { ArrowRight, BookOpen, Info } from 'lucide-react';

import {
  CitationVerificationChip,
  ClaimOriginBadge,
  ClaimSupportChip,
  SourceProviderChip,
  SourceVerificationChip,
} from '@/components/common/badges';
import { ExternalLink } from '@/components/common/ExternalLink';
import { JsonDisclosure } from '@/components/common/JsonBlock';
import { Button, buttonClass } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { ErrorState } from '@/components/ui/ErrorState';
import { Skeleton, SkeletonText } from '@/components/ui/Skeleton';
import { useSource } from '@/hooks/queries';
import {
  formatAuthorList,
  formatDate,
  formatDateTime,
  humanizeToken,
  truncate,
} from '@/lib/format';
import { safeExternalUrl } from '@/lib/url';
import { doiUrl } from '@/lib/url';
import type { SourceDetail } from '@/types/api';

interface SourceDetailDialogProps {
  sourceId: string | null;
  onClose: () => void;
  /** Open the claim inspector for a citing claim (Evidence Verification 2.0). */
  onOpenClaim?: (claimId: string) => void;
}

const VERIFICATION_NOTES: Record<string, string> = {
  UNVERIFIED:
    'Stored as retrieved. Metadata retrieval is not independent verification; the auditor has not checked this record yet.',
  METADATA_VERIFIED:
    'Bibliographic metadata was checked against an external source. This does not establish that any claim citing it is supported.',
  INVALID: 'The metadata was found to be invalid. Avoid citing this record.',
};

/**
 * Source metadata, verification state, provider provenance, and the claims
 * that cite it. Citation verification is shown separately from claim support.
 */
export function SourceDetailDialog({ sourceId, onClose, onOpenClaim }: SourceDetailDialogProps) {
  const query = useSource(sourceId, Boolean(sourceId));
  const source = query.data;

  return (
    <Dialog
      open={Boolean(sourceId)}
      onClose={onClose}
      title={source?.title ?? (query.isPending && sourceId ? 'Loading source…' : 'Source details')}
      description="Stored bibliographic metadata, verification state, and the claims that cite this source."
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
          {source?.doi ? (
            <a
              href={doiUrl(source.doi) ?? undefined}
              target="_blank"
              rel="noopener noreferrer"
              className={buttonClass({ variant: 'primary' })}
            >
              Open DOI
            </a>
          ) : null}
        </>
      }
    >
      {query.isPending && sourceId ? (
        <div role="status" aria-live="polite" className="space-y-4">
          <span className="sr-only">Loading source metadata…</span>
          <Skeleton className="h-4 w-40" />
          <SkeletonText lines={4} />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : source ? (
        <SourceDetailBody source={source} onOpenClaim={onOpenClaim} />
      ) : (
        <p className="text-sm text-muted">Select a source to see its metadata.</p>
      )}
    </Dialog>
  );
}

function SourceDetailBody({
  source,
  onOpenClaim,
}: {
  source: SourceDetail;
  onOpenClaim?: (claimId: string) => void;
}) {
  const pdfUrl = safeExternalUrl(source.pdf_url);
  const landingUrl = safeExternalUrl(source.url);

  return (
    <div className="space-y-6">
      {/* Identity + verification */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <SourceProviderChip provider={source.source_provider} />
          <SourceVerificationChip status={source.verification_status} />
          {source.publication_year ? (
            <span className="text-xs text-muted">{source.publication_year}</span>
          ) : null}
        </div>
        <div className="text-[13px] leading-6 text-ink-soft">
          <p className="font-medium text-ink">{formatAuthorList(source.authors, 12)}</p>
          {source.venue ? <p className="text-muted">{source.venue}</p> : null}
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs">
          {source.doi ? (
            <ExternalLink href={doiUrl(source.doi)} className="text-[12px]">
              DOI: {source.doi}
            </ExternalLink>
          ) : (
            <span className="text-muted">No DOI on record</span>
          )}
          {landingUrl ? (
            <ExternalLink href={landingUrl} className="text-[12px]">
              Landing page
            </ExternalLink>
          ) : null}
          {pdfUrl ? (
            <ExternalLink href={pdfUrl} className="text-[12px]">
              PDF (external)
            </ExternalLink>
          ) : null}
        </div>
      </div>

      {/* Abstract */}
      <section aria-label="Abstract">
        <h3 className="eyebrow">Abstract</h3>
        {source.abstract ? (
          <p className="mt-2 whitespace-pre-line text-[13.5px] leading-6 text-ink-soft">{source.abstract}</p>
        ) : (
          <p className="mt-2 text-[13px] leading-5 text-muted">
            No abstract was available from the metadata provider.
          </p>
        )}
      </section>

      {/* Verification + evidence */}
      <section aria-label="Verification and evidence" className="rounded-lg border border-line bg-surface-subtle/50 p-4">
        <div className="flex items-center gap-2">
          <h3 className="text-[13px] font-semibold text-ink">Verification &amp; evidence</h3>
          <Info aria-hidden="true" className="h-3.5 w-3.5 text-muted" />
        </div>
        <p className="mt-1.5 text-[13px] leading-5 text-ink-soft">
          {VERIFICATION_NOTES[source.verification_status] ?? 'Verification status not recorded.'}
        </p>
        <p className="mt-2 text-xs leading-5 text-muted">
          {source.verified_at
            ? `Last verified ${formatDateTime(source.verified_at)}.`
            : 'No verification timestamp has been recorded.'}{' '}
          A source can be cited by claims; each citation link has its own verification status below.
        </p>
      </section>

      {/* Citations */}
      <section aria-label="Citation relationships">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="eyebrow">Citation relationships</h3>
          <span className="meta-mono">
            {source.citations.length} {source.citations.length === 1 ? 'citation' : 'citations'}
          </span>
        </div>
        {source.citations.length === 0 ? (
          <div className="mt-2 flex items-start gap-2.5 rounded-lg border border-dashed border-line px-3.5 py-4">
            <BookOpen aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
            <p className="text-[13px] leading-5 text-muted">
              No claim cites this source yet. Citations are created by the literature and analysis
              stages of the workflow.
            </p>
          </div>
        ) : (
          <ul className="mt-2.5 space-y-2.5">
            {source.citations.map((citation) => (
              <li key={citation.citation_id} className="rounded-lg border border-line bg-surface p-3.5">
                <p className="text-[13.5px] leading-5 text-ink">{citation.claim_statement}</p>
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <ClaimOriginBadge origin={citation.claim_origin} />
                  <ClaimSupportChip status={citation.claim_support_status} />
                  <CitationVerificationChip status={citation.citation_verification_status} />
                </div>
                <dl className="mt-2.5 grid grid-cols-1 gap-x-4 gap-y-1.5 text-xs sm:grid-cols-2">
                  <div className="flex gap-1.5">
                    <dt className="text-muted">Locator</dt>
                    <dd className="text-ink-soft">{citation.locator ?? 'Not specified'}</dd>
                  </div>
                  <div className="flex gap-1.5">
                    <dt className="text-muted">Linked</dt>
                    <dd className="text-ink-soft">{formatDate(citation.created_at)}</dd>
                  </div>
                  <div className="flex gap-1.5">
                    <dt className="text-muted">Verified</dt>
                    <dd className="text-ink-soft">
                      {citation.verified_at ? formatDateTime(citation.verified_at) : 'Not verified'}
                    </dd>
                  </div>
                </dl>
                {onOpenClaim ? (
                  <div className="mt-2.5">
                    <Button
                      variant="ghost"
                      size="sm"
                      rightIcon={<ArrowRight />}
                      onClick={() => onOpenClaim(citation.claim_id)}
                      aria-label={`Inspect claim and support evidence: ${truncate(citation.claim_statement, 80)}`}
                    >
                      Inspect claim &amp; evidence
                    </Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        <p className="mt-2.5 text-xs leading-5 text-muted">
          A citation link means a claim points at this source. It becomes support only when the claim
          status says so and evidence is recorded.
        </p>
      </section>

      {/* Provenance */}
      <section aria-label="Provider provenance">
        <h3 className="eyebrow">Record provenance</h3>
        <dl className="mt-2.5 grid grid-cols-1 gap-x-6 gap-y-2.5 text-xs sm:grid-cols-2">
          <Fact label="Provider" value={humanizeToken(source.source_provider)} />
          <Fact label="Retrieved" value={formatDateTime(source.retrieved_at)} />
          <Fact label="Stored" value={formatDateTime(source.created_at)} />
          <Fact label="License" value={source.license ?? 'Not recorded'} />
          <Fact label="OpenAlex ID" value={source.openalex_id ?? '—'} mono />
          <Fact label="Crossref ID" value={source.crossref_id ?? '—'} mono />
          <Fact label="Semantic Scholar ID" value={source.semantic_scholar_id ?? '—'} mono />
          <Fact label="Source record ID" value={source.id} mono />
        </dl>
        {source.source_metadata && Object.keys(source.source_metadata).length > 0 ? (
          <JsonDisclosure
            summary="Provider metadata (raw)"
            value={source.source_metadata}
            className="mt-3"
          />
        ) : null}
      </section>
    </div>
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
