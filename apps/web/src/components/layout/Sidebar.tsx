import {
  BookOpen,
  FileText,
  FlaskConical,
  LayoutDashboard,
  Lightbulb,
  Microscope,
  Network,
  Orbit,
  Settings,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import { useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';

import { useHealth } from '@/hooks/queries';
import { useMediaQuery } from '@/hooks/useMediaQuery';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { cn } from '@/lib/cn';
import { formatApiError } from '@/lib/errors';
import { humanizeToken } from '@/lib/format';

interface SidebarProps {
  mobileOpen: boolean;
  onClose: () => void;
}

interface NavItem {
  label: string;
  icon: typeof LayoutDashboard;
  matches: (pathname: string) => boolean;
  href: (selectedId: string | null) => string;
}

const RESEARCH_NAV: NavItem[] = [
  {
    label: 'Overview',
    icon: LayoutDashboard,
    href: () => '/',
    matches: (pathname) => pathname === '/',
  },
  {
    label: 'Research workspace',
    icon: Microscope,
    href: (selectedId) => (selectedId ? `/research/${selectedId}` : '/research'),
    matches: (pathname) => pathname === '/research' || pathname.startsWith('/research/'),
  },
  {
    label: 'Literature',
    icon: BookOpen,
    href: () => '/literature',
    matches: (pathname) => pathname.startsWith('/literature'),
  },
  {
    label: 'Hypotheses',
    icon: Lightbulb,
    href: () => '/hypotheses',
    matches: (pathname) => pathname.startsWith('/hypotheses'),
  },
  {
    label: 'Experiments',
    icon: FlaskConical,
    href: () => '/experiments',
    matches: (pathname) => pathname.startsWith('/experiments'),
  },
  {
    label: 'Knowledge graph',
    icon: Network,
    href: () => '/graph',
    matches: (pathname) => pathname.startsWith('/graph'),
  },
  {
    label: 'Reports',
    icon: FileText,
    href: () => '/reports',
    matches: (pathname) => pathname.startsWith('/reports'),
  },
];

const SYSTEM_NAV: NavItem[] = [
  {
    label: 'Settings',
    icon: Settings,
    href: () => '/settings',
    matches: (pathname) => pathname.startsWith('/settings'),
  },
];

/**
 * Persistent dark navigation rail (off-canvas drawer below the lg breakpoint).
 * Includes a live API health indicator so connectivity problems are visible
 * from every page.
 */
export function Sidebar({ mobileOpen, onClose }: SidebarProps) {
  const isDesktop = useMediaQuery('(min-width: 1024px)');
  const location = useLocation();
  const health = useHealth();
  const { selectedId } = useResearchSelection();

  useEffect(() => {
    if (!mobileOpen || isDesktop) return;
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [mobileOpen, isDesktop, onClose]);

  if (!isDesktop && !mobileOpen) return null;

  const apiState: 'checking' | 'connected' | 'unreachable' = health.isPending
    ? 'checking'
    : health.isError
      ? 'unreachable'
      : 'connected';
  const healthTitle = health.isError ? formatApiError(health.error).message : undefined;

  const renderNavItem = (item: NavItem) => {
    const active = item.matches(location.pathname);
    const Icon = item.icon;
    return (
      <li key={item.label}>
        <Link
          to={item.href(selectedId)}
          onClick={isDesktop ? undefined : onClose}
          aria-current={active ? 'page' : undefined}
          className={cn(
            'relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sidebar-accent/70',
            active
              ? 'bg-sidebar-active text-sidebar-ink'
              : 'text-sidebar-ink/70 hover:bg-sidebar-active/60 hover:text-sidebar-ink',
          )}
        >
          {active ? (
            <span
              aria-hidden="true"
              className="absolute -left-3 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-sidebar-accent"
            />
          ) : null}
          <Icon
            aria-hidden="true"
            className={cn('h-[17px] w-[17px] shrink-0', active ? 'text-sidebar-accent' : 'text-sidebar-muted')}
          />
          <span className="truncate">{item.label}</span>
        </Link>
      </li>
    );
  };

  return (
    <>
      {!isDesktop ? (
        <div
          aria-hidden="true"
          className="fixed inset-0 z-40 bg-black/55 backdrop-blur-sm animate-fade-in"
          onClick={onClose}
        />
      ) : null}
      <aside
        aria-label="Primary navigation"
        className={cn(
          'flex flex-col bg-sidebar text-sidebar-ink',
          isDesktop
            ? 'sticky top-0 h-screen w-full'
            : 'fixed inset-y-0 left-0 z-50 w-[276px] max-w-[85vw] shadow-raised animate-rise-in',
        )}
      >
        <div className="flex items-center justify-between gap-2 px-5 pb-5 pt-5">
          <Link
            to="/"
            className="group flex min-w-0 items-center gap-3 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sidebar-accent/70"
            aria-label="ORION overview"
            onClick={isDesktop ? undefined : onClose}
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-sidebar-line bg-sidebar-active text-sidebar-accent">
              <Orbit aria-hidden="true" className="h-5 w-5" />
            </span>
            <span className="min-w-0">
              <span className="block font-serif text-[19px] font-semibold leading-5 tracking-[0.16em] text-sidebar-ink">
                ORION
              </span>
              <span className="mt-1 block text-[10.5px] font-medium uppercase tracking-[0.13em] text-sidebar-muted">
                Research workspace
              </span>
            </span>
          </Link>
          {!isDesktop ? (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close navigation"
              className="rounded-md p-1.5 text-sidebar-muted transition-colors hover:bg-sidebar-active hover:text-sidebar-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sidebar-accent/70"
            >
              <X aria-hidden="true" className="h-4 w-4" />
            </button>
          ) : null}
        </div>

        <nav className="min-h-0 flex-1 overflow-y-auto px-5 pb-4">
          <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-sidebar-muted">
            Investigations
          </p>
          <ul className="space-y-0.5">{RESEARCH_NAV.map(renderNavItem)}</ul>
          <p className="mb-2 mt-7 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-sidebar-muted">
            System
          </p>
          <ul className="space-y-0.5">{SYSTEM_NAV.map(renderNavItem)}</ul>
        </nav>

        <div className="px-5 pb-5">
          <div
            className="rounded-lg border border-sidebar-line bg-sidebar-active/50 px-3.5 py-3"
            title={healthTitle}
          >
            <div className="flex items-center gap-2">
              {apiState === 'unreachable' ? (
                <WifiOff aria-hidden="true" className="h-3.5 w-3.5 shrink-0 text-sidebar-muted" />
              ) : (
                <Wifi
                  aria-hidden="true"
                  className={cn(
                    'h-3.5 w-3.5 shrink-0',
                    apiState === 'connected' ? 'text-sidebar-accent' : 'text-sidebar-muted',
                  )}
                />
              )}
              <span className="flex items-center gap-1.5 text-[11.5px] font-medium text-sidebar-ink">
                <span
                  aria-hidden="true"
                  className={cn(
                    'h-1.5 w-1.5 rounded-full',
                    apiState === 'connected'
                      ? 'bg-sidebar-accent'
                      : apiState === 'unreachable'
                        ? 'bg-red-400'
                        : 'animate-pulse bg-sidebar-muted',
                  )}
                />
                {apiState === 'connected'
                  ? 'API connected'
                  : apiState === 'unreachable'
                    ? 'API unreachable'
                    : 'Checking API…'}
              </span>
            </div>
            <p className="mt-1.5 text-[10.5px] leading-4 text-sidebar-muted">
              {health.data
                ? `ORION v${health.data.version} · ${humanizeToken(health.data.environment)}`
                : 'Health is checked from /health'}
            </p>
            <p className="mt-2 border-t border-sidebar-line pt-2 text-[10.5px] leading-4 text-sidebar-muted">
              Every claim keeps its provenance. Model output is never shown as verified evidence.
            </p>
          </div>
        </div>
      </aside>
    </>
  );
}
