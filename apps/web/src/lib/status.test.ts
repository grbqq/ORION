import { describe, expect, it } from 'vitest';

import {
  auditSeverityMeta,
  contentOriginMeta,
  experimentStatusMeta,
  projectStatusMeta,
  researchActionFlags,
  researchPollInterval,
  researchStatusMeta,
  verificationMethodLabel,
  verificationMethodTone,
} from './status';

describe('research lifecycle flags (mirror the API transitions)', () => {
  it('allows start from DRAFT, PLANNED and FAILED only', () => {
    expect(researchActionFlags('DRAFT').start).toBe(true);
    expect(researchActionFlags('PLANNED').start).toBe(true);
    expect(researchActionFlags('FAILED').start).toBe(true);
    expect(researchActionFlags('RUNNING').start).toBe(false);
    expect(researchActionFlags('PAUSED').start).toBe(false);
    expect(researchActionFlags('REVIEWING').start).toBe(false);
    expect(researchActionFlags('COMPLETED').start).toBe(false);
  });

  it('offers continue only at the review gate and resume only when paused', () => {
    expect(researchActionFlags('REVIEWING').continue).toBe(true);
    expect(researchActionFlags('FAILED').continue).toBe(false);
    expect(researchActionFlags('PAUSED').resume).toBe(true);
    expect(researchActionFlags('RUNNING').resume).toBe(false);
    expect(researchActionFlags('RUNNING').pause).toBe(true);
    expect(researchActionFlags('PAUSED').pause).toBe(false);
  });

  it('treats completed and cancelled research as terminal', () => {
    expect(researchActionFlags('COMPLETED')).toEqual({
      start: false,
      pause: false,
      resume: false,
      cancel: false,
      continue: false,
    });
    expect(researchActionFlags('CANCELLED')).toEqual({
      start: false,
      pause: false,
      resume: false,
      cancel: false,
      continue: false,
    });
  });
});

describe('researchPollInterval', () => {
  it('polls while a research is live and stops when terminal', () => {
    expect(researchPollInterval({ status: 'RUNNING' })).toBe(2000);
    expect(researchPollInterval({ status: 'PLANNED' })).toBe(2000);
    expect(researchPollInterval({ status: 'REVIEWING' })).toBe(4000);
    expect(researchPollInterval({ status: 'RUNNING', pause_requested: true })).toBe(2000);
    expect(researchPollInterval({ status: 'DRAFT' })).toBe(false);
    expect(researchPollInterval({ status: 'COMPLETED' })).toBe(false);
    expect(researchPollInterval(null)).toBe(false);
  });
});

describe('status metadata', () => {
  it('maps known values and falls back gracefully for unknown ones', () => {
    expect(researchStatusMeta('RUNNING')).toMatchObject({ label: 'Running', tone: 'accent' });
    expect(researchStatusMeta('SOMETHING_NEW')).toEqual({
      label: 'Something new',
      tone: 'neutral',
    });
    expect(projectStatusMeta('ARCHIVED').tone).toBe('neutral');
    expect(experimentStatusMeta('PROPOSED').pulse).toBeFalsy();
    expect(auditSeverityMeta('CRITICAL').tone).toBe('danger');
    expect(contentOriginMeta('MODEL_GENERATED').tone).toBe('warning');
    expect(contentOriginMeta('unknown_origin').tone).toBe('neutral');
  });

  it('labels verification methods and treats model review as assistive', () => {
    expect(verificationMethodLabel('DETERMINISTIC')).toBe('Deterministic check');
    expect(verificationMethodLabel('MODEL_REVIEW')).toBe('Model review');
    expect(verificationMethodLabel(null)).toBe('Method not recorded');
    expect(verificationMethodTone('MODEL_REVIEW')).toBe('warning');
    expect(verificationMethodTone('DETERMINISTIC')).toBe('info');
    expect(verificationMethodTone('HUMAN_REVIEW')).toBe('success');
  });
});
