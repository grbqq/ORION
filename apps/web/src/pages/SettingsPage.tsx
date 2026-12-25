import { LogOut, Monitor, Moon, Sun, Wifi, WifiOff } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Dialog } from '@/components/ui/Dialog';
import { PageHeader } from '@/components/ui/PageHeader';
import { Skeleton } from '@/components/ui/Skeleton';
import { ProviderSettings } from '@/features/settings/ProviderSettings';
import { useAuth } from '@/hooks/useAuth';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useHealth, useWorkspace } from '@/hooks/queries';
import { useTheme, type ThemePreference } from '@/hooks/useTheme';
import { cn } from '@/lib/cn';
import { formatApiError } from '@/lib/errors';
import { formatDate, formatNumber, humanizeToken } from '@/lib/format';
import { describeApiTarget } from '@/services/apiClient';

const THEME_OPTIONS: Array<{ value: ThemePreference; label: string; icon: typeof Sun }> = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
];

/**
 * Settings: non-secret provider/model defaults, workspace details, the local
 * browser session (token disconnect), API diagnostics, and theme preference.
 *
 * This page never accepts or displays provider API keys. The workspace token
 * is stored in localStorage by the Connect screen and is not shown again here
 * — only the server-side key name/prefix metadata and a disconnect action.
 */
export default function SettingsPage() {
  useDocumentTitle('Settings');

  return (
    <div className="mx-auto w-full max-w-4xl space-y-6">
      <PageHeader
        eyebrow="Settings"
        title="Settings"
        description="Model provider defaults, workspace details, the browser session, and appearance. Provider credentials are never entered or displayed in this workspace."
      />
      <ProviderSettings />
      <WorkspaceCard />
      <AppearanceCard />
      <p className="text-xs leading-5 text-muted">
        Provider credentials (for example <code className="font-mono">DEEPSEEK_API_KEY</code>) are
        configured by the ORION operator on the API server. This workspace never asks for them and
        cannot display them. The token you pasted on the Connect screen is issued by{' '}
        <code className="font-mono">uv run orion-bootstrap</code> and is not a provider key.
      </p>
    </div>
  );
}

function Fact({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="eyebrow">{label}</dt>
      <dd className={cn('mt-0.5 break-words text-[12.5px] leading-5 text-ink-soft', mono && 'font-mono text-[11.5px]')}>
        {value}
      </dd>
    </div>
  );
}

