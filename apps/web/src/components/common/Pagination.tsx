import { ChevronLeft, ChevronRight } from 'lucide-react';

import { Button } from '@/components/ui/Button';
import { cn } from '@/lib/cn';
import { formatNumber } from '@/lib/format';

interface PaginationProps {
  total: number;
  limit: number;
  offset: number;
  onOffsetChange: (offset: number) => void;
  className?: string;
  /** Label for the thing being paginated, e.g. "sources". */
  itemLabel?: string;
}

/** Offset pagination that mirrors the API's {items,total,limit,offset} envelope. */
export function Pagination({ total, limit, offset, onOffsetChange, className, itemLabel = 'items' }: PaginationProps) {
  if (total <= 0) return null;
  const from = Math.min(offset + 1, total);
  const to = Math.min(offset + limit, total);
  const page = Math.floor(offset / limit) + 1;
  const pageCount = Math.max(1, Math.ceil(total / limit));

  return (
    <nav
      aria-label={`Pagination for ${itemLabel}`}
      className={cn('flex flex-wrap items-center justify-between gap-3', className)}
    >
      <p className="text-xs text-muted">
        Showing <span className="font-medium text-ink-soft">{formatNumber(from)}</span>–
        <span className="font-medium text-ink-soft">{formatNumber(to)}</span> of{' '}
        <span className="font-medium text-ink-soft">{formatNumber(total)}</span> {itemLabel}
        {pageCount > 1 ? <span className="ml-2 font-mono text-[11px]">page {page}/{pageCount}</span> : null}
      </p>
      {pageCount > 1 ? (
        <div className="flex items-center gap-1.5">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => onOffsetChange(Math.max(0, offset - limit))}
            disabled={offset <= 0}
            aria-label={`Previous page of ${itemLabel}`}
            leftIcon={<ChevronLeft />}
          >
            Previous
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => onOffsetChange(offset + limit)}
            disabled={to >= total}
            aria-label={`Next page of ${itemLabel}`}
            rightIcon={<ChevronRight />}
          >
            Next
          </Button>
        </div>
      ) : null}
    </nav>
  );
}
