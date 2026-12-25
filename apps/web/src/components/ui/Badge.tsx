import type { HTMLAttributes, ReactNode } from 'react';

import { cn } from '@/lib/cn';
import type { Tone } from '@/lib/status';

export type BadgeTone = Tone | 'outline';

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: 'border-line bg-surface-subtle text-ink-soft',
  accent: 'border-accent/25 bg-accent-soft text-accent',
  success: 'border-success/25 bg-success-soft text-success',
  warning: 'border-warning/25 bg-warning-soft text-warning',
  danger: 'border-danger/25 bg-danger-soft text-danger',
  info: 'border-info/25 bg-info-soft text-info',
  violet: 'border-violet/25 bg-violet-soft text-violet',
  outline: 'border-line-strong bg-transparent text-ink-soft',
};

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
  /** Show a leading status dot in the current text color. */
  dot?: boolean;
  /** Pulse the dot for in-flight states (running, testing, reviewing). */
  pulse?: boolean;
  icon?: ReactNode;
  children: ReactNode;
}

/** Compact, text-labelled status pill. Color is never the only signal. */
export function Badge({ tone = 'neutral', dot = false, pulse = false, icon, className, children, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex max-w-full items-center gap-1.5 whitespace-nowrap rounded-md border px-2 py-0.5 text-[11.5px] font-medium leading-5',
        TONE_CLASSES[tone],
        className,
      )}
      {...props}
    >
      {dot ? (
        <span
          aria-hidden="true"
          className={cn('h-1.5 w-1.5 shrink-0 rounded-full bg-current', pulse && 'animate-pulse')}
        />
      ) : null}
      {icon ? (
        <span aria-hidden="true" className="flex shrink-0 items-center [&>svg]:h-3.5 [&>svg]:w-3.5">
          {icon}
        </span>
      ) : null}
      {children}
    </span>
  );
}
