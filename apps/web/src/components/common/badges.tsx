import type { ReactNode } from 'react';
import {
  AlertTriangle,
  BookOpen,
  FlaskConical,
  Layers,
  Settings,
  Sigma,
  Sparkles,
  type LucideIcon,
} from 'lucide-react';

import { Badge } from '@/components/ui/Badge';
import { humanizeToken } from '@/lib/format';
import {
  auditResultMeta,
  auditSeverityMeta,
  auditStatusMeta,
  citationVerificationLabel,
  claimOriginMeta,
  claimSupportMeta,
  claimTypeMeta,
  contentOriginMeta,
  experimentStatusMeta,
  hypothesisStatusMeta,
  projectStatusMeta,
  reportStatusMeta,
  researchStatusMeta,
  runStatusMeta,
  sourceVerificationMeta,
  stageMeta,
  supportReviewStatusMeta,
  supportVerdictMeta,
  taskStatusMeta,
  variableRoleMeta,
  verificationMethodLabel,
  verificationMethodTone,
  type StatusMeta,
  type Tone,
} from '@/lib/status';
import type {
  AuditResult,
  AuditSeverity,
  AuditStatus,
  CitationVerificationStatus,
  ClaimOrigin,
  ClaimSupportStatus,
  ClaimType,
  ContentOrigin,
  EvidenceDirection,
  ExperimentRunStatus,
  ExperimentStatus,
  HypothesisStatus,
  ProjectStatus,
  ReportStatus,
  ResearchStage,
  ResearchStatus,
  SourceVerificationStatus,
  SupportReviewStatus,
  SupportVerdict,
  TaskStatus,
  VariableRole,
} from '@/types/api';

/* --------------------------- Generic / wrappers --------------------------- */

export function StatusChip({ meta, className }: { meta: StatusMeta; className?: string }) {
  return (
    <Badge tone={meta.tone} dot pulse={meta.pulse} className={className}>
      {meta.label}
    </Badge>
  );
}

export const ProjectStatusChip = ({ status }: { status: ProjectStatus | string }) => (
  <StatusChip meta={projectStatusMeta(status)} />
);

export const ResearchStatusChip = ({ status }: { status: ResearchStatus | string }) => (
  <StatusChip meta={researchStatusMeta(status)} />
);

export function StageChip({ stage }: { stage: ResearchStage | string | null | undefined }) {
  const meta = stageMeta(stage);
  return (
    <Badge tone="outline" className="font-mono text-[10.5px] uppercase tracking-wide" title="Workflow stage">
      {meta.label}
    </Badge>
  );
}

export const TaskStatusChip = ({ status }: { status: TaskStatus | string }) => (
  <StatusChip meta={taskStatusMeta(status)} />
);

export const ClaimTypeChip = ({ type }: { type: ClaimType | string }) => (
  <StatusChip meta={claimTypeMeta(type)} />
);

export const ClaimSupportChip = ({ status }: { status: ClaimSupportStatus | string }) => (
  <StatusChip meta={claimSupportMeta(status)} />
);

/** Verdict of a source-level support assessment (advisory until reviewed). */
export const SupportVerdictChip = ({ verdict }: { verdict: SupportVerdict | string }) => (
  <StatusChip meta={supportVerdictMeta(verdict)} />
);

/**
 * Review state of a support assessment. PROPOSED is a model proposal and is
 * rendered with a dashed border so it can never be mistaken for a verified
 * finding; ACCEPTED/REJECTED reflect a human review; SUPERSEDED is history.
 */
