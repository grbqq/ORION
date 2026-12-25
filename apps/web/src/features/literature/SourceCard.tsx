import { ArrowRight } from 'lucide-react';

import {
  SourceProviderChip,
  SourceVerificationChip,
} from '@/components/common/badges';
import { ExternalLink } from '@/components/common/ExternalLink';
import { Button } from '@/components/ui/Button';
import { formatAuthorList } from '@/lib/format';
import { doiUrl } from '@/lib/url';
import type { SourceRead } from '@/types/api';

interface SourceCardProps {
  source: SourceRead;
  onOpen: (sourceId: string) => void;
}

/** Stored-source card in the literature library. Opening it fetches full detail + citations. */
export function SourceCard({ source, onOpen }: SourceCardProps) {
  return (
    <article className="flex h-full flex-col rounded-xl border border-line bg-surface p-4 shadow-card transition-colors hover:border-line-strong">
      <div className="flex flex-wrap items-center gap-1.5">
        <SourceProviderChip provider={source.source_provider} />
        <SourceVerificationChip status={source.verification_status} />
        {source.publication_year ? (
          <span className="ml-auto font-mono text-[11px] text-muted">{source.publication_year}</span>
        ) : null}
      </div>

      <h3 className="mt-2.5 text-[14px] font-medium leading-snug text-ink">
        <button
          type="button"
          onClick={() => onOpen(source.id)}
          className="rounded-sm text-left transition-colors hover:text-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50"
        >
          {source.title}
        </button>
      </h3>
      <p className="mt-1 line-clamp-1 text-xs text-muted">{formatAuthorList(source.authors, 4)}</p>
      {source.venue ? <p className="mt-0.5 line-clamp-1 text-xs text-muted">{source.venue}</p> : null}
      {source.abstract ? (
        <p className="mt-2 line-clamp-2 text-xs leading-5 text-ink-soft">{source.abstract}</p>
      ) : null}

      <div className="mt-auto pt-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
          {source.doi ? (
            <ExternalLink href={doiUrl(source.doi)} className="min-w-0 truncate text-[11.5px]">
              {source.doi}
            </ExternalLink>
          ) : (
            <span className="text-[11px] text-muted">No DOI on record</span>
          )}
          <Button
            variant="ghost"
            size="sm"
            rightIcon={<ArrowRight />}
            onClick={() => onOpen(source.id)}
            aria-label={`Open details for ${source.title}`}
          >
            Details
          </Button>
        </div>
      </div>
    </article>
  );
}
