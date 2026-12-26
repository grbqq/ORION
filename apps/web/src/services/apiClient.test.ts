import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError, formatApiError } from '@/lib/errors';

import {
  appendQuery,
  apiRequest,
  buildQueryString,
  filenameFromContentDisposition,
  normalizeApiOrigin,
  openEventStream,
  sanitizeFilename,
} from './apiClient';

function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json', ...headers },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('query string helpers', () => {
  it('skips empty values but keeps zero and false', () => {
    expect(buildQueryString({ limit: 20, offset: 0, q: '', status: null, flag: false })).toBe(
      '?limit=20&offset=0&flag=false',
    );
    expect(buildQueryString()).toBe('');
    expect(appendQuery('/projects', { limit: 5, skip: undefined })).toBe('/projects?limit=5');
  });
});

describe('normalizeApiOrigin', () => {
  it('trims slashes and a trailing /api/v1 segment', () => {
    expect(normalizeApiOrigin(undefined)).toBe('');
    expect(normalizeApiOrigin('  ')).toBe('');
    expect(normalizeApiOrigin('http://localhost:8000/')).toBe('http://localhost:8000');
    expect(normalizeApiOrigin('http://localhost:8000/api/v1/')).toBe('http://localhost:8000');
    expect(normalizeApiOrigin('https://orion.example.org')).toBe('https://orion.example.org');
  });
});

describe('download filename helpers', () => {
  it('parses plain and RFC 5987 Content-Disposition headers', () => {
    expect(filenameFromContentDisposition('attachment; filename="orion-report-v2.md"')).toBe(
      'orion-report-v2.md',
    );
    expect(filenameFromContentDisposition("attachment; filename*=UTF-8''orion%20report.pdf")).toBe(
      'orion report.pdf',
    );
    expect(filenameFromContentDisposition('inline; filename=no-quotes.txt')).toBe('no-quotes.txt');
    expect(filenameFromContentDisposition(null)).toBeNull();
  });

  it('strips path separators from suggested filenames', () => {
    expect(sanitizeFilename('../../etc/passwd')).toBe('.._.._etc_passwd');
    expect(sanitizeFilename('  ')).toBe('orion-download');
  });
});

describe('apiRequest', () => {
  it('attaches the bearer token, query string, and JSON body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ ok: true }));
    vi.stubGlobal('fetch', fetchMock);

    const result = await apiRequest<{ ok: boolean }>('/research/abc/start', {
      method: 'POST',
      token: 'orion_test_token',
      body: { reason: 'retry' },
      query: { limit: 5, q: 'a b', skip: undefined },
    });

    expect(result).toEqual({ ok: true });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/v1/research/abc/start?limit=5&q=a+b');
    const headers = init.headers as Record<string, string>;
    expect(headers.Authorization).toBe('Bearer orion_test_token');
    expect(headers['Content-Type']).toBe('application/json');
    expect(init.body).toBe('{"reason":"retry"}');
    expect(init.method).toBe('POST');
    expect(init.credentials).toBe('omit');
  });

  it('does not attach Content-Type when there is no body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ ok: true }));
    vi.stubGlobal('fetch', fetchMock);
    await apiRequest('/research/abc', { token: 'orion_test_token' });
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect((init.headers as Record<string, string>)['Content-Type']).toBeUndefined();
  });

  it('throws a typed ApiError built from the error envelope', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: 'pending_experiment_review',
            message: 'Proposed experiments must be approved or rejected before continuing.',
            request_id: 'req-123',
            details: { pending_experiments: 2 },
          },
        },
        409,
      ),
    );
    vi.stubGlobal('fetch', fetchMock);

    const thrown = await apiRequest('/research/abc/continue', {
      method: 'POST',
      token: 'orion_test_token',
    }).catch((error: unknown) => error);

    expect(thrown).toBeInstanceOf(ApiError);
    const error = thrown as ApiError;
    expect(error.status).toBe(409);
    expect(error.code).toBe('pending_experiment_review');
    expect(error.requestId).toBe('req-123');
    expect(error.details).toEqual({ pending_experiments: 2 });
    expect(formatApiError(error).title).toBe('Action blocked');
  });

  it('turns a network failure into an offline ApiError', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('fetch failed')));
    const thrown = await apiRequest('/projects').catch((error: unknown) => error);
    expect(thrown).toBeInstanceOf(ApiError);
    const error = thrown as ApiError;
    expect(error.offline).toBe(true);
    expect(error.status).toBe(0);
    expect(formatApiError(error).title).toBe('API unreachable');
  });

  it('treats a non-JSON gateway error as an unreachable API', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response('<html>Bad Gateway</html>', {
          status: 502,
          headers: { 'content-type': 'text/html' },
        }),
      ),
    );
    const thrown = await apiRequest('/projects').catch((error: unknown) => error);
    expect(thrown).toBeInstanceOf(ApiError);
    expect((thrown as ApiError).offline).toBe(true);
    expect((thrown as ApiError).status).toBe(0);
  });

  it('returns undefined for 204 responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    const result = await apiRequest<void>('/projects/abc', {
      method: 'DELETE',
      token: 'orion_test_token',
    });
    expect(result).toBeUndefined();
  });
});

describe('openEventStream', () => {
  it('opens an authenticated text/event-stream request with the cursor query', async () => {
    const body = 'retry: 3000\n\nevent: research_event\ndata: {}\n\n';
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(body, {
        status: 200,
        headers: { 'content-type': 'text/event-stream; charset=utf-8' },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const response = await openEventStream('/research/res-1/events/stream', {
      query: { after: 'evt-9' },
    });

    expect(response.ok).toBe(true);
    expect(response.headers.get('content-type')).toContain('text/event-stream');
    await expect(response.text()).resolves.toBe(body);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/v1/research/res-1/events/stream?after=evt-9');
    const headers = init.headers as Record<string, string>;
    expect(headers.Accept).toBe('text/event-stream');
    // Only CORS-safelisted request headers (plus Authorization from storage)
    // are added; the API's CORS allow_headers does not include Cache-Control.
    expect(headers['Cache-Control']).toBeUndefined();
    expect(init.cache).toBe('no-store');
    expect(init.credentials).toBe('omit');
    expect(init.method).toBe('GET');
  });

  it('turns a JSON error envelope into an ApiError before reading the stream', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(
          {
            error: {
              code: 'not_found',
              message: 'Research not found.',
              request_id: 'req-live-1',
            },
          },
          404,
        ),
      ),
    );
    const thrown = await openEventStream('/research/missing/events/stream').catch(
      (error: unknown) => error,
    );
    expect(thrown).toBeInstanceOf(ApiError);
    const error = thrown as ApiError;
    expect(error.status).toBe(404);
    expect(error.code).toBe('not_found');
    expect(error.requestId).toBe('req-live-1');
  });
});
