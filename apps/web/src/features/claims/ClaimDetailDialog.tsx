import { useMutation, useQueryClient } from '@tanstack/react-query';
import { BookOpen, Check, Info, RefreshCw, X } from 'lucide-react';
import { useState } from 'react';

import {
  CitationVerificationChip,
  ClaimOriginBadge,
  ClaimSupportChip,
  ClaimTypeChip,
  EvidenceDirectionChip,
  SourceVerificationChip,
  SupportReviewStatusChip,
  SupportVerdictChip,
  VerificationMethodChip,
} from '@/components/common/badges';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { Skeleton, SkeletonText } from '@/components/ui/Skeleton';
import { Textarea } from '@/components/ui/Textarea';
import { useClaim, useSupportAssessments } from '@/hooks/queries';
import { useToast } from '@/hooks/useToast';
import { cn } from '@/lib/cn';
import {
  formatDateTime,
  formatRelativeTime,
  humanizeToken,
  pluralize,
  truncate,
} from '@/lib/format';
import { qk } from '@/services/queryKeys';
import { reviewSupportAssessment, verifyClaimEvidence } from '@/services/endpoints';
import type { ClaimDetail, SupportAssessmentRead } from '@/types/api';

type ReviewDecision = 'ACCEPT' | 'REJECT';

interface ClaimDetailDialogProps {
  claimId: string | null;
  onClose: () => void;
}

function shortId(id: string | null | undefined): string {
  if (!id) return '—';
  return id.length > 10 ? `${id.slice(0, 8)}…` : id;
}

function confidencePercent(confidence: number | null): number | null {
  if (typeof confidence !== 'number' || !Number.isFinite(confidence)) return null;
  return Math.round(Math.max(0, Math.min(1, confidence)) * 100);
}

interface AssessmentCardProps {
  assessment: SupportAssessmentRead;
  claim: ClaimDetail;
  reviewPending: boolean;
  onReview: (assessment: SupportAssessmentRead, decision: ReviewDecision) => void;
}

/**
 * One source-level support assessment. PROPOSED items are model proposals and
 * carry an explicit advisory notice; ACCEPTED/REJECTED reflect human review;
 * SUPERSEDED is kept only as history.
 */
