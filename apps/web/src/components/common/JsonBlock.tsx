import { useMemo, type ReactNode } from 'react';

import { cn } from '@/lib/cn';

/** Pretty-print JSON (or pass strings through) without ever evaluating them. */
export function stringifyJson(value: unknown): string {
  if (value === undefined) return 'No data recorded.';
  if (value === null) return 'null';
  if (typeof value === 'string') return value;
  try {
    return JSON.stringify(value, null, 2) ?? String(value);
  } catch {
    return 'Value could not be displayed as JSON.';
  }
}

interface JsonBlockProps {
  value: unknown;
  className?: string;
  /** Tailwind max-height class, e.g. "max-h-72". */
  maxHeightClassName?: string;
}

/** Read-only JSON viewer for payloads, configurations, and run results. */
export function JsonBlock({ value, className, maxHeightClassName = 'max-h-72' }: JsonBlockProps) {
  const text = useMemo(() => stringifyJson(value), [value]);
  return (
    <pre
      className={cn(
        'overflow-auto whitespace-pre-wrap break-words rounded-lg border border-line bg-surface-subtle p-3.5 font-mono text-[12px] leading-5 text-ink-soft',
        maxHeightClassName,
        className,
      )}
    >
      {text}
    </pre>
  );
}

interface JsonDisclosureProps {
  summary: ReactNode;
  value: unknown;
  defaultOpen?: boolean;
  className?: string;
}

/** Collapsible raw-data row used in timelines, runs, and findings. */
export function JsonDisclosure({ summary, value, defaultOpen = false, className }: JsonDisclosureProps) {
  return (
    <details
      open={defaultOpen}
      className={cn('group rounded-lg border border-line bg-surface-subtle/60', className)}
    >
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-ink-soft transition-colors hover:text-ink [&::-webkit-details-marker]:hidden">
        <span
          aria-hidden="true"
          className="text-[10px] text-muted transition-transform group-open:rotate-90"
        >
          ▶
        </span>
        {summary}
      </summary>
      <div className="border-t border-line p-3">
        <JsonBlock value={value} />
      </div>
    </details>
  );
}
