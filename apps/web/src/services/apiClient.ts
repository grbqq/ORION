/**
 * Typed fetch wrapper for the ORION API.
 *
 * Responsibilities:
 *  - resolve the API origin (`/api/v1` root + optional VITE_API_BASE_URL),
 *  - attach `Authorization: Bearer <token>` from the local token store,
 *  - parse the JSON error envelope into an `ApiError`,
 *  - clear the session and notify the auth layer on 401,
 *  - support authenticated blob downloads (reports, artifacts).
 */

import { ApiError, parseApiErrorEnvelope, parseRetryAfter } from '@/lib/errors';
import type { HealthResponse } from '@/types/api';

import { announceUnauthorized, clearToken, readToken } from './tokenStore';

export type QueryValue = string | number | boolean | null | undefined;

/**
 * `VITE_API_BASE_URL` is the API *origin* (with optional `/api/v1` suffix).
 * Empty means "same origin", which is the Vite dev proxy in development and
 * usually the deployed web origin in production.
 */
export function normalizeApiOrigin(value: string | null | undefined): string {
  let origin = (value ?? '').trim().replace(/\/+$/, '');
  if (origin.endsWith('/api/v1')) origin = origin.slice(0, -'/api/v1'.length);
  return origin;
}

export const API_ORIGIN = normalizeApiOrigin(import.meta.env.VITE_API_BASE_URL as string | undefined);
export const API_ROOT = `${API_ORIGIN}/api/v1`;

/** Human-readable API target for connection/error hints. Never includes a token. */
export function describeApiTarget(): string {
  if (API_ORIGIN) return API_ORIGIN;
  if (typeof window === 'undefined') return 'the configured API origin';
  if (import.meta.env.DEV) {
    const proxyTarget =
      (import.meta.env.VITE_API_PROXY_TARGET as string | undefined) || 'http://127.0.0.1:8000';
    return `${window.location.origin} (Vite dev proxy → ${proxyTarget})`;
  }
  return window.location.origin;
}

export function buildQueryString(params?: Record<string, QueryValue>): string {
  if (!params) return '';
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === '') continue;
    search.append(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : '';
}

export function appendQuery(path: string, params?: Record<string, QueryValue>): string {
  return `${path}${buildQueryString(params)}`;
}

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export interface RequestOptions {
  method?: HttpMethod;
  query?: Record<string, QueryValue>;
  body?: unknown;
  signal?: AbortSignal;
  /**
   * Explicit token for pre-save validation. When provided it replaces the
   * stored token and 401s never clear or announce the global session.
   */
  token?: string;
  /** Do not attach Authorization (health/readiness probes). */
  anonymous?: boolean;
  /** Suppress the global logout side effect on 401. */
  suppressUnauthorizedHandling?: boolean;
  accept?: string;
}

/** Extract a download filename from Content-Disposition (plain or RFC 5987). */
export function filenameFromContentDisposition(header: string | null | undefined): string | null {
  if (!header) return null;
  const extended = /filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i.exec(header);
  if (extended?.[1]) {
    const raw = extended[1].trim().replace(/^"|"$/g, '');
    try {
      return sanitizeFilename(decodeURIComponent(raw));
    } catch {
      return sanitizeFilename(raw);
    }
  }
  const plain = /filename\s*=\s*"?([^";]+)"?/i.exec(header);
  return plain?.[1] ? sanitizeFilename(plain[1].trim()) : null;
}

export function sanitizeFilename(name: string): string {
  const noSeparators = name.replace(/[\\/]/g, '_');
  // Drop ASCII control characters without a control-character regex.
  const printable = Array.from(noSeparators)
    .filter((character) => character.charCodeAt(0) >= 32)
    .join('');
  return printable.trim() || 'orion-download';
}

function isJsonContentType(response: Response): boolean {
  return (response.headers.get('content-type') ?? '').toLowerCase().includes('json');
}

