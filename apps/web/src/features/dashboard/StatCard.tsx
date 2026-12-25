import { ArrowUpRight, type LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import { formatNumber } from '@/lib/format';
import type { Tone } from '@/lib/status';

const ICON_TONES: Record<Tone, string> = {
  neutral: 'bg-surface-subtle text-ink-soft',
  accent: 'bg-accent-soft text-accent',
  success: 'bg-success-soft text-success',
  warning: 'bg-warning-soft text-warning',
  danger: 'bg-danger-soft text-danger',
  info: 'bg-info-soft text-info',
  violet: 'bg-violet-soft text-violet',
};

interface StatCardProps {
  label: string;
  value: number | string | null | undefined;
  hint?: ReactNode;
  icon: LucideIcon;
  tone?: Tone;
  /** Link target; when absent the card is not interactive. */
  to?: string;
  /** Accessible description of where the link goes. */
  linkDescription?: string;
}

/** One overview metric. Values come straight from API counts — never hardcoded. */
export function StatCard({ label, value, hint, icon: Icon, tone = 'neutral', to, linkDescription }: StatCardProps) {
  const display = typeof value === 'number' ? formatNumber(value) : (value ?? '—');
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase leading-4 tracking-[0.12em] text-muted">{label}</p>
        <span className={cn('flex h-8 w-8 shrink-0 items-center justify-center rounded-lg', ICON_TONES[tone])}>
          <Icon aria-hidden="true" className="h-4 w-4" />
        </span>
      </div>
      <p className="mt-3 font-serif text-[30px] font-semibold leading-none tracking-tight text-ink">{display}</p>
      {hint ? <p className="mt-2 text-xs leading-5 text-muted">{hint}</p> : null}
      {to ? (
        <span className="mt-3 inline-flex items-center gap-1 text-[11.5px] font-medium text-muted transition-colors group-hover:text-accent">
          Open
          <ArrowUpRight aria-hidden="true" className="h-3 w-3" />
        </span>
      ) : null}
    </>
  );

  if (to) {
    return (
      <Link
        to={to}
        aria-label={linkDescription}
        className="group block rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50 focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
      >
        <Card className="h-full p-4.5 transition-colors group-hover:border-line-strong group-hover:bg-surface-subtle">
          {body}
        </Card>
      </Link>
    );
  }

  return <Card className="h-full p-4.5">{body}</Card>;
}