function AssessmentCard({ assessment, claim, reviewPending, onReview }: AssessmentCardProps) {
  const proposed = assessment.review_status === 'PROPOSED';
  const percent = confidencePercent(assessment.confidence);
  const citation = claim.citations.find(
    (item) =>
      item.id === assessment.citation_id ||
      (assessment.source_id !== null && item.source_id === assessment.source_id),
  );
  const sourceLabel = citation?.source_title ?? null;

  return (
    <li
      className={cn(
        'rounded-lg border px-3.5 py-3',
        proposed
          ? 'border-warning/30 bg-warning-soft/30'
          : 'border-line bg-surface-subtle/40',
      )}
    >
      <div className="flex flex-wrap items-center gap-1.5">
        <SupportVerdictChip verdict={assessment.verdict} />
        <SupportReviewStatusChip status={assessment.review_status} />
        <VerificationMethodChip method={assessment.verification_method} />
        {percent !== null ? (
          <span
            className="meta-mono"
            title={`Model-reported confidence ${assessment.confidence}`}
          >
            confidence {percent}%
          </span>
        ) : null}
        <span
          className="meta-mono ml-auto shrink-0"
          title={formatDateTime(assessment.created_at)}
        >
          {formatRelativeTime(assessment.created_at)}
        </span>
      </div>

      {proposed ? (
        <p className="mt-1.5 flex items-start gap-1.5 text-[11.5px] leading-5 text-warning">
          <Info aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          Advisory model proposal — not a verified finding. Accept or reject it as a human reviewer.
        </p>
      ) : null}

      <p className="mt-2 whitespace-pre-line text-[13px] leading-5 text-ink-soft">
        {assessment.rationale}
      </p>

      {assessment.excerpt ? (
        <blockquote className="mt-2 border-l-2 border-line-strong pl-3">
          <p className="text-[12.5px] italic leading-5 text-ink-soft">“{assessment.excerpt}”</p>
          <p
            className={cn(
              'mt-1 text-[11px] leading-5',
              assessment.excerpt_verified === false ? 'text-warning' : 'text-muted',
            )}
          >
            {assessment.excerpt_verified === true
              ? 'Quote verified verbatim in the supplied source text.'
              : assessment.excerpt_verified === false
                ? 'Not verified as a verbatim quote in the supplied source text — treat with caution.'
                : 'Verbatim quote verification was not recorded.'}
          </p>
        </blockquote>
      ) : (
        <p className="mt-1.5 text-[11px] leading-5 text-muted">
          No supporting excerpt was provided.
        </p>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] leading-5 text-muted">
        <span>
          Source: {sourceLabel ? truncate(sourceLabel, 90) : `not matched (${shortId(assessment.source_id)})`}
        </span>
        {assessment.provider ? (
          <span>
            Provider: <span className="text-ink-soft">{humanizeToken(assessment.provider)}</span>
          </span>
        ) : null}
        {assessment.model_id ? (
          <span className="font-mono text-ink-soft">{assessment.model_id}</span>
        ) : null}
        {assessment.agent_run_id ? (
          <span title={assessment.agent_run_id}>Agent run {shortId(assessment.agent_run_id)}</span>
        ) : null}
      </div>

      {assessment.review_status !== 'PROPOSED' ? (
        <div className="mt-2.5 rounded-lg border border-line bg-surface px-3 py-2.5 text-[11.5px] leading-5 text-ink-soft">
          {assessment.review_status === 'SUPERSEDED' ? (
            <p>
              Superseded by a newer evidence-verification run. Earlier review history is kept for
              inspection; it no longer represents the current proposal.
            </p>
          ) : (
            <>
              <p>
                {assessment.review_status === 'ACCEPTED' ? 'Accepted' : 'Rejected'} in human review
                {assessment.reviewed_at
                  ? ` ${formatRelativeTime(assessment.reviewed_at)}`
                  : ''}
                {assessment.reviewer_id ? ` · reviewer ${shortId(assessment.reviewer_id)}` : ''}.
                {assessment.review_status === 'ACCEPTED'
                  ? ' This records a review decision only; it does not change the claim’s support status or turn the proposal into verified evidence.'
                  : ''}
              </p>
              {assessment.review_note ? (
                <p className="mt-1 text-muted">
                  <span className="font-medium text-ink-soft">Review note:</span>{' '}
                  {assessment.review_note}
                </p>
              ) : null}
            </>
          )}
        </div>
      ) : null}

      {proposed ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button
            variant="primary"
            size="sm"
            leftIcon={<Check />}
            disabled={reviewPending}
            onClick={() => onReview(assessment, 'ACCEPT')}
            aria-label={`Accept proposed support assessment (${humanizeToken(assessment.verdict)})`}
          >
            Accept
          </Button>
          <Button
            variant="secondary"
            size="sm"
            className="text-danger hover:border-danger/40 hover:bg-danger-soft hover:text-danger"
            leftIcon={<X />}
            disabled={reviewPending}
            onClick={() => onReview(assessment, 'REJECT')}
            aria-label={`Reject proposed support assessment (${humanizeToken(assessment.verdict)})`}
          >
            Reject
          </Button>
          <span className="text-[11px] leading-5 text-muted">
            A review is recorded separately from claim support.
          </span>
        </div>
      ) : null}
    </li>
  );
}

/**
 * Claim inspector with Evidence Verification 2.0.
 *
 * Shows the claim, its citations and evidence records, and the source-level
 * support assessments produced by the EVIDENCE_VERIFIER agent. PROPOSED
 * assessments are clearly marked advisory; a human can accept or reject each
 * one (with an optional note). Accepting a proposal never rewrites the claim's
 * support status — the API keeps assessments as a separate review record.
 */
