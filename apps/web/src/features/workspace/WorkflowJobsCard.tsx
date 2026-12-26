import { Cpu, Info } from 'lucide-react';
import { useMemo, useState } from 'react';

import { StatusChip } from '@/components/common/badges';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { Skeleton } from '@/components/ui/Skeleton';
import { useResearchJobs } from '@/hooks/queries';
import { cn } from '@/lib/cn';
import {
  formatDateTime,
  formatNumber,
  formatRelativeTime,
  pluralize,
  truncate,
} from '@/lib/format';
import { isActiveJobStatus, jobStatusMeta, workflowPhaseLabel } from '@/lib/status';
import type { ResearchStatus, WorkflowJobRead } from '@/types/api';

const JOB_FETCH_LIMIT = 100;
const COLLAPSED_JOBS = 4;

interface WorkflowJobsCardProps {
  researchId: string;
  researchStatus: ResearchStatus | string;
}

function emptyDescription(researchStatus: string): string {
  switch (researchStatus) {
    case 'DRAFT':
      return 'Starting the research queues the first workflow job. It appears here with its queue and worker state.';
    case 'PAUSED':
      return 'Resume the research to queue a continuation job. Earlier jobs remain listed here.';
    case 'COMPLETED':
    case 'CANCELLED':
      return 'The research is terminal, so no further jobs are queued.';
    default:
      return 'Jobs appear when the research is started, resumed, or continued after review.';
  }
}

/**
 * Compact durable job queue / worker status for one research.
 *
 * Reads `GET /research/{id}/jobs` (WorkflowJobRead): phase, status, attempts,
 * worker, lease, availability, and last error. Queued and running jobs are
 * listed first, then finished jobs, newest first within each group. The query
 * polls every 2 s while any job is active and stops when all known jobs are
 * terminal; live job events also refresh it through SSE-driven invalidation.
 */
