import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, Info, Save, ShieldCheck } from 'lucide-react';
import { useEffect, useId, useMemo, useState, type FormEvent } from 'react';

import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { ErrorState } from '@/components/ui/ErrorState';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Skeleton, SkeletonText } from '@/components/ui/Skeleton';
import { useProviders } from '@/hooks/queries';
import { useToast } from '@/hooks/useToast';
import { cn } from '@/lib/cn';
import { serverFieldErrors } from '@/lib/errors';
import {
  formatDateTime,
  formatNumber,
  formatRelativeTime,
  humanizeToken,
} from '@/lib/format';
import { setDefaultProvider } from '@/services/endpoints';
import { qk } from '@/services/queryKeys';
import type {
  ProviderDefaultUpdate,
  ProviderId,
  ProviderListResponse,
  ProviderRead,
} from '@/types/api';

/**
 * Non-secret provider configuration only.
 *
 * The form can select the provider, model, and safe generation defaults. It
 * deliberately has no field for API keys: the DeepSeek credential lives in the
 * API server's environment and the browser only receives a boolean indicating
 * whether it is configured.
 */

const EMPTY_PROVIDERS: ProviderRead[] = [];

const PROVIDER_OPTIONS: Array<{ value: ProviderId; label: string }> = [
  { value: 'deepseek', label: 'DeepSeek' },
  { value: 'mock', label: 'Mock (offline, clearly labelled)' },
];

/** Documented defaults from the repository (providers package / .env.example). */
const MODEL_SUGGESTIONS: Record<ProviderId, { defaultModel: string; models: string[] }> = {
  deepseek: { defaultModel: 'deepseek-flash', models: ['deepseek-flash', 'deepseek-v4-pro'] },
  mock: { defaultModel: 'mock-orion-v1', models: ['mock-orion-v1'] },
};

type FormErrors = Partial<
  Record<'provider' | 'model' | 'temperature' | 'max_tokens' | 'timeout_seconds' | 'max_retries', string>
>;

interface ProviderFormState {
  provider: ProviderId;
  model: string;
  temperature: string;
  maxTokens: string;
  timeoutSeconds: string;
  maxRetries: string;
  thinking: boolean;
}

function asProvider(value: unknown): ProviderId {
  return value === 'deepseek' ? 'deepseek' : 'mock';
}

function parameterNumber(
  parameters: Record<string, unknown> | null | undefined,
  key: string,
  fallback: number,
): string {
  const value = parameters?.[key];
  return typeof value === 'number' && Number.isFinite(value) ? String(value) : String(fallback);
}

function initialState(
  defaultConfig: ProviderRead | undefined,
  deepseekConfigured: boolean,
): ProviderFormState {
  const provider = defaultConfig
    ? asProvider(defaultConfig.provider)
    : deepseekConfigured
      ? 'deepseek'
      : 'mock';
  const parameters = defaultConfig?.parameters ?? {};
  return {
    provider,
    model: defaultConfig?.model ?? MODEL_SUGGESTIONS[provider].defaultModel,
    temperature: parameterNumber(parameters, 'temperature', 0),
    maxTokens: parameterNumber(parameters, 'max_tokens', 2048),
    timeoutSeconds: parameterNumber(parameters, 'timeout_seconds', 60),
    maxRetries: parameterNumber(parameters, 'max_retries', 2),
    thinking: parameters.thinking === true,
  };
}

function parametersSummary(parameters: Record<string, unknown> | null | undefined): string {
  if (!parameters) return 'Default generation parameters';
  const parts: string[] = [];
  if (typeof parameters.temperature === 'number') parts.push(`temperature ${parameters.temperature}`);
  if (typeof parameters.max_tokens === 'number') parts.push(`max tokens ${formatNumber(parameters.max_tokens)}`);
  if (typeof parameters.timeout_seconds === 'number') parts.push(`timeout ${parameters.timeout_seconds}s`);
  if (typeof parameters.max_retries === 'number') parts.push(`retries ${parameters.max_retries}`);
  if (typeof parameters.thinking === 'boolean') parts.push(`thinking ${parameters.thinking ? 'on' : 'off'}`);
  return parts.length > 0 ? parts.join(' · ') : 'Default generation parameters';
}

