import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { useResearchCatalog, type CatalogResearch, type ResearchCatalog } from '@/hooks/queries';

const STORAGE_KEY = 'orion.selectedResearch';

function readStoredSelection(): string | null {
  if (typeof window === 'undefined') return null;
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return value && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

interface ResearchSelectionValue {
  selectedId: string | null;
  selected: CatalogResearch | null;
  catalog: ResearchCatalog;
  selectResearch: (researchId: string | null) => void;
  clearSelection: () => void;
}

const ResearchSelectionContext = createContext<ResearchSelectionValue | null>(null);

/**
 * Remembers the research the user is working on across the research-scoped
 * pages (Literature, Hypotheses, Experiments, Graph, Reports) and the switcher
 * in the top bar. The ID lives in localStorage; it is not a secret and never
 * appears in a URL except as the explicit `/research/:researchId` route.
 */
export function ResearchSelectionProvider({ children }: { children: ReactNode }) {
  const catalog = useResearchCatalog();
  const [selectedId, setSelectedId] = useState<string | null>(() => readStoredSelection());

  useEffect(() => {
    try {
      if (selectedId) window.localStorage.setItem(STORAGE_KEY, selectedId);
      else window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* selection still works for this tab */
    }
  }, [selectedId]);

  // If the stored research disappeared from the catalog after it loaded, keep
  // the ID (the workspace can still fetch it directly) — pages decide how to
  // present a missing record. Clearing happens only on explicit user action.
  const selectResearch = useCallback((researchId: string | null) => {
    setSelectedId(researchId);
  }, []);

  const clearSelection = useCallback(() => setSelectedId(null), []);

  const selected = useMemo(
    () => (selectedId ? catalog.researches.find((research) => research.id === selectedId) ?? null : null),
    [catalog.researches, selectedId],
  );

  const value = useMemo<ResearchSelectionValue>(
    () => ({ selectedId, selected, catalog, selectResearch, clearSelection }),
    [selectedId, selected, catalog, selectResearch, clearSelection],
  );

  return <ResearchSelectionContext.Provider value={value}>{children}</ResearchSelectionContext.Provider>;
}

export function useResearchSelection(): ResearchSelectionValue {
  const context = useContext(ResearchSelectionContext);
  if (!context) throw new Error('useResearchSelection must be used inside ResearchSelectionProvider');
  return context;
}
