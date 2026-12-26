/**
 * Presentation metadata for server-side enums: labels, semantic tones, and
 * whether a state is still "in flight" (and should pulse / be polled).
 * Lookups fall back gracefully so a future enum value never crashes a page.
 */

import { humanizeToken } from '@/lib/format';
import type {
  AuditResult,
  AuditSeverity,
  AuditStatus,
  ClaimOrigin,
  ClaimSupportStatus,
  ClaimType,
  CitationVerificationStatus,
  ContentOrigin,
  EvidenceDirection,
  ExperimentRunStatus,
  ExperimentStatus,
  HypothesisStatus,
  KnowledgeNodeType,
  ProjectStatus,
  ReportStatus,
  ResearchStage,
  ResearchStatus,
  SourceVerificationStatus,
  SupportReviewStatus,
  SupportVerdict,
  TaskStatus,
  VariableRole,
  WorkflowJobStatus,
} from '@/types/api';

export type Tone = 'neutral' | 'accent' | 'success' | 'warning' | 'danger' | 'info' | 'violet';

export interface StatusMeta {
  label: string;
  tone: Tone;
  /** State is transitional; the UI polls while it is present. */
  pulse?: boolean;
}

function lookup<T extends string>(map: Record<string, StatusMeta>, value: T | string | null | undefined): StatusMeta {
  if (!value) return { label: 'Unknown', tone: 'neutral' };
  return map[value] ?? { label: humanizeToken(value), tone: 'neutral' };
}

/* ----------------------------- Projects ----------------------------- */

export const PROJECT_STATUS: Record<ProjectStatus, StatusMeta> = {
  DRAFT: { label: 'Draft', tone: 'neutral' },
  ACTIVE: { label: 'Active', tone: 'accent' },
  COMPLETED: { label: 'Completed', tone: 'success' },
  ARCHIVED: { label: 'Archived', tone: 'neutral' },
};
export const projectStatusMeta = (value: ProjectStatus | string) => lookup(PROJECT_STATUS, value);

/* ----------------------------- Research ----------------------------- */

export const RESEARCH_STATUS: Record<ResearchStatus, StatusMeta> = {
  DRAFT: { label: 'Draft', tone: 'neutral' },
  PLANNED: { label: 'Planned', tone: 'info', pulse: true },
  RUNNING: { label: 'Running', tone: 'accent', pulse: true },
  REVIEWING: { label: 'Reviewing', tone: 'warning', pulse: true },
  PAUSED: { label: 'Paused', tone: 'warning' },
  COMPLETED: { label: 'Completed', tone: 'success' },
  FAILED: { label: 'Failed', tone: 'danger' },
  CANCELLED: { label: 'Cancelled', tone: 'neutral' },
};
export const researchStatusMeta = (value: ResearchStatus | string) => lookup(RESEARCH_STATUS, value);

const STAGE_TONES: Partial<Record<ResearchStage, Tone>> = {
  COMPLETED: 'success',
  FAILED: 'danger',
  CANCELLED: 'neutral',
  PAUSED: 'warning',
  AWAITING_APPROVAL: 'warning',
  EXPERIMENT_EXECUTION: 'accent',
  EVALUATION: 'accent',
  AUDIT: 'accent',
  REPORTING: 'accent',
};

export function stageMeta(value: ResearchStage | string | null | undefined): StatusMeta {
  if (!value) return { label: 'No stage', tone: 'neutral' };
  return { label: humanizeToken(value), tone: STAGE_TONES[value as ResearchStage] ?? 'info' };
}

export const TASK_STATUS: Record<TaskStatus, StatusMeta> = {
  PENDING: { label: 'Pending', tone: 'neutral' },
  RUNNING: { label: 'Running', tone: 'info', pulse: true },
  COMPLETED: { label: 'Completed', tone: 'success' },
  FAILED: { label: 'Failed', tone: 'danger' },
  SKIPPED: { label: 'Skipped', tone: 'neutral' },
};
export const taskStatusMeta = (value: TaskStatus | string) => lookup(TASK_STATUS, value);

/* ---------------------------- Verification -------------------------- */

