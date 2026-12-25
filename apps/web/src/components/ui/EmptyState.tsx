import { Telescope, type LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';

import { cn } from '@/lib/cn';

interface EmptyStateProps {
  icon?: LucideIcon;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  secondaryAction?: ReactNode;
  className?: string;
  compact?: boolean;
}

/**
 * A deliberate "nothing here yet" panel that says what the user can do next.
 * Empty is a normal state in a research workflow, not an error.
 */
export function EmptyState({
  icon: Icon = Telescope,
  title,
  description,
  action,
  secondaryAction,
  className,
  compact = false,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center rounded-xl border border-dashed border-line-strong bg-surface-subtle/60 px-6 text-center',
        compact ? 'py-8' : 'py-14',
        className,
      )}
    >
      <span className="flex h-11 w-11 items-center justify-center rounded-full border border-line bg-surface text-accent shadow-sm">
        <Icon aria-hidden="true" className="h-5 w-5" />
      </span>
      <h2 className="mt-4 font-serif text-lg font-semibold leading-snug tracking-tight text-ink">{title}</h2>
      {description ? (
        <div className="mt-1.5 max-w-md text-sm leading-6 text-muted">{description}</div>
      ) : null}
      {action || secondaryAction ? (
        <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
          {action}
          {secondaryAction}
        </div>
      ) : null}
    </div>
  );
}
