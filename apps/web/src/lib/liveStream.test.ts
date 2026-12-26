import { describe, expect, it } from 'vitest';

import {
  LIVE_STREAM_META,
  liveInvalidationScopes,
  liveStatusLabel,
  mergeResearchEvents,
  newestEventId,
  parseResearchStreamEvent,
  parseSseBuffer,
} from './liveStream';
import type { ResearchEventRead } from '@/types/api';

const RAW_EVENT = {
  id: 'evt-1',
  research_id: 'res-1',
  event_type: 'workflow_started',
  stage: 'PLANNING',
  actor: 'user',
  payload: { phase: 'initial' },
  created_at: '2026-01-01T10:00:00+00:00',
};

function frame(event: unknown, id = (event as { id?: string }).id ?? ''): string {
  return `id: ${id}\nevent: research_event\ndata: ${JSON.stringify(event)}\n\n`;
}

function event(id: string, createdAt: string, eventType = 'workflow_stage_completed'): ResearchEventRead {
  return {
    id,
    event_type: eventType,
    stage: 'PLANNING',
    actor: 'system',
    payload: null,
    created_at: createdAt,
  };
}

describe('parseSseBuffer', () => {
  it('parses a research_event frame with id, event, and data', () => {
    const { messages, rest } = parseSseBuffer(frame(RAW_EVENT));
    expect(rest).toBe('');
    expect(messages).toHaveLength(1);
    expect(messages[0]).toMatchObject({ event: 'research_event', id: 'evt-1' });
    expect(JSON.parse(messages[0]!.data)).toEqual(RAW_EVENT);
  });

  it('parses the retry frame and ignores heartbeat comments', () => {
    expect(parseSseBuffer('retry: 3000\n\n').messages).toEqual([
      { event: 'message', data: '', retry: 3000 },
    ]);
    expect(parseSseBuffer(': keepalive\n\n').messages).toEqual([]);
    expect(parseSseBuffer(': keepalive\n\n: another\n\n').messages).toEqual([]);
  });

  it('keeps incomplete frames for the next chunk and handles CRLF', () => {
    const full = frame(RAW_EVENT);
    const cut = Math.floor(full.length / 2);
    const first = parseSseBuffer(full.slice(0, cut));
    expect(first.messages).toEqual([]);
    expect(first.rest).toBe(full.slice(0, cut));
    const second = parseSseBuffer(first.rest + full.slice(cut));
    expect(second.messages).toHaveLength(1);
    expect(second.rest).toBe('');
    expect(second.messages[0]!.id).toBe('evt-1');

    const crlf = full.replace(/\n/g, '\r\n');
    const parsed = parseSseBuffer(crlf);
    expect(parsed.messages).toHaveLength(1);
    expect(parsed.messages[0]!.event).toBe('research_event');
  });

  it('parses several frames in one buffer and keeps a trailing partial frame', () => {
    const first = frame({ ...RAW_EVENT, id: 'evt-1' });
    const second = frame({ ...RAW_EVENT, id: 'evt-2' });
    const third = frame({ ...RAW_EVENT, id: 'evt-3' });
    const { messages, rest } = parseSseBuffer(first + second + third.slice(0, 20));
    expect(messages.map((message) => message.id)).toEqual(['evt-1', 'evt-2']);
    expect(rest).toBe(third.slice(0, 20));
  });

  it('joins multi-line data and strips one leading space after the colon', () => {
    const { messages } = parseSseBuffer('event: note\ndata: line one\ndata:  line two\ndata:line three\n\n');
    expect(messages).toEqual([{ event: 'note', data: 'line one\n line two\nline three' }]);
  });

  it('ignores unknown fields, NUL ids, and invalid retry values; clamps retry', () => {
    const { messages } = parseSseBuffer(
      'event: research_event\nfoo: bar\nid: bad\u0000id\nretry: soon\nretry: 999999\ndata: {}\n\n',
    );
    expect(messages).toHaveLength(1);
    expect(messages[0]).toEqual({ event: 'research_event', data: '{}', retry: 30_000 });
  });

  it('returns no messages for whitespace-only blocks', () => {
    expect(parseSseBuffer('\n\n\n\n').messages).toEqual([]);
    expect(parseSseBuffer('').messages).toEqual([]);
  });
});

