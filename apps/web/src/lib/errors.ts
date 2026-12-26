/**
 * Typed API errors and human-readable formatting for ORION's error envelope:
 *
 *   {"error": {"code", "message", "details", "request_id"}}
 *
 * The API guarantees that `message` is safe to display. This module adds
 * context-sensitive guidance for the codes the workspace can act on, while
 * always retaining the machine code and request id for support.
 */

export interface ApiErrorInit {
  status: number;
  code: string;
  message: string;
  requestId?: string | null;
  details?: Record<string, unknown> | null;
  retryAfterSeconds?: number | null;
  /** True when the browser could not reach the API at all (network/gateway). */
  offline?: boolean;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly details: Record<string, unknown> | null;
  readonly retryAfterSeconds: number | null;
  readonly offline: boolean;

  constructor(init: ApiErrorInit) {
    super(init.message);
    this.name = 'ApiError';
    this.status = init.status;
    this.code = init.code;
    this.requestId = init.requestId ?? null;
    this.details = init.details ?? null;
    this.retryAfterSeconds = init.retryAfterSeconds ?? null;
    this.offline = init.offline ?? false;
  }

  get isUnauthorized(): boolean {
    return this.status === 401;
  }

  get isNotFound(): boolean {
    return this.status === 404;
  }

  get isConflict(): boolean {
    return this.status === 409;
  }

  get isValidation(): boolean {
    return this.status === 422;
  }

  /**
   * Endpoint may simply not exist on the connected backend version yet.
   * Callers of *planned* endpoints use this to show a "not available yet"
   * state instead of a generic failure. A 404 can also mean a missing record,
   * so it is only a hint.
   */
  get endpointUnavailable(): boolean {
    return this.status === 404 || this.status === 405 || this.status === 501;
  }
}

export interface ParsedErrorEnvelope {
  code: string;
  message: string;
  requestId: string | null;
  details: Record<string, unknown> | null;
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** Validate and extract the ORION error envelope from arbitrary JSON. */
export function parseApiErrorEnvelope(body: unknown): ParsedErrorEnvelope | null {
  if (!isRecord(body) || !isRecord(body.error)) return null;
  const error = body.error;
  if (typeof error.code !== 'string' || typeof error.message !== 'string') return null;
  return {
    code: error.code,
    message: error.message,
    requestId: typeof error.request_id === 'string' ? error.request_id : null,
    details: isRecord(error.details) ? error.details : null,
  };
}

/** True when the error likely means the endpoint is absent from this backend version. */
export function isEndpointUnavailable(error: unknown): boolean {
  return error instanceof ApiError && error.endpointUnavailable;
}

/** Extract a Retry-After header value (delta seconds) for 429 responses. */
export function parseRetryAfter(header: string | null | undefined): number | null {
  if (!header) return null;
  const seconds = Number(header);
  if (Number.isFinite(seconds) && seconds >= 0) return Math.round(seconds);
  const date = new Date(header);
  if (!Number.isNaN(date.getTime())) {
    return Math.max(0, Math.round((date.getTime() - Date.now()) / 1000));
  }
  return null;
}

export interface FieldError {
  /** Field path without the leading "body" segment, e.g. "variables.0.name". */
  path: string;
  /** Last path segment, e.g. "name". */
  field: string;
  message: string;
  type: string | null;
}

/** Read FastAPI validation errors from `details.errors`. */
export function fieldErrorsFromDetails(details: Record<string, unknown> | null | undefined): FieldError[] {
  if (!details || !Array.isArray(details.errors)) return [];
  const errors: FieldError[] = [];
  for (const raw of details.errors) {
    if (!isRecord(raw) || typeof raw.message !== 'string') continue;
    const location = Array.isArray(raw.location)
      ? raw.location.filter((part): part is string => typeof part === 'string' || typeof part === 'number').map(String)
      : [];
    const pathParts = location[0] === 'body' ? location.slice(1) : location;
    const field = pathParts.length > 0 ? pathParts[pathParts.length - 1]! : 'request';
    errors.push({
      path: pathParts.join('.') || 'request',
      field,
      message: raw.message,
      type: typeof raw.type === 'string' ? raw.type : null,
    });
  }
  return errors;
}

/** Map top-level field errors to a `{field: message}` record for form display. */
export function serverFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError)) return {};
  const map: Record<string, string> = {};
  for (const item of fieldErrorsFromDetails(error.details)) {
    if (!item.path.includes('.')) map[item.path] = item.message;
  }
  return map;
}

