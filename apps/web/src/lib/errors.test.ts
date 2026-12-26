import { describe, expect, it } from 'vitest';

import {
  ApiError,
  fieldErrorsFromDetails,
  formatApiError,
  isEndpointUnavailable,
  parseApiErrorEnvelope,
  parseRetryAfter,
  serverFieldErrors,
} from './errors';

describe('parseApiErrorEnvelope', () => {
  it('extracts a valid ORION error envelope', () => {
    expect(
      parseApiErrorEnvelope({
        error: { code: 'not_found', message: 'Missing.', request_id: 'req-1', details: { a: 1 } },
      }),
    ).toEqual({ code: 'not_found', message: 'Missing.', requestId: 'req-1', details: { a: 1 } });
  });

  it('rejects malformed bodies', () => {
    expect(parseApiErrorEnvelope(null)).toBeNull();
    expect(parseApiErrorEnvelope({})).toBeNull();
    expect(parseApiErrorEnvelope({ error: { code: 1, message: 'x' } })).toBeNull();
    expect(parseApiErrorEnvelope('nope')).toBeNull();
  });
});

describe('fieldErrorsFromDetails', () => {
  it('normalizes FastAPI validation errors', () => {
    const fields = fieldErrorsFromDetails({
      errors: [
        { location: ['body', 'title'], type: 'string_too_short', message: 'Too short.' },
        { location: ['body', 'variables', 0, 'name'], type: 'missing', message: 'Name required.' },
      ],
    });
    expect(fields).toEqual([
      { path: 'title', field: 'title', message: 'Too short.', type: 'string_too_short' },
      { path: 'variables.0.name', field: 'name', message: 'Name required.', type: 'missing' },
    ]);
  });

  it('maps only top-level fields for forms', () => {
    const error = new ApiError({
      status: 422,
      code: 'validation_error',
      message: 'Request validation failed.',
      details: {
        errors: [
          { location: ['body', 'question'], message: 'Too short.' },
          { location: ['body', 'variables', 0, 'name'], message: 'Nested.' },
        ],
      },
    });
    expect(serverFieldErrors(error)).toEqual({ question: 'Too short.' });
    expect(serverFieldErrors(new Error('plain'))).toEqual({});
  });
});

describe('parseRetryAfter', () => {
  it('parses seconds and HTTP dates', () => {
    expect(parseRetryAfter('15')).toBe(15);
    expect(parseRetryAfter(null)).toBeNull();
    expect(parseRetryAfter('soon')).toBeNull();
    expect(parseRetryAfter(new Date(Date.now() + 5000).toUTCString())).toBeGreaterThanOrEqual(0);
  });
});