export function WorkflowJobsCard({ researchId, researchStatus }: WorkflowJobsCardProps) {
  const [showAll, setShowAll] = useState(false);
  const jobsQuery = useResearchJobs(researchId, { limit: JOB_FETCH_LIMIT, offset: 0 });
  const jobs = useMemo(() => jobsQuery.data?.items ?? [], [jobsQuery.data]);

  // Stable sort: active jobs first, preserving the server's newest-first order.
  const orderedJobs = useMemo(() => {
    const rank = (job: WorkflowJobRead) => (isActiveJobStatus(job.status) ? 0 : 1);
    return [...jobs].sort((a, b) => rank(a) - rank(b));
  }, [jobs]);

  const activeJobs = orderedJobs.filter((job) => isActiveJobStatus(job.status));
  const queuedCount = jobs.filter((job) => job.status === 'QUEUED').length;
  const runningCount = jobs.filter((job) => job.status === 'RUNNING').length;
  const failedCount = jobs.filter((job) => job.status === 'FAILED').length;
  const visibleJobs = showAll ? orderedJobs : orderedJobs.slice(0, COLLAPSED_JOBS);

  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <div>
          <CardTitle>Workflow jobs</CardTitle>
          <CardDescription>
            Durable queue state. Jobs are claimed by a worker; a queued job waits for one.
          </CardDescription>
        </div>
        <Cpu aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
      </CardHeader>
      <CardContent className="pt-4">
        {jobsQuery.isPending ? (
          <div role="status" aria-live="polite" className="space-y-2.5">
            <span className="sr-only">Loading workflow jobs…</span>
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : jobsQuery.isError ? (
          <FeatureUnavailable
            compact
            feature="Workflow jobs"
            error={jobsQuery.error}
            onRetry={() => void jobsQuery.refetch()}
            description="The connected API does not expose durable job state yet. Workflow progress and the event timeline are still available."
          />
        ) : jobs.length === 0 ? (
          <EmptyState
            compact
            icon={Cpu}
            title="No durable jobs yet"
            description={emptyDescription(String(researchStatus))}
          />
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {queuedCount > 0 ? (
                <Badge tone="info" dot>
                  {queuedCount} queued
                </Badge>
              ) : null}
              {runningCount > 0 ? (
                <Badge tone="accent" dot pulse>
                  {runningCount} running
                </Badge>
              ) : null}
              {failedCount > 0 ? (
                <Badge tone="danger" dot>
                  {failedCount} failed
                </Badge>
              ) : null}
              {activeJobs.length === 0 ? (
                <span className="text-[11.5px] text-muted">No active jobs</span>
              ) : null}
              <span className="meta-mono ml-auto shrink-0">
                {formatNumber(jobsQuery.data?.total ?? jobs.length)}{' '}
                {pluralize(jobsQuery.data?.total ?? jobs.length, 'job')}
              </span>
            </div>

            <ul className="space-y-2">
              {visibleJobs.map((job) => (
                <JobItem key={job.id} job={job} />
              ))}
            </ul>

            {orderedJobs.length > COLLAPSED_JOBS ? (
              <Button variant="ghost" size="sm" onClick={() => setShowAll((current) => !current)}>
                {showAll
                  ? 'Show fewer jobs'
                  : `Show all ${orderedJobs.length} ${pluralize(orderedJobs.length, 'job')}`}
              </Button>
            ) : null}

            {jobsQuery.data && jobsQuery.data.total > jobs.length ? (
              <p className="text-[11px] leading-5 text-muted">
                Showing the {jobs.length} most recent jobs of {formatNumber(jobsQuery.data.total)}.
              </p>
            ) : null}

            {queuedCount > 0 ? (
              <p className="flex items-start gap-2 rounded-lg border border-line bg-surface-subtle/50 px-3 py-2.5 text-[11.5px] leading-5 text-muted">
                <Info aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                <span>
                  A queued job is waiting for a worker to claim it. The API can run an inline worker, or a
                  dedicated <code className="font-mono text-[11px]">orion-worker</code> process can be
                  started. If a job stays queued while the research is running, check the worker.
                </span>
              </p>
            ) : null}

            <p className="text-[11px] leading-5 text-muted">
              Attempts are counted per claim; a failed job is retried up to its maximum. A running job
              holds a lease on a worker and is reclaimed if the lease expires.
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function JobItem({ job }: { job: WorkflowJobRead }) {
  const active = isActiveJobStatus(job.status);
  return (
    <li
      className={cn(
        'rounded-lg border px-3.5 py-3',
        active ? 'border-accent/25 bg-accent-soft/20' : 'border-line bg-surface-subtle/40',
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <StatusChip meta={jobStatusMeta(job.status)} />
        <span className="text-[12.5px] font-medium leading-5 text-ink">
          {workflowPhaseLabel(job.phase)}
        </span>
        <span
          className="meta-mono ml-auto shrink-0"
          title={`Attempt ${job.attempts} of ${job.max_attempts} used`}
        >
          attempt {job.attempts}/{job.max_attempts}
        </span>
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] leading-5 text-muted">
        {job.worker_id ? (
          <span title={job.worker_id}>
            worker <span className="font-mono">{truncate(job.worker_id, 24)}</span>
          </span>
        ) : (
          <span>{job.status === 'QUEUED' ? 'Waiting for a worker' : 'No worker recorded'}</span>
        )}
        <span title={formatDateTime(job.created_at)}>created {formatRelativeTime(job.created_at)}</span>
        {job.started_at ? (
          <span title={formatDateTime(job.started_at)}>started {formatRelativeTime(job.started_at)}</span>
        ) : null}
        {job.completed_at ? (
          <span title={formatDateTime(job.completed_at)}>
            finished {formatRelativeTime(job.completed_at)}
          </span>
        ) : null}
        {job.status === 'RUNNING' && job.lease_expires_at ? (
          <span
            title={`Lease ends ${formatDateTime(job.lease_expires_at)}. A running worker renews its lease; an expired lease may be reclaimed by another worker.`}
          >
            lease ends {formatRelativeTime(job.lease_expires_at)}
          </span>
        ) : null}
      </div>
      {job.last_error ? (
        <p className="mt-1.5 break-words text-[12px] leading-5 text-danger">
          <span className="font-medium">Last error:</span> {job.last_error}
        </p>
      ) : null}
    </li>
  );
}