const CONFLICT_GUIDANCE: Record<string, string> = {
  research_not_startable:
    'This research cannot be started from its current state. Refresh the workspace to see the latest status.',
  research_not_running: 'Only a running research workflow can be paused.',
  research_not_paused: 'Only a paused research workflow can be resumed.',
  research_not_reviewing: 'Research can only continue from the review stage.',
  research_not_cancellable: 'Completed or already cancelled research cannot be cancelled.',
  pending_experiment_review:
    'Proposed experiments must be approved or rejected before the research can continue.',
  invalid_state_transition:
    'That status change is not allowed from the current state. Refresh to see the latest status.',
  project_has_research:
    'This project still contains research. Archive it instead so the research history is preserved.',
  project_has_active_research:
    'Finish or cancel the active research in this project before completing or archiving it.',
  project_archived: 'Archived projects are read-only.',
  project_not_editable: 'Research cannot be added to an archived or completed project.',
  report_not_ready: 'The report is not ready to export yet. Wait for generation to finish and try again.',
  experiment_not_approvable: 'Only proposed or previously failed experiments can be approved.',
  experiment_not_rejectable: 'Only proposed experiments can be rejected.',
  experiment_not_approved: 'Only approved experiments can be run. Approve the experiment first.',
  hypothesis_not_testable:
    'The hypothesis is not in a testable state. Approve an experiment for it and make sure it is ready for testing.',
  report_not_generated: 'The report is not ready to export yet. Wait for generation to finish and try again.',
  claim_has_no_citations:
    'This claim has no citations to assess. Link at least one source citation before running evidence verification.',
  too_many_citations:
    'A claim can have at most 20 cited sources per verification run. Reduce its citations before verifying.',
  assessment_not_reviewable:
    'Only proposed assessments can be reviewed. This one was already reviewed or superseded — refresh to see its current state.',
};

/**
 * Provider failures come from the API with provider-specific codes and
 * statuses (502/503/504). They are not generic server errors: the fix is
 * usually server-side configuration, so they get specific titles, hints, and
 * retry semantics. Credentials are never involved on the client side.
 */
const PROVIDER_ERROR_COPY: Record<
  string,
  { title: string; message: string; hint: string; retryable: boolean }
> = {
  provider_not_configured: {
    title: 'Model provider not configured',
    message: 'Model-backed work cannot run until the provider is configured on the API server.',
    hint: 'Configure the provider server-side (DeepSeek API key, and ORION_ALLOW_PAID_PROVIDER_CALLS=true for paid calls) or switch the workspace default to the mock provider. Provider keys never reach this browser.',
    retryable: false,
  },
  provider_authentication_failed: {
    title: 'Provider credential rejected',
    message: 'The model provider rejected the credential configured on the API server.',
    hint: 'Ask the API operator to review the server-side provider key. It is never shown to this browser.',
    retryable: false,
  },
  provider_rate_limited: {
    title: 'Provider rate limited',
    message: "The model provider's rate limit was reached.",
    hint: 'Wait a moment and retry.',
    retryable: true,
  },
  provider_timeout: {
    title: 'Provider timed out',
    message: 'The model provider did not respond in time.',
    hint: 'Retry; if it keeps timing out, ask the operator to review the provider timeout setting.',
    retryable: true,
  },
  provider_unavailable: {
    title: 'Provider unavailable',
    message: 'The model provider could not be reached.',
    hint: 'Retry in a moment.',
    retryable: true,
  },
  provider_invalid_request: {
    title: 'Provider request rejected',
    message: 'The model provider rejected the request.',
    hint: 'Retry with different inputs, or check the provider configuration.',
    retryable: false,
  },
  provider_invalid_response: {
    title: 'Provider response invalid',
    message: 'The model provider returned a response ORION could not use.',
    hint: 'Retry; if it persists, check the provider configuration and API logs.',
    retryable: true,
  },
  provider_structured_output_invalid: {
    title: 'Provider response invalid',
    message: 'The model provider response did not match the required structure.',
    hint: 'Retry; if it persists, try a different model or check the provider configuration.',
    retryable: true,
  },
};

