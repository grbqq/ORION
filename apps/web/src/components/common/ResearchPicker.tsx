import { Search } from 'lucide-react';
import { useId, useMemo, useState } from 'react';

import { ResearchStatusChip } from '@/components/common/badges';
import { cn } from '@/lib/cn';
import { formatRelativeTime } from '@/lib/format';
import type { CatalogResearch } from '@/hooks/queries';

interface ResearchPickerProps {
  researches: CatalogResearch[];
  selectedId?: string | null;
  onSelect: (researchId: string) => void;
  /** Tighter rows for the top-bar switcher popover. */
  compact?: boolean;
  autoFocusSearch?: boolean;
  /** Tailwind max-height for the scrolling list. */
  listClassName?: string;
}

/**
 * Searchable, project-grouped list of research investigations. Used by the
 * top-bar switcher, the `/research` index, and research-required empty states.
 */
export function ResearchPicker({
  researches,
  selectedId,
  onSelect,
  compact = false,
  autoFocusSearch = false,
  listClassName = 'max-h-[420px]',
}: ResearchPickerProps) {
  const inputId = useId();
  const [query, setQuery] = useState('');

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = q
      ? researches.filter(
          (research) =>
            research.title.toLowerCase().includes(q) ||
            research.question.toLowerCase().includes(q) ||
            research.project_title.toLowerCase().includes(q),
        )
      : researches;
    const byProject = new Map<string, CatalogResearch[]>();
    for (const research of filtered) {
      const list = byProject.get(research.project_title) ?? [];
      list.push(research);
      byProject.set(research.project_title, list);
    }
    return Array.from(byProject.entries()).map(([projectTitle, items]) => ({ projectTitle, items }));
  }, [researches, query]);

  return (
    <div>
      <div className="relative">
        <label htmlFor={inputId} className="sr-only">
          Filter research investigations
        </label>
        <Search
          aria-hidden="true"
          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
        />
        <input
          id={inputId}
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Filter by title, question, or project"
          autoFocus={autoFocusSearch}
          className="field-base h-9 pl-9"
          autoComplete="off"
        />
      </div>

      <div className={cn('mt-3 space-y-4 overflow-y-auto pr-1', listClassName)}>
        {groups.length === 0 ? (
          <p className="rounded-lg border border-dashed border-line px-3 py-6 text-center text-sm text-muted">
            {query.trim()
              ? `No research matches “${query.trim()}”.`
              : 'No research investigations yet.'}
          </p>
        ) : (
          groups.map((group) => (
            <div key={group.projectTitle}>
              <p className="eyebrow mb-1.5 truncate">{group.projectTitle}</p>
              <ul className="space-y-1.5">
                {group.items.map((research) => {
                  const active = research.id === selectedId;
                  return (
                    <li key={research.id}>
                      <button
                        type="button"
                        onClick={() => onSelect(research.id)}
                        aria-current={active ? 'true' : undefined}
                        className={cn(
                          'group flex w-full items-start justify-between gap-3 rounded-lg border px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50',
                          active
                            ? 'border-accent/40 bg-accent-soft/60'
                            : 'border-line bg-surface hover:border-line-strong hover:bg-surface-subtle',
                        )}
                      >
                        <span className="min-w-0 flex-1">
                          <span className="flex flex-wrap items-center gap-2">
                            <span
                              className={cn(
                                'line-clamp-2 text-sm font-medium leading-5 text-ink',
                                compact && 'line-clamp-1',
                              )}
                            >
                              {research.title}
                            </span>
                            <ResearchStatusChip status={research.status} />
                          </span>
                          {!compact ? (
                            <span className="mt-1 line-clamp-2 block text-xs leading-5 text-muted">
                              {research.question}
                            </span>
                          ) : null}
                        </span>
                        {!compact ? (
                          <span className="mt-0.5 shrink-0 whitespace-nowrap text-[11px] text-muted">
                            {formatRelativeTime(research.updated_at)}
                          </span>
                        ) : null}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