export function SupportReviewStatusChip({ status }: { status: SupportReviewStatus | string }) {
  const meta = supportReviewStatusMeta(status);
  const title =
    status === 'PROPOSED'
      ? 'Model proposal — advisory, not verified. Accept or reject it as a human reviewer.'
      : status === 'ACCEPTED'
        ? 'Accepted in human review. This does not automatically change the claim support status.'
        : status === 'REJECTED'
          ? 'Rejected in human review.'
          : status === 'SUPERSEDED'
            ? 'Superseded by a newer evidence-verification run.'
            : undefined;
  return (
    <Badge
      tone={meta.tone}
      dot
      title={title}
      className={status === 'PROPOSED' ? 'border-dashed' : undefined}
    >
      {meta.label}
    </Badge>
  );
}

export const HypothesisStatusChip = ({ status }: { status: HypothesisStatus | string }) => (
  <StatusChip meta={hypothesisStatusMeta(status)} />
);

export const ExperimentStatusChip = ({ status }: { status: ExperimentStatus | string }) => (
  <StatusChip meta={experimentStatusMeta(status)} />
);

export const RunStatusChip = ({ status }: { status: ExperimentRunStatus | string }) => (
  <StatusChip meta={runStatusMeta(status)} />
);

export const AuditStatusChip = ({ status }: { status: AuditStatus | string }) => (
  <StatusChip meta={auditStatusMeta(status)} />
);

export const AuditResultChip = ({ result }: { result: AuditResult | string }) => (
  <StatusChip meta={auditResultMeta(result)} />
);

export const ReportStatusChip = ({ status }: { status: ReportStatus | string }) => (
  <StatusChip meta={reportStatusMeta(status)} />
);

export const VariableRoleChip = ({ role }: { role: VariableRole | string }) => (
  <StatusChip meta={variableRoleMeta(role)} />
);

const EVIDENCE_DIRECTION: Record<EvidenceDirection, StatusMeta> = {
  SUPPORTS: { label: 'Supports', tone: 'success' },
  CONTRADICTS: { label: 'Contradicts', tone: 'danger' },
  NEUTRAL: { label: 'Neutral', tone: 'neutral' },
  UNASSESSED: { label: 'Not assessed', tone: 'neutral' },
};

export const EvidenceDirectionChip = ({ direction }: { direction: EvidenceDirection | string }) => (
  <StatusChip
    meta={EVIDENCE_DIRECTION[direction as EvidenceDirection] ?? { label: humanizeToken(direction), tone: 'neutral' }}
  />
);

export function SeverityChip({ severity }: { severity: AuditSeverity | string }) {
  const meta = auditSeverityMeta(severity);
  const critical = severity === 'HIGH' || severity === 'CRITICAL';
  return (
    <Badge tone={meta.tone} icon={critical ? <AlertTriangle /> : undefined} title={`Severity: ${meta.label}`}>
      {meta.label}
    </Badge>
  );
}

/* ------------------------------ Provenance -------------------------------- */

const ORIGIN_ICONS: Record<ContentOrigin, LucideIcon> = {
  SOURCE_BASED: BookOpen,
  MODEL_GENERATED: Sparkles,
  EXPERIMENT_OBSERVED: FlaskConical,
  STATISTICAL_RESULT: Sigma,
  SYSTEM_GENERATED: Settings,
  MIXED: Layers,
};

/**
 * Content provenance chip. Model-generated content gets a dashed border and
 * warning tone so it can never be mistaken for verified evidence.
 */
export function OriginBadge({ origin, className }: { origin: ContentOrigin | string | null | undefined; className?: string }) {
  const meta = contentOriginMeta(origin);
  const Icon = ORIGIN_ICONS[origin as ContentOrigin] ?? Layers;
  const modelGenerated = origin === 'MODEL_GENERATED';
  return (
    <Badge
      tone={meta.tone}
      icon={<Icon />}
      title={meta.description || undefined}
      className={[modelGenerated ? 'border-dashed' : '', className ?? ''].join(' ').trim() || undefined}
    >
      {meta.label}
    </Badge>
  );
}

const CLAIM_ORIGIN_ICONS: Record<ClaimOrigin, LucideIcon> = {
  EXTERNAL_SOURCE: BookOpen,
  MODEL_GENERATED: Sparkles,
  EXPERIMENT_OBSERVATION: FlaskConical,
  SYSTEM: Settings,
};

