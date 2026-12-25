import { describe, expect, it } from 'vitest';

import { doiUrl, hostnameOf, safeExternalUrl } from './url';
import { hasPayloadContent, summarizePayload } from './payload';

describe('safeExternalUrl', () => {
  it('allows only http, https, and mailto URLs', () => {
    expect(safeExternalUrl('https://example.org/paper')).toBe('https://example.org/paper');
    expect(safeExternalUrl('http://example.org')).toBe('http://example.org/');
    expect(safeExternalUrl('mailto:research@example.org')).toBe('mailto:research@example.org');
    expect(safeExternalUrl('javascript:alert(1)')).toBeNull();
    expect(safeExternalUrl('data:text/html,<script>alert(1)</script>')).toBeNull();
    expect(safeExternalUrl('file:///etc/passwd')).toBeNull();
    expect(safeExternalUrl('not a url')).toBeNull();
    expect(safeExternalUrl(null)).toBeNull();
  });
});

describe('doiUrl', () => {
  it('builds doi.org links from bare and URL-formatted identifiers', () => {
    expect(doiUrl('10.18653/v1/2023.emnlp-main.495')).toBe(
      'https://doi.org/10.18653/v1/2023.emnlp-main.495',
    );
    expect(doiUrl('https://doi.org/10.1000/xyz')).toBe('https://doi.org/10.1000/xyz');
    expect(doiUrl('10.1000/with space')).toBeNull();
    expect(doiUrl(null)).toBeNull();
  });
});

describe('hostnameOf', () => {
  it('extracts a hostname without www for safe URLs', () => {
    expect(hostnameOf('https://www.example.org/path')).toBe('example.org');
    expect(hostnameOf('javascript:alert(1)')).toBeNull();
  });
});

describe('payload helpers', () => {
  it('summarizes only known informational keys', () => {
    expect(summarizePayload({ message: '  Source added  ' })).toBe('Source added');
    expect(summarizePayload({ query: 'retrieval augmented generation' })).toBe(
      'retrieval augmented generation',
    );
    expect(summarizePayload({ experiment_id: 'abc' })).toBeNull();
    expect(summarizePayload(null)).toBeNull();
    expect(summarizePayload({ message: 'x'.repeat(400) })?.length).toBeLessThanOrEqual(240);
  });

  it('reports whether there is any payload content', () => {
    expect(hasPayloadContent({})).toBe(false);
    expect(hasPayloadContent(null)).toBe(false);
    expect(hasPayloadContent({ a: 1 })).toBe(true);
  });
});
