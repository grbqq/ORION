/**
 * Locale-stable formatting helpers shared across the workspace.
 * All dates arrive as ISO-8601 UTC strings and are rendered in the viewer's
 * local time zone. Formatting helpers never throw on absent or malformed input.
 */

const DATE_LOCALE = 'en-US';

const dateFormatter = new Intl.DateTimeFormat(DATE_LOCALE, {
  year: 'numeric',
  month: 'short',
  day: 'numeric',
});

const dateTimeFormatter = new Intl.DateTimeFormat(DATE_LOCALE, {
  year: 'numeric',
  month: 'short',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

const timeFormatter = new Intl.DateTimeFormat(DATE_LOCALE, {
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
});

export function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** e.g. "Dec 25, 2026". Returns an em dash when the value is missing/invalid. */
export function formatDate(value: string | null | undefined): string {
  const date = parseDate(value);
  return date ? dateFormatter.format(date) : '—';
}

/** e.g. "Dec 25, 2026, 06:30 PM". */
export function formatDateTime(value: string | null | undefined): string {
  const date = parseDate(value);
  return date ? dateTimeFormatter.format(date) : '—';
}

export function formatTime(value: string | null | undefined): string {
  const date = parseDate(value);
  return date ? timeFormatter.format(date) : '—';
}

/**
 * Compact relative time for activity feeds. Falls back to an absolute date
 * after 30 days. `now` is injectable for tests.
 */
export function formatRelativeTime(value: string | null | undefined, now: number = Date.now()): string {
  const date = parseDate(value);
  if (!date) return '—';
  const diffMs = date.getTime() - now;
  const future = diffMs > 0;
  const absSeconds = Math.round(Math.abs(diffMs) / 1000);

  if (absSeconds < 45) return future ? 'in a moment' : 'just now';
  const units: Array<{ limit: number; divisor: number; unit: Intl.RelativeTimeFormatUnit }> = [
    { limit: 45 * 60, divisor: 60, unit: 'minute' },
    { limit: 22 * 3600, divisor: 3600, unit: 'hour' },
    { limit: 26 * 86400, divisor: 86400, unit: 'day' },
  ];
  for (const { limit, divisor, unit } of units) {
    if (absSeconds < limit) {
      const amount = Math.max(1, Math.round(absSeconds / divisor));
      return future ? `in ${amount} ${unit}${amount === 1 ? '' : 's'}` : `${amount} ${unit}${amount === 1 ? '' : 's'} ago`;
    }
  }
  if (absSeconds < 30 * 86400) {
    const amount = Math.round(absSeconds / 86400);
    return future ? `in ${amount} days` : `${amount} days ago`;
  }
  return formatDate(value);
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return new Intl.NumberFormat(DATE_LOCALE).format(value);
}

/** Format an arbitrary numeric metric result without implying false precision. */
export function formatMetricValue(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'string') return value;
  if (!Number.isFinite(value)) return String(value);
  if (Number.isInteger(value)) return new Intl.NumberFormat(DATE_LOCALE).format(value);
  const magnitude = Math.abs(value);
  if (magnitude !== 0 && magnitude < 0.001) return value.toExponential(2);
  return new Intl.NumberFormat(DATE_LOCALE, { maximumSignificantDigits: 5 }).format(value);
}

export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes) || bytes < 0) return '—';
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let size = bytes / 1024;
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  return `${new Intl.NumberFormat(DATE_LOCALE, { maximumFractionDigits: 1 }).format(size)} ${units[unitIndex]}`;
}

/** Human duration between two timestamps, e.g. "1.4 s", "3 min 4 s", "2 hr 3 min". */
export function formatDuration(
  startedAt: string | null | undefined,
  completedAt: string | null | undefined,
): string {
  const start = parseDate(startedAt);
  if (!start) return '—';
  const end = parseDate(completedAt) ?? new Date();
  let seconds = Math.max(0, Math.round((end.getTime() - start.getTime()) / 1000));
  if (seconds < 60) return `${(Math.max(0, end.getTime() - start.getTime()) / 1000).toFixed(1).replace(/\.0$/, '')} s`;
  const hours = Math.floor(seconds / 3600);
  seconds -= hours * 3600;
  const minutes = Math.floor(seconds / 60);
  seconds -= minutes * 60;
  if (hours > 0) return `${hours} hr ${minutes} min`;
  return minutes > 0 ? `${minutes} min ${seconds} s` : `${seconds} s`;
}

const ACRONYMS = new Set([
  'llm',
  'doi',
  'api',
  'url',
  'id',
  'orcid',
  'csv',
  'json',
  'html',
  'pdf',
  'ai',
  'ml',
  'nl',
  'ui',
  'qa',
]);

/**
 * Token -> human label. "READY_FOR_TESTING" -> "Ready for testing",
 * "llm_stability" -> "LLM stability", "research_created" -> "Research created".
 */
export function humanizeToken(value: string | null | undefined): string {
  if (!value) return '';
  return value
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .split(' ')
    .filter(Boolean)
    .map((word, index) => {
      const lower = word.toLowerCase();
      if (ACRONYMS.has(lower)) return lower.toUpperCase();
      return index === 0 ? lower.charAt(0).toUpperCase() + lower.slice(1) : lower;
    })
    .join(' ');
}

export function pluralize(count: number, singular: string, plural?: string): string {
  return count === 1 ? singular : (plural ?? `${singular}s`);
}

export function truncate(text: string, max: number): string {
  if (max <= 0) return '';
  if (text.length <= max) return text;
  return `${text.slice(0, Math.max(0, max - 1)).trimEnd()}…`;
}

/** URL-safe slug for download filenames. */
export function slugify(text: string): string {
  return (
    text
      .normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 64) || 'orion'
  );
}

/** Join author names for compact display. */
export function formatAuthorList(
  authors: Array<{ name: string }> | null | undefined,
  max = 4,
): string {
  if (!authors || authors.length === 0) return 'Authors not listed';
  const names = authors.slice(0, max).map((author) => author.name);
  const remaining = authors.length - names.length;
  return remaining > 0 ? `${names.join(', ')}, +${remaining} more` : names.join(', ');
}
