import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';

import { cn } from '@/lib/cn';
import { safeExternalUrl } from '@/lib/url';

/**
 * Report markdown renderer.
 *
 * Safety model:
 *  - `skipHtml` drops embedded HTML entirely (it is never parsed or injected),
 *  - no rehype-raw / dangerouslySetInnerHTML anywhere,
 *  - links are restricted to http(s)/mailto; external links open in a new tab,
 *  - images are converted to links and never auto-loaded (no tracking pixels).
 */
const markdownComponents: Components = {
  a({ href, children, ...props }) {
    const safe = typeof href === 'string' ? safeExternalUrl(href) : null;
    if (!safe) return <span>{children}</span>;
    const external = /^https?:/i.test(safe);
    return (
      <a
        href={safe}
        title={props.title}
        {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
      >
        {children}
      </a>
    );
  },
  img({ src, alt }) {
    const safe = typeof src === 'string' ? safeExternalUrl(src) : null;
    const label = alt || 'external image';
    if (!safe) return <span className="text-muted">[Image: {label}]</span>;
    return (
      <a href={safe} target="_blank" rel="noopener noreferrer">
        [Image: {label}]
      </a>
    );
  },
  table({ children }) {
    return (
      <div className="my-4 overflow-x-auto rounded-lg border border-line">
        <table>{children}</table>
      </div>
    );
  },
  input({ type, checked, disabled }) {
    if (type !== 'checkbox') return null;
    return (
      <input
        type="checkbox"
        checked={checked === true}
        disabled={disabled}
        readOnly
        className="mr-1.5 accent-[rgb(var(--accent))]"
      />
    );
  },
};

export function Markdown({ content, className }: { content: string; className?: string }) {
  return (
    <div className={cn('markdown', className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml components={markdownComponents}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
