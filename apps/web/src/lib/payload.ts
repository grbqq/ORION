import { truncate } from '@/lib/format';

/**
 * Pull a human-readable line out of an event payload without inventing one.
 * Only well-known informational keys are considered; anything else is left to
 * the raw JSON disclosure.
 */
export function summarizePayload(payload: Record<string, unknown> | null | undefined): string | null {
  if (!payload) return null;
  for (const key of ['message', 'summary', 'reason', 'error', 'query', 'detail', 'warning']) {
    const value = payload[key];
    if (typeof value === 'string' && value.trim()) return truncate(value.trim().replace(/\s+/g, ' '), 240);
  }
  return null;
}

/** True when a payload has at least one key worth showing in a disclosure. */
export function hasPayloadContent(payload: Record<string, unknown> | null | undefined): boolean {
  return Boolean(payload && Object.keys(payload).length > 0);
}
