import { describe, expect, it } from 'vitest';

import {
  auditSeverityMeta,
  contentOriginMeta,
  experimentStatusMeta,
  experimentTypeLabel,
  isActiveJobStatus,
  JOB_STATUS,
  jobStatusMeta,
  projectStatusMeta,
  researchActionFlags,
  researchPollInterval,
  researchStatusMeta,
  supportReviewStatusMeta,
  supportVerdictMeta,
  verificationMethodLabel,
  verificationMethodTone,
  workflowPhaseLabel,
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

describe('durable workflow job metadata', () => {
  it('maps job statuses with running as the only pulsing state', () => {
    expect(jobStatusMeta('QUEUED')).toMatchObject({ label: 'Queued', tone: 'info' });
    expect(jobStatusMeta('RUNNING')).toMatchObject({ label: 'Running', tone: 'accent', pulse: true });
    expect(jobStatusMeta('SUCCEEDED')).toMatchObject({ label: 'Succeeded', tone: 'success' });
    expect(jobStatusMeta('FAILED')).toMatchObject({ label: 'Failed', tone: 'danger' });
    expect(jobStatusMeta('CANCELLED')).toMatchObject({ label: 'Cancelled', tone: 'neutral' });
    expect(JOB_STATUS.QUEUED.pulse).toBeFalsy();
    expect(jobStatusMeta('SOMETHING_ELSE')).toEqual({ label: 'Something else', tone: 'neutral' });
  });

  it('identifies active jobs', () => {
    expect(isActiveJobStatus('QUEUED')).toBe(true);
    expect(isActiveJobStatus('RUNNING')).toBe(true);
    expect(isActiveJobStatus('SUCCEEDED')).toBe(false);
    expect(isActiveJobStatus('FAILED')).toBe(false);
    expect(isActiveJobStatus('CANCELLED')).toBe(false);
    expect(isActiveJobStatus(null)).toBe(false);
  });

  it('labels workflow phases', () => {
    expect(workflowPhaseLabel('initial')).toBe('Initial workflow');
    expect(workflowPhaseLabel('continue')).toBe('Continue after review');
    expect(workflowPhaseLabel('custom_phase')).toBe('Custom phase');
    expect(workflowPhaseLabel(null)).toBe('Workflow');
  });
});

describe('experiment type labels (0.2.0 additions)', () => {
  it('labels all four registered experiment types', () => {
    expect(experimentTypeLabel('llm_stability')).toBe('LLM stability');
    expect(experimentTypeLabel('llm_condition_replication')).toBe('LLM condition replication');
    expect(experimentTypeLabel('dataset_classification')).toBe('Dataset classification');
    expect(experimentTypeLabel('dataset_classification_cv')).toBe(
      'Dataset classification (cross-validation)',
    );
    expect(experimentTypeLabel('unknown_type')).toBe('Unknown type');
    expect(experimentTypeLabel(null)).toBe('Unspecified type');
  });
});

describe('evidence support assessment metadata', () => {
  it('labels verdicts and marks proposed assessments as advisory', () => {
    expect(supportVerdictMeta('SUPPORTS')).toMatchObject({ label: 'Supports', tone: 'success' });
    expect(supportVerdictMeta('CONTRADICTS')).toMatchObject({ label: 'Contradicts', tone: 'danger' });
    expect(supportVerdictMeta('INCONCLUSIVE')).toMatchObject({ label: 'Inconclusive', tone: 'warning' });
    expect(supportReviewStatusMeta('PROPOSED')).toMatchObject({
      label: 'Proposed · advisory',
      tone: 'warning',
    });
    expect(supportReviewStatusMeta('ACCEPTED')).toMatchObject({ label: 'Accepted', tone: 'success' });
    expect(supportReviewStatusMeta('REJECTED')).toMatchObject({ label: 'Rejected', tone: 'danger' });
    expect(supportReviewStatusMeta('SUPERSEDED')).toMatchObject({ label: 'Superseded', tone: 'neutral' });
    expect(supportReviewStatusMeta('NEW_STATE')).toEqual({ label: 'New state', tone: 'neutral' });
  });
});
