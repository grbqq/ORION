import { useMutation, useQueryClient } from '@tanstack/react-query';
import { FastForward, FileText, FlaskConical, Pause, Play, RotateCcw, Square } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';

import { ResearchStatusChip, StageChip } from '@/components/common/badges';
import { LiveStatusChip } from '@/components/common/LiveStatusChip';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { Button, buttonClass } from '@/components/ui/Button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card';
import { Dialog } from '@/components/ui/Dialog';
import { ErrorState } from '@/components/ui/ErrorState';
import { invalidateResearchQueries } from '@/hooks/queries';
import { useToast } from '@/hooks/useToast';
import { cn } from '@/lib/cn';
import { isEndpointUnavailable } from '@/lib/errors';
import { formatDateTime, formatRelativeTime, pluralize } from '@/lib/format';
import type { LiveFeedSummary } from '@/lib/liveStream';
import { researchActionFlags, type ResearchAction } from '@/lib/status';
import { sendResearchAction } from '@/services/endpoints';
import { qk } from '@/services/queryKeys';
import type { ResearchRead } from '@/types/api';

interface WorkflowStatusCardProps {
  research: ResearchRead;
  /** Experiments still in PROPOSED status, or null while unknown/failed. */
  proposedExperimentCount: number | null;
  /** True once the experiments query resolved successfully. */
  experimentsKnown: boolean;
  /** State of the live SSE feed for this research (used for visible connection state). */
  feed: LiveFeedSummary;
}

function feedNoteFor(feed: LiveFeedSummary): string | null {
  switch (feed.status) {
    case 'connecting':
      return 'Opening the live event stream…';
    case 'live':
      return feed.lastEventAt
        ? `Live stream connected — last event ${formatRelativeTime(feed.lastEventAt)}. Progress events update this workspace immediately; polling stays on as a fallback.`
        : 'Live stream connected — waiting for the next event. Progress events update this workspace immediately; polling stays on as a fallback.';
    case 'reconnecting':
      return `Live stream dropped — reconnecting (attempt ${feed.attempts || 1}). Polling keeps this workspace current meanwhile.`;
    case 'fallback':
      return feed.retrying
        ? `Live stream unavailable — using polling fallback while retrying${feed.attempts ? ` (attempt ${feed.attempts})` : ''}.`
        : 'Live stream unavailable — using polling fallback.';
    case 'ended':
      return 'Live stream closed: the research reached a terminal state.';
    default:
      return null;
  }
}

const ACTION_LABELS: Record<ResearchAction, string> = {
  start: 'Start workflow',
  pause: 'Pause',
  resume: 'Resume',
  cancel: 'Cancel research',
  continue: 'Continue workflow',
};

const ACTION_PENDING_LABELS: Record<ResearchAction, string> = {
  start: 'Starting…',
  pause: 'Pausing…',
  resume: 'Resuming…',
  cancel: 'Cancelling…',
  continue: 'Continuing…',
};

const ACTION_TOASTS: Record<ResearchAction, { title: string; description: string }> = {
  start: {
    title: 'Workflow accepted',
    description: 'Background work is scheduled. This panel will refresh as the status changes.',
  },
  pause: {
    title: 'Pause requested',
    description: 'ORION will stop at the next safe checkpoint.',
  },
  resume: {
    title: 'Resume requested',
    description: 'The workflow will continue from the last completed stage.',
  },
  cancel: {
    title: 'Cancellation requested',
    description: 'Background work will stop and the research will become read-only.',
  },
  continue: {
    title: 'Continuation accepted',
    description: 'ORION will execute the approved experiments and carry the research forward.',
  },
};

/**
 * Confirmation copy for the three consequential actions. Mirrors the API's
 * transition rules: /start accepts DRAFT, PLANNED, and FAILED; /continue is
 * only valid from REVIEWING; /cancel is valid for every non-terminal status.
 */
