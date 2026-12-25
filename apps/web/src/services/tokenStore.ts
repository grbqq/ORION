/**
 * The ORION workspace token lives only in this browser's localStorage.
 *
 * - It is never placed in a URL, logged, or rendered after it is saved.
 * - A 401 from the API clears it and notifies the auth layer so the user is
 *   returned to the Connect screen.
 * - localStorage is readable by scripts on this origin (XSS); the Connect
 *   screen explains that trade-off and nothing else sensitive is stored here.
 */

const TOKEN_KEY = 'orion.api.token';

export type AuthEventType = 'token-changed' | 'unauthorized';

const AUTH_EVENT = 'orion:auth';

function storageAvailable(): boolean {
  return typeof window !== 'undefined' && typeof window.localStorage !== 'undefined';
}

function emit(type: AuthEventType, detail?: string): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent<{ type: AuthEventType; detail?: string }>(AUTH_EVENT, { detail: { type, detail } }));
}

export function readToken(): string | null {
  if (!storageAvailable()) return null;
  try {
    const value = window.localStorage.getItem(TOKEN_KEY);
    if (!value) return null;
    const trimmed = value.trim();
    return trimmed.length > 0 ? trimmed : null;
  } catch {
    return null;
  }
}

/** Persist a token entered by the user. Never call this with a token from a URL. */
export function writeToken(token: string): void {
  if (!storageAvailable()) return;
  try {
    window.localStorage.setItem(TOKEN_KEY, token.trim());
    emit('token-changed');
  } catch {
    /* Storage may be blocked (private mode/quota); the session then lasts for this tab only. */
  }
}

export function clearToken(): void {
  if (!storageAvailable()) return;
  try {
    window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
  emit('token-changed');
}

/** Signal that the API rejected the stored credential. */
export function announceUnauthorized(): void {
  emit('unauthorized');
}

export function isAuthEvent(value: unknown): value is { type: AuthEventType; detail?: string } {
  return (
    typeof value === 'object' &&
    value !== null &&
    'type' in value &&
    ((value as { type?: unknown }).type === 'token-changed' ||
      (value as { type?: unknown }).type === 'unauthorized')
  );
}

export function onAuthEvent(listener: (event: { type: AuthEventType; detail?: string }) => void): () => void {
  if (typeof window === 'undefined') return () => undefined;
  const handler = (event: Event) => {
    const detail = (event as CustomEvent<{ type: AuthEventType; detail?: string }>).detail;
    if (isAuthEvent(detail)) listener(detail);
  };
  window.addEventListener(AUTH_EVENT, handler);
  return () => window.removeEventListener(AUTH_EVENT, handler);
}

export const TOKEN_STORAGE_KEY = TOKEN_KEY;