describe('formatApiError', () => {
  it('explains a rejected session', () => {
    const formatted = formatApiError(
      new ApiError({ status: 401, code: 'authentication_required', message: 'Authentication required.' }),
    );
    expect(formatted.title).toBe('Connection rejected');
    expect(formatted.hint).toContain('orion-bootstrap');
    expect(formatted.retryable).toBe(false);
  });

  it('turns review-gate conflicts into actionable guidance', () => {
    const formatted = formatApiError(
      new ApiError({
        status: 409,
        code: 'pending_experiment_review',
        message: 'Proposed experiments must be approved or rejected before continuing.',
        requestId: 'req-9',
        details: { pending_experiments: 2 },
      }),
    );
    expect(formatted.title).toBe('Action blocked');
    expect(formatted.message).toContain('approved or rejected');
    expect(formatted.code).toBe('pending_experiment_review');
    expect(formatted.requestId).toBe('req-9');
    expect(formatted.retryable).toBe(false);
  });

  it('uses server guidance for newer conflict codes', () => {
    const formatted = formatApiError(
      new ApiError({
        status: 409,
        code: 'experiment_not_approved',
        message: 'Only approved experiments can be run. Approve the experiment first.',
      }),
    );
    expect(formatted.message).toContain('Approve the experiment first');
  });

  it('flags 404/405/501 as endpoint-unavailable and keeps request ids', () => {
    const notFound = formatApiError(
      new ApiError({ status: 404, code: 'not_found', message: 'Not found.', requestId: 'req-404' }),
    );
    expect(notFound.title).toBe('Not found');
    expect(notFound.requestId).toBe('req-404');
    expect(isEndpointUnavailable(new ApiError({ status: 404, code: 'x', message: 'x' }))).toBe(true);
    expect(isEndpointUnavailable(new ApiError({ status: 405, code: 'x', message: 'x' }))).toBe(true);
    expect(isEndpointUnavailable(new ApiError({ status: 409, code: 'x', message: 'x' }))).toBe(false);
    expect(isEndpointUnavailable(new Error('x'))).toBe(false);
  });

  it('surfaces the first validation message', () => {
    const formatted = formatApiError(
      new ApiError({
        status: 422,
        code: 'validation_error',
        message: 'Request validation failed.',
        details: {
          errors: [
            { location: ['body', 'question'], message: 'String should have at least 5 characters.' },
            { location: ['body', 'objectives', 0], message: 'Blank objective.' },
          ],
        },
      }),
    );
    expect(formatted.title).toBe('Check the highlighted fields');
    expect(formatted.message).toBe('String should have at least 5 characters.');
    expect(formatted.fieldErrors).toHaveLength(2);
    expect(formatted.hint).toContain('1 more validation');
  });

  it('reports unreachable APIs as retryable and offline', () => {
    const formatted = formatApiError(
      new ApiError({ status: 0, code: 'network_error', message: 'unreachable', offline: true }),
    );
    expect(formatted.title).toBe('API unreachable');
    expect(formatted.offline).toBe(true);
    expect(formatted.retryable).toBe(true);
  });

  it('mentions Retry-After for rate limits', () => {
    const formatted = formatApiError(
      new ApiError({ status: 429, code: 'rate_limit_exceeded', message: 'Slow down.', retryAfterSeconds: 15 }),
    );
    expect(formatted.title).toBe('Too many requests');
    expect(formatted.hint).toContain('15 seconds');
    expect(formatted.retryable).toBe(true);
  });

  it('names failed literature providers', () => {
    const formatted = formatApiError(
      new ApiError({
        status: 502,
        code: 'literature_search_failed',
        message: 'The scholarly metadata providers could not be reached.',
        details: { providers_failed: [{ provider: 'openalex' }, { provider: 'crossref' }] },
      }),
    );
    expect(formatted.title).toBe('Literature search failed');
    expect(formatted.hint).toContain('openalex, crossref');
    expect(formatted.retryable).toBe(true);
  });

  it('never leaks raw objects for unexpected errors', () => {
    const formatted = formatApiError(new TypeError('cannot read properties of undefined'));
    expect(formatted.title).toBe('Unexpected error');
    expect(formatted.message).not.toContain('undefined');
    expect(formatted.technical).toContain('cannot read');
  });
});

describe('domain and provider errors', () => {
  it('shows the server message for a 422 domain error without field list', () => {
    const formatted = formatApiError(
      new ApiError({
        status: 422,
        code: 'claim_has_no_citations',
        message: 'The claim has no citations to assess.',
      }),
    );
    expect(formatted.title).toBe('Request could not be processed');
    expect(formatted.message).toBe('The claim has no citations to assess.');
    expect(formatted.fieldErrors).toEqual([]);
  });

  it('maps provider configuration failures to actionable guidance and no retry', () => {
    const formatted = formatApiError(
      new ApiError({
        status: 503,
        code: 'provider_not_configured',
        message:
          'Paid model-provider calls are disabled. Set ORION_ALLOW_PAID_PROVIDER_CALLS=true only after reviewing provider pricing and run limits.',
      }),
    );
    expect(formatted.title).toBe('Model provider not configured');
    expect(formatted.message).toContain('ORION_ALLOW_PAID_PROVIDER_CALLS');
    expect(formatted.hint).toContain('mock provider');
    expect(formatted.retryable).toBe(false);
  });

  it('treats provider rate limits as retryable', () => {
    const formatted = formatApiError(
      new ApiError({
        status: 503,
        code: 'provider_rate_limited',
        message: 'The model provider rate limit was exceeded.',
      }),
    );
    expect(formatted.title).toBe('Provider rate limited');
    expect(formatted.retryable).toBe(true);
  });

  it('maps already-reviewed assessment conflicts to guidance', () => {
    const formatted = formatApiError(
      new ApiError({
        status: 409,
        code: 'assessment_not_reviewable',
        message: 'Only PROPOSED assessments can be reviewed.',
      }),
    );
    expect(formatted.title).toBe('Action blocked');
    expect(formatted.message).toContain('already reviewed or superseded');
  });
});
