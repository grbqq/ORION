import { Menu, Moon, Sun } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { ResearchSwitcher } from '@/components/layout/ResearchSwitcher';
import { NewProjectDialog } from '@/features/research/NewProjectDialog';
import { NewResearchDialog } from '@/features/research/NewResearchDialog';
import { useTheme } from '@/hooks/useTheme';
import { useWorkspace } from '@/hooks/queries';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import type { ResearchRead } from '@/types/api';

type ModalState =
  | { type: 'project'; thenResearch: boolean }
  | { type: 'research'; projectId?: string }
  | null;

interface TopbarProps {
  onOpenNav: () => void;
}

/**
 * Sticky top bar: mobile nav trigger, research context switcher, workspace
 * name (from `/workspace` when available), and the theme toggle.
 */
export function Topbar({ onOpenNav }: TopbarProps) {
  const workspaceQuery = useWorkspace();
  const { resolvedTheme, toggleTheme } = useTheme();
  const { selectResearch } = useResearchSelection();
  const [modal, setModal] = useState<ModalState>(null);
  const navigate = useNavigate();

  const handleResearchCreated = (research: ResearchRead) => {
    selectResearch(research.id);
    setModal(null);
    navigate(`/research/${research.id}`);
  };

  return (
    <>
      <header className="sticky top-0 z-30 border-b border-line bg-canvas/90 backdrop-blur supports-[backdrop-filter]:bg-canvas/80">
        <div className="flex h-14 items-center gap-2 px-4 sm:gap-3 sm:px-6 lg:px-8">
          <button
            type="button"
            onClick={onOpenNav}
            aria-label="Open navigation"
            className="-ml-1 rounded-lg p-2 text-ink-soft transition-colors hover:bg-surface-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50 lg:hidden"
          >
            <Menu aria-hidden="true" className="h-5 w-5" />
          </button>

          <ResearchSwitcher onNewResearch={() => setModal({ type: 'research' })} />

          <div className="ml-auto flex min-w-0 items-center gap-1.5 sm:gap-2">
            <div
              className="hidden min-w-0 text-right sm:block"
              title={workspaceQuery.data?.name ?? (workspaceQuery.isError ? 'Workspace details unavailable' : 'Workspace')}
            >
              <p className="text-[10px] font-semibold uppercase leading-4 tracking-[0.14em] text-muted">
                Workspace
              </p>
              <p className="max-w-[150px] truncate text-[13px] font-medium leading-5 text-ink lg:max-w-[200px]">
                {workspaceQuery.data?.name ?? 'ORION'}
              </p>
            </div>
            <span aria-hidden="true" className="mx-0.5 hidden h-6 w-px bg-line sm:block" />
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={resolvedTheme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              title={resolvedTheme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              className="rounded-lg p-2 text-ink-soft transition-colors hover:bg-surface-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50"
            >
              {resolvedTheme === 'dark' ? (
                <Sun aria-hidden="true" className="h-[18px] w-[18px]" />
              ) : (
                <Moon aria-hidden="true" className="h-[18px] w-[18px]" />
              )}
            </button>
          </div>
        </div>
      </header>

      <NewProjectDialog
        open={modal?.type === 'project'}
        onClose={() => setModal(null)}
        onCreated={(project) => {
          if (modal?.type === 'project' && modal.thenResearch) setModal({ type: 'research', projectId: project.id });
          else setModal(null);
        }}
      />
      <NewResearchDialog
        open={modal?.type === 'research'}
        initialProjectId={modal?.type === 'research' ? modal.projectId : null}
        onClose={() => setModal(null)}
        onCreated={handleResearchCreated}
        onRequestProject={() => setModal({ type: 'project', thenResearch: true })}
      />
    </>
  );
}
