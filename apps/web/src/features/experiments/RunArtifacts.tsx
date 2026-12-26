import { useMutation } from '@tanstack/react-query';
import { Download, Eye, EyeOff, FileText } from 'lucide-react';
import { useState } from 'react';

import { Button } from '@/components/ui/Button';
import { ErrorState } from '@/components/ui/ErrorState';
import { Skeleton } from '@/components/ui/Skeleton';
import { useToast } from '@/hooks/useToast';
import {
  formatBytes,
  formatDateTime,
  formatRelativeTime,
  humanizeToken,
} from '@/lib/format';
import { saveBlob } from '@/services/apiClient';
import { downloadArtifact } from '@/services/endpoints';
import type { ArtifactRead } from '@/types/api';

/**
 * Shared run artifact UI: authenticated downloads, a compact artifact row, and
 * an inline viewer for text log artifacts. Logs are fetched through the
 * authenticated artifact endpoint (they are not public URLs) and only when the
 * user opens them.
 */

const MAX_INLINE_LOG_CHARS = 20_000;

const ARTIFACT_KIND_LABELS: Record<string, string> = {
  run_result: 'Run result (JSON)',
  run_log: 'Log (text)',
  predictions: 'Predictions (CSV)',
};

export function artifactKindLabel(kind: string | null | undefined): string {
  if (!kind) return 'Artifact';
  return ARTIFACT_KIND_LABELS[kind] ?? humanizeToken(kind);
}

/**
 * True for text log artifacts (kind `run_log`, `text/plain`, or a `.log` file).
 * Result JSON, prediction CSVs, and other binary artifacts are not treated as logs.
 */
export function isLogArtifact(artifact: ArtifactRead): boolean {
  const kind = (artifact.kind ?? '').toLowerCase();
  const contentType = (artifact.content_type ?? '').toLowerCase();
  const filename = (artifact.filename ?? '').toLowerCase();
  return kind.includes('log') || contentType.startsWith('text/plain') || filename.endsWith('.log');
}

export function ArtifactDownloadButton({ artifact }: { artifact: ArtifactRead }) {
  const toast = useToast();
  const mutation = useMutation({
    mutationFn: () => downloadArtifact(artifact.id),
    onSuccess: (download) => {
      saveBlob(download.blob, download.filename ?? artifact.filename);
      toast.success('Download started', artifact.filename);
    },
    onError: (error) => toast.error(error),
  });

  return (
    <Button
      variant="secondary"
      size="sm"
      loading={mutation.isPending}
      leftIcon={<Download />}
      onClick={() => mutation.mutate()}
      aria-label={`Download ${artifact.filename}`}
    >
      Download
    </Button>
  );
}

interface ArtifactRowProps {
  artifact: ArtifactRead;
  /** Optional context such as "Run #2" when artifacts from several runs are listed. */
  contextLabel?: string;
}

/** Compact artifact summary for non-log artifacts, with an authenticated download. */
export function ArtifactRow({ artifact, contextLabel }: ArtifactRowProps) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3">
      <div className="flex min-w-0 items-start gap-2.5">
        <FileText aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
        <div className="min-w-0">
          <p className="break-all text-[13px] font-medium leading-5 text-ink">{artifact.filename}</p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted">
            {contextLabel ? (
              <>
                <span>{contextLabel}</span>
                <span aria-hidden="true">·</span>
              </>
            ) : null}
            <span>{artifactKindLabel(artifact.kind)}</span>
            <span aria-hidden="true">·</span>
            <span>{formatBytes(artifact.size_bytes)}</span>
            <span aria-hidden="true">·</span>
            <span>{artifact.content_type}</span>
            <span aria-hidden="true">·</span>
            <span title={formatDateTime(artifact.created_at)}>
              {formatRelativeTime(artifact.created_at)}
            </span>
          </p>
          {artifact.sha256 ? (
            <p className="mt-0.5 break-all font-mono text-[10.5px] text-muted" title={artifact.sha256}>
              sha256: {artifact.sha256.slice(0, 25)}…
            </p>
          ) : null}
        </div>
      </div>
      <ArtifactDownloadButton artifact={artifact} />
    </div>
  );
}