async function toApiError(response: Response): Promise<ApiError> {
  let envelope = null;
  let text = '';
  try {
    text = await response.text();
  } catch {
    text = '';
  }
  if (text) {
    try {
      envelope = parseApiErrorEnvelope(JSON.parse(text));
    } catch {
      envelope = null;
    }
  }
  const retryAfterSeconds = parseRetryAfter(response.headers.get('retry-after'));
  if (envelope) {
    return new ApiError({
      status: response.status,
      code: envelope.code,
      message: envelope.message,
      requestId: envelope.requestId,
      details: envelope.details,
      retryAfterSeconds,
    });
  }

  // A non-JSON 5xx usually comes from the dev proxy or a gateway when the API
  // process is down. Report it as unreachable instead of as a server error.
  const gatewayStatuses = new Set([500, 502, 503, 504]);
  if (gatewayStatuses.has(response.status) && !isJsonContentType(response)) {
    return new ApiError({
      status: 0,
      code: 'network_error',
      message: 'The ORION API could not be reached.',
      offline: true,
    });
  }

  const fallbackCode =
    response.status === 401
      ? 'authentication_required'
      : response.status === 404
        ? 'not_found'
        : response.status === 409
          ? 'conflict'
          : response.status === 422
            ? 'validation_error'
            : `http_${response.status}`;
  return new ApiError({
    status: response.status,
    code: fallbackCode,
    message: response.statusText || 'The request failed.',
    requestId: response.headers.get('x-request-id'),
    retryAfterSeconds,
  });
}

interface RawRequest extends RequestOptions {
  /** Absolute URL, already including `/api/v1` or a probe path. */
  url: string;
}

async function fetchRaw({ url, method = 'GET', body, signal, token, anonymous, suppressUnauthorizedHandling, accept, headers: extraHeaders }: RawRequest & { headers?: Record<string, string> }): Promise<Response> {
  const headers: Record<string, string> = {
    Accept: accept ?? 'application/json',
    ...extraHeaders,
  };
  const fromStorage = !anonymous && token === undefined;
  const effectiveToken = anonymous ? null : (token ?? readToken());
  if (effectiveToken) headers.Authorization = `Bearer ${effectiveToken}`;

  let payload: BodyInit | undefined;
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: payload,
      signal,
      cache: 'no-store',
      credentials: 'omit',
      redirect: 'follow',
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message: 'The ORION API could not be reached.',
      offline: true,
    });
  }

  if (response.status === 401 && fromStorage && !suppressUnauthorizedHandling) {
    clearToken();
    announceUnauthorized();
  }
  if (!response.ok) throw await toApiError(response);
  return response;
}

async function readSuccessBody<T>(response: Response): Promise<T> {
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  if (!text) return undefined as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiError({
      status: response.status,
      code: 'invalid_response',
      message: 'The API returned a response this app could not read.',
      requestId: response.headers.get('x-request-id'),
    });
  }
}

export interface EventStreamOptions {
  query?: Record<string, QueryValue>;
  signal?: AbortSignal;
}

/**
 * Open an authenticated streaming response (Server-Sent Events).
 *
 * EventSource cannot send an Authorization header, so the caller parses the
 * response body itself. 401s go through the same global logout path as other
 * requests; non-2xx responses throw a typed ApiError parsed from the JSON
 * error envelope.
 */
export async function openEventStream(path: string, options: EventStreamOptions = {}): Promise<Response> {
  return fetchRaw({
    url: `${API_ROOT}${appendQuery(path, options.query)}`,
    method: 'GET',
    accept: 'text/event-stream',
    signal: options.signal,
  });
}

/** Perform a JSON request against `/api/v1`. */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await fetchRaw({ ...options, url: `${API_ROOT}${appendQuery(path, options.query)}` });
  return readSuccessBody<T>(response);
}

export interface BlobDownload {
  blob: Blob;
  filename: string | null;
  contentType: string | null;
}

/** Authenticated binary download (report exports, artifacts). */
export async function apiDownload(path: string, options: RequestOptions = {}): Promise<BlobDownload> {
  const response = await fetchRaw({
    ...options,
    method: options.method ?? 'GET',
    accept: options.accept ?? '*/*',
    url: `${API_ROOT}${appendQuery(path, options.query)}`,
  });
  const blob = await response.blob();
  return {
    blob,
    filename: filenameFromContentDisposition(response.headers.get('content-disposition')),
    contentType: response.headers.get('content-type'),
  };
}

/** Trigger a browser download for a blob; the object URL is revoked afterwards. */
export function saveBlob(blob: Blob, filename: string): void {
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = filename;
  anchor.rel = 'noopener';
  anchor.style.display = 'none';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  // Give the browser a moment to start the download before releasing the URL.
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 4000);
}

/** Unauthenticated liveness probe. `/health` is outside the versioned API root. */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetchRaw({ url: `${API_ORIGIN}/health`, anonymous: true, accept: 'application/json', signal });
  return readSuccessBody<HealthResponse>(response);
}
