import { useEffect, useRef, useState } from 'react';

import { ApiError } from '@/lib/errors';
import {
  parseResearchStreamEvent,
  parseSseBuffer,
  type LiveFeedSummary,
} from '@/lib/liveStream';
import { streamResearchEvents } from '@/services/endpoints';
import type { ResearchStreamEvent } from '@/types/api';

export interface ResearchEventStreamState extends LiveFeedSummary {
  /** The research this state belongs to; guards against stale events after a switch. */
  researchId: string | null;
  /** Events received over SSE, de-duplicated, oldest first. */
  events: ResearchStreamEvent[];
  lastEventId: string | null;
  /** Last stream failure, or null. */
  error: unknown;
}

export interface UseResearchEventStreamOptions {
  researchId: string | null | undefined;
  /** Open/maintain the stream only while true (i.e. while the workflow is active). */
  enabled: boolean;
  /** True when the research is terminal: the stream ends and must not reconnect. */
  terminal: boolean;
  /**
   * Wait for the REST timeline before connecting, so the cursor (`after`) is
   * known and no gap is created between the loaded history and the stream.
   */
  ready: boolean;
  /** Newest event id from the REST timeline; used as the first cursor. */
  initialCursor?: string | null;
  /** Called once per received batch, in arrival order and already de-duplicated. */
  onEvents?: (events: ResearchStreamEvent[]) => void;
}

const DEFAULT_RETRY_HINT_MS = 3000;
const MAX_RECONNECT_DELAY_MS = 15_000;
const FATAL_HTTP_STATUSES = new Set([401, 403, 404, 405, 422, 501]);

function createInitialState(researchId: string | null): ResearchEventStreamState {
  return {
    researchId,
    status: 'idle',
    events: [],
    lastEventId: null,
    lastEventAt: null,
    attempts: 0,
    retrying: false,
    error: null,
  };
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError';
}

function retryDelayMs(attempts: number, hintMs: number): number {
  const exponent = Math.min(Math.max(attempts - 1, 0), 4);
  return Math.min(hintMs * 2 ** exponent, MAX_RECONNECT_DELAY_MS);
}

/**
 * Live research events over an authenticated fetch stream.
 *
 * EventSource cannot attach `Authorization: Bearer …`, so this hook opens the
 * SSE endpoint with the same fetch client as the REST calls, then reads and
 * parses the response body incrementally. It:
 *  - seeds its cursor from the newest event in the REST timeline (`initialCursor`)
 *    and reconnects with `after=<last received event id>`,
 *  - de-duplicates events by id (frames may be replayed after a reconnect),
 *  - backs off (1×, 2×, 4× … the server's `retry:` hint, capped at 15 s),
 *  - marks the stream as a polling fallback after repeated failures or when the
 *    endpoint is absent (404/405/422/501), leaving REST polling in charge,
 *  - stops and reports "ended" when the research is terminal,
 *  - aborts the fetch and timers on unmount, disable, or research change.
 *
 * The hook does not fetch REST events itself: the workspace keeps its normal
 * cached queries as the polling fallback and merges them with `events`.
 */