function parseNumber(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const value = Number(trimmed);
  return Number.isFinite(value) ? value : null;
}

export function ProviderSettings() {
  const formId = useId();
  const datalistId = useId();
  const queryClient = useQueryClient();
  const toast = useToast();

  const providersQuery = useProviders();
  const providers = providersQuery.data?.items ?? EMPTY_PROVIDERS;
  const deepseekConfigured = providersQuery.data?.deepseek_key_configured ?? false;
  // Older API versions omit this flag; treat a missing flag as "not allowed".
  const paidCallsAllowed = providersQuery.data?.paid_provider_calls_allowed === true;
  const defaultConfig = useMemo(
    () => providers.find((item) => item.is_default) ?? providers[0],
    [providers],
  );

  const [form, setForm] = useState<ProviderFormState>(() => initialState(undefined, false));
  const [dirty, setDirty] = useState(false);
  const [errors, setErrors] = useState<FormErrors>({});

  const updateMutation = useMutation({
    mutationFn: (payload: ProviderDefaultUpdate) => setDefaultProvider(payload),
    onSuccess: (config) => {
      // Reflect the saved configuration in the cache before clearing the dirty
      // flag, so the form re-initializes from the saved values instead of the
      // previous server snapshot while the refetch is in flight.
      queryClient.setQueryData<ProviderListResponse>(qk.providers(), (current) => {
        if (!current) return current;
        const exists = current.items.some((item) => item.id === config.id);
        const items = current.items.map((item) =>
          item.id === config.id ? config : item.is_default ? { ...item, is_default: false } : item,
        );
        return { ...current, items: exists ? items : [config, ...items] };
      });
      setDirty(false);
      void queryClient.invalidateQueries({ queryKey: qk.providers() });
      toast.success('Provider settings saved', `${humanizeToken(config.provider)} · ${config.model}`);
    },
  });

  // Initialize from the server whenever the form is clean and fresh data arrives.
  useEffect(() => {
    if (!providersQuery.data || dirty) return;
    setForm(initialState(defaultConfig, deepseekConfigured));
    setErrors({});
  }, [providersQuery.data, defaultConfig, deepseekConfigured, dirty]);

  const serverErrors = serverFieldErrors(updateMutation.error) as FormErrors;

  const markDirty = () => {
    setDirty(true);
    if (updateMutation.isError) updateMutation.reset();
  };

  const setField = <K extends keyof ProviderFormState>(key: K, value: ProviderFormState[K]) => {
    setForm((current) => ({ ...current, [key]: value }));
    markDirty();
    if (errors[key as keyof FormErrors]) {
      setErrors((current) => ({ ...current, [key]: undefined }));
    }
  };

  const handleProviderChange = (nextProvider: ProviderId) => {
    setForm((current) => {
      // Replace the model only when it is empty or still a documented default;
      // never clobber a custom model identifier the user typed.
      const knownDefaults = Object.values(MODEL_SUGGESTIONS).flatMap((entry) => entry.models);
      const trimmed = current.model.trim();
      const replaceModel = trimmed.length === 0 || knownDefaults.includes(trimmed);
      return {
        ...current,
        provider: nextProvider,
        model: replaceModel ? MODEL_SUGGESTIONS[nextProvider].defaultModel : current.model,
      };
    });
    markDirty();
    if (errors.provider || errors.model) {
      setErrors((current) => ({ ...current, provider: undefined, model: undefined }));
    }
  };

  const discardChanges = () => {
    setDirty(false);
    setErrors({});
    updateMutation.reset();
    setForm(initialState(defaultConfig, deepseekConfigured));
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextErrors: FormErrors = {};
    const model = form.model.trim();
    if (!model) nextErrors.model = 'Enter the model identifier.';
    else if (model.length > 128) nextErrors.model = 'Keep the model identifier to 128 characters or fewer.';

    const temperature = parseNumber(form.temperature);
    if (temperature === null || temperature < 0 || temperature > 2) {
      nextErrors.temperature = 'Temperature must be a number between 0 and 2.';
    }
    const maxTokens = parseNumber(form.maxTokens);
    if (maxTokens === null || !Number.isInteger(maxTokens) || maxTokens < 1 || maxTokens > 32_768) {
      nextErrors.max_tokens = 'Use a whole number between 1 and 32,768.';
    }
    const timeout = parseNumber(form.timeoutSeconds);
    if (timeout === null || timeout <= 0 || timeout > 600) {
      nextErrors.timeout_seconds = 'Use a timeout greater than 0 and at most 600 seconds.';
    }
    const retries = parseNumber(form.maxRetries);
    if (retries === null || !Number.isInteger(retries) || retries < 0 || retries > 5) {
      nextErrors.max_retries = 'Use a whole number between 0 and 5 retries.';
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    // base_url is shown read-only (operator-managed). If the provider is
    // unchanged, send the existing value so the API does not clear a custom
    // endpoint. Switching provider intentionally lets the API apply its default.
    const preserveBaseUrl =
      defaultConfig?.base_url && form.provider === asProvider(defaultConfig.provider)
        ? { base_url: defaultConfig.base_url }
        : {};
    const payload: ProviderDefaultUpdate = {
      provider: form.provider,
      model,
      ...preserveBaseUrl,
      temperature: temperature as number,
      max_tokens: maxTokens as number,
      timeout_seconds: timeout as number,
      max_retries: retries as number,
      thinking: form.thinking,
    };
    updateMutation.mutate(payload);
  };

  const selectedProviderConfigured = form.provider === 'mock' || (deepseekConfigured && paidCallsAllowed);
  const selectedProviderLabel =
    PROVIDER_OPTIONS.find((option) => option.value === form.provider)?.label ?? humanizeToken(form.provider);
  const suggestions = MODEL_SUGGESTIONS[form.provider];

  return (
    <Card className="overflow-hidden" id="provider">
      <CardHeader>
        <div>
          <CardTitle>Provider &amp; model</CardTitle>
          <CardDescription>
            The default model provider for this workspace and its safe, non-secret generation
            settings. Credentials are managed only on the API server.
          </CardDescription>
        </div>
        <ShieldCheck aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
      </CardHeader>

      <CardContent className="space-y-5 pt-4">
        {providersQuery.isPending ? (
          <div role="status" aria-live="polite" className="space-y-4">
            <span className="sr-only">Loading provider configuration…</span>
            <Skeleton className="h-16 w-full" />
            <SkeletonText lines={2} />
            <div className="grid gap-3 sm:grid-cols-2">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          </div>
        ) : providersQuery.isError ? (
          <FeatureUnavailable
            feature="Provider settings"
            error={providersQuery.error}
            onRetry={() => void providersQuery.refetch()}
          />
        ) : (
          <>
            {/* DeepSeek credential status — boolean only */}
            <div
              className={cn(
                'flex items-start gap-3 rounded-lg border px-3.5 py-3',
                deepseekConfigured
                  ? 'border-success/30 bg-success-soft/50'
                  : 'border-warning/30 bg-warning-soft/60',
              )}
              role="status"
            >
              {deepseekConfigured ? (
                <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-success" />
              ) : (
                <AlertTriangle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
              )}
              <div className="min-w-0">
                <p className="text-[13px] font-medium leading-5 text-ink">
                  DeepSeek API key:{' '}
                  {deepseekConfigured ? 'configured on the server' : 'not configured on the server'}
                </p>
                <p className="mt-0.5 text-xs leading-5 text-ink-soft">
                  {deepseekConfigured
                    ? 'The API reports this as a boolean. The key stays in the API server environment and is never returned, displayed, or stored in this browser.'
                    : 'Set DEEPSEEK_API_KEY in the API server environment and restart it. The key cannot be entered or viewed in this workspace.'}
                </p>
                {!selectedProviderConfigured ? (
                  <p className="mt-1.5 text-xs font-medium leading-5 text-warning">
                    DeepSeek is selected as the default, but DeepSeek-backed calls are currently
                    blocked on this server
                    {!deepseekConfigured ? ' (no DeepSeek API key configured)' : ''}
                    {!paidCallsAllowed ? ' (paid provider calls are disabled)' : ''}. Workflow model
                    calls will fail until the operator changes these server settings — or choose the
                    mock provider.
                  </p>
                ) : null}
              </div>
            </div>

            {/* Paid provider calls allowance — server-side switch, boolean only */}
            <div
              className={cn(
                'flex items-start gap-3 rounded-lg border px-3.5 py-3',
                paidCallsAllowed
                  ? 'border-success/30 bg-success-soft/50'
                  : 'border-line bg-surface-subtle/60',
              )}
              role="status"
            >
              {paidCallsAllowed ? (
                <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-success" />
              ) : (
                <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
              )}
              <div className="min-w-0">
                <p className="text-[13px] font-medium leading-5 text-ink">
                  Paid provider calls: {paidCallsAllowed ? 'allowed' : 'disabled'}
                </p>
                <p className="mt-0.5 text-xs leading-5 text-ink-soft">
                  {paidCallsAllowed
                    ? 'The server operator has allowed paid model-provider calls. DeepSeek-backed stages can consume provider quota.'
                    : 'Paid DeepSeek calls are disabled by default. DeepSeek-backed work fails until the server operator sets ORION_ALLOW_PAID_PROVIDER_CALLS=true after reviewing provider pricing and run limits. The mock provider stays available offline and is clearly labelled in runs.'}
                </p>
              </div>
            </div>

            <div className="flex items-start gap-2 rounded-lg border border-line bg-surface-subtle/60 px-3.5 py-3 text-[12.5px] leading-5 text-ink-soft">
              <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
              <p>
                No secret fields exist on this screen. Provider API keys are configured by the
                operator on the server, never sent through this form, and never rendered here.
              </p>
            </div>

            {/* Current configurations */}
            {providers.length > 0 ? (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="eyebrow">Current configurations</h3>
                  <span className="meta-mono">
                    {providers.length} {providers.length === 1 ? 'entry' : 'entries'}
                  </span>
                </div>
                <ul className="mt-2 space-y-2">
                  {providers.map((item) => (
                    <li
                      key={item.id}
                      className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[13px] font-medium text-ink">{item.name}</span>
                          {item.is_default ? <Badge tone="accent">Default</Badge> : null}
                          <Badge tone="outline">{humanizeToken(item.provider)}</Badge>
                        </div>
                        <p className="mt-1 break-all font-mono text-[12px] text-ink-soft">{item.model}</p>
                        <p className="mt-1 text-[11.5px] leading-5 text-muted">
                          {parametersSummary(item.parameters)}
                        </p>
                        {item.base_url ? (
                          <p className="mt-0.5 break-all font-mono text-[10.5px] text-muted">
                            base_url: {item.base_url}
                          </p>
                        ) : null}
                      </div>
                      <span
                        className="shrink-0 text-[11px] text-muted"
                        title={formatDateTime(item.updated_at)}
                      >
                        Updated {formatRelativeTime(item.updated_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="rounded-lg border border-dashed border-line px-3.5 py-3 text-[13px] leading-5 text-muted">
                No provider configuration is stored yet. Saving the form below creates the workspace
                default.
              </p>
            )}

            {/* Update form */}
            <form id={formId} onSubmit={handleSubmit} className="space-y-4 border-t border-line pt-5" noValidate>
              <div>
                <h3 className="font-serif text-base font-semibold tracking-tight text-ink">
                  Default provider &amp; model
                </h3>
                <p className="mt-0.5 text-xs leading-5 text-muted">
                  Applies to subsequent model calls and new research runs. Model IDs are validated by
                  the API when you save.
                </p>
              </div>

              {updateMutation.isError ? <ErrorState error={updateMutation.error} compact /> : null}

              <div className="grid gap-4 sm:grid-cols-2">
                <Select
                  label="Provider"
                  value={form.provider}
                  onChange={(event) => handleProviderChange(event.target.value as ProviderId)}
                  required
                  error={errors.provider ?? serverErrors.provider}
                  hint="DeepSeek calls the real API and needs both a server-side key and paid calls enabled (ORION_ALLOW_PAID_PROVIDER_CALLS=true). Mock is offline and clearly labelled in runs."
                >
                  {PROVIDER_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>

                <Input
                  label="Model identifier"
                  value={form.model}
                  onChange={(event) => setField('model', event.target.value)}
                  list={datalistId}
                  placeholder={suggestions.defaultModel}
                  maxLength={128}
                  required
                  autoComplete="off"
                  spellCheck={false}
                  error={errors.model ?? serverErrors.model}
                  hint={`Free-text model ID. Documented suggestions for ${selectedProviderLabel}: ${suggestions.models.join(', ')}.`}
                />
                <datalist id={datalistId}>
                  {suggestions.models.map((model) => (
                    <option key={model} value={model} />
                  ))}
                </datalist>
              </div>

              <fieldset>
                <legend className="text-[13px] font-medium leading-5 text-ink">
                  Generation defaults{' '}
                  <span className="ml-1.5 text-xs font-normal text-muted">Optional overrides</span>
                </legend>
                <p className="mt-1 text-xs leading-5 text-muted">
                  Safe, non-secret parameters applied when a request does not override them. Bounds
                  mirror the API schema.
                </p>
                <div className="mt-2.5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <Input
                    label="Temperature"
                    type="number"
                    inputMode="decimal"
                    min={0}
                    max={2}
                    step={0.1}
                    value={form.temperature}
                    onChange={(event) => setField('temperature', event.target.value)}
                    error={errors.temperature ?? serverErrors.temperature}
                    hint="0–2"
                  />
                  <Input
                    label="Max tokens"
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={32768}
                    step={1}
                    value={form.maxTokens}
                    onChange={(event) => setField('maxTokens', event.target.value)}
                    error={errors.max_tokens ?? serverErrors.max_tokens}
                    hint="1–32,768"
                  />
                  <Input
                    label="Timeout (seconds)"
                    type="number"
                    inputMode="decimal"
                    min={0.1}
                    max={600}
                    step={1}
                    value={form.timeoutSeconds}
                    onChange={(event) => setField('timeoutSeconds', event.target.value)}
                    error={errors.timeout_seconds ?? serverErrors.timeout_seconds}
                    hint="0–600"
                  />
                  <Input
                    label="Max retries"
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={5}
                    step={1}
                    value={form.maxRetries}
                    onChange={(event) => setField('maxRetries', event.target.value)}
                    error={errors.max_retries ?? serverErrors.max_retries}
                    hint="0–5"
                  />
                </div>
                <label className="mt-3.5 inline-flex cursor-pointer items-start gap-2.5 text-[13px] leading-5 text-ink-soft">
                  <input
                    type="checkbox"
                    checked={form.thinking}
                    onChange={(event) => setField('thinking', event.target.checked)}
                    className="mt-1 h-4 w-4 rounded border-line-strong accent-[rgb(var(--accent))]"
                  />
                  <span>
                    Enable DeepSeek thinking mode
                    <span className="mt-0.5 block text-xs leading-5 text-muted">
                      DeepSeek-specific; other providers ignore this flag.
                    </span>
                  </span>
                </label>
              </fieldset>

              <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
                <Button
                  type="submit"
                  variant="primary"
                  leftIcon={<Save />}
                  loading={updateMutation.isPending}
                  disabled={!dirty}
                >
                  {updateMutation.isPending ? 'Saving…' : 'Save provider settings'}
                </Button>
                <Button
                  variant="ghost"
                  onClick={discardChanges}
                  disabled={!dirty || updateMutation.isPending}
                >
                  Discard changes
                </Button>
                <p className="text-xs leading-5 text-muted">
                  Saved values apply to subsequent model calls; existing runs keep their recorded
                  provider, model, and configuration snapshot.
                </p>
              </div>
            </form>
          </>
        )}
      </CardContent>
    </Card>
  );
}