export const SOURCE_VERIFICATION: Record<SourceVerificationStatus, StatusMeta> = {
  UNVERIFIED: { label: 'Unverified', tone: 'neutral' },
  METADATA_VERIFIED: { label: 'Metadata verified', tone: 'info' },
  INVALID: { label: 'Invalid', tone: 'danger' },
};
export const sourceVerificationMeta = (value: SourceVerificationStatus | string) =>
  lookup(SOURCE_VERIFICATION, value);

export const CITATION_VERIFICATION: Record<CitationVerificationStatus, StatusMeta> = {
  UNVERIFIED: { label: 'Unverified', tone: 'neutral' },
  METADATA_VERIFIED: { label: 'Metadata verified', tone: 'info' },
  METADATA_MISMATCH: { label: 'Metadata mismatch', tone: 'warning' },
  INVALID: { label: 'Invalid', tone: 'danger' },
};

export function citationVerificationLabel(value: string | null | undefined): string {
  if (!value) return 'Unknown';
  return CITATION_VERIFICATION[value as CitationVerificationStatus]?.label ?? humanizeToken(value);
}

export const VERIFICATION_METHOD_LABELS: Record<string, string> = {
  DETERMINISTIC: 'Deterministic check',
  METADATA_LOOKUP: 'Metadata lookup',
  MODEL_REVIEW: 'Model review',
  HUMAN_REVIEW: 'Human review',
};

export function verificationMethodLabel(value: string | null | undefined): string {
  if (!value) return 'Method not recorded';
  return VERIFICATION_METHOD_LABELS[value] ?? humanizeToken(value);
}

/** Model review is an assistive signal, never independent verification. */
export function verificationMethodTone(value: string | null | undefined): Tone {
  switch (value) {
    case 'DETERMINISTIC':
    case 'METADATA_LOOKUP':
      return 'info';
    case 'HUMAN_REVIEW':
      return 'success';
    case 'MODEL_REVIEW':
      return 'warning';
    default:
      return 'neutral';
  }
}

/* ------------------------------ Claims ------------------------------ */

export const CLAIM_TYPE: Record<ClaimType, StatusMeta> = {
  FINDING: { label: 'Finding', tone: 'accent' },
  BACKGROUND: { label: 'Background', tone: 'neutral' },
  METHOD: { label: 'Method', tone: 'info' },
  LIMITATION: { label: 'Limitation', tone: 'warning' },
  CONCLUSION: { label: 'Conclusion', tone: 'success' },
};
export const claimTypeMeta = (value: ClaimType | string) => lookup(CLAIM_TYPE, value);

export const CLAIM_ORIGIN: Record<ClaimOrigin, StatusMeta> = {
  EXTERNAL_SOURCE: { label: 'Source-based', tone: 'info' },
  MODEL_GENERATED: { label: 'Model-generated', tone: 'warning' },
  EXPERIMENT_OBSERVATION: { label: 'Experiment observed', tone: 'success' },
  SYSTEM: { label: 'System', tone: 'neutral' },
};
export const claimOriginMeta = (value: ClaimOrigin | string) => lookup(CLAIM_ORIGIN, value);

export const CLAIM_SUPPORT: Record<ClaimSupportStatus, StatusMeta> = {
  UNVERIFIED: { label: 'Unverified', tone: 'neutral' },
  EVIDENCE_LINKED: { label: 'Evidence linked', tone: 'info' },
  SUPPORTED_BY_EXPERIMENT: { label: 'Supported by experiment', tone: 'success' },
  REFUTED_BY_EXPERIMENT: { label: 'Refuted by experiment', tone: 'danger' },
  INCONCLUSIVE: { label: 'Inconclusive', tone: 'warning' },
};
export const claimSupportMeta = (value: ClaimSupportStatus | string) => lookup(CLAIM_SUPPORT, value);

export const EVIDENCE_DIRECTION: Record<EvidenceDirection, StatusMeta> = {
  SUPPORTS: { label: 'Supports', tone: 'success' },
  CONTRADICTS: { label: 'Contradicts', tone: 'danger' },
  NEUTRAL: { label: 'Neutral', tone: 'neutral' },
  UNASSESSED: { label: 'Not assessed', tone: 'neutral' },
};

