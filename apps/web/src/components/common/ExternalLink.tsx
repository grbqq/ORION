import { ArrowUpRight } from 'lucide-react';
import type { ReactNode } from 'react';

import { cn } from '@/lib/cn';
import { safeExternalUrl } from '@/lib/url';

interface ExternalLinkProps {
  href: string | null | undefined;
  children: ReactNode;
  className?: string;
  showIcon?: boolean;
  /** Visible text used only when a link is unsafe/unavailable (defaults to children). */
  title?: string;
}

/**
 * External anchor with protocol allow-listing. Missing or unsafe URLs (e.g.
 * `javascript:`) degrade to plain text; every link opens in a new tab with
 * `noopener noreferrer`.
 */
export function ExternalLink({ href, children, className, showIcon = true, title }: ExternalLinkProps) {
  const safe = safeExternalUrl(href);
  if (!safe) {
    return <span className={className}>{children}</span>;
  }
  return (
    <a
      href={safe}
      target="_blank"
      rel="noopener noreferrer"
      title={title}
      className={cn('link inline-flex items-center gap-1 break-words', className)}
    >
      {children}
      {showIcon ? <ArrowUpRight aria-hidden="true" className="h-3.5 w-3.5 shrink-0" /> : null}
    </a>
  );
}
