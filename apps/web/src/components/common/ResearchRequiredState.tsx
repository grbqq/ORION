import { Microscope, Plus } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';

import { ResearchPicker } from '@/components/common/ResearchPicker';
import { Button, buttonClass } from '@/components/ui/Button';
import { SectionCard } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { Skeleton } from '@/components/ui/Skeleton';
import { NewProjectDialog } from '@/features/research/NewProjectDialog';
import { NewResearchDialog } from '@/features/research/NewResearchDialog';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import type { ResearchRead } from '@/types/api';

interface ResearchRequiredStateProps {
  /** Human name of the research-scoped section, e.g. "literature explorer". */
  feature: string;
}

/**
 * Shown by research-scoped pages when no research has been selected yet.
 * Offers a real picker built from live project/research data, a self-contained
 * "New research" flow (project → research), and a link to the overview.
 * After creation the new research is selected in place, so the current page
 * immediately switches to it.
 */
export function ResearchRequiredState({ feature }: ResearchRequiredStateProps) {
  const { selectedId, catalog, selectResearch } = useResearchSelection();
  const [researchOpen, setResearchOpen] = useState(false);
  const [projectOpen, setProjectOpen] = useState(false);
  const [initialProjectId, setInitialProjectId] = useState<string | undefined>(undefined);

  const handleCreated = (research: ResearchRead) => {
    setResearchOpen(false);
    selectResearch(research.id);
  };

  const openNewResearch = () => {
    setInitialProjectId(undefined);
    setResearchOpen(true);
  };

  return (
    <>
      <SectionCard
        title={`Choose a research for the ${feature}`}
        description="Everything in this section belongs to one research investigation. Pick one to continue — your choice is remembered in this browser."
        actions={
          <Button variant="secondary" size="sm" leftIcon={<Plus />} onClick={openNewResearch}>
            New research
          </Button>
        }
        contentClassName="py-5"
      >
        {catalog.isLoading ? (
          <div role="status" aria-live="polite" className="space-y-3">
            <span className="sr-only">Loading research investigations…</span>
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : catalog.isError ? (
          <ErrorState error={catalog.error} onRetry={catalog.refetch} />
        ) : catalog.researches.length === 0 ? (
          <EmptyState
            icon={Microscope}
            title="No research investigations yet"
            description="Create a project and a research question to get started. Once a research exists, it can be opened from every research-scoped page."
            action={
              <Button variant="primary" leftIcon={<Plus />} onClick={openNewResearch}>
                Create research
              </Button>
            }
            secondaryAction={
              <Link to="/" className={buttonClass({ variant: 'secondary' })}>
                Open overview
              </Link>
            }
          />
        ) : (
          <ResearchPicker researches={catalog.researches} selectedId={selectedId} onSelect={selectResearch} />
        )}
      </SectionCard>

      <NewProjectDialog
        open={projectOpen}
        onClose={() => setProjectOpen(false)}
        onCreated={(project) => {
          setProjectOpen(false);
          setInitialProjectId(project.id);
          setResearchOpen(true);
        }}
      />
      <NewResearchDialog
        open={researchOpen}
        initialProjectId={initialProjectId}
        onClose={() => setResearchOpen(false)}
        onCreated={handleCreated}
        onRequestProject={() => {
          setResearchOpen(false);
          setProjectOpen(true);
        }}
      />
    </>
  );
}