/* -------------------- Evidence support assessments ------------------ */

export const SUPPORT_VERDICT: Record<SupportVerdict, StatusMeta> = {
  SUPPORTS: { label: 'Supports', tone: 'success' },
  CONTRADICTS: { label: 'Contradicts', tone: 'danger' },
  INCONCLUSIVE: { label: 'Inconclusive', tone: 'warning' },
};
export const supportVerdictMeta = (value: SupportVerdict | string) => lookup(SUPPORT_VERDICT, value);

export const SUPPORT_REVIEW_STATUS: Record<SupportReviewStatus, StatusMeta> = {
  PROPOSED: { label: 'Proposed · advisory', tone: 'warning' },
  ACCEPTED: { label: 'Accepted', tone: 'success' },
  REJECTED: { label: 'Rejected', tone: 'danger' },
  SUPERSEDED: { label: 'Superseded', tone: 'neutral' },
};
export const supportReviewStatusMeta = (value: SupportReviewStatus | string) =>
  lookup(SUPPORT_REVIEW_STATUS, value);

/* ---------------------------- Hypotheses ---------------------------- */

export const HYPOTHESIS_STATUS: Record<HypothesisStatus, StatusMeta> = {
  PROPOSED: { label: 'Proposed', tone: 'neutral' },
  REVIEWED: { label: 'Reviewed', tone: 'info' },
  READY_FOR_TESTING: { label: 'Ready for testing', tone: 'info' },
  TESTING: { label: 'Testing', tone: 'accent', pulse: true },
  SUPPORTED: { label: 'Supported', tone: 'success' },
  NOT_SUPPORTED: { label: 'Not supported', tone: 'danger' },
  INCONCLUSIVE: { label: 'Inconclusive', tone: 'warning' },
  REJECTED: { label: 'Rejected', tone: 'neutral' },
};
export const hypothesisStatusMeta = (value: HypothesisStatus | string) => lookup(HYPOTHESIS_STATUS, value);

export const VARIABLE_ROLE: Record<VariableRole, StatusMeta> = {
  INDEPENDENT: { label: 'Independent', tone: 'info' },
  DEPENDENT: { label: 'Dependent', tone: 'accent' },
  CONTROL: { label: 'Control', tone: 'neutral' },
  CONFOUNDER: { label: 'Confounder', tone: 'warning' },
};
export const variableRoleMeta = (value: VariableRole | string) => lookup(VARIABLE_ROLE, value);

/* ---------------------------- Experiments --------------------------- */

export const EXPERIMENT_STATUS: Record<ExperimentStatus, StatusMeta> = {
  PROPOSED: { label: 'Awaiting approval', tone: 'warning' },
  APPROVED: { label: 'Approved', tone: 'info' },
  REJECTED: { label: 'Rejected', tone: 'neutral' },
  RUNNING: { label: 'Running', tone: 'accent', pulse: true },
  COMPLETED: { label: 'Completed', tone: 'success' },
  FAILED: { label: 'Failed', tone: 'danger' },
  CANCELLED: { label: 'Cancelled', tone: 'neutral' },
};
export const experimentStatusMeta = (value: ExperimentStatus | string) => lookup(EXPERIMENT_STATUS, value);

export const RUN_STATUS: Record<ExperimentRunStatus, StatusMeta> = {
  QUEUED: { label: 'Queued', tone: 'info' },
  RUNNING: { label: 'Running', tone: 'accent', pulse: true },
  COMPLETED: { label: 'Completed', tone: 'success' },
  FAILED: { label: 'Failed', tone: 'danger' },
  CANCELLED: { label: 'Cancelled', tone: 'neutral' },
};
export const runStatusMeta = (value: ExperimentRunStatus | string) => lookup(RUN_STATUS, value);

export const EXPERIMENT_TYPE_LABELS: Record<string, string> = {
  llm_stability: 'LLM stability',
  llm_condition_replication: 'LLM condition replication',
  dataset_classification: 'Dataset classification',
  dataset_classification_cv: 'Dataset classification (cross-validation)',
};