function confirmCopyFor(
  action: ResearchAction,
  status: ResearchRead['status'],
): { title: string; body: string; cta: string } | undefined {
  if (action === 'start') {
    if (status === 'FAILED') {
      return {
        title: 'Retry this workflow?',
        body: 'ORION will retry from the stage where the workflow stopped. That may repeat provider calls. It pauses at the review gate before any experiment executes, and may use your configured model provider and its quota.',
        cta: 'Retry workflow',
      };
    }
    if (status === 'PLANNED') {
      return {
        title: 'Start this planned workflow?',
        body: 'ORION will run the workflow in the background from its current stage. It pauses at the review gate before any experiment executes, and may use your configured model provider and its quota.',
        cta: 'Start workflow',
      };
    }
    return {
      title: 'Start this research workflow?',
      body: 'ORION will run literature search, source analysis, hypothesis generation, and experiment design in the background. It pauses at the review gate before any experiment executes, and may use your configured model provider and its quota.',
      cta: 'Start workflow',
    };
  }
  if (action === 'continue') {
    return {
      title: 'Continue the workflow?',
      body: 'With experiments reviewed, ORION runs approved experiments, evaluates results, audits the evidence, and drafts a report. This may use your configured model provider and can take a while. You can pause or cancel from the workspace.',
      cta: 'Continue workflow',
    };
  }
  if (action === 'cancel') {
    return {
      title: 'Cancel this research?',
      body: 'If the workflow is running, ORION stops it at the next safe checkpoint. Cancelled research is read-only and cannot be resumed. Existing sources, hypotheses, experiments, runs, and reports are kept.',
      cta: 'Cancel research',
    };
  }
  return undefined;
}

function narrativeFor(research: ResearchRead): string {
  switch (research.status) {
    case 'DRAFT':
      return 'Not started. Starting the workflow runs literature search, hypothesis generation, and experiment design in the background, then pauses for your review before any experiment executes.';
    case 'PLANNED':
      return 'Queued. ORION accepted the request and will begin as soon as the worker picks it up. This panel refreshes automatically.';
    case 'RUNNING':
      return 'Running in the background. Tasks and the event timeline refresh as stages complete.';
    case 'REVIEWING':
      return 'Waiting on you. Review the proposed experiments, approve or reject each one, then continue the workflow.';
    case 'PAUSED':
      return research.pause_requested
        ? 'A pause was requested; ORION will stop at the next safe checkpoint.'
        : 'Paused. Resume to continue from the last completed stage.';
    case 'COMPLETED':
      return 'Complete. Read the report and audit findings, and inspect experiment metrics for the evidence behind each conclusion.';
    case 'FAILED':
      return 'The workflow stopped with an error. Retry it from the current stage with “Retry workflow”, or cancel the research.';
    case 'CANCELLED':
      return 'Cancelled. This research is read-only; existing sources, hypotheses, and results are kept.';
    default:
      return '';
  }
}

/**
 * Lifecycle controls for a research investigation.
 *
 * - Start / Continue / Cancel ask for confirmation; Pause / Resume act directly.
 * - A 409 from the API is shown with its specific guidance (for example
 *   `pending_experiment_review`); a 404/405 marks the lifecycle endpoints as
 *   not available on this API version and keeps the rest of the workspace usable.
 * - While REVIEWING with proposed experiments, Continue is disabled client-side
 *   with an explanation (the backend enforces the same rule).
 */