export function useResearchEventStream({
  researchId = null,
  enabled,
  terminal,
  ready,
  initialCursor = null,
  onEvents,
}: UseResearchEventStreamOptions): ResearchEventStreamState {
  const [state, setState] = useState<ResearchEventStreamState>(() => createInitialState(researchId));

  // Latest callbacks/values without reconnecting when they change.
  const onEventsRef = useRef(onEvents);
  useEffect(() => {
    onEventsRef.current = onEvents;
  }, [onEvents]);
  const initialCursorRef = useRef<string | null>(initialCursor);
  useEffect(() => {
    initialCursorRef.current = initialCursor;
  }, [initialCursor]);

  // Per-research cursor + dedupe state, shared across reconnects.
  const activeResearchRef = useRef<string | null>(researchId);
  const seenIdsRef = useRef<Set<string>>(new Set());
  const lastEventIdRef = useRef<string | null>(null);
  const lastEventAtRef = useRef<string | null>(null);
  const retryHintRef = useRef(DEFAULT_RETRY_HINT_MS);

  useEffect(() => {
    // A different research means a fresh timeline, cursor and dedupe set.
    if (activeResearchRef.current !== researchId) {
      activeResearchRef.current = researchId;
      seenIdsRef.current = new Set();
      lastEventIdRef.current = null;
      lastEventAtRef.current = null;
      retryHintRef.current = DEFAULT_RETRY_HINT_MS;
      setState(createInitialState(researchId));
    }

    if (!researchId) {
      setState((previous) => ({ ...previous, status: 'idle', attempts: 0, retrying: false }));
      return;
    }
    if (!enabled) {
      setState((previous) => ({
        ...previous,
        status: terminal ? 'ended' : 'idle',
        attempts: 0,
        retrying: false,
      }));
      return;
    }
    if (terminal) {
      setState((previous) => ({
        ...previous,
        status: 'ended',
        attempts: 0,
        retrying: false,
        error: null,
      }));
      return;
    }
    if (!ready) {
      // Waiting for the REST timeline to provide the initial cursor.
      setState((previous) => ({ ...previous, status: 'connecting', error: null }));
      return;
    }

    let cancelled = false;
    let controller: AbortController | null = null;
    let wakeUp: (() => void) | null = null;
    let attempts = 0;

    const sleep = (delay: number) =>
      new Promise<void>((resolve) => {
        const timer = window.setTimeout(() => {
          wakeUp = null;
          resolve();
        }, delay);
        wakeUp = () => {
          window.clearTimeout(timer);
          wakeUp = null;
          resolve();
        };
      });

    const connectLoop = async () => {
      setState((previous) => ({
        ...previous,
        status: 'connecting',
        attempts: 0,
        retrying: false,
        error: null,
      }));

      while (!cancelled) {
        const cursor = lastEventIdRef.current ?? initialCursorRef.current;
        const abort = new AbortController();
        controller = abort;

        try {
          const response = await streamResearchEvents(researchId, cursor, abort.signal);
          if (cancelled) {
            abort.abort();
            return;
          }

          // Connected: the server sends headers immediately, then events.
          attempts = 0;
          setState((previous) => ({
            ...previous,
            status: 'live',
            attempts: 0,
            retrying: false,
            error: null,
          }));

          const reader = response.body?.getReader();
          if (!reader) throw new Error('The live stream response has no body.');
          const decoder = new TextDecoder();
          let buffer = '';

          while (!cancelled) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const { messages, rest } = parseSseBuffer(buffer);
            buffer = rest;

            const batch: ResearchStreamEvent[] = [];
            for (const message of messages) {
              if (message.retry !== undefined) retryHintRef.current = message.retry;
              if (message.event !== 'research_event') continue;
              const event = parseResearchStreamEvent(message.data);
              if (!event) continue;
              if (event.research_id && event.research_id !== researchId) continue;
              const id = message.id || event.id;
              if (!id || seenIdsRef.current.has(id)) continue;
              seenIdsRef.current.add(id);
              lastEventIdRef.current = id;
              lastEventAtRef.current = event.created_at;
              batch.push(event);
            }

            if (batch.length > 0) {
              attempts = 0;
              setState((previous) => ({
                ...previous,
                status: 'live',
                events: [...previous.events, ...batch],
                lastEventId: lastEventIdRef.current,
                lastEventAt: lastEventAtRef.current,
                attempts: 0,
                retrying: false,
                error: null,
              }));
              onEventsRef.current?.(batch);
            }
          }

          if (cancelled) return;

          // Clean EOF. The server closes the stream on terminal status; the
          // research query (refreshed by events and polling) will flip
          // `terminal`, which stops this effect. Until then, reconnect from the
          // last event id with backoff instead of tight-looping.
          attempts += 1;
          setState((previous) => ({
            ...previous,
            status: attempts >= 3 ? 'fallback' : 'reconnecting',
            attempts,
            retrying: true,
            error: null,
          }));
        } catch (error) {
          if (cancelled || isAbortError(error)) return;
          attempts += 1;
          const status = error instanceof ApiError ? error.status : null;
          const fatal = status !== null && FATAL_HTTP_STATUSES.has(status);
          if (fatal) {
            // Endpoint missing (older API), auth rejection, or the research is
            // gone. Do not hammer the server: REST polling takes over.
            setState((previous) => ({
              ...previous,
              status: 'fallback',
              attempts,
              retrying: false,
              error,
            }));
            return;
          }
          setState((previous) => ({
            ...previous,
            status: attempts >= 3 ? 'fallback' : 'reconnecting',
            attempts,
            retrying: true,
            error,
          }));
        }

        if (cancelled) return;
        await sleep(retryDelayMs(attempts, retryHintRef.current));
      }
    };

    void connectLoop();

    return () => {
      cancelled = true;
      controller?.abort();
      wakeUp?.();
      controller = null;
      wakeUp = null;
    };
  }, [researchId, enabled, terminal, ready]);

  // A render that precedes the reset effect must never leak the previous
  // research's events into the new research's timeline.
  if (state.researchId !== researchId) return createInitialState(researchId);
  return state;
}