export function ClaimDetailDialog({ claimId, onClose }: ClaimDetailDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const claimQuery = useClaim(claimId, Boolean(claimId));
  const claim = claimQuery.data;

  const [includeSuperseded, setIncludeSuperseded] = useState(false);
  const [reviewTarget, setReviewTarget] = useState<{
    assessment: SupportAssessmentRead;
    decision: ReviewDecision;
  } | null>(null);
  const [reviewNote, setReviewNote] = useState('');

  const assessmentsQuery = useSupportAssessments(claimId, {
    includeSuperseded,
    limit: 100,
    offset: 0,
  });
  const assessments = assessmentsQuery.data?.items ?? [];
  const researchId = claim?.research_id ?? null;

  const invalidateClaim = () => {
    if (!claimId) return;
    void queryClient.invalidateQueries({ queryKey: qk.claim(claimId) });
    void queryClient.invalidateQueries({ queryKey: qk.supportAssessments(claimId) });
    if (researchId) {
      void queryClient.invalidateQueries({ queryKey: ['research-events', researchId] });
    }
  };

  const verifyMutation = useMutation({
    mutationFn: () => verifyClaimEvidence(claimId as string),
    onSuccess: (result) => {
      invalidateClaim();
      const supports = result.assessments.filter((item) => item.verdict === 'SUPPORTS').length;
      const contradicts = result.assessments.filter((item) => item.verdict === 'CONTRADICTS').length;
      const inconclusive = result.assessments.filter((item) => item.verdict === 'INCONCLUSIVE').length;
      toast.success(
        'Evidence verification complete',
        `${result.assessments.length} proposed ${pluralize(result.assessments.length, 'assessment')} stored: ${supports} support, ${contradicts} contradict, ${inconclusive} inconclusive. Review them below.`,
      );
    },
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      assessmentId,
      decision,
      note,
    }: {
      assessmentId: string;
      decision: ReviewDecision;
      note: string;
    }) =>
      reviewSupportAssessment(assessmentId, {
        decision,
        note: note.trim() ? note.trim() : null,
      }),
    onSuccess: (_updated, variables) => {
      invalidateClaim();
      setReviewTarget(null);
      setReviewNote('');
      toast.success(
        variables.decision === 'ACCEPT' ? 'Assessment accepted' : 'Assessment rejected',
        'Your review is recorded separately. The claim’s support status is unchanged.',
      );
    },
  });

  const closeReview = () => {
    if (reviewMutation.isPending) return;
    setReviewTarget(null);
    setReviewNote('');
    reviewMutation.reset();
  };

  const openReview = (assessment: SupportAssessmentRead, decision: ReviewDecision) => {
    reviewMutation.reset();
    setReviewNote('');
    setReviewTarget({ assessment, decision });
  };

  const confirmReview = () => {
    if (!reviewTarget) return;
    reviewMutation.mutate({
      assessmentId: reviewTarget.assessment.id,
      decision: reviewTarget.decision,
      note: reviewNote,
    });
  };

  return (
    <>
      <Dialog
        open={Boolean(claimId)}
        onClose={onClose}
        title="Claim & evidence"
        description="Support status, citations, evidence records, and advisory source-support assessments."
        size="xl"
        footer={
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        }
      >
        {claimQuery.isPending && claimId ? (
          <div role="status" aria-live="polite" className="space-y-4">
            <span className="sr-only">Loading claim…</span>
            <Skeleton className="h-5 w-3/4" />
            <Skeleton className="h-5 w-40" />
            <Skeleton className="h-28 w-full" />
            <SkeletonText lines={3} />
          </div>
        ) : claimQuery.isError ? (
          <ErrorState error={claimQuery.error} onRetry={() => void claimQuery.refetch()} />
        ) : claim ? (
          <div className="space-y-6">
            {/* Claim */}
            <header>
              <p className="eyebrow">Claim</p>
              <h3 className="mt-1.5 font-serif text-lg font-semibold leading-snug tracking-tight text-ink">
                {claim.statement}
              </h3>
              <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                <ClaimTypeChip type={claim.claim_type} />
                <ClaimOriginBadge origin={claim.origin} />
                <ClaimSupportChip status={claim.support_status} />
                <span className="meta-mono">
                  {claim.citation_count} {pluralize(claim.citation_count, 'citation')} ·{' '}
                  {claim.evidence_count} {pluralize(claim.evidence_count, 'evidence record')}
                </span>
                <span className="meta-mono" title={formatDateTime(claim.updated_at)}>
                  updated {formatRelativeTime(claim.updated_at)}
                </span>
              </div>
              {claim.origin === 'MODEL_GENERATED' ? (
                <p className="mt-2.5 flex items-start gap-2 rounded-lg border border-warning/30 bg-warning-soft/60 px-3.5 py-2.5 text-[12.5px] leading-5 text-ink-soft">
                  <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                  This claim was generated by a model. Its wording is not verified; the citations,
                  support status, and assessments below show how far it is grounded.
                </p>
              ) : null}
            </header>

            {/* Evidence verification 2.0: support assessments */}
            <section
              aria-label="Support assessments"
              className="rounded-xl border border-line bg-surface-subtle/30 p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h4 className="font-serif text-base font-semibold leading-snug tracking-tight text-ink">
                    Source support assessments
                  </h4>
                  <p className="mt-1 max-w-2xl text-xs leading-5 text-muted">
                    The EVIDENCE_VERIFIER agent proposes one verdict per cited source. Proposals are
                    advisory model reviews, not verified findings. Accepting or rejecting one records a
                    human review; neither action rewrites this claim’s support status.
                  </p>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={<RefreshCw />}
                  loading={verifyMutation.isPending}
                  disabled={verifyMutation.isPending || claim.citations.length === 0}
                  title={
                    claim.citations.length === 0
                      ? 'This claim has no citations to assess.'
                      : undefined
                  }
                  onClick={() => verifyMutation.mutate()}
                >
                  {verifyMutation.isPending ? 'Verifying…' : 'Run evidence verification'}
                </Button>
              </div>

              {claim.citations.length === 0 ? (
                <p className="mt-2.5 rounded-lg border border-dashed border-line px-3.5 py-2.5 text-[12.5px] leading-5 text-muted">
                  This claim has no citations to assess. Link citations before running evidence
                  verification; a claim without citations stays unverified.
                </p>
              ) : null}

              {verifyMutation.isPending ? (
                <div
                  role="status"
                  aria-live="polite"
                  className="mt-3 flex items-start gap-2.5 rounded-lg border border-line bg-surface px-3.5 py-3 text-[12.5px] leading-5 text-ink-soft"
                >
                  <span
                    aria-hidden="true"
                    className="mt-1.5 h-2 w-2 shrink-0 animate-pulse rounded-full bg-accent"
                  />
                  <p>
                    Running evidence verification — the EVIDENCE_VERIFIER agent is assessing{' '}
                    {claim.citations.length} cited{' '}
                    {pluralize(claim.citations.length, 'source')}. This can take a while and uses the
                    workspace&apos;s default model provider (paid provider quota may be consumed if
                    paid calls are enabled). Previous PROPOSED assessments are superseded when this
                    batch is stored; accepted and rejected history is kept.
                  </p>
                </div>
              ) : null}

              {verifyMutation.isError ? (
                <ErrorState error={verifyMutation.error} compact className="mt-3" />
              ) : null}

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
                <p className="text-[12.5px] font-medium text-ink">
                  Assessments
                  {assessmentsQuery.data ? (
                    <span className="ml-1.5 font-mono text-[11px] font-normal text-muted">
                      {assessmentsQuery.data.total}
                    </span>
                  ) : null}
                </p>
                <label className="inline-flex cursor-pointer items-center gap-2 text-[11.5px] text-muted">
                  <input
                    type="checkbox"
                    checked={includeSuperseded}
                    onChange={(event) => setIncludeSuperseded(event.target.checked)}
                    className="h-4 w-4 rounded border-line-strong accent-[rgb(var(--accent))]"
                  />
                  Include superseded
                </label>
              </div>

              {assessmentsQuery.isPending ? (
                <div role="status" aria-live="polite" className="mt-2.5 space-y-2.5">
                  <span className="sr-only">Loading support assessments…</span>
                  <Skeleton className="h-24 w-full" />
                  <Skeleton className="h-24 w-full" />
                </div>
              ) : assessmentsQuery.isError ? (
                <FeatureUnavailable
                  compact
                  className="mt-2.5"
                  feature="Support assessments"
                  error={assessmentsQuery.error}
                  onRetry={() => void assessmentsQuery.refetch()}
                  description="The connected API does not expose claim support assessments yet. Citations and evidence records remain available below."
                />
              ) : assessments.length === 0 ? (
                <EmptyState
                  compact
                  icon={BookOpen}
                  title={
                    includeSuperseded ? 'No support assessments recorded' : 'No support assessments yet'
                  }
                  description={
                    claim.citations.length === 0
                      ? 'Add citations to this claim first; evidence verification assesses each cited source.'
                      : 'Run evidence verification to ask the EVIDENCE_VERIFIER agent to propose a support verdict for each cited source. Proposals are stored as PROPOSED and require your review.'
                  }
                  className="mt-2.5"
                />
              ) : (
                <>
                  <ul className="mt-2.5 space-y-2.5">
                    {assessments.map((assessment) => (
                      <AssessmentCard
                        key={assessment.id}
                        assessment={assessment}
                        claim={claim}
                        reviewPending={reviewMutation.isPending}
                        onReview={openReview}
                      />
                    ))}
                  </ul>
                  {assessmentsQuery.data && assessmentsQuery.data.total > assessments.length ? (
                    <p className="mt-2 text-[11.5px] leading-5 text-muted">
                      Showing {assessments.length} of {assessmentsQuery.data.total} assessments.
                    </p>
                  ) : null}
                </>
              )}
              <p className="mt-3 text-[11px] leading-5 text-muted">
                Model review is assistive and not independent verification. A source can support a
                claim only as far as its text warrants; check the cited source and the claim&apos;s
                support status before relying on it.
              </p>
            </section>

            {/* Citations */}
            <section aria-label="Citations">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="eyebrow">Citations</h4>
                <span className="meta-mono">
                  {claim.citations.length} {pluralize(claim.citations.length, 'citation')}
                </span>
              </div>
              {claim.citations.length === 0 ? (
                <p className="mt-2 rounded-lg border border-dashed border-line px-3.5 py-3 text-[13px] leading-5 text-muted">
                  No citations are linked to this claim. A claim with no citation stays unverified and
                  cannot be sent for support verification.
                </p>
              ) : (
                <ul className="mt-2.5 space-y-2">
                  {claim.citations.map((citation) => (
                    <li
                      key={citation.id}
                      className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                    >
                      <p className="text-[13px] font-medium leading-5 text-ink">
                        {citation.source_title}
                      </p>
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <SourceVerificationChip status={citation.source_verification_status} />
                        <CitationVerificationChip status={citation.verification_status} />
                        {citation.verification_method ? (
                          <VerificationMethodChip method={citation.verification_method} />
                        ) : null}
                      </div>
                      {citation.quoted_text ? (
                        <blockquote className="mt-2 border-l-2 border-line-strong pl-3 text-[12.5px] italic leading-5 text-ink-soft">
                          “{citation.quoted_text}”
                        </blockquote>
                      ) : null}
                      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] leading-5 text-muted">
                        <span>Locator: {citation.locator ?? 'not specified'}</span>
                        <span>
                          Verified:{' '}
                          {citation.verified_at ? formatDateTime(citation.verified_at) : 'not yet'}
                        </span>
                        <span title={formatDateTime(citation.created_at)}>
                          Linked {formatRelativeTime(citation.created_at)}
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* Evidence records */}
            <section aria-label="Evidence records">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="eyebrow">Evidence records</h4>
                <span className="meta-mono">
                  {claim.evidence.length} {pluralize(claim.evidence.length, 'record')}
                </span>
              </div>
              {claim.evidence.length === 0 ? (
                <p className="mt-2 rounded-lg border border-dashed border-line px-3.5 py-3 text-[13px] leading-5 text-muted">
                  No evidence records are linked to this claim yet. A citation alone means
                  &ldquo;evidence linked&rdquo;, not &ldquo;supported&rdquo;.
                </p>
              ) : (
                <ul className="mt-2.5 space-y-2">
                  {claim.evidence.map((evidence) => {
                    const links = [
                      evidence.source_id ? `source ${shortId(evidence.source_id)}` : null,
                      evidence.citation_id ? `citation ${shortId(evidence.citation_id)}` : null,
                      evidence.experiment_run_id
                        ? `run ${shortId(evidence.experiment_run_id)}`
                        : null,
                    ].filter((value): value is string => value !== null);
                    return (
                      <li
                        key={evidence.id}
                        className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                      >
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[13px] font-medium text-ink">
                            {humanizeToken(evidence.evidence_type)}
                          </span>
                          <EvidenceDirectionChip direction={evidence.direction} />
                          <VerificationMethodChip method={evidence.verification_method} />
                          <span
                            className="meta-mono ml-auto shrink-0"
                            title={formatDateTime(evidence.created_at)}
                          >
                            {formatRelativeTime(evidence.created_at)}
                          </span>
                        </div>
                        {evidence.excerpt ? (
                          <p className="mt-2 whitespace-pre-line text-[12.5px] leading-5 text-ink-soft">
                            {evidence.excerpt}
                          </p>
                        ) : null}
                        <p className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] leading-5 text-muted">
                          <span>Links:</span>
                          {links.length > 0 ? (
                            links.map((link) => (
                              <span key={link} className="font-mono text-[10.5px]">
                                {link}
                              </span>
                            ))
                          ) : (
                            <span>none recorded</span>
                          )}
                        </p>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-line pt-3 text-[11px] leading-5 text-muted">
              <span className="font-mono" title={claim.id}>
                Claim {shortId(claim.id)}
              </span>
              {claim.hypothesis_id ? (
                <span className="font-mono" title={claim.hypothesis_id}>
                  Hypothesis {shortId(claim.hypothesis_id)}
                </span>
              ) : null}
              <span>Created {formatDateTime(claim.created_at)}</span>
            </div>
          </div>
        ) : (
          <p className="text-sm text-muted">Select a claim to inspect its evidence.</p>
        )}
      </Dialog>

      {/* Human review of one proposed assessment. Rendered as a sibling so the
          nested modal has its own focus trap and close handling. */}
      <Dialog
        open={reviewTarget !== null}
        onClose={closeReview}
        preventClose={reviewMutation.isPending}
        title={
          reviewTarget?.decision === 'ACCEPT'
            ? 'Accept support assessment'
            : 'Reject support assessment'
        }
        description={
          reviewTarget
            ? `Advisory model proposal — verdict: ${humanizeToken(reviewTarget.assessment.verdict)}`
            : undefined
        }
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={closeReview} disabled={reviewMutation.isPending}>
              Cancel
            </Button>
            <Button
              variant={reviewTarget?.decision === 'REJECT' ? 'danger' : 'primary'}
              loading={reviewMutation.isPending}
              onClick={confirmReview}
            >
              {reviewTarget?.decision === 'REJECT' ? 'Reject assessment' : 'Accept assessment'}
            </Button>
          </>
        }
      >
        {reviewMutation.isError ? (
          <ErrorState error={reviewMutation.error} compact />
        ) : null}
        <p className="text-sm leading-6 text-ink-soft">
          This records your {reviewTarget?.decision === 'REJECT' ? 'rejection' : 'acceptance'} of a
          model-proposed support assessment. The review is stored separately and does not
          automatically change the claim&apos;s support status, nor does it turn the proposal into
          independently verified evidence.
        </p>
        <Textarea
          label="Review note"
          optional
          value={reviewNote}
          onChange={(event) => setReviewNote(event.target.value)}
          placeholder="Why are you accepting or rejecting this proposal?"
          rows={3}
          maxLength={2000}
          hint={`${reviewNote.trim().length.toLocaleString()} / 2,000 characters. Stored with the assessment as the review note.`}
          containerClassName="mt-4"
        />
      </Dialog>
    </>
  );
}
