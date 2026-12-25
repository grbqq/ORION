import { Suspense, useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';

import { Sidebar } from '@/components/layout/Sidebar';
import { Topbar } from '@/components/layout/Topbar';
import { PageSkeleton } from '@/components/ui/Skeleton';
import { ResearchSelectionProvider } from '@/hooks/useResearchSelection';

/**
 * Authenticated application frame: dark navigation rail, sticky top bar, and
 * a centered content column. Research selection is provided here so every
 * research-scoped page and the top-bar switcher share one context.
 */
export function AppShell() {
  const [navOpen, setNavOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setNavOpen(false);
  }, [location.pathname]);

  return (
    <ResearchSelectionProvider>
      <div className="min-h-screen lg:grid lg:grid-cols-[260px_minmax(0,1fr)]">
        <a href="#main-content" className="skip-link">
          Skip to content
        </a>
        <Sidebar mobileOpen={navOpen} onClose={() => setNavOpen(false)} />
        <div className="flex min-h-screen min-w-0 flex-col">
          <Topbar onOpenNav={() => setNavOpen(true)} />
          <main
            id="main-content"
            tabIndex={-1}
            className="mx-auto w-full max-w-[1480px] flex-1 px-4 py-6 outline-none sm:px-6 lg:px-8 lg:py-8"
          >
            <Suspense fallback={<PageSkeleton />}>
              <Outlet />
            </Suspense>
          </main>
          <footer className="mx-auto w-full max-w-[1480px] px-4 pb-6 pt-2 text-[11px] leading-5 text-muted sm:px-6 lg:px-8">
            ORION · Autonomous Research &amp; Discovery Engine. Generated content is labeled by
            provenance; model output is not evidence unless it is verified.
          </footer>
        </div>
      </div>
    </ResearchSelectionProvider>
  );
}
