import { lazy, Suspense } from 'react';
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';

import { AppShell } from '@/components/layout/AppShell';
import { PageSkeleton } from '@/components/ui/Skeleton';
import { useAuth } from '@/hooks/useAuth';
import ConnectPage from '@/pages/ConnectPage';
import NotFoundPage from '@/pages/NotFoundPage';

const DashboardPage = lazy(() => import('@/pages/DashboardPage'));
const ResearchIndexPage = lazy(() => import('@/pages/ResearchIndexPage'));
const ResearchWorkspacePage = lazy(() => import('@/pages/ResearchWorkspacePage'));
const LiteraturePage = lazy(() => import('@/pages/LiteraturePage'));
const HypothesesPage = lazy(() => import('@/pages/HypothesesPage'));
const ExperimentsPage = lazy(() => import('@/pages/ExperimentsPage'));
const KnowledgeGraphPage = lazy(() => import('@/pages/KnowledgeGraphPage'));
const ReportsPage = lazy(() => import('@/pages/ReportsPage'));
const SettingsPage = lazy(() => import('@/pages/SettingsPage'));

/** Gate authenticated routes; the intended path is restored after connecting. */
function RequireAuth() {
  const { isAuthenticated } = useAuth();
  const location = useLocation();
  if (!isAuthenticated) {
    return (
      <Navigate
        to="/connect"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    );
  }
  return <Outlet />;
}

export default function App() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-3xl p-6">
          <PageSkeleton />
        </div>
      }
    >
      <Routes>
        <Route path="/connect" element={<ConnectPage />} />
        <Route element={<RequireAuth />}>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="research" element={<ResearchIndexPage />} />
            <Route path="research/:researchId" element={<ResearchWorkspacePage />} />
            <Route path="literature" element={<LiteraturePage />} />
            <Route path="hypotheses" element={<HypothesesPage />} />
            <Route path="experiments" element={<ExperimentsPage />} />
            <Route path="graph" element={<KnowledgeGraphPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
}
