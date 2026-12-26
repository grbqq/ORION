import { describe, expect, it } from 'vitest';

import {
  buildReferenceIndex,
  evidenceTypeLabel,
  normalizeEvidenceRefs,
  resolveEvidenceRef,
} from './references';
import type {
  AuditRecordRead,
  ClaimRead,
  ExperimentRead,
  HypothesisRead,
  SourceRead,
} from '@/types/api';

const index = buildReferenceIndex({
  sources: [
    {
      id: 'source-1',
      title: 'A study of sampling stability',
      publication_year: 2023,
      verification_status: 'METADATA_VERIFIED',
    } as unknown as SourceRead,
  ],
  claims: [
    {
      id: 'claim-1',
      statement: 'Sampling reduces answer variance.',
      claim_type: 'FINDING',
      support_status: 'EVIDENCE_LINKED',
    } as unknown as ClaimRead,
  ],
  hypotheses: [
    {
      id: 'hyp-1',
      statement: 'Temperature 0.7 stabilises answers.',
      status: 'READY_FOR_TESTING',
    } as unknown as HypothesisRead,
  ],
  experiments: [
    {
      id: 'exp-1',
      title: 'Stability at temperature 0.7',
      experiment_type: 'llm_stability',
      status: 'APPROVED',
    } as unknown as ExperimentRead,
  ],
  audits: [
    {
      id: 'audit-1',
      audit_type: 'citation_integrity',
      status: 'PASSED_WITH_WARNINGS',
    } as unknown as AuditRecordRead,
  ],
});

describe('normalizeEvidenceRefs', () => {
  it('keeps typed refs and fills defaults for loose dicts', () => {
    expect(normalizeEvidenceRefs(undefined)).toEqual([]);
    expect(normalizeEvidenceRefs('nope')).toEqual([]);
    const refs = normalizeEvidenceRefs([
      { type: 'source', id: 'source-1' },
      { id: 'no-type' },
      { type: 'claim' },
      'invalid',
      null,
    ]);
    expect(refs).toEqual([
      { type: 'source', id: 'source-1' },
      { type: 'reference', id: 'no-type' },
      { type: 'claim', id: '' },
    ]);
  });
});

describe('resolveEvidenceRef', () => {
  it('resolves objects already loaded for the research', () => {
    const source = resolveEvidenceRef({ type: 'source', id: 'source-1' }, index);
    expect(source.typeLabel).toBe('Source');
    expect(source.label).toBe('A study of sampling stability');
    expect(source.meta).toBe('2023');
    expect(source.statusLabel).toBe('Metadata verified');

    const claim = resolveEvidenceRef({ type: 'claim', id: 'claim-1' }, index);
    expect(claim.label).toBe('Sampling reduces answer variance.');
    expect(claim.statusLabel).toBe('Evidence linked');
    expect(claim.meta).toBe('Finding');

    expect(resolveEvidenceRef({ type: 'hypothesis', id: 'hyp-1' }, index)).toMatchObject({
      label: 'Temperature 0.7 stabilises answers.',
      statusLabel: 'Ready for testing',
    });
    expect(resolveEvidenceRef({ type: 'experiment', id: 'exp-1' }, index)).toMatchObject({
      label: 'Stability at temperature 0.7',
      meta: 'LLM stability',
      statusLabel: 'Approved',
    });
    expect(resolveEvidenceRef({ type: 'audit', id: 'audit-1' }, index)).toMatchObject({
      label: 'Citation integrity audit',
      statusLabel: 'Passed with warnings',
    });
  });

  it('falls back to type + short id for refs that are not loaded', () => {
    expect(resolveEvidenceRef({ type: 'source', id: 'unknown-source-id' }, index)).toMatchObject({
      label: 'Source unknown-…',
    });
    expect(resolveEvidenceRef({ type: 'experiment_run', id: 'run-123456789' }, index)).toMatchObject({
      typeLabel: 'Experiment run',
      label: 'Run run-1234…',
    });
    expect(resolveEvidenceRef({ type: 'dataset', id: 'dataset-abcdef' }, index).label).toContain(
      'Dataset',
    );
    expect(resolveEvidenceRef({ type: 'claim', id: '' }, index).label).toBe(
      'Reference without an id',
    );
  });

  it('labels known and unknown evidence types', () => {
    expect(evidenceTypeLabel('source')).toBe('Source');
    expect(evidenceTypeLabel('experiment_run')).toBe('Experiment run');
    expect(evidenceTypeLabel('custom_thing')).toBe('Custom thing');
  });
});