function WorkspaceCard() {
  const workspaceQuery = useWorkspace();
  const healthQuery = useHealth();
  const { isAuthenticated, signOut } = useAuth();
  const navigate = useNavigate();
  const [disconnectOpen, setDisconnectOpen] = useState(false);

  const workspace = workspaceQuery.data;
  const health = healthQuery.data;

  const confirmDisconnect = () => {
    setDisconnectOpen(false);
    signOut('You are disconnected. The token was removed from this browser.');
    navigate('/connect', { replace: true });
  };

  return (
    <>
      <Card className="overflow-hidden" id="workspace">
        <CardHeader>
          <div>
            <CardTitle>Workspace &amp; connection</CardTitle>
            <CardDescription>
              The workspace this browser token belongs to, how the session is stored, and the API it
              talks to.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-5 pt-4">
          {/* Workspace metadata */}
          <div>
            <h3 className="eyebrow">Workspace info</h3>
            {workspaceQuery.isPending ? (
              <div role="status" aria-live="polite" className="mt-2.5 space-y-3">
                <span className="sr-only">Loading workspace information…</span>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              </div>
            ) : workspaceQuery.isError ? (
              <div className="mt-2.5">
                <FeatureUnavailable
                  compact
                  feature="Workspace details"
                  error={workspaceQuery.error}
                  onRetry={() => void workspaceQuery.refetch()}
                />
              </div>
            ) : workspace ? (
              <dl className="mt-2.5 grid gap-x-6 gap-y-3.5 sm:grid-cols-2">
                <Fact label="Workspace name" value={workspace.name} />
                <Fact label="Slug" value={workspace.slug} mono />
                <Fact label="Owner email" value={workspace.owner_email ?? 'Not recorded'} />
                <Fact label="Created" value={formatDate(workspace.created_at)} />
                <Fact label="Projects" value={formatNumber(workspace.project_count)} />
                <Fact label="Research investigations" value={formatNumber(workspace.research_count)} />
                <Fact label="API key name" value={workspace.api_key_name ?? 'Not recorded'} />
                <Fact
                  label="API key prefix"
                  value={workspace.api_key_prefix ?? 'Not recorded'}
                  mono
                />
              </dl>
            ) : null}
            {workspace ? (
              <p className="mt-3 text-xs leading-5 text-muted">
                The API exposes only the key&apos;s name and prefix for identification. The full key
                and the token stored in this browser are never returned by the API and are not shown
                here.
              </p>
            ) : null}
          </div>

          {/* Browser session */}
          <div className="rounded-lg border border-line bg-surface-subtle/50 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="flex items-center gap-2 text-[13px] font-medium text-ink">
                  <span aria-hidden="true" className="h-2 w-2 rounded-full bg-success" />
                  Connected in this browser
                </p>
                <p className="mt-1.5 text-[13px] leading-5 text-ink-soft">
                  This browser holds a workspace token in{' '}
                  <code className="font-mono text-[11.5px]">localStorage</code> under{' '}
                  <code className="font-mono text-[11.5px]">orion.api.token</code>. It is sent as a{' '}
                  <code className="font-mono text-[11.5px]">Bearer</code> token only to the ORION
                  API and is not shown again after connecting.
                </p>
                <p className="mt-1.5 text-xs leading-5 text-muted">
                  A 401 response clears the token and returns you to the Connect screen. Disconnecting
                  removes the token from this browser and clears cached research data from memory; data
                  stored on the server is not affected.
                </p>
                <p className="mt-1.5 text-xs leading-5 text-muted">
                  Anyone with access to this browser profile can read localStorage. Avoid shared
                  computers, and disconnect when you finish on one.
                </p>
              </div>
              <Button
                variant="secondary"
                className="text-danger hover:border-danger/40 hover:bg-danger-soft hover:text-danger"
                leftIcon={<LogOut />}
                onClick={() => setDisconnectOpen(true)}
                disabled={!isAuthenticated}
              >
                Disconnect
              </Button>
            </div>
          </div>

          {/* API diagnostics */}
          <dl className="grid gap-x-6 gap-y-3.5 border-t border-line pt-4 sm:grid-cols-2">
            <Fact label="API target" value={describeApiTarget()} mono />
            <Fact label="Token storage" value="localStorage · orion.api.token" mono />
            <div className="min-w-0">
              <dt className="eyebrow">API health</dt>
              <dd className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[12.5px] leading-5 text-ink-soft">
                {healthQuery.isPending ? (
                  <>
                    <span aria-hidden="true" className="h-2 w-2 animate-pulse rounded-full bg-line-strong" />
                    Checking <span className="font-mono text-[11.5px]">/health</span>…
                  </>
                ) : healthQuery.isError ? (
                  <>
                    <WifiOff aria-hidden="true" className="h-3.5 w-3.5 text-danger" />
                    {formatApiError(healthQuery.error).message}
                  </>
                ) : health ? (
                  <>
                    <Wifi aria-hidden="true" className="h-3.5 w-3.5 text-success" />
                    ORION v{health.version} · {humanizeToken(health.environment)} ·{' '}
                    <span className="font-mono text-[11.5px]">/health {health.status}</span>
                  </>
                ) : null}
              </dd>
              <button
                type="button"
                onClick={() => void healthQuery.refetch()}
                disabled={healthQuery.isFetching}
                className="mt-1 rounded-sm text-[11.5px] font-medium text-accent underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50 disabled:opacity-50"
              >
                {healthQuery.isFetching ? 'Checking…' : 'Check API health again'}
              </button>
            </div>
          </dl>
        </CardContent>
      </Card>

      <Dialog
        open={disconnectOpen}
        onClose={() => setDisconnectOpen(false)}
        title="Disconnect this browser?"
        description="The workspace token stored in localStorage will be removed from this browser."
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDisconnectOpen(false)}>
              Cancel
            </Button>
            <Button variant="danger" leftIcon={<LogOut />} onClick={confirmDisconnect}>
              Disconnect
            </Button>
          </>
        }
      >
        <p className="text-sm leading-6 text-ink-soft">
          You will need the token printed by <code className="font-mono text-[12.5px]">uv run orion-bootstrap</code>{' '}
          to reconnect. Cached research data in this tab is cleared; nothing on the server is
          changed or deleted.
        </p>
      </Dialog>
    </>
  );
}

function AppearanceCard() {
  const { preference, resolvedTheme, setPreference } = useTheme();

  return (
    <Card className="overflow-hidden" id="appearance">
      <CardHeader>
        <div>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>
            Choose how ORION looks. The theme is remembered in this browser and can also be toggled
            from the top bar.
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-4 pt-4">
        <div role="group" aria-label="Theme preference" className="inline-flex rounded-lg border border-line bg-surface-subtle/60 p-1">
          {THEME_OPTIONS.map((option) => {
            const Icon = option.icon;
            const active = preference === option.value;
            return (
              <button
                key={option.value}
                type="button"
                aria-pressed={active}
                onClick={() => setPreference(option.value)}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50',
                  active
                    ? 'bg-surface text-ink shadow-sm ring-1 ring-line'
                    : 'text-muted hover:text-ink',
                )}
              >
                <Icon aria-hidden="true" className="h-4 w-4" />
                {option.label}
              </button>
            );
          })}
        </div>
        <p className="text-xs leading-5 text-muted">
          Currently showing the <span className="font-medium text-ink-soft">{resolvedTheme}</span>{' '}
          theme. <span className="font-medium text-ink-soft">System</span> follows your operating
          system preference and updates automatically when it changes.
        </p>
      </CardContent>
    </Card>
  );
}
