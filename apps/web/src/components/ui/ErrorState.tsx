import { AlertTriangle, RefreshCw } from 'lucide-react';
import type { ReactNode } from 'react';

import { cn } from '@/lib/cn';
import { formatApiError } from '@/lib/errors';

import { Button } from './Button';

interface ErrorStateProps {
  /** The thrown value (usually an ApiError). When omitted, pass title/message. */
  error?: unknown;
  title?: string;
  message?: string;
  hint?: string;
  onRetry?: () => void;
  retryLabel?: string;
  /** Extra action next to Retry. */
  action?: ReactNode;
  compact?: boolean;
  className?: string;
}

/**
 * Full error card for failed requests, with retry and safe technical context
 * (error code + request_id). Uses role="alert" so it is announced.
 */
export function ErrorState({
  error,
  title,
  message,
  hint,
  onRetry,
  retryLabel = 'Retry',
  action,
  compact = false,
  className,
}: ErrorStateProps) {
  const formatted = error !== undefined ? formatApiError(error) : null;
  const displayTitle = title ?? formatted?.title ?? 'Something went wrong';
  const displayMessage = message ?? formatted?.message;
  const displayHint = hint ?? formatted?.hint;
  const technicalParts = [
    formatted?.status ? `HTTP ${formatted.status}` : null,
    formatted?.code ? `code: ${formatted.code}` : null,
    formatted?.requestId ? `request_id: ${formatted.requestId}` : null,
    formatted?.technical ? `details: ${formatted.technical}` : null,
  ].filter(Boolean);

  return (
    <div
      role="alert"
      className={cn(
        'rounded-xl border border-danger/25 bg-danger-soft/50',
        compact ? 'flex flex-wrap items-start gap-3 px-4 py-3' : 'flex flex-col gap-3 px-5 py-5 sm:flex-row sm:items-start',
        className,
      )}
    >
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-danger/25 bg-surface text-danger">
        <AlertTriangle aria-hidden="true" className="h-4 w-4" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="font-serif text-base font-semibold leading-snug text-ink">{displayTitle}</p>
        {displayMessage ? <p className="mt-1 text-sm leading-6 text-ink-soft">{displayMessage}</p> : null}
        {displayHint ? <p className="mt-1 text-[13px] leading-5 text-muted">{displayHint}</p> : null}
        {technicalParts.length > 0 ? (
          <p className="meta-mono mt-2 break-words">{technicalParts.join(' · ')}</p>
        ) : null}
        {onRetry || action ? (
          <div className="mt-3.5 flex flex-wrap items-center gap-2">
            {onRetry ? (
              <Button variant="secondary" size="sm" onClick={onRetry} leftIcon={<RefreshCw />}>
                {retryLabel}
              </Button>
            ) : null}
            {action}
          </div>
        ) : null}
      </div>
    </div>
  );
}