const CODE_MESSAGES: Record<string, string> = {
  project_not_editable: 'Research cannot be added to an archived or completed project.',
  project_archived: 'This project is archived and read-only.',
  project_has_research:
    'This project still contains research. Archive it instead so the research history is preserved.',
  project_has_active_research:
    'Finish or cancel the active research in this project before completing or archiving it.',
  research_not_startable:
    'This research cannot be started from its current state. Refresh the workspace to see the latest status.',
  research_not_running: 'Only a running research workflow can be paused.',
  research_not_paused: 'Only a paused research workflow can be resumed.',
  research_not_reviewing: 'Research can only continue from the review stage.',
  research_not_cancellable: 'Completed or already cancelled research cannot be cancelled.',
  pending_experiment_review:
    'Proposed experiments must be approved or rejected before the research can continue.',
  invalid_state_transition:
    'That state change is not allowed from the current state. Refresh to see the latest status.',
  literature_search_failed:
    'The scholarly metadata providers could not be reached. No sources were stored for this search.',
  service_unavailable: 'The API is temporarily unavailable. Try again in a moment.',
  rate_limit_exceeded: 'Too many requests were sent in a short time. Wait a moment and try again.',
  authentication_required: 'A valid workspace token is required.',
  not_found: 'The requested record was not found on the connected API.',
  validation_error: 'The request did not pass validation.',
};

export interface FormattedError {
  title: string;
  message: string;
  hint?: string;
  technical?: string;
  code?: string;
  requestId?: string;
  status?: number;
  retryable: boolean;
  offline: boolean;
  fieldErrors: FieldError[];
}

function statusTitle(status: number, code: string): string {
  if (code === 'validation_error') return 'Check the highlighted fields';
  if (code === 'literature_search_failed') return 'Literature search failed';
  if (status === 400) return 'Request could not be processed';
  if (status === 401) return 'Connection rejected';
  if (status === 403) return 'Not permitted';
  if (status === 404) return 'Not found';
  if (status === 405 || status === 501) return 'Feature not available';
  if (status === 409) return 'Action blocked';
  if (status === 413) return 'Payload too large';
  if (status === 422) return 'Check the highlighted fields';
  if (status === 429) return 'Too many requests';
  if (status >= 500) return 'Server error';
  return 'Request failed';
}

/**
 * Convert any thrown value into display-ready copy plus retry/field metadata.
 * Never includes raw server internals beyond the safe `message` + `request_id`.
 */
