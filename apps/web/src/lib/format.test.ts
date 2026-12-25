import { describe, expect, it } from 'vitest';

import {
  formatBytes,
  formatDuration,
  formatMetricValue,
  formatRelativeTime,
  humanizeToken,
  pluralize,
  slugify,
  truncate,
} from './format';

describe('formatRelativeTime', () => {
  const now = Date.parse('2026-01-10T12:05:00Z');

  it('handles recent, minute, hour, day and future values', () => {
    expect(formatRelativeTime('2026-01-10T12:04:50Z', now)).toBe('just now');
    expect(formatRelativeTime('2026-01-10T12:04:30Z', now)).toBe('just now');
    expect(formatRelativeTime('2026-01-10T12:03:45Z', now)).toBe('1 minute ago');
    expect(formatRelativeTime('2026-01-10T12:00:00Z', now)).toBe('5 minutes ago');
    expect(formatRelativeTime('2026-01-10T10:05:00Z', now)).toBe('2 hours ago');
    expect(formatRelativeTime('2026-01-08T12:05:00Z', now)).toBe('2 days ago');
    expect(formatRelativeTime('2026-01-10T12:07:00Z', now)).toBe('in 2 minutes');
    expect(formatRelativeTime('2026-01-10T14:05:00Z', now)).toBe('in 2 hours');
  });

  it('returns an em dash for missing or invalid timestamps', () => {
    expect(formatRelativeTime(null, now)).toBe('—');
    expect(formatRelativeTime('not-a-date', now)).toBe('—');
  });
});

describe('format helpers', () => {
  it('formats byte sizes', () => {
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(1023)).toBe('1023 B');
    expect(formatBytes(1536)).toBe('1.5 KB');
    expect(formatBytes(10 * 1024 * 1024)).toBe('10 MB');
    expect(formatBytes(null)).toBe('—');
  });

  it('formats durations between timestamps', () => {
    expect(formatDuration('2026-01-01T00:00:00Z', '2026-01-01T00:00:02.500Z')).toBe('2.5 s');
    expect(formatDuration('2026-01-01T00:00:00Z', '2026-01-01T00:01:30Z')).toBe('1 min 30 s');
    expect(formatDuration('2026-01-01T00:00:00Z', '2026-01-01T02:03:00Z')).toBe('2 hr 3 min');
    expect(formatDuration(null, '2026-01-01T00:00:00Z')).toBe('—');
  });

  it('formats metric values without false precision', () => {
    expect(formatMetricValue(0.123456)).toBe('0.12346');
    expect(formatMetricValue(3)).toBe('3');
    expect(formatMetricValue(0.00000012)).toBe('1.20e-7');
    expect(formatMetricValue(null)).toBe('—');
  });

  it('humanizes enum-like tokens and keeps known acronyms', () => {
    expect(humanizeToken('READY_FOR_TESTING')).toBe('Ready for testing');
    expect(humanizeToken('PASSED_WITH_WARNINGS')).toBe('Passed with warnings');
    expect(humanizeToken('llm_stability')).toBe('LLM stability');
    expect(humanizeToken('experiment_run')).toBe('Experiment run');
    expect(humanizeToken('PASSED')).toBe('Passed');
    expect(humanizeToken('PASS')).toBe('Pass');
    expect(humanizeToken('')).toBe('');
  });

  it('truncates, pluralizes and slugifies', () => {
    expect(truncate('abcdefghij', 5)).toBe('abcd…');
    expect(truncate('short', 10)).toBe('short');
    expect(pluralize(1, 'source')).toBe('source');
    expect(pluralize(2, 'source')).toBe('sources');
    expect(pluralize(2, 'hypothesis', 'hypotheses')).toBe('hypotheses');
    expect(slugify('A study: RAG & more!')).toBe('a-study-rag-more');
    expect(slugify('')).toBe('orion');
  });
});
