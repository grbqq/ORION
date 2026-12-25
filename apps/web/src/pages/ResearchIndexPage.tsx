import { Microscope, Plus } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';

import { ResearchPicker } from '@/components/common/ResearchPicker';
import { Button } from '@/components/ui/Button';
import { SectionCard } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { PageHeader } from '@/components/ui/PageHeader';
import { Skeleton } from '@/components/ui/Skeleton';
import { NewProjectDialog } from '@/features/research/NewProjectDialog';
import { NewResearchDialog } from '@/features/research/NewResearchDialog';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import type { ResearchRead } from '@/types/api';

/**
 * `/research` without an ID: a picker for every investigation in the
 * workspace. When a valid research is already selected this route forwards to
 * its workspace so the sidebar link lands in the right place.
 */
export default function ResearchIndexPage() {
  useDocumentTitle('Research');
  const { selectedId, catalog, selectResearch, clearSelection } = useResearchSelection();
  const navigate = useNavigate();
  const [researchOpen, setResearchOpen] = useState(false);
  const [projectOpen, setProjectOpen] = useState(false);
  const [initialProjectId, setInitialProjectId] = useState<string | undefined>(undefined);

  const selectedExists = Boolean(selectedId && catalog.researches.some((research) => research.id === selectedId));

  useEffect(() => {
    // Drop a stale selection once the catalog has loaded and no longer contains it.
    if (selectedId && !selectedExists && !catalog.isLoading && !catalog.isError) clearSelection();
  }, [selectedId, selectedExists, catalog.isLoading, catalog.isError, clearSelection]);

  if (selectedExists && selectedId) {
    return <Navigate to={`/research/${selectedId}`} replace />;
  }

  const openResearch = (researchId: string) => {
    selectResearch(researchId);
    navigate(`/research/${researchId}`);
  };

  const handleCreated = (research: ResearchRead) => {
    selectResearch(research.id);
    setResearchOpen(false);
    navigate(`/research/${research.id}`);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Research"
        title="Research workspaces"
        description="Every investigation in this workspace, grouped by project. Open one to see its question, workflow status, tasks, timeline, sources, hypotheses, experiments, and conclusions."
        actions={
          <>
            <Button variant="secondary" leftIcon={<Plus />} onClick={() => setProjectOpen(true)}>
              New project
            </Button>
            <Button
              variant="primary"
              leftIcon={<Plus />}
              onClick={() => {
                setInitialProjectId(undefined);
                setResearchOpen(true);
              }}
            >
              New research
            </Button>
          </>
        }
      />

      <SectionCard
        title="Choose an investigation"
        description="Your selection is remembered in this browser and shared with Literature, Hypotheses, Experiments, Reports, and the graph."
      >
        {catalog.isLoading ? (
          <div role="status" aria-live="polite" className="space-y-3">
            <span className="sr-only">Loading research investigations…</span>
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : catalog.isError ? (
          <ErrorState error={catalog.error} onRetry={catalog.refetch} />
        ) : catalog.researches.length === 0 ? (
          <EmptyState
            icon={Microscope}
            title="No research investigations yet"
            description="Start with a project and a focused research question. Once created, the investigation appears here and can be opened from every research-scoped page."
            action={
              <Button
                variant="primary"
                leftIcon={<Plus />}
                onClick={() => {
                  setInitialProjectId(undefined);
                  setResearchOpen(true);
                }}
              >
                Create research
              </Button>
            }
            secondaryAction={
              <Button variant="secondary" leftIcon={<Plus />} onClick={() => setProjectOpen(true)}>
                New project
              </Button>
            }
          />
        ) : (
          <>
            <ResearchPicker
              researches={catalog.researches}
              selectedId={selectedId}
              onSelect={openResearch}
              autoFocusSearch
            />
            {catalog.projectsTotal > catalog.projects.length ? (
              <p className="mt-3 text-xs leading-5 text-muted">
                Showing research from the first {catalog.projects.length} of{' '}
                {catalog.projectsTotal} projects. Pagination for projects arrives with a later API
                update.
              </p>
            ) : null}
          </>
        )}
      </SectionCard>

      <p className="text-xs leading-5 text-muted">
        Research belongs to a project.{' '}
        <Link to="/" className="link">
          Go to the overview
        </Link>{' '}
        to create or archive projects.
      </p>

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
    </div>
  );
}
