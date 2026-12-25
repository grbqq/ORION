import { useMutation } from '@tanstack/react-query';
import {
  ArrowRight,
  CheckCircle2,
  FlaskConical,
  KeyRound,
  LogOut,
  Microscope,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';

import { Button } from '@/components/ui/Button';
import { ErrorState } from '@/components/ui/ErrorState';
import { Input } from '@/components/ui/Input';
import { useAuth } from '@/hooks/useAuth';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useWorkspace } from '@/hooks/queries';
import { describeApiTarget } from '@/services/apiClient';
import { verifyToken } from '@/services/endpoints';
import { formatApiError } from '@/lib/errors';

interface ConnectLocationState {
  from?: string;
}

/**
 * First-run / session-expired screen. The user pastes a workspace API token
 * issued by `uv run orion-bootstrap`. The token is verified before it is
 * persisted and is never displayed again after connecting.
 *
 * This screen never asks for provider (DeepSeek) API keys — those stay on the
 * API server and are configured by the operator.
 */
export default function ConnectPage() {
  useDocumentTitle('Connect');
  const { isAuthenticated, notice, signIn, signOut, dismissNotice } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const workspaceQuery = useWorkspace(isAuthenticated);

  const fromState = (location.state ?? null) as ConnectLocationState | null;
  const redirectTo = fromState?.from && fromState.from.startsWith('/') && !fromState.from.startsWith('//') ? fromState.from : '/';

  const [token, setToken] = useState('');
  const [fieldError, setFieldError] = useState<string | undefined>(undefined);

  const mutation = useMutation({
    mutationFn: (candidate: string) => verifyToken(candidate),
    onSuccess: (_workspace, candidate) => {
      signIn(candidate);
      navigate(redirectTo, { replace: true });
    },
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = token.trim();
    if (!trimmed) {
      setFieldError('Paste the workspace token to connect.');
      return;
    }
    if (/\s/.test(trimmed)) {
      setFieldError('A token should not contain spaces. Paste it as a single value.');
      return;
    }
    setFieldError(undefined);
    mutation.mutate(trimmed);
  };

  return (
    <div className="min-h-screen bg-canvas lg:grid lg:grid-cols-[minmax(0,440px)_minmax(0,1fr)]">
      <a href="#connect-panel" className="skip-link">
        Skip to connection form
      </a>

      {/* Left: brand + research principles (hidden on small screens) */}
      <aside className="relative hidden overflow-hidden bg-sidebar text-sidebar-ink lg:flex lg:flex-col lg:justify-between lg:p-10">
        <div>
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-lg border border-sidebar-line bg-sidebar-active text-sidebar-accent">
              <Microscope aria-hidden="true" className="h-5 w-5" />
            </span>
            <div>
              <p className="font-serif text-[22px] font-semibold leading-6 tracking-[0.16em] text-sidebar-ink">
                ORION
              </p>
              <p className="text-[10.5px] font-medium uppercase tracking-[0.14em] text-sidebar-muted">
                Autonomous Research &amp; Discovery Engine
              </p>
            </div>
          </div>

          <div className="mt-16 max-w-sm">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-sidebar-accent">
              Research, held to evidence
            </p>
            <h2 className="mt-3 font-serif text-[32px] font-semibold leading-[1.2] tracking-tight text-sidebar-ink">
              A workspace for questions that deserve a defensible answer.
            </h2>
            <p className="mt-4 text-sm leading-6 text-sidebar-muted">
              ORION turns a research question into a traceable investigation: literature,
              falsifiable hypotheses, controlled experiments, independent audits, and reports that
              keep their provenance.
            </p>
          </div>

          <ul className="mt-10 space-y-4">
            {[
              {
                icon: Sparkles,
                title: 'Provenance by default',
                body: 'Model-generated, source-based, experimental, and statistical content are labeled differently. Model output is never dressed up as verified evidence.',
              },
              {
                icon: FlaskConical,
                title: 'You approve experiments',
                body: 'The workflow pauses for human review before any approved experiment runs and bills against a provider.',
              },
              {
                icon: ShieldCheck,
                title: 'Independent audit',
                body: 'Claim–citation links, evidence, and experiment results are checked by deterministic rules; model review is flagged as assistive.',
              },
            ].map((item) => (
              <li key={item.title} className="flex gap-3.5">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-sidebar-line bg-sidebar-active/60 text-sidebar-accent">
                  <item.icon aria-hidden="true" className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-[13.5px] font-semibold text-sidebar-ink">{item.title}</p>
                  <p className="mt-0.5 text-[12.5px] leading-5 text-sidebar-muted">{item.body}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <p className="text-[11px] leading-5 text-sidebar-muted">
          ORION v0.1 · open-source research platform. Workflow stages run server-side; this
          workspace only talks to your ORION API.
        </p>
      </aside>

      {/* Right: connection panel */}
      <main id="connect-panel" className="flex min-h-screen flex-col">
        <div className="flex items-center gap-2.5 border-b border-line px-5 py-4 lg:hidden">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-sidebar text-sidebar-accent">
            <Microscope aria-hidden="true" className="h-4 w-4" />
          </span>
          <span className="font-serif text-lg font-semibold tracking-[0.16em] text-ink">ORION</span>
          <span className="ml-auto text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
            Research workspace
          </span>
        </div>

        <div className="flex flex-1 items-start justify-center px-5 py-10 sm:items-center sm:py-14">
          <div className="w-full max-w-[480px]">
            {isAuthenticated ? (
              <ConnectedPanel
                workspaceName={workspaceQuery.data?.name}
                apiKeyPrefix={workspaceQuery.data?.api_key_prefix}
                onOpen={() => navigate(redirectTo === '/connect' ? '/' : redirectTo, { replace: true })}
                onDisconnect={() => signOut('You are disconnected. The token was removed from this browser.')}
              />
            ) : (
              <>
                <p className="eyebrow flex items-center gap-2">
                  <KeyRound aria-hidden="true" className="h-3.5 w-3.5" />
                  Workspace access
                </p>
                <h1 className="mt-3 font-serif text-[32px] font-semibold leading-[1.15] tracking-tight text-ink sm:text-[36px]">
                  Connect to ORION
                </h1>
                <p className="mt-3 max-w-md text-sm leading-6 text-muted">
                  Paste the workspace API token issued by the bootstrap command. This browser uses
                  it to read and control your research; no other credentials are entered here.
                </p>

                {notice ? (
                  <div
                    role="status"
                    className="mt-5 flex items-start gap-3 rounded-lg border border-warning/30 bg-warning-soft/70 px-3.5 py-3 text-[13px] leading-5 text-ink-soft"
                  >
                    <ShieldCheck aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                    <p className="min-w-0 flex-1">{notice}</p>
                    <button
                      type="button"
                      onClick={dismissNotice}
                      className="shrink-0 text-xs font-medium text-muted underline underline-offset-2 hover:text-ink"
                    >
                      Dismiss
                    </button>
                  </div>
                ) : null}

                <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
                  {mutation.isError ? (
                    <ErrorState
                      error={mutation.error}
                      title={
                        mutation.error instanceof Error && formatApiError(mutation.error).status === 401
                          ? 'That token was rejected'
                          : undefined
                      }
                    />
                  ) : null}

                  <Input
                    label="Workspace API token"
                    type="password"
                    value={token}
                    onChange={(event) => {
                      setToken(event.target.value);
                      if (fieldError) setFieldError(undefined);
                      if (mutation.isError) mutation.reset();
                    }}
                    placeholder="orion_…"
                    autoComplete="off"
                    autoCapitalize="none"
                    autoCorrect="off"
                    spellCheck={false}
                    required
                    autoFocus
                    error={fieldError}
                    hint="Shown once when you run the bootstrap command. Stored only in this browser after it is verified."
                  />

                  <Button
                    type="submit"
                    variant="primary"
                    size="lg"
                    className="w-full"
                    loading={mutation.isPending}
                    rightIcon={<ArrowRight />}
                  >
                    {mutation.isPending ? 'Verifying token…' : 'Connect to workspace'}
                  </Button>
                </form>

                <div className="mt-7 rounded-xl border border-line bg-surface p-4 shadow-card sm:p-5">
                  <div className="flex items-center gap-2">
                    <ShieldCheck aria-hidden="true" className="h-4 w-4 text-accent" />
                    <h2 className="font-serif text-base font-semibold text-ink">How your token is handled</h2>
                  </div>
                  <ul className="mt-3 space-y-2 text-[13px] leading-5 text-ink-soft">
                    <li className="flex gap-2">
                      <CheckCircle2 aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                      <span>
                        Stored in this browser&rsquo;s <code className="font-mono text-[12px]">localStorage</code>{' '}
                        only after the API accepts it, and sent as{' '}
                        <code className="font-mono text-[12px]">Authorization: Bearer</code> to the ORION API.
                      </span>
                    </li>
                    <li className="flex gap-2">
                      <CheckCircle2 aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                      <span>Never placed in a URL, analytics, logs, or error messages.</span>
                    </li>
                    <li className="flex gap-2">
                      <CheckCircle2 aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                      <span>Removed when you disconnect, or automatically if the API rejects it (401).</span>
                    </li>
                  </ul>
                  <p className="mt-3 border-t border-line pt-3 text-xs leading-5 text-muted">
                    Anyone with access to this browser profile can read localStorage. Avoid shared or
                    untrusted computers, and disconnect when you finish on one.
                  </p>
                </div>

                <div className="mt-5 rounded-xl border border-dashed border-line-strong bg-surface-subtle/60 p-4 sm:p-5">
                  <h2 className="font-serif text-base font-semibold text-ink">Where do I get a token?</h2>
                  <p className="mt-1.5 text-[13px] leading-5 text-muted">
                    In the ORION repository, apply migrations and run the bootstrap command. It prints
                    the token once — copy it then:
                  </p>
                  <pre className="mt-3 overflow-x-auto rounded-lg border border-line bg-surface p-3 font-mono text-[12px] leading-5 text-ink-soft">
{`uv run alembic upgrade head
uv run orion-bootstrap`}
                  </pre>
                  <p className="mt-3 text-xs leading-5 text-muted">
                    Provider credentials are different: DeepSeek API keys belong on the API server
                    (environment variables) and are never entered in this workspace.
                  </p>
                </div>

                <p className="mt-5 text-[11px] leading-5 text-muted">
                  API target: <span className="font-mono">{describeApiTarget()}</span>. If the API
                  is not running, connection attempts fail with a clear error.
                </p>
              </>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}

interface ConnectedPanelProps {
  workspaceName?: string;
  apiKeyPrefix?: string | null;
  onOpen: () => void;
  onDisconnect: () => void;
}

function ConnectedPanel({ workspaceName, apiKeyPrefix, onOpen, onDisconnect }: ConnectedPanelProps) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-6 shadow-card sm:p-8">
      <span className="flex h-11 w-11 items-center justify-center rounded-full border border-success/25 bg-success-soft text-success">
        <CheckCircle2 aria-hidden="true" className="h-5 w-5" />
      </span>
      <p className="eyebrow mt-5">Connected</p>
      <h1 className="mt-2 font-serif text-[28px] font-semibold leading-tight tracking-tight text-ink">
        You&rsquo;re connected{workspaceName ? ` to ${workspaceName}` : ''}
      </h1>
      <p className="mt-3 text-sm leading-6 text-muted">
        This browser holds a workspace token in <code className="font-mono text-[12px]">localStorage</code>.
        For your security it is not shown again. Disconnect to remove it from this browser.
      </p>
      {apiKeyPrefix ? (
        <dl className="mt-5 grid grid-cols-1 gap-3 rounded-lg border border-line bg-surface-subtle px-4 py-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="eyebrow">Workspace</dt>
            <dd className="mt-0.5 truncate font-medium text-ink">{workspaceName ?? '—'}</dd>
          </div>
          <div>
            <dt className="eyebrow">API key prefix (metadata)</dt>
            <dd className="mt-0.5 truncate font-mono text-[12px] text-ink-soft">{apiKeyPrefix}…</dd>
          </div>
        </dl>
      ) : null}
      <div className="mt-6 flex flex-wrap items-center gap-2">
        <Button variant="primary" onClick={onOpen} rightIcon={<ArrowRight />}>
          Open research workspace
        </Button>
        <Button variant="secondary" onClick={onDisconnect} leftIcon={<LogOut />}>
          Disconnect
        </Button>
      </div>
    </div>
  );
}