export function experimentTypeLabel(value: string | null | undefined): string {
  if (!value) return 'Unspecified type';
  return EXPERIMENT_TYPE_LABELS[value] ?? humanizeToken(value);
}

/* ------------------------------ Audits ------------------------------ */

export const AUDIT_STATUS: Record<AuditStatus, StatusMeta> = {
  PASSED: { label: 'Passed', tone: 'success' },
  PASSED_WITH_WARNINGS: { label: 'Passed with warnings', tone: 'warning' },
  FAILED: { label: 'Failed', tone: 'danger' },
};
export const auditStatusMeta = (value: AuditStatus | string) => lookup(AUDIT_STATUS, value);

export const AUDIT_RESULT: Record<AuditResult, StatusMeta> = {
  PASS: { label: 'Pass', tone: 'success' },
  FAIL: { label: 'Fail', tone: 'danger' },
  WARNING: { label: 'Warning', tone: 'warning' },
  INFO: { label: 'Info', tone: 'info' },
};
export const auditResultMeta = (value: AuditResult | string) => lookup(AUDIT_RESULT, value);

export const AUDIT_SEVERITY: Record<AuditSeverity, StatusMeta> = {
  INFO: { label: 'Info', tone: 'neutral' },
  LOW: { label: 'Low severity', tone: 'info' },
  MEDIUM: { label: 'Medium severity', tone: 'warning' },
  HIGH: { label: 'High severity', tone: 'danger' },
  CRITICAL: { label: 'Critical severity', tone: 'danger' },
};
export const auditSeverityMeta = (value: AuditSeverity | string) => lookup(AUDIT_SEVERITY, value);

/* ------------------------------ Reports ----------------------------- */

export const REPORT_STATUS: Record<ReportStatus, StatusMeta> = {
  DRAFT: { label: 'Draft', tone: 'neutral' },
  FINAL: { label: 'Final', tone: 'success' },
  FAILED: { label: 'Failed', tone: 'danger' },
};
export const reportStatusMeta = (value: ReportStatus | string) => lookup(REPORT_STATUS, value);

/**
 * Provenance labels for generated content. These are deliberately explicit:
 * model output must never read as verified evidence.
 */
export const CONTENT_ORIGIN: Record<ContentOrigin, { label: string; tone: Tone; description: string }> = {
  SOURCE_BASED: {
    label: 'Source-based',
    tone: 'info',
    description: 'Derived from a cited external source. Check the citation verification status.',
  },
  MODEL_GENERATED: {
    label: 'Model-generated',
    tone: 'warning',
    description: 'Written by a language model. Not independently verified unless linked evidence says so.',
  },
  EXPERIMENT_OBSERVED: {
    label: 'Experiment observed',
    tone: 'success',
    description: 'Observed directly in an ORION experiment run.',
  },
  STATISTICAL_RESULT: {
    label: 'Statistical result',
    tone: 'violet',
    description: 'Computed by the evaluation pipeline from experiment data.',
  },
  SYSTEM_GENERATED: {
    label: 'System generated',
    tone: 'neutral',
    description: 'Assembled deterministically by ORION from stored records.',
  },
  MIXED: {
    label: 'Mixed provenance',
    tone: 'neutral',
    description: 'Combines more than one origin. Inspect individual claims and citations.',
  },
};

export function contentOriginMeta(value: string | null | undefined) {
  const known = value ? CONTENT_ORIGIN[value as ContentOrigin] : undefined;
  return known ?? { label: humanizeToken(value ?? 'Unknown origin'), tone: 'neutral' as Tone, description: '' };
}

/* --------------------------- Knowledge graph ------------------------ */

export const KNOWLEDGE_NODE_TYPES: Record<
  KnowledgeNodeType,
  { label: string; short: string; colorVar: string }