interface LogArtifactBlockProps {
  artifact: ArtifactRead;
  contextLabel?: string;
}

/**
 * A text log artifact with an inline, on-demand viewer plus download. The text
 * is fetched via the authenticated artifact endpoint and truncated for display
 * if it is very long; the full file remains downloadable.
 */
export function LogArtifactBlock({ artifact, contextLabel }: LogArtifactBlockProps) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState<string | null>(null);

  const loadMutation = useMutation({
    mutationFn: async () => {
      const download = await downloadArtifact(artifact.id);
      return download.blob.text();
    },
    onSuccess: (content) => setText(content),
  });

  const toggle = () => {
    if (!open && text === null && !loadMutation.isPending) loadMutation.mutate();
    setOpen((current) => !current);
  };

  const truncated = text !== null && text.length > MAX_INLINE_LOG_CHARS;
  const preview = text === null ? null : truncated ? text.slice(0, MAX_INLINE_LOG_CHARS) : text;

  return (
    <div className="rounded-lg border border-line bg-surface-subtle/40">
      <div className="flex flex-wrap items-start justify-between gap-3 px-3.5 py-3">
        <div className="flex min-w-0 items-start gap-2.5">
          <FileText aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
          <div className="min-w-0">
            <p className="break-all text-[13px] font-medium leading-5 text-ink">{artifact.filename}</p>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted">
              {contextLabel ? (
                <>
                  <span>{contextLabel}</span>
                  <span aria-hidden="true">·</span>
                </>
              ) : null}
              <span>Log</span>
              <span aria-hidden="true">·</span>
              <span>{formatBytes(artifact.size_bytes)}</span>
              <span aria-hidden="true">·</span>
              <span title={formatDateTime(artifact.created_at)}>
                {formatRelativeTime(artifact.created_at)}
              </span>
            </p>
            {artifact.sha256 ? (
              <p className="mt-0.5 break-all font-mono text-[10.5px] text-muted" title={artifact.sha256}>
                sha256: {artifact.sha256.slice(0, 25)}…
              </p>
            ) : null}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <Button
            variant="secondary"
            size="sm"
            leftIcon={open ? <EyeOff /> : <Eye />}
            onClick={toggle}
            aria-expanded={open}
            aria-label={`${open ? 'Hide' : 'View'} log ${artifact.filename}`}
          >
            {open ? 'Hide log' : 'View log'}
          </Button>
          <ArtifactDownloadButton artifact={artifact} />
        </div>
      </div>

      {open ? (
        <div className="border-t border-line px-3.5 py-3">
          {loadMutation.isPending && text === null ? (
            <div role="status" aria-live="polite" className="space-y-2">
              <span className="sr-only">Loading log…</span>
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-5/6" />
              <Skeleton className="h-4 w-2/3" />
            </div>
          ) : loadMutation.isError && text === null ? (
            <ErrorState
              error={loadMutation.error}
              compact
              onRetry={() => loadMutation.mutate()}
            />
          ) : preview !== null ? (
            <>
              {preview.trim() ? (
                <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-line bg-surface p-3 font-mono text-[11.5px] leading-5 text-ink-soft">
                  {preview}
                </pre>
              ) : (
                <p className="text-[13px] text-muted">This log artifact is empty.</p>
              )}
              {truncated ? (
                <p className="mt-2 text-[11.5px] leading-5 text-muted">
                  Showing the first {MAX_INLINE_LOG_CHARS.toLocaleString()} characters of{' '}
                  {text?.length.toLocaleString() ?? '?'}. Download the artifact for the complete log.
                </p>
              ) : null}
            </>
          ) : null}
          <p className="mt-2 text-[11px] leading-5 text-muted">
            Fetched with your authenticated session; the log is stored as a run artifact and is not a
            public URL.
          </p>
        </div>
      ) : null}
    </div>
  );
}
