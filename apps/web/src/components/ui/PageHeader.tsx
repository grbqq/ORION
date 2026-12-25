import type { ReactNode } from 'react';

import { cn } from '@/lib/cn';

interface PageHeaderProps {
  eyebrow?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  meta?: ReactNode;
  className?: string;
}

/**
 * The single <h1> for a page. Serif display title, quiet eyebrow, optional
 * meta row and a responsive action cluster.
 */
export function PageHeader({ eyebrow, title, description, actions, meta, className }: PageHeaderProps) {
  return (
    <header
      className={cn(
        'flex flex-col gap-5 border-b border-line pb-6 lg:flex-row lg:items-end lg:justify-between',
        className,
      )}
    >
      <div className="min-w-0">
        {eyebrow ? <p className="eyebrow mb-2 flex items-center gap-2">{eyebrow}</p> : null}
        <h1 className="font-serif text-[28px] font-semibold leading-[1.15] tracking-tight text-ink sm:text-[34px]">
          {title}
        </h1>
        {description ? (
          <div className="mt-2.5 max-w-3xl text-sm leading-6 text-muted">{description}</div>
        ) : null}
        {meta ? <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">{meta}</div> : null}
      </div>
      {actions ? (
        <div className="flex shrink-0 flex-wrap items-center gap-2 lg:pb-0.5">{actions}</div>
      ) : null}
    </header>
  );
}
