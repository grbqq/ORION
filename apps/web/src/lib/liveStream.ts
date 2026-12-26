/**
 * Pure helpers for the live research dashboard:
 *  - incremental Server-Sent Events parsing (authenticated fetch stream),
 *  - research event frame validation, dedupe and ordering,
 *  - cursor lookup for reconnects,
 *  - the mapping from event types to data that should be refetched,
 *  - live connection status metadata.
 *
 * No React or DOM dependencies live here so the logic can be unit-tested.
 */

import type { ResearchEventRead, ResearchStreamEvent } from '@/types/api';

import type { Tone } from '@/lib/status';

/* ------------------------------------------------------------------ */
/* Connection status                                                   */
/* ------------------------------------------------------------------ */

export type LiveStreamStatus = 'idle' | 'connecting' | 'live' | 'reconnecting' | 'fallback' | 'ended';

export interface LiveStatusMeta {
  label: string;
  tone: Tone;
  pulse: boolean;
  description: string;
}

export const LIVE_STREAM_META: Record<LiveStreamStatus, LiveStatusMeta> = {
  idle: {
    label: 'Live feed idle',
    tone: 'neutral',
    pulse: false,
    description: 'The workflow is not active. The live feed starts automatically when work begins.',
  },
  connecting: {
    label: 'Connecting…',
    tone: 'info',
    pulse: true,
    description: 'Opening an authenticated server-sent event stream.',
  },
  live: {
    label: 'Live stream',
    tone: 'success',
    pulse: true,
    description:
      'Progress events arrive over an authenticated SSE stream. Polling remains as a fallback.',
  },
  reconnecting: {
    label: 'Reconnecting…',
    tone: 'warning',
    pulse: true,
    description:
      'The live stream dropped. Reconnecting from the last received event id while polling covers the gap.',
  },
  fallback: {
    label: 'Polling fallback',
    tone: 'warning',
    pulse: false,
    description:
      'The live stream is unavailable or unstable, so this page is polling the API instead.',
  },
  ended: {
    label: 'Stream ended',
    tone: 'neutral',
    pulse: false,
    description: 'The research reached a terminal state, so the live stream is closed.',
  },
};

/** Visible label for a connection state; includes the retry attempt count. */
export function liveStatusLabel(
  status: LiveStreamStatus,
  attempts = 0,
  retrying = false,
): string {
  if (status === 'reconnecting' && attempts > 0) return `Reconnecting (${attempts})`;
  if (status === 'fallback' && retrying) return 'Polling fallback · retrying';
  return LIVE_STREAM_META[status].label;
}

/** Fields the UI needs from the live hook; the hook returns a superset of this. */
export interface LiveFeedSummary {
  status: LiveStreamStatus;
  attempts: number;
  retrying: boolean;
  lastEventAt: string | null;
}

/* ------------------------------------------------------------------ */
/* SSE parsing                                                         */
/* ------------------------------------------------------------------ */

export interface SseMessage {
  event: string;
  data: string;
  id?: string;
  retry?: number;
}

const DEFAULT_SSE_EVENT = 'message';
const MAX_RETRY_HINT_MS = 30_000;

/**
 * Parse complete SSE frames from the accumulated text received so far.
 *
 * Returns the parsed messages plus the trailing incomplete frame text, which
 * the caller must keep and prepend to the next chunk. Handles LF and CRLF
 * separators, comment lines (heartbeats), multi-line `data`, and an optional
 * `retry` hint. Unknown fields are ignored, as the SSE specification requires.
 */
export function parseSseBuffer(buffer: string): { messages: SseMessage[]; rest: string } {
  // The ORION stream emits LF, but normalise CRLF too. A trailing CR is left
  // in `rest` until the next chunk completes the CRLF pair.
  const normalized = buffer.replace(/\r\n/g, '\n');
  const parts = normalized.split('\n\n');
  const rest = parts.pop() ?? '';
  const messages: SseMessage[] = [];
  for (const block of parts) {
    if (!block.trim()) continue;
    const message = parseSseBlock(block);
    if (message) messages.push(message);
  }
  return { messages, rest };
}