describe('parseResearchStreamEvent', () => {
  it('validates the research_event payload', () => {
    const parsed = parseResearchStreamEvent(JSON.stringify(RAW_EVENT));
    expect(parsed).toEqual(RAW_EVENT);
  });

  it('tolerates a missing optional actor/stage/payload and keeps research_id optional', () => {
    const parsed = parseResearchStreamEvent(
      JSON.stringify({ id: 'e', event_type: 'x', created_at: '2026-01-01T00:00:00Z' }),
    );
    expect(parsed).toEqual({
      id: 'e',
      event_type: 'x',
      stage: null,
      actor: '',
      payload: null,
      created_at: '2026-01-01T00:00:00Z',
    });
  });

  it('rejects malformed or incomplete frames instead of inventing events', () => {
    expect(parseResearchStreamEvent('')).toBeNull();
    expect(parseResearchStreamEvent('not json')).toBeNull();
    expect(parseResearchStreamEvent('null')).toBeNull();
    expect(parseResearchStreamEvent('[]')).toBeNull();
    expect(parseResearchStreamEvent(JSON.stringify({ event_type: 'x', created_at: 't' }))).toBeNull();
    expect(parseResearchStreamEvent(JSON.stringify({ id: 'e', created_at: 't' }))).toBeNull();
    expect(parseResearchStreamEvent(JSON.stringify({ id: 'e', event_type: 'x' }))).toBeNull();
    expect(
      parseResearchStreamEvent(
        JSON.stringify({ id: 'e', event_type: 'x', created_at: 't', payload: 'not-an-object' }),
      ),
    ).toMatchObject({ payload: null });
  });
});

describe('mergeResearchEvents', () => {
  it('de-duplicates by id and orders oldest-first by created_at then id', () => {
    const rest = [event('a', '2026-01-01T10:00:00Z'), event('b', '2026-01-01T10:01:00Z')];
    const live = [
      event('b', '2026-01-01T10:01:00Z'),
      event('c', '2026-01-01T10:02:00Z'),
      event('d', '2026-01-01T10:02:00Z'),
    ];
    const merged = mergeResearchEvents(rest, live);
    expect(merged.map((item) => item.id)).toEqual(['a', 'b', 'c', 'd']);
    // inputs are not mutated
    expect(rest).toHaveLength(2);
    expect(live).toHaveLength(3);
  });

  it('tie-breaks equal timestamps by id and handles empty input', () => {
    const merged = mergeResearchEvents(
      [event('zzz', '2026-01-01T10:00:00Z')],
      [event('aaa', '2026-01-01T10:00:00Z')],
    );
    expect(merged.map((item) => item.id)).toEqual(['aaa', 'zzz']);
    expect(mergeResearchEvents()).toEqual([]);
    expect(mergeResearchEvents([], [])).toEqual([]);
  });
});

describe('newestEventId', () => {
  it('returns the newest id or null', () => {
    expect(newestEventId([])).toBeNull();
    expect(
      newestEventId([
        event('a', '2026-01-01T10:00:00Z'),
        event('b', '2026-01-01T10:02:00Z'),
        event('c', '2026-01-01T10:01:00Z'),
      ]),
    ).toBe('b');
  });
});

describe('live status labels', () => {
  it('exposes a label, tone and description for every state', () => {
    for (const status of Object.keys(LIVE_STREAM_META) as Array<keyof typeof LIVE_STREAM_META>) {
      expect(LIVE_STREAM_META[status].label.length).toBeGreaterThan(0);
      expect(LIVE_STREAM_META[status].description.length).toBeGreaterThan(0);
    }
  });

  it('adds attempt counts to reconnecting and retrying to fallback labels', () => {
    expect(liveStatusLabel('live')).toBe('Live stream');
    expect(liveStatusLabel('reconnecting')).toBe('Reconnecting…');
    expect(liveStatusLabel('reconnecting', 2)).toBe('Reconnecting (2)');
    expect(liveStatusLabel('fallback', 3, true)).toBe('Polling fallback · retrying');
    expect(liveStatusLabel('fallback', 3, false)).toBe('Polling fallback');
    expect(liveStatusLabel('ended')).toBe('Stream ended');
  });
});

