import { ChevronDown, Microscope, Plus } from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';

import { ResearchStatusChip } from '@/components/common/badges';
import { ResearchPicker } from '@/components/common/ResearchPicker';
import { Button } from '@/components/ui/Button';
import { ErrorState } from '@/components/ui/ErrorState';
import { Skeleton } from '@/components/ui/Skeleton';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { cn } from '@/lib/cn';

interface ResearchSwitcherProps {
  onNewResearch: () => void;
}

/**
 * Top-bar research context. The popover lists research grouped by project with
 * a filter box. Selecting while on `/research/:id` navigates to the chosen
 * workspace; on other research-scoped pages it simply switches the context.
 */
export function ResearchSwitcher({ onNewResearch }: ResearchSwitcherProps) {
  const { selectedId, selected, catalog, selectResearch } = useResearchSelection();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) setOpen(false);
    };
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleKey);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const frame = window.requestAnimationFrame(() => {
      panelRef.current?.querySelector<HTMLInputElement>('input[type="search"]')?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [open]);

  const handleSelect = (researchId: string) => {
    selectResearch(researchId);
    setOpen(false);
    if (location.pathname === '/research' || location.pathname.startsWith('/research/')) {
      navigate(`/research/${researchId}`);
    }
  };

  let label = 'Select a research';
  if (selected) label = selected.title;
  else if (selectedId && catalog.isLoading) label = 'Loading selected research…';

  return (
    <div ref={containerRef} className="relative min-w-0">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((current) => !current)}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        className="flex max-w-full min-w-0 items-center gap-2.5 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-left shadow-sm transition-colors hover:border-line-strong hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50"
      >
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-accent-soft text-accent">
          <Microscope aria-hidden="true" className="h-4 w-4" />
        </span>
        <span className="hidden min-w-0 flex-col sm:flex">
          <span className="text-[10px] font-semibold uppercase leading-4 tracking-[0.14em] text-muted">
            Current research
          </span>
          <span className="flex min-w-0 items-center gap-2">
            <span className="max-w-[200px] truncate text-[13px] font-medium leading-5 text-ink lg:max-w-[280px]">
              {label}
            </span>
            {selected ? (
              <span className="hidden md:inline-flex">
                <ResearchStatusChip status={selected.status} />
              </span>
            ) : null}
          </span>
        </span>
        <span className="flex min-w-0 items-center gap-1.5 sm:hidden">
          <span className="max-w-[130px] truncate text-[13px] font-medium text-ink">{label}</span>
        </span>
        <ChevronDown
          aria-hidden="true"
          className={cn('h-4 w-4 shrink-0 text-muted transition-transform', open && 'rotate-180')}
        />
      </button>

      {open ? (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-label="Switch research investigation"
          className="absolute left-0 top-full z-50 mt-2 w-[min(380px,calc(100vw-2rem))] rounded-xl border border-line bg-surface-raised p-4 shadow-raised animate-rise-in"
        >
          <div className="mb-2.5 flex items-center justify-between gap-3">
            <p className="eyebrow">Switch research</p>
            {catalog.researches.length > 0 ? (
              <span className="meta-mono">{catalog.researches.length} in catalog</span>
            ) : null}
          </div>

          {catalog.isLoading ? (
            <div role="status" aria-live="polite" className="space-y-2 py-1">
              <span className="sr-only">Loading research…</span>
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
            </div>
          ) : catalog.isError ? (
            <ErrorState error={catalog.error} onRetry={catalog.refetch} compact />
          ) : catalog.researches.length === 0 ? (
            <p className="rounded-lg border border-dashed border-line px-3 py-5 text-center text-[13px] leading-5 text-muted">
              No research yet. Create a project and research question to start your first
              investigation.
            </p>
          ) : (
            <ResearchPicker
              researches={catalog.researches}
              selectedId={selectedId}
              onSelect={handleSelect}
              compact
              autoFocusSearch
              listClassName="max-h-72"
            />
          )}

          <div className="mt-3.5 flex items-center gap-2 border-t border-line pt-3.5">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Plus />}
              onClick={() => {
                setOpen(false);
                onNewResearch();
              }}
            >
              New research
            </Button>
            <Link
              to="/research"
              onClick={() => setOpen(false)}
              className="ml-auto text-xs font-medium text-muted underline-offset-2 hover:text-ink hover:underline"
            >
              All research
            </Link>
          </div>
        </div>
      ) : null}
    </div>
  );
}