export function WorkflowStatusCard({
  research,
  proposedExperimentCount,
  experimentsKnown,
  feed,
}: WorkflowStatusCardProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [confirmAction, setConfirmAction] = useState<ResearchAction | null>(null);
  const [controlsError, setControlsError] = useState<unknown>(null);
  const [actionError, setActionError] = useState<unknown>(null);

  const flags = researchActionFlags(research.status);
  const feedNote = feedNoteFor(feed);

  const mutation = useMutation({
    mutationFn: (action: ResearchAction) => sendResearchAction(research.id, action),
    onSuccess: (updated, action) => {
      queryClient.setQueryData(qk.research(research.id), updated);
      void invalidateResearchQueries(queryClient, research.id);
      const toastCopy =
        action === 'start' && research.status === 'FAILED'
          ? { title: 'Workflow retry accepted', description: 'ORION will retry from the stage where it stopped.' }
          : ACTION_TOASTS[action];
      toast.success(toastCopy.title, toastCopy.description);
      setConfirmAction(null);
      setActionError(null);
    },
    onError: (error) => {
      setConfirmAction(null);
      if (isEndpointUnavailable(error)) {
        setControlsError(error);
        setActionError(null);
      } else {
        setActionError(error);
      }
    },
  });

  const pendingAction = mutation.isPending ? mutation.variables : null;

  const reviewBlocked =
    research.status === 'REVIEWING' && proposedExperimentCount !== null && proposedExperimentCount > 0;

  const runAction = (action: ResearchAction) => {
    setActionError(null);
    if (action === 'pause' || action === 'resume') {
      mutation.mutate(action);
    } else {
      setConfirmAction(action);
    }
  };

  const confirmCopy = confirmAction ? confirmCopyFor(confirmAction, research.status) : undefined;

  return (
    <>
      <Card className="overflow-hidden">
        <CardHeader>
          <div>
            <CardTitle>Workflow status</CardTitle>
            <p className="mt-1 text-[13px] leading-5 text-muted">
              {research.updated_at ? (
                <span title={formatDateTime(research.updated_at)}>
                  Updated {formatRelativeTime(research.updated_at)}
                </span>
              ) : null}
            </p>
          </div>
          {feed.status !== 'idle' ? (
            <LiveStatusChip
              status={feed.status}
              attempts={feed.attempts}
              retrying={feed.retrying}
              lastEventAt={feed.lastEventAt}
            />
          ) : null}
        </CardHeader>

        <CardContent className="space-y-4 pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <ResearchStatusChip status={research.status} />
            <StageChip stage={research.stage} />
          </div>

          <p className="text-[13px] leading-6 text-ink-soft">{narrativeFor(research)}</p>

          {feedNote ? (
            <p className="flex items-start gap-2 text-[11.5px] leading-5 text-muted">
              <span
                aria-hidden="true"
                className={cn(
                  'mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full',
                  feed.status === 'live'
                    ? 'bg-success'
                    : feed.status === 'reconnecting' || feed.status === 'fallback'
                      ? 'bg-warning'
                      : 'bg-line-strong',
                  (feed.status === 'live' || feed.status === 'connecting' || feed.status === 'reconnecting') &&
                    'animate-pulse',
                )}
              />
              <span>{feedNote}</span>
            </p>
          ) : null}

          {research.pause_requested && research.status !== 'PAUSED' ? (
            <p className="rounded-lg border border-warning/30 bg-warning-soft/60 px-3 py-2.5 text-[12.5px] leading-5 text-ink-soft">
              Pause requested — ORION will stop at a safe checkpoint and then show the paused status.
            </p>
          ) : null}
          {research.cancel_requested && research.status !== 'CANCELLED' ? (
            <p className="rounded-lg border border-warning/30 bg-warning-soft/60 px-3 py-2.5 text-[12.5px] leading-5 text-ink-soft">
              Cancellation requested — remaining work is winding down.
            </p>
          ) : null}

          {research.status === 'REVIEWING' ? (
            <div
              className={cn(
                'rounded-lg border px-3.5 py-3 text-[13px] leading-5',
                reviewBlocked
                  ? 'border-warning/30 bg-warning-soft/60 text-ink-soft'
                  : 'border-line bg-surface-subtle text-ink-soft',
              )}
            >
              {reviewBlocked ? (
                <>
                  <p className="font-medium text-ink">
                    {proposedExperimentCount} proposed {pluralize(proposedExperimentCount ?? 0, 'experiment')} need a decision.
                  </p>
                  <p className="mt-1">
                    Approve or reject each proposed experiment before continuing. The API rejects
                    continuation with <code className="font-mono text-[11.5px]">pending_experiment_review</code>{' '}
                    while any remain.
                  </p>
                </>
              ) : experimentsKnown ? (
                <>
                  <p className="font-medium text-ink">Review gate</p>
                  <p className="mt-1">
                    Nothing is waiting for approval. Continue when you are ready for ORION to run the
                    approved experiments, evaluate them, audit the evidence, and draft the report.
                  </p>
                </>
              ) : (
                <>
                  <p className="font-medium text-ink">Review gate</p>
                  <p className="mt-1">
                    Review the proposed experiments and approve or reject each one before continuing.
                  </p>
                </>
              )}
              <Link to="/experiments" className={buttonClass({ variant: 'secondary', size: 'sm', className: 'mt-2.5' })}>
                <FlaskConical aria-hidden="true" className="h-4 w-4" />
                Open experiment center
              </Link>
            </div>
          ) : null}

          {research.error_message ? (
            <div role="alert" className="rounded-lg border border-danger/30 bg-danger-soft/60 px-3.5 py-3">
              <p className="text-[12px] font-semibold uppercase tracking-[0.1em] text-danger">Workflow error</p>
              <p className="mt-1 break-words text-[13px] leading-5 text-ink-soft">{research.error_message}</p>
            </div>
          ) : null}

          {actionError ? <ErrorState error={actionError} compact /> : null}

          {controlsError ? (
            <FeatureUnavailable
              compact
              feature="Workflow lifecycle controls"
              error={controlsError}
              onRetry={() => setControlsError(null)}
              description="The connected API does not expose /start, /pause, /resume, /cancel, or /continue yet. Status, tasks, and evidence still refresh from the read API."
            />
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              {flags.start ? (
                <Button
                  variant="primary"
                  leftIcon={<Play />}
                  loading={pendingAction === 'start'}
                  disabled={mutation.isPending}
                  onClick={() => runAction('start')}
                >
                  {pendingAction === 'start'
                    ? ACTION_PENDING_LABELS.start
                    : research.status === 'FAILED'
                      ? 'Retry workflow'
                      : ACTION_LABELS.start}
                </Button>
              ) : null}
              {flags.continue ? (
                <Button
                  variant="primary"
                  leftIcon={<FastForward />}
                  loading={pendingAction === 'continue'}
                  disabled={mutation.isPending || reviewBlocked}
                  title={
                    reviewBlocked
                      ? 'Approve or reject all proposed experiments first.'
                      : undefined
                  }
                  onClick={() => runAction('continue')}
                >
                  {pendingAction === 'continue' ? ACTION_PENDING_LABELS.continue : ACTION_LABELS.continue}
                </Button>
              ) : null}
              {flags.resume ? (
                <Button
                  variant="primary"
                  leftIcon={<RotateCcw />}
                  loading={pendingAction === 'resume'}
                  disabled={mutation.isPending}
                  onClick={() => runAction('resume')}
                >
                  {pendingAction === 'resume' ? ACTION_PENDING_LABELS.resume : ACTION_LABELS.resume}
                </Button>
              ) : null}
              {flags.pause ? (
                <Button
                  variant="secondary"
                  leftIcon={<Pause />}
                  loading={pendingAction === 'pause'}
                  disabled={mutation.isPending}
                  onClick={() => runAction('pause')}
                >
                  {pendingAction === 'pause' ? ACTION_PENDING_LABELS.pause : ACTION_LABELS.pause}
                </Button>
              ) : null}
              {flags.cancel ? (
                <Button
                  variant="secondary"
                  className="text-danger hover:border-danger/40 hover:bg-danger-soft hover:text-danger"
                  leftIcon={<Square />}
                  loading={pendingAction === 'cancel'}
                  disabled={mutation.isPending}
                  onClick={() => runAction('cancel')}
                >
                  {pendingAction === 'cancel' ? ACTION_PENDING_LABELS.cancel : ACTION_LABELS.cancel}
                </Button>
              ) : null}
            </div>
          )}

          {research.status === 'COMPLETED' ? (
            <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3.5">
              <Link to="/reports" className={buttonClass({ variant: 'secondary', size: 'sm' })}>
                <FileText aria-hidden="true" className="h-4 w-4" />
                Open reports
              </Link>
              <Link to="/experiments" className={buttonClass({ variant: 'ghost', size: 'sm' })}>
                <FlaskConical aria-hidden="true" className="h-4 w-4" />
                Experiment results
              </Link>
            </div>
          ) : null}

          {!flags.start && !flags.continue && !flags.resume && !flags.pause && !flags.cancel && research.status === 'CANCELLED' ? (
            <p className="border-t border-line pt-3.5 text-xs leading-5 text-muted">
              Cancelled research has no lifecycle actions. Sources, hypotheses, experiments, and
              reports that were created before cancellation remain available.
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Dialog
        open={confirmAction !== null && confirmCopy !== undefined}
        onClose={() => {
          if (!mutation.isPending) setConfirmAction(null);
        }}
        preventClose={mutation.isPending}
        title={confirmCopy?.title ?? 'Confirm workflow action'}
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirmAction(null)} disabled={mutation.isPending}>
              Not now
            </Button>
            <Button
              variant={confirmAction === 'cancel' ? 'danger' : 'primary'}
              loading={mutation.isPending}
              onClick={() => {
                if (confirmAction) mutation.mutate(confirmAction);
              }}
            >
              {confirmCopy?.cta ?? 'Confirm'}
            </Button>
          </>
        }
      >
        <p className="text-sm leading-6 text-ink-soft">{confirmCopy?.body}</p>
        <p className="mt-3 text-xs leading-5 text-muted">
          The API is the authority on allowed transitions. If the current state does not permit this
          action, ORION returns a 409 with a specific reason here.
        </p>
      </Dialog>
    </>
  );
}