export function formatApiError(error: unknown): FormattedError {
  if (error instanceof ApiError) {
    const fields = fieldErrorsFromDetails(error.details);
    const { status, code, requestId } = error;
    const base = {
      code,
      requestId: requestId ?? undefined,
      status,
      retryable: error.offline || status === 0 || status === 429 || status >= 500,
      offline: error.offline,
      fieldErrors: fields,
    };

    if (error.offline || status === 0) {
      return {
        ...base,
        title: 'API unreachable',
        message: 'The ORION API could not be reached.',
        hint: 'Check that the API is running and that this app points at the right API origin. Then retry.',
      };
    }
    if (status === 401) {
      return {
        ...base,
        title: 'Connection rejected',
        message: 'Your workspace token was rejected or is no longer valid.',
        hint: 'Reconnect with a token issued by `uv run orion-bootstrap`. Tokens are shown only once when issued.',
      };
    }
    const providerCopy = PROVIDER_ERROR_COPY[code];
    if (providerCopy) {
      return {
        ...base,
        title: providerCopy.title,
        message: error.message || providerCopy.message,
        hint: providerCopy.hint,
        retryable: providerCopy.retryable,
      };
    }
    if (status === 403) {
      return {
        ...base,
        title: 'Not permitted',
        message: CODE_MESSAGES[code] ?? error.message,
      };
    }
    if (status === 404) {
      return {
        ...base,
        title: 'Not found',
        message: CODE_MESSAGES[code] ?? error.message,
        hint: 'The record may have been removed, or this backend version may not implement the feature yet.',
      };
    }
    if (status === 405 || status === 501) {
      return {
        ...base,
        title: 'Feature not available',
        message: 'The connected API does not support this operation yet.',
        hint: 'Update the backend to a version that includes this endpoint, then try again.',
      };
    }
    if (status === 409) {
      return {
        ...base,
        title: 'Action blocked',
        message:
          CONFLICT_GUIDANCE[code] ??
          CODE_MESSAGES[code] ??
          (error.message || 'The action conflicts with the current state of the research.'),
      };
    }
    if (status === 422) {
      // Request-validation errors carry a `details.errors` list. Domain
      // validation errors (for example "this claim has no citations") use a
      // custom code and a safe descriptive message but no field list: show that
      // message instead of a generic form error.
      const hasFields = fields.length > 0;
      return {
        ...base,
        title:
          hasFields || code === 'validation_error'
            ? 'Check the highlighted fields'
            : 'Request could not be processed',
        message:
          fields[0]?.message ??
          CODE_MESSAGES[code] ??
          error.message ??
          'Some submitted values are not valid. Review the form and try again.',
        hint: fields.length > 1 ? `${fields.length - 1} more validation issue(s) were reported.` : undefined,
      };
    }
    if (status === 429) {
      return {
        ...base,
        title: 'Too many requests',
        message: CODE_MESSAGES[code] ?? error.message,
        hint:
          error.retryAfterSeconds !== null
            ? `Try again in ${error.retryAfterSeconds} second${error.retryAfterSeconds === 1 ? '' : 's'}.`
            : 'Wait a moment before retrying.',
      };
    }
    if (code === 'literature_search_failed') {
      const failed = Array.isArray(error.details?.providers_failed)
        ? error.details.providers_failed
        : [];
      const providers = failed
        .map((item) => (isRecord(item) && typeof item.provider === 'string' ? item.provider : null))
        .filter((item): item is string => Boolean(item));
      return {
        ...base,
        title: 'Literature search failed',
        message: error.message || CODE_MESSAGES.literature_search_failed!,
        hint:
          providers.length > 0
            ? `Providers that failed: ${providers.join(', ')}. Check their availability and retry.`
            : 'All providers failed. Check network connectivity and retry.',
      };
    }
    if (code === 'invalid_response') {
      return {
        ...base,
        title: 'Unexpected response',
        message: 'The API returned a response this app could not read.',
        hint: 'Confirm the web app and API versions are compatible.',
      };
    }
    if (status >= 500) {
      return {
        ...base,
        title: 'Server error',
        message: CODE_MESSAGES[code] ?? 'ORION could not complete the request.',
        hint: 'Retry in a moment. If the problem persists, share the request ID below with the API operator.',
      };
    }
    return {
      ...base,
      title: statusTitle(status, code),
      message: CODE_MESSAGES[code] ?? error.message,
    };
  }

  if (error instanceof DOMException && error.name === 'AbortError') {
    return {
      title: 'Request cancelled',
      message: 'The request was cancelled before it finished.',
      retryable: true,
      offline: false,
      fieldErrors: [],
    };
  }

  if (error instanceof Error) {
    return {
      title: 'Unexpected error',
      message: 'Something went wrong while preparing this view.',
      hint: 'Reload the page or retry. If the problem persists, check the browser console for details.',
      technical: error.message,
      retryable: true,
      offline: false,
      fieldErrors: [],
    };
  }

  return {
    title: 'Unexpected error',
    message: 'Something went wrong while preparing this view.',
    retryable: true,
    offline: false,
    fieldErrors: [],
  };
}

/** Short single-line message for toasts. */
export function errorToMessage(error: unknown): string {
  const formatted = formatApiError(error);
  return `${formatted.title}: ${formatted.message}`;
}

/** Stable identity for a query error used in error boundaries. */
export function errorKey(error: unknown): string {
  if (error instanceof ApiError) return `${error.status}:${error.code}`;
  return error instanceof Error ? error.message : 'unknown';
}
