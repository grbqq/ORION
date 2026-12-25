/**
 * URL helpers for data that arrives from the API or from scholarly providers.
 * Only http(s) and mailto links are ever rendered as anchors, so a stored
 * `javascript:` or `data:` URL can never become a clickable script vector.
 */

const ALLOWED_PROTOCOLS = new Set(['http:', 'https:', 'mailto:']);

export function safeExternalUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  try {
    const url = new URL(trimmed);
    return ALLOWED_PROTOCOLS.has(url.protocol) ? url.toString() : null;
  } catch {
    return null;
  }
}

/** Build a resolvable DOI link from a bare or URL-formatted DOI. */
export function doiUrl(doi: string | null | undefined): string | null {
  if (!doi) return null;
  const cleaned = doi.trim().replace(/^https?:\/\/(dx\.)?doi\.org\//i, '');
  if (!cleaned || /\s/.test(cleaned)) return null;
  const encoded = cleaned
    .split('/')
    .map((segment) => encodeURIComponent(segment))
    .join('/');
  return `https://doi.org/${encoded}`;
}

export function hostnameOf(url: string | null | undefined): string | null {
  const safe = safeExternalUrl(url);
  if (!safe) return null;
  try {
    return new URL(safe).hostname.replace(/^www\./, '');
  } catch {
    return null;
  }
}