export function ClaimOriginBadge({ origin, className }: { origin: ClaimOrigin | string; className?: string }) {
  const meta = claimOriginMeta(origin);
  const Icon = CLAIM_ORIGIN_ICONS[origin as ClaimOrigin] ?? Layers;
  const modelGenerated = origin === 'MODEL_GENERATED';
  return (
    <Badge
      tone={meta.tone}
      icon={<Icon />}
      title={
        modelGenerated
          ? 'Generated by a language model and not independently verified.'
          : origin === 'EXTERNAL_SOURCE'
            ? 'Derived from an external source; see citations.'
            : origin === 'EXPERIMENT_OBSERVATION'
              ? 'Observed in an ORION experiment run.'
              : 'Created by the ORION system.'
      }
      className={[modelGenerated ? 'border-dashed' : '', className ?? ''].join(' ').trim() || undefined}
    >
      {meta.label}
    </Badge>
  );
}

/* ---------------------------- Verification -------------------------------- */

export function SourceVerificationChip({ status }: { status: SourceVerificationStatus | string }) {
  const meta = sourceVerificationMeta(status);
  return (
    <Badge
      tone={meta.tone}
      dot
      title={
        status === 'METADATA_VERIFIED'
          ? 'Bibliographic metadata was checked. This is not independent verification of any claim.'
          : status === 'INVALID'
            ? 'The source metadata was found to be invalid.'
            : 'Stored as retrieved. Not independently verified.'
      }
    >
      {meta.label}
    </Badge>
  );
}

export function CitationVerificationChip({ status }: { status: CitationVerificationStatus | string }) {
  const label = citationVerificationLabel(status);
  const tone: Tone =
    status === 'METADATA_VERIFIED'
      ? 'info'
      : status === 'METADATA_MISMATCH'
        ? 'warning'
        : status === 'INVALID'
          ? 'danger'
          : 'neutral';
  return (
    <Badge tone={tone} dot title="Verification status of the citation link">
      {label}
    </Badge>
  );
}

export function VerificationMethodChip({ method }: { method: string | null | undefined }) {
  const label = verificationMethodLabel(method);
  const title =
    method === 'MODEL_REVIEW'
      ? 'A model reviewed this item. Model review is assistive and not independent verification.'
      : method === 'DETERMINISTIC'
        ? 'Checked by a deterministic program.'
        : method === 'METADATA_LOOKUP'
          ? 'Checked against external bibliographic metadata.'
          : method === 'HUMAN_REVIEW'
            ? 'Reviewed by a human.'
            : undefined;
  return (
    <Badge tone={verificationMethodTone(method)} dot title={title}>
      {label}
    </Badge>
  );
}

/* ------------------------------- Literature -------------------------------- */

const PROVIDER_LABELS: Record<string, string> = {
  openalex: 'OpenAlex',
  crossref: 'Crossref',
  semantic_scholar: 'Semantic Scholar',
  manual: 'Manual',
  unknown: 'Unknown provider',
};

export function sourceProviderLabel(provider: string | null | undefined): string {
  if (!provider) return 'Unknown provider';
  return PROVIDER_LABELS[provider] ?? humanizeToken(provider);
}

export function SourceProviderChip({ provider }: { provider: string | null | undefined }) {
  return (
    <Badge tone="outline" className="font-mono text-[10.5px]" title="Provider that supplied the bibliographic metadata">
      {sourceProviderLabel(provider)}
    </Badge>
  );
}

/** Note to place next to model-generated prose. */
export function ModelGeneratedNotice({ children }: { children?: ReactNode }) {
  return (
    <p className="flex items-start gap-1.5 text-[12px] leading-5 text-warning">
      <Sparkles aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <span>{children ?? 'Model-generated — not independently verified.'}</span>
    </p>
  );
}