function parseSseBlock(block: string): SseMessage | null {
  let event: string | undefined;
  let id: string | undefined;
  let retry: number | undefined;
  const dataLines: string[] = [];

  for (const line of block.split('\n')) {
    if (!line || line.startsWith(':')) continue; // comment / heartbeat
    const colon = line.indexOf(':');
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? '' : line.slice(colon + 1);
    if (value.startsWith(' ')) value = value.slice(1);
    switch (field) {
      case 'event':
        event = value;
        break;
      case 'data':
        dataLines.push(value);
        break;
      case 'id':
        // The SSE specification ignores ids containing NUL.
        if (!value.includes('\u0000')) id = value;
        break;
      case 'retry': {
        const parsed = Number(value);
        if (Number.isInteger(parsed) && parsed >= 0) retry = Math.min(parsed, MAX_RETRY_HINT_MS);
        break;
      }
      default:
        break;
    }
  }

  if (event === undefined && id === undefined && retry === undefined && dataLines.length === 0) {
    return null;
  }
  return {
    event: event || DEFAULT_SSE_EVENT,
    data: dataLines.join('\n'),
    ...(id !== undefined ? { id } : {}),
    ...(retry !== undefined ? { retry } : {}),
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/**
 * Validate a `research_event` SSE frame's JSON data. Returns null for
 * malformed frames instead of inventing an event. `research_id` is optional
 * because the REST event shape omits it; the SSE stream includes it.
 */
export function parseResearchStreamEvent(data: string): ResearchStreamEvent | null {
  if (!data) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(data);
  } catch {
    return null;
  }
  if (!isRecord(parsed)) return null;
  const { id, research_id, event_type, stage, actor, payload, created_at } = parsed;
  if (typeof id !== 'string' || id.length === 0) return null;
  if (typeof event_type !== 'string' || event_type.length === 0) return null;
  if (typeof created_at !== 'string' || created_at.length === 0) return null;

  return {
    id,
    event_type,
    stage: typeof stage === 'string' ? stage : null,
    actor: typeof actor === 'string' ? actor : '',
    payload: isRecord(payload) ? payload : null,
    created_at,
    ...(typeof research_id === 'string' ? { research_id } : {}),
  };
}

/* ------------------------------------------------------------------ */
/* Event merge / cursor                                                */
/* ------------------------------------------------------------------ */

function compareEvents(a: ResearchEventRead, b: ResearchEventRead): number {
  const timeA = Date.parse(a.created_at);
  const timeB = Date.parse(b.created_at);
  if (!Number.isNaN(timeA) && !Number.isNaN(timeB) && timeA !== timeB) return timeA - timeB;
  // Same timestamp (or unparseable): IDs are UUIDs and compare lexicographically.
  if (a.id < b.id) return -1;
  if (a.id > b.id) return 1;
  return 0;
}

/**
 * Merge an already-loaded REST timeline with events received over SSE,
 * de-duplicating by event id and ordering oldest-first (the same order the
 * API uses). Inputs are never mutated.
 */
export function mergeResearchEvents(
  ...groups: ReadonlyArray<ReadonlyArray<ResearchEventRead>>
): ResearchEventRead[] {
  const byId = new Map<string, ResearchEventRead>();
  for (const group of groups) {
    for (const event of group) {
      if (!byId.has(event.id)) byId.set(event.id, event);
    }
  }
  return Array.from(byId.values()).sort(compareEvents);
}

/** The id of the newest event by (created_at, id), or null when there are none. */
export function newestEventId(events: ReadonlyArray<ResearchEventRead>): string | null {
  let newest: ResearchEventRead | null = null;
  for (const event of events) {
    if (newest === null || compareEvents(newest, event) < 0) newest = event;
  }
  return newest ? newest.id : null;
}

/* ------------------------------------------------------------------ */
/* Which cached data to refresh after live events                      */
/* ------------------------------------------------------------------ */

export interface LiveInvalidationScopes {
  events: boolean;
  research: boolean;
  tasks: boolean;
  jobs: boolean;
  sources: boolean;
  claims: boolean;
  hypotheses: boolean;
  experiments: boolean;
  audits: boolean;
  reports: boolean;
  graph: boolean;
  catalog: boolean;
  overview: boolean;
}

function emptyScopes(): LiveInvalidationScopes {
  return {
    events: false,
    research: false,
    tasks: false,
    jobs: false,
    sources: false,
    claims: false,
    hypotheses: false,
    experiments: false,
    audits: false,
    reports: false,
    graph: false,
    catalog: false,
    overview: false,
  };
}

const CATALOG_EVENTS = new Set([
  'research_status_changed',
  'workflow_started',
  'workflow_paused',
  'workflow_completed',
  'workflow_failed',
  'workflow_cancelled',
  'workflow_awaiting_approval',
]);

/**
 * Map a batch of live research events to the client caches that should be
 * refreshed. This mirrors the workflow's event vocabulary (orion_core.events)
 * and deliberately avoids refetching unrelated collections for every job
 * heartbeat. The event timeline itself is always refreshed.
 */
export function liveInvalidationScopes(
  events: ReadonlyArray<Pick<ResearchEventRead, 'event_type'>>,
): LiveInvalidationScopes {
  const scopes = emptyScopes();
  for (const { event_type: type } of events) {
    if (!type) continue;
    scopes.events = true;

    const isJob = type.startsWith('workflow_job_');
    const isWorkflow = type.startsWith('workflow_');
    const isStatus = type === 'research_status_changed';
    const isSource = type.includes('source') || type === 'citation_added';
    const isClaim = type === 'claim_created' || type.startsWith('evidence_');
    const isHypothesis = type.startsWith('hypothesis_');
    const isExperiment = type.startsWith('experiment_');
    const isAudit = type.startsWith('audit_');
    const isReport = type.startsWith('report_');

    if (isWorkflow || isStatus || isJob) {
      scopes.research = true;
      scopes.tasks = true;
      scopes.jobs = true;
    }
    if (isSource || isClaim) {
      scopes.sources = true;
      scopes.claims = true;
      scopes.graph = true;
    }
    if (isHypothesis) {
      scopes.hypotheses = true;
      scopes.graph = true;
    }
    if (isExperiment) {
      scopes.experiments = true;
      scopes.hypotheses = true;
      scopes.graph = true;
    }
    if (isAudit) scopes.audits = true;
    if (isReport) scopes.reports = true;
    if (CATALOG_EVENTS.has(type)) scopes.catalog = true;
    // The overview counts sources/hypotheses/experiments/audits/reports and
    // active research, so non-job events can change it. Overview is only
    // fetched when the dashboard is visible, so invalidating it is cheap.
    if (!isJob) scopes.overview = true;
  }
  return scopes;
}
