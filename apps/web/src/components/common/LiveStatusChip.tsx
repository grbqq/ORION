import { Badge } from '@/components/ui/Badge';
import { cn } from '@/lib/cn';
import { formatRelativeTime } from '@/lib/format';
import {
  LIVE_STREAM_META,
  liveStatusLabel,
  type LiveStreamStatus,
} from '@/lib/liveStream';

interface LiveStatusChipProps {
  status: LiveStreamStatus;
  /** Consecutive reconnect attempts. */
  attempts?: number;
  /** True while a polling fallback is still retrying the stream in the background. */
  retrying?: boolean;
  lastEventAt?: string | null;
  className?: string;
}

/**
 * Visible live-feed state. The label always spells out the connection state
 * (color is never the only signal); the title explains what the state means.
 */
export function LiveStatusChip({
  status,
  attempts = 0,
  retrying = false,
  lastEventAt,
  className,
}: LiveStatusChipProps) {
  const meta = LIVE_STREAM_META[status];
  const label = liveStatusLabel(status, attempts, retrying);
  const explanation = [meta.description];
  if (status === 'reconnecting' && attempts > 0) {
    explanation.push(`Reconnect attempt ${attempts}.`);
  }
  if (status === 'fallback' && retrying) {
    explanation.push('A reconnect is being retried in the background while polling continues.');
  }
  if (lastEventAt) {
    explanation.push(`Last event received ${formatRelativeTime(lastEventAt)}.`);
  }

  return (
    <Badge
      tone={meta.tone}
      dot
      pulse={meta.pulse}
      title={explanation.join(' ')}
      className={cn('shrink-0', className)}
    >
      {label}
    </Badge>
  );
}
