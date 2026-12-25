import { Layers, RefreshCw } from 'lucide-react';
import type { ReactNode } from 'react';

import { Button } from '@/components/ui/Button';
import { ErrorState } from '@/components/ui/ErrorState';
import { cn } from '@/lib/cn';
import { formatApiError, isEndpointUnavailable } from '@/lib/errors';

interface FeatureUnavailableProps {
  /** Feature name used in the heading, e.g. "Hypotheses". */
  feature: string;
  error: unknown;
  onRetry?: () => void;
  description?: ReactNode;
  /** Smaller variant for summary cards on the research workspace. */
  compact?: boolean;
  className?: string;
}

/**
 * Rendered when a planned endpoint answers 404/405/501. Explains that the
 * screen is waiting on the backend rather than showing an error or fake data.
 * Any other failure falls through to the normal ErrorState.
 */
export function FeatureUnavailable({
  feature,
  error,
  onRetry,
  description,
  compact = false,
  className,
}: FeatureUnavailableProps) {
  if (!isEndpointUnavailable(error)) {
    return <ErrorState error={error} onRetry={onRetry} />;
  }
  const formatted = formatApiError(error);
  const technical = [
    formatted.status ? `HTTP ${formatted.status}` : null,
    formatted.code ? `code: ${formatted.code}` : null,
    formatted.requestId ? `request_id: ${formatted.requestId}` : null,
  ].filter(Boolean);

  return (
    <div
      role="status"
      className={cn(
        'rounded-xl border border-dashed border-line-strong bg-surface-subtle/60',
        compact ? 'px-4 py-4' : 'px-6 py-8 sm:px-8',
        className,
      )}
    >
      <div className={cn('flex gap-4', compact ? 'flex-row items-start gap-3' : 'flex-col sm:flex-row sm:items-start')}>
        <span
          className={cn(
            'flex shrink-0 items-center justify-center rounded-full border border-line bg-surface text-accent shadow-sm',
            compact ? 'h-8 w-8' : 'h-10 w-10',
          )}
        >
          <Layers aria-hidden="true" className={compact ? 'h-4 w-4' : 'h-5 w-5'} />
        </span>
        <div className="min-w-0 flex-1">
          <h2
            className={cn(
              'font-serif font-semibold leading-snug tracking-tight text-ink',
              compact ? 'text-base' : 'text-lg',
            )}
          >
            {feature} isn&rsquo;t available on this API yet
          </h2>
          <p className={cn('mt-1 max-w-2xl text-muted', compact ? 'text-[13px] leading-5' : 'mt-1.5 text-sm leading-6')}>
            {description ??
              'This screen is wired to the endpoint and will populate as soon as the connected backend exposes it. Nothing is mocked while you wait.'}
          </p>
          {technical.length > 0 ? (
            <p className="meta-mono mt-2 break-words">{technical.join(' · ')}</p>
          ) : null}
          {onRetry ? (
            <div className={compact ? 'mt-2.5' : 'mt-4'}>
              <Button variant="secondary" size="sm" onClick={onRetry} leftIcon={<RefreshCw />}>
                Check again
              </Button>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
