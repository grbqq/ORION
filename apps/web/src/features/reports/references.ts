import {
  claimSupportMeta,
  claimTypeMeta,
  experimentStatusMeta,
  experimentTypeLabel,
  hypothesisStatusMeta,
  sourceVerificationMeta,
  auditStatusMeta,
  type Tone,
} from '@/lib/status';
import { humanizeToken } from '@/lib/format';
import type {
  AuditRecordRead,
  AuditStatus,
  ClaimRead,
  ExperimentRead,
  HypothesisRead,
  SourceRead,
} from '@/types/api';

/** Loose shape of a report section's `evidence_refs` entry (contract: dict). */
export interface EvidenceRef {
  type: string;
  id: string;
  [key: string]: unknown;
}

const TYPE_LABELS: Record<string, string> = {
  source: 'Source',
  claim: 'Claim',
  hypothesis: 'Hypothesis',
  experiment: 'Experiment',
  experiment_run: 'Experiment run',
  run: 'Experiment run',
  audit: 'Audit',
  audit_record: 'Audit',
  dataset: 'Dataset',
  metric: 'Metric',
  result: 'Result',
  conclusion: 'Conclusion',
};

export function evidenceTypeLabel(type: string): string {
  return TYPE_LABELS[type] ?? humanizeToken(type || 'reference');
}

/** Normalize raw `evidence_refs` JSON into typed refs; malformed entries are skipped. */
export function normalizeEvidenceRefs(raw: unknown): EvidenceRef[] {
  if (!Array.isArray(raw)) return [];
  const refs: EvidenceRef[] = [];
  for (const item of raw) {
    if (typeof item !== 'object' || item === null || Array.isArray(item)) continue;
    const record = item as Record<string, unknown>;
    refs.push({
      ...record,
      type: typeof record.type === 'string' && record.type ? record.type : 'reference',
      id: typeof record.id === 'string' ? record.id : '',
    });
  }
  return refs;
}

export interface ReferenceIndex {
  sources: Map<string, SourceRead>;
  claims: Map<string, ClaimRead>;
  hypotheses: Map<string, HypothesisRead>;
  experiments: Map<string, ExperimentRead>;
  audits: Map<string, { auditType: string; status: AuditStatus }>;
}

export function emptyReferenceIndex(): ReferenceIndex {
  return {
    sources: new Map(),
    claims: new Map(),
    hypotheses: new Map(),
    experiments: new Map(),
    audits: new Map(),
  };
}

export function buildReferenceIndex(input: {
  sources?: SourceRead[];
  claims?: ClaimRead[];
  hypotheses?: HypothesisRead[];
  experiments?: ExperimentRead[];
  audits?: AuditRecordRead[];
}): ReferenceIndex {
  const index = emptyReferenceIndex();
  for (const source of input.sources ?? []) index.sources.set(source.id, source);
  for (const claim of input.claims ?? []) index.claims.set(claim.id, claim);
  for (const hypothesis of input.hypotheses ?? []) index.hypotheses.set(hypothesis.id, hypothesis);
  for (const experiment of input.experiments ?? []) index.experiments.set(experiment.id, experiment);
  for (const audit of input.audits ?? []) {
    index.audits.set(audit.id, { auditType: audit.audit_type, status: audit.status });
  }
  return index;
}

export interface ResolvedReference {
  key: string;
  type: string;
  typeLabel: string;
  label: string;
  /** Secondary context such as the publication year or claim type. */
  meta?: string;
  /** Semantic verification/support/status label, when the referenced object has one. */
  statusLabel?: string;
  statusTone?: Tone;
}

function shortId(id: string): string {
  return id.length > 10 ? `${id.slice(0, 8)}…` : id;
}

/**
 * Resolve a ref to a readable label using records already loaded for the
 * report's research. Unknown or unloaded refs degrade to "Type short-id"
 * rather than being dropped or guessed.
 */
export function resolveEvidenceRef(ref: EvidenceRef, index: ReferenceIndex): ResolvedReference {
  const typeLabel = evidenceTypeLabel(ref.type);
  const key = `${ref.type}:${ref.id}`;
  const base = { key, type: ref.type, typeLabel };

  if (!ref.id) {
    return { ...base, label: 'Reference without an id' };
  }

  switch (ref.type) {
    case 'source': {
      const source = index.sources.get(ref.id);
      if (!source) return { ...base, label: `Source ${shortId(ref.id)}` };
      const status = sourceVerificationMeta(source.verification_status);
      return {
        ...base,
        label: source.title,
        meta: source.publication_year ? String(source.publication_year) : undefined,
        statusLabel: status.label,
        statusTone: status.tone,
      };
    }
    case 'claim': {
      const claim = index.claims.get(ref.id);
      if (!claim) return { ...base, label: `Claim ${shortId(ref.id)}` };
      const status = claimSupportMeta(claim.support_status);
      return {
        ...base,
        label: claim.statement,
        meta: claimTypeMeta(claim.claim_type).label,
        statusLabel: status.label,
        statusTone: status.tone,
      };
    }
    case 'hypothesis': {
      const hypothesis = index.hypotheses.get(ref.id);
      if (!hypothesis) return { ...base, label: `Hypothesis ${shortId(ref.id)}` };
      const status = hypothesisStatusMeta(hypothesis.status);
      return {
        ...base,
        label: hypothesis.statement,
        statusLabel: status.label,
        statusTone: status.tone,
      };
    }
    case 'experiment': {
      const experiment = index.experiments.get(ref.id);
      if (!experiment) return { ...base, label: `Experiment ${shortId(ref.id)}` };
      const status = experimentStatusMeta(experiment.status);
      return {
        ...base,
        label: experiment.title,
        meta: experimentTypeLabel(experiment.experiment_type),
        statusLabel: status.label,
        statusTone: status.tone,
      };
    }
    case 'audit':
    case 'audit_record': {
      const audit = index.audits.get(ref.id);
      if (!audit) return { ...base, label: `Audit ${shortId(ref.id)}` };
      const status = auditStatusMeta(audit.status);
      return {
        ...base,
        label: `${humanizeToken(audit.auditType)} audit`,
        statusLabel: status.label,
        statusTone: status.tone,
      };
    }
    case 'experiment_run':
    case 'run':
      return { ...base, label: `Run ${shortId(ref.id)}` };
    case 'dataset':
      return { ...base, label: `Dataset ${shortId(ref.id)}` };
    default:
      return { ...base, label: `${typeLabel} ${shortId(ref.id)}` };
  }
}