> = {
  RESEARCH_QUESTION: { label: 'Research question', short: 'Question', colorVar: 'var(--chart-1)' },
  HYPOTHESIS: { label: 'Hypothesis', short: 'Hypothesis', colorVar: 'var(--chart-5)' },
  SOURCE: { label: 'Source', short: 'Source', colorVar: 'var(--chart-2)' },
  CLAIM: { label: 'Claim', short: 'Claim', colorVar: 'var(--chart-3)' },
  EXPERIMENT: { label: 'Experiment', short: 'Experiment', colorVar: 'var(--chart-4)' },
  RESULT: { label: 'Result', short: 'Result', colorVar: 'var(--chart-6)' },
  CONCLUSION: { label: 'Conclusion', short: 'Conclusion', colorVar: 'var(--chart-1)' },
  DATASET: { label: 'Dataset', short: 'Dataset', colorVar: 'var(--chart-6)' },
};

export function knowledgeNodeMeta(type: string | null | undefined) {
  return (
    KNOWLEDGE_NODE_TYPES[type as KnowledgeNodeType] ?? {
      label: humanizeToken(type ?? 'Node'),
      short: humanizeToken(type ?? 'Node'),
      colorVar: 'var(--chart-6)',
    }
  );
}

/* ----------------------- Durable workflow jobs ---------------------- */

export const JOB_STATUS: Record<WorkflowJobStatus, StatusMeta> = {
  QUEUED: { label: 'Queued', tone: 'info' },
  RUNNING: { label: 'Running', tone: 'accent', pulse: true },
  SUCCEEDED: { label: 'Succeeded', tone: 'success' },
  FAILED: { label: 'Failed', tone: 'danger' },
  CANCELLED: { label: 'Cancelled', tone: 'neutral' },
};
export const jobStatusMeta = (value: WorkflowJobStatus | string) => lookup(JOB_STATUS, value);

export function isActiveJobStatus(status: string | null | undefined): boolean {
  return status === 'QUEUED' || status === 'RUNNING';
}

const WORKFLOW_PHASE_LABELS: Record<string, string> = {
  initial: 'Initial workflow',
  continue: 'Continue after review',
};

export function workflowPhaseLabel(value: string | null | undefined): string {
  if (!value) return 'Workflow';
  return WORKFLOW_PHASE_LABELS[value] ?? humanizeToken(value);
}

/* ---------------------------- Workflow ------------------------------ */

export type ResearchAction = 'start' | 'pause' | 'resume' | 'cancel' | 'continue';

export interface ResearchActionFlags {
  start: boolean;
  pause: boolean;
  resume: boolean;
  cancel: boolean;
  continue: boolean;
}

/**
 * Which lifecycle controls make sense for a research status. The backend
 * remains the authority (409 responses are surfaced); this only avoids
 * offering obviously invalid transitions.
 */
export function researchActionFlags(status: ResearchStatus | string): ResearchActionFlags {
  switch (status) {
    case 'DRAFT':
      return { start: true, pause: false, resume: false, cancel: true, continue: false };
    case 'PLANNED':
      // POST /start accepts PLANNED as well as DRAFT/FAILED.
      return { start: true, pause: false, resume: false, cancel: true, continue: false };
    case 'RUNNING':
      return { start: false, pause: true, resume: false, cancel: true, continue: false };
    case 'PAUSED':
      return { start: false, pause: false, resume: true, cancel: true, continue: false };
    case 'REVIEWING':
      return { start: false, pause: false, resume: false, cancel: true, continue: true };
    case 'FAILED':
      // Retry goes through POST /start (resumes from the stage where it stopped).
      return { start: true, pause: false, resume: false, cancel: true, continue: false };
    default:
      return { start: false, pause: false, resume: false, cancel: false, continue: false };
  }
}

export function isTerminalResearchStatus(status: ResearchStatus | string): boolean {
  return status === 'COMPLETED' || status === 'CANCELLED';
}

/**
 * Polling interval for a research record. Work that is queued, running, in
 * review, or has a pending pause/cancel request is live and should refresh.
 * Returns `false` when the record is stable.
 */
export function researchPollInterval(
  research: { status: ResearchStatus | string; pause_requested?: boolean; cancel_requested?: boolean } | null | undefined,
): number | false {
  if (!research) return false;
  if (research.pause_requested || research.cancel_requested) return 2000;
  switch (research.status) {
    case 'PLANNED':
    case 'RUNNING':
      return 2000;
    case 'REVIEWING':
      return 4000;
    default:
      return false;
  }
}