describe('liveInvalidationScopes', () => {
  it('returns all-false scopes when there are no events', () => {
    const scopes = liveInvalidationScopes([]);
    expect(Object.values(scopes).every((value) => value === false)).toBe(true);
  });

  it('refreshes research, tasks, jobs and events for job events, without evidence collections', () => {
    const scopes = liveInvalidationScopes([{ event_type: 'workflow_job_claimed' }]);
    expect(scopes).toMatchObject({
      events: true,
      research: true,
      tasks: true,
      jobs: true,
      sources: false,
      claims: false,
      hypotheses: false,
      experiments: false,
      audits: false,
      reports: false,
      graph: false,
      catalog: false,
      overview: false,
    });
  });

  it('refreshes the research catalog on lifecycle/status events', () => {
    for (const eventType of [
      'research_status_changed',
      'workflow_started',
      'workflow_paused',
      'workflow_completed',
      'workflow_failed',
      'workflow_cancelled',
      'workflow_awaiting_approval',
    ]) {
      const scopes = liveInvalidationScopes([{ event_type: eventType }]);
      expect(scopes.catalog, eventType).toBe(true);
      expect(scopes.research, eventType).toBe(true);
      expect(scopes.tasks, eventType).toBe(true);
      expect(scopes.jobs, eventType).toBe(true);
      expect(scopes.overview, eventType).toBe(true);
    }
  });

  it('does not refresh the catalog for a stage-started event', () => {
    const scopes = liveInvalidationScopes([{ event_type: 'workflow_stage_started' }]);
    expect(scopes.catalog).toBe(false);
    expect(scopes.research).toBe(true);
    expect(scopes.overview).toBe(true);
  });

  it('maps literature and evidence events to sources, claims and the graph', () => {
    for (const eventType of [
      'sources_searched',
      'sources_search_failed',
      'citation_added',
      'claim_created',
      'evidence_verification_completed',
      'evidence_assessment_reviewed',
    ]) {
      const scopes = liveInvalidationScopes([{ event_type: eventType }]);
      expect(scopes.sources, eventType).toBe(true);
      expect(scopes.claims, eventType).toBe(true);
      expect(scopes.graph, eventType).toBe(true);
      expect(scopes.overview, eventType).toBe(true);
      expect(scopes.research, eventType).toBe(false);
    }
  });

  it('maps hypothesis, experiment, audit and report events', () => {
    expect(liveInvalidationScopes([{ event_type: 'hypothesis_created' }])).toMatchObject({
      hypotheses: true,
      graph: true,
      overview: true,
      experiments: false,
    });
    expect(liveInvalidationScopes([{ event_type: 'experiment_approved' }])).toMatchObject({
      experiments: true,
      hypotheses: true,
      graph: true,
      overview: true,
      audits: false,
    });
    expect(liveInvalidationScopes([{ event_type: 'experiment_run_completed' }])).toMatchObject({
      experiments: true,
      hypotheses: true,
      graph: true,
    });
    expect(liveInvalidationScopes([{ event_type: 'audit_completed' }])).toMatchObject({
      audits: true,
      overview: true,
      experiments: false,
      reports: false,
    });
    expect(liveInvalidationScopes([{ event_type: 'report_generated' }])).toMatchObject({
      reports: true,
      overview: true,
      audits: false,
    });
  });

  it('aggregates multiple events and ignores empty event types', () => {
    const scopes = liveInvalidationScopes([
      { event_type: 'workflow_job_completed' },
      { event_type: 'experiment_run_completed' },
      { event_type: 'report_generated' },
      { event_type: '' },
    ]);
    expect(scopes).toMatchObject({
      events: true,
      research: true,
      tasks: true,
      jobs: true,
      experiments: true,
      reports: true,
      overview: true,
    });
  });
});
