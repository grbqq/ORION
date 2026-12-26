import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, BookOpen, CheckCircle2, Info, Search } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';

import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { ResearchRequiredState } from '@/components/common/ResearchRequiredState';
import { ResearchStatusChip, sourceProviderLabel } from '@/components/common/badges';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { Input } from '@/components/ui/Input';
import { PageHeader } from '@/components/ui/PageHeader';
import { Pagination } from '@/components/common/Pagination';
import { Select } from '@/components/ui/Select';
import { Skeleton } from '@/components/ui/Skeleton';
import { Tabs, type TabItem } from '@/components/ui/Tabs';
import { ClaimDetailDialog } from '@/features/claims/ClaimDetailDialog';
import { SourceCard } from '@/features/literature/SourceCard';
import { SourceDetailDialog } from '@/features/literature/SourceDetailDialog';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useDebouncedValue } from '@/hooks/useDebouncedValue';
import { useResearch } from '@/hooks/queries';
import {
  invalidateSourcesQueries,
  useAllSources,
  useResearchSources,
} from '@/hooks/queries';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { useToast } from '@/hooks/useToast';
import { formatNumber, pluralize, truncate } from '@/lib/format';
import { searchSources } from '@/services/endpoints';
import type {
  ProviderFailure,
  SourceSearchRequest,
  SourceSearchResponse,
} from '@/types/api';

const PROVIDER_OPTIONS = [
  { value: 'openalex', label: 'OpenAlex', hint: 'Broad coverage of scholarly works' },
  { value: 'crossref', label: 'Crossref', hint: 'DOI registration metadata' },
] as const;

type ProviderName = (typeof PROVIDER_OPTIONS)[number]['value'];
type SourceScope = 'research' | 'all';

const LIMIT_OPTIONS = [5, 10, 15, 20, 25];
const PAGE_SIZE_OPTIONS = [12, 24, 48];

interface SearchFormState {
  query: string;
  limit: number;
  providers: ProviderName[];
  yearFrom: string;
  yearTo: string;
}

interface SearchFormErrors {
  query?: string;
  providers?: string;
  yearFrom?: string;
  yearTo?: string;
}

const INITIAL_FORM: SearchFormState = {
  query: '',
  limit: 10,
  providers: ['openalex', 'crossref'],
  yearFrom: '',
  yearTo: '',
};

/**
 * Literature explorer: search OpenAlex/Crossref and add sources to the
 * selected research, then browse stored sources with a filter and inspect
 * source metadata, DOI, verification state, and citation relationships.
 *
 * The cross-research browser uses the planned `GET /sources`; until the
 * connected API exposes it, that tab shows an explicit "not available" state.
 */
export default function LiteraturePage() {
  useDocumentTitle('Literature');
  const { selectedId } = useResearchSelection();

  if (!selectedId) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Literature"
          title="Literature explorer"
          description="Search OpenAlex and Crossref for scholarly metadata, add sources to a research, and inspect how they are cited. Metadata retrieval is not independent verification."
        />
        <ResearchRequiredState feature="literature explorer" />
      </div>
    );
  }

  return <LiteratureExplorer key={selectedId} researchId={selectedId} />;
}

function LiteratureExplorer({ researchId }: { researchId: string }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const researchQuery = useResearch(researchId);
  const research = researchQuery.data;

  /* --------------------------------- Search -------------------------------- */
  const [form, setForm] = useState<SearchFormState>(INITIAL_FORM);
  const [formErrors, setFormErrors] = useState<SearchFormErrors>({});

  const searchMutation = useMutation({
    mutationFn: (payload: SourceSearchRequest) => searchSources(researchId, payload),
    onSuccess: (result) => {
      invalidateSourcesQueries(queryClient, researchId);
      setScope('research');
      setFilter('');
      setOffset(0);
      const newCount = result.new_sources;
      const existing = result.existing_sources;
      toast.success(
        `Search complete: ${newCount} new ${pluralize(newCount, 'source')} stored`,
        existing > 0
          ? `${existing} ${pluralize(existing, 'record')} were already in this research.`
          : 'Results are stored as unverified bibliographic metadata.',
      );
    },
  });

  const updateForm = <K extends keyof SearchFormState>(key: K, value: SearchFormState[K]) => {
    setForm((current) => ({ ...current, [key]: value }));
    if (formErrors[key as keyof SearchFormErrors]) {
      setFormErrors((current) => ({ ...current, [key]: undefined }));
    }
    if (searchMutation.isError) searchMutation.reset();
  };

  const toggleProvider = (provider: ProviderName) => {
    setForm((current) => {
      const active = current.providers.includes(provider);
      return {
        ...current,
        providers: active
          ? current.providers.filter((item) => item !== provider)
          : [...current.providers, provider],
      };
    });
    if (formErrors.providers) setFormErrors((current) => ({ ...current, providers: undefined }));
    if (searchMutation.isError) searchMutation.reset();
  };

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextErrors: SearchFormErrors = {};
    const query = form.query.trim();
    if (query.length < 3) nextErrors.query = 'Enter at least 3 characters to search.';
    else if (query.length > 500) nextErrors.query = 'Keep the query to 500 characters or fewer.';
    if (form.providers.length === 0) nextErrors.providers = 'Select at least one provider.';

    const parseYear = (raw: string, label: string): number | null => {
      const trimmed = raw.trim();
      if (!trimmed) return null;
      if (!/^\d+$/.test(trimmed)) {
        nextErrors[label === 'from' ? 'yearFrom' : 'yearTo'] = 'Use a four-digit year.';
        return null;
      }
      const year = Number(trimmed);
      if (year < 1500 || year > 2100) {
        nextErrors[label === 'from' ? 'yearFrom' : 'yearTo'] = 'Year must be between 1500 and 2100.';
        return null;
      }
      return year;
    };
    const yearFrom = parseYear(form.yearFrom, 'from');
    const yearTo = parseYear(form.yearTo, 'to');
    if (yearFrom !== null && yearTo !== null && yearFrom > yearTo) {
      nextErrors.yearFrom = 'Start year must be on or before end year.';
    }

    setFormErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    const payload: SourceSearchRequest = {
      query,
      limit: form.limit,
      providers: form.providers,
      year_from: yearFrom,
      year_to: yearTo,
    };
    searchMutation.mutate(payload);
  };

  /* ------------------------------ Sources browser --------------------------- */
  const [scope, setScope] = useState<SourceScope>('research');
  const [filter, setFilter] = useState('');
  const debouncedFilter = useDebouncedValue(filter.trim(), 350);
  const [pageSize, setPageSize] = useState(12);
  const [offset, setOffset] = useState(0);
  const [detailSourceId, setDetailSourceId] = useState<string | null>(null);
  const [claimDetailId, setClaimDetailId] = useState<string | null>(null);

  const researchSourcesQuery = useResearchSources(
    researchId,
    { q: debouncedFilter || undefined, limit: pageSize, offset },
    { enabled: scope === 'research' },
  );
  const allSourcesQuery = useAllSources(
    { q: debouncedFilter || undefined, limit: pageSize, offset },
    { enabled: scope === 'all' },
  );
  const activeSourcesQuery = scope === 'research' ? researchSourcesQuery : allSourcesQuery;
  const sourcePage = activeSourcesQuery.data;

  const scopeTabs: Array<TabItem<SourceScope>> = [
    { value: 'research', label: 'This research' },
    { value: 'all', label: 'All research' },
  ];

  const handleScopeChange = (next: SourceScope) => {
    setScope(next);
    setOffset(0);
  };

  const result = searchMutation.data;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Literature"
        title="Literature explorer"
        description="Search OpenAlex and Crossref for bibliographic metadata, add sources to this research, then inspect verification state, DOI, and citation relationships."
        meta={
          <>
            <span className="text-xs text-muted">Research</span>
            <Link to={`/research/${researchId}`} className="link text-[13px]">
              {research?.title ?? 'Open research workspace'}
            </Link>
            {research ? <ResearchStatusChip status={research.status} /> : null}
          </>
        }
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-line bg-surface-subtle/70 px-4 py-3 text-[13px] leading-5 text-ink-soft">
        <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p>
          Searching stores <span className="font-medium text-ink">bibliographic metadata only</span>{' '}
          — no full texts or PDFs are downloaded. New records are saved as{' '}
          <span className="font-medium text-ink">UNVERIFIED</span>; metadata retrieval is not
          independent verification. Citation links have their own verification status.
        </p>
      </div>

      {/* ---------------------------------- Search ------------------------------- */}
      <Card className="overflow-hidden">
        <CardHeader>
          <div>
            <CardTitle>Search scholarly metadata</CardTitle>
            <CardDescription>
              Query OpenAlex and/or Crossref. New records are added to this research; duplicates
              are merged into existing sources.
            </CardDescription>
          </div>
          <Search aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
        </CardHeader>
        <CardContent className="space-y-4 pt-4">
          <form onSubmit={handleSearch} className="space-y-4" noValidate>
            {searchMutation.isError ? (
              <ErrorState
                error={searchMutation.error}
                compact
                onRetry={
                  searchMutation.variables
                    ? () => searchMutation.mutate(searchMutation.variables as SourceSearchRequest)
                    : undefined
                }
              />
            ) : null}

            <Input
              label="Search query"
              value={form.query}
              onChange={(event) => updateForm('query', event.target.value)}
              placeholder="e.g. retrieval augmented generation evaluation"
              maxLength={500}
              required
              autoComplete="off"
              error={formErrors.query}
              hint="3–500 characters. Uses the selected research as the destination for new sources."
            />

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <fieldset className="sm:col-span-2 lg:col-span-1">
                <legend className="text-[13px] font-medium leading-5 text-ink">
                  Providers
                  <span aria-hidden="true" className="ml-0.5 text-danger">
                    *
                  </span>
                </legend>
                <div className="mt-1 flex flex-wrap gap-x-4 gap-y-2">
                  {PROVIDER_OPTIONS.map((provider) => (
                    <label
                      key={provider.value}
                      className="inline-flex cursor-pointer items-center gap-2 text-[13px] text-ink-soft"
                    >
                      <input
                        type="checkbox"
                        checked={form.providers.includes(provider.value)}
                        onChange={() => toggleProvider(provider.value)}
                        className="h-4 w-4 rounded border-line-strong accent-[rgb(var(--accent))]"
                        aria-describedby={formErrors.providers ? 'providers-error' : undefined}
                      />
                      {provider.label}
                    </label>
                  ))}
                </div>
                {formErrors.providers ? (
                  <p id="providers-error" className="mt-1 text-xs font-medium leading-5 text-danger">
                    {formErrors.providers}
                  </p>
                ) : (
                  <p className="mt-1 text-xs leading-5 text-muted">At least one is required.</p>
                )}
              </fieldset>

              <Select
                label="Results per provider"
                value={String(form.limit)}
                onChange={(event) => updateForm('limit', Number(event.target.value))}
                hint="1–25; duplicates may reduce the count."
              >
                {LIMIT_OPTIONS.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </Select>

              <Input
                label="Year from"
                optional
                type="number"
                inputMode="numeric"
                min={1500}
                max={2100}
                value={form.yearFrom}
                onChange={(event) => updateForm('yearFrom', event.target.value)}
                placeholder="e.g. 2020"
                error={formErrors.yearFrom}
              />
              <Input
                label="Year to"
                optional
                type="number"
                inputMode="numeric"
                min={1500}
                max={2100}
                value={form.yearTo}
                onChange={(event) => updateForm('yearTo', event.target.value)}
                placeholder="e.g. 2026"
                error={formErrors.yearTo}
              />
            </div>

            <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
              <Button
                type="submit"
                variant="primary"
                loading={searchMutation.isPending}
                leftIcon={<Search />}
              >
                {searchMutation.isPending ? 'Searching providers…' : 'Search and add sources'}
              </Button>
              <p className="text-xs leading-5 text-muted">
                OpenAlex and Crossref are queried over the network; this can take a few seconds.
                Responses are cached for 15 minutes per provider/query.
              </p>
            </div>
          </form>

          {searchMutation.isPending ? (
            <div
              role="status"
              aria-live="polite"
              className="flex items-center gap-2.5 rounded-lg border border-line bg-surface-subtle px-3.5 py-3 text-[13px] text-ink-soft"
            >
              <span aria-hidden="true" className="h-2 w-2 animate-pulse rounded-full bg-accent" />
              Querying {form.providers.map((provider) => sourceProviderLabel(provider)).join(' and ')} —
              storing new records as they arrive.
            </div>
          ) : null}

          {searchMutation.isSuccess && result ? (
            <SearchSummary result={result} onDismiss={() => searchMutation.reset()} />
          ) : null}
        </CardContent>
      </Card>

      {/* ------------------------------ Stored sources ---------------------------- */}
      <Card className="overflow-hidden">
        <CardHeader>
          <div>
            <CardTitle>Stored sources</CardTitle>
            <CardDescription>
              Browse stored bibliographic records. Select a source to see its metadata, DOI,
              verification state, and citing claims.
            </CardDescription>
          </div>
          {sourcePage ? (
            <span className="shrink-0 rounded-md border border-line bg-surface-subtle px-2 py-1 font-mono text-[10.5px] text-muted">
              {formatNumber(sourcePage.total)} {pluralize(sourcePage.total, 'source')}
            </span>
          ) : null}
        </CardHeader>

        <div className="px-5 pt-4">
          <Tabs items={scopeTabs} value={scope} onValueChange={handleScopeChange} ariaLabel="Source browser scope" />
        </div>

        <CardContent className="space-y-4 pt-4">
          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_170px] sm:items-start">
            <Input
              label="Filter stored sources"
              type="search"
              value={filter}
              onChange={(event) => {
                setFilter(event.target.value);
                setOffset(0);
              }}
              placeholder="Title, abstract, or venue"
              autoComplete="off"
              hint={
                scope === 'all'
                  ? 'Filters stored sources across every research in this workspace.'
                  : 'Filters sources stored in this research. Filtering happens server-side.'
              }
            />
            <Select
              label="Per page"
              value={String(pageSize)}
              onChange={(event) => {
                setPageSize(Number(event.target.value));
                setOffset(0);
              }}
            >
              {PAGE_SIZE_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option} per page
                </option>
              ))}
            </Select>
          </div>

          {scope === 'all' ? (
            <p className="flex items-start gap-2 text-xs leading-5 text-muted">
              <Info aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              Browsing across research uses the workspace-wide sources endpoint. Searching still adds
              new sources to the currently selected research.
            </p>
          ) : null}

          {activeSourcesQuery.isPending ? (
            <div
              role="status"
              aria-live="polite"
              className="grid gap-3 md:grid-cols-2 xl:grid-cols-3"
            >
              <span className="sr-only">Loading stored sources…</span>
              {Array.from({ length: 6 }, (_, index) => (
                <div key={index} className="rounded-xl border border-line bg-surface p-4">
                  <div className="flex gap-2">
                    <Skeleton className="h-5 w-20" />
                    <Skeleton className="h-5 w-24" />
                  </div>
                  <Skeleton className="mt-3 h-4 w-full" />
                  <Skeleton className="mt-2 h-4 w-3/4" />
                  <Skeleton className="mt-3 h-3 w-1/2" />
                  <Skeleton className="mt-4 h-3 w-2/3" />
                </div>
              ))}
            </div>
          ) : activeSourcesQuery.isError ? (
            scope === 'all' ? (
              <FeatureUnavailable
                feature="Cross-research source browser"
                error={activeSourcesQuery.error}
                onRetry={() => void activeSourcesQuery.refetch()}
              />
            ) : (
              <ErrorState
                error={activeSourcesQuery.error}
                onRetry={() => void activeSourcesQuery.refetch()}
              />
            )
          ) : !sourcePage || sourcePage.items.length === 0 ? (
            <EmptyState
              icon={BookOpen}
              compact
              title={
                debouncedFilter
                  ? `No sources match “${truncate(debouncedFilter, 60)}”`
                  : scope === 'all'
                    ? 'No sources stored in this workspace yet'
                    : 'No sources in this research yet'
              }
              description={
                debouncedFilter
                  ? 'Try a shorter or different filter, or search the providers above to add matching records.'
                  : 'Use the search above to query OpenAlex and Crossref. Results are stored as UNVERIFIED bibliographic metadata; verification happens in later stages.'
              }
              action={
                debouncedFilter ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setFilter('');
                      setOffset(0);
                    }}
                  >
                    Clear filter
                  </Button>
                ) : null
              }
            />
          ) : (
            <>
              <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {sourcePage.items.map((source) => (
                  <li key={source.id} className="h-full">
                    <SourceCard source={source} onOpen={setDetailSourceId} />
                  </li>
                ))}
              </ul>
              <Pagination
                total={sourcePage.total}
                limit={sourcePage.limit}
                offset={sourcePage.offset}
                onOffsetChange={setOffset}
                itemLabel="sources"
              />
              {activeSourcesQuery.isFetching ? (
                <p className="text-[11px] text-muted" role="status" aria-live="polite">
                  Updating results…
                </p>
              ) : null}
            </>
          )}
        </CardContent>
      </Card>

      <SourceDetailDialog
        sourceId={detailSourceId}
        onClose={() => setDetailSourceId(null)}
        onOpenClaim={(claimId) => {
          // Move from the source inspector to the claim inspector without
          // stacking two source/claim dialogs.
          setDetailSourceId(null);
          setClaimDetailId(claimId);
        }}
      />
      <ClaimDetailDialog
        key={claimDetailId ?? 'closed'}
        claimId={claimDetailId}
        onClose={() => setClaimDetailId(null)}
      />
    </div>
  );
}

interface SearchSummaryProps {
  result: SourceSearchResponse;
  onDismiss: () => void;
}

function SearchSummary({ result, onDismiss }: SearchSummaryProps) {
  const totals = Object.entries(result.provider_totals ?? {});
  return (
    <section
      role="status"
      aria-live="polite"
      aria-label="Search summary"
      className="rounded-xl border border-success/30 bg-success-soft/40 p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-[13px] font-semibold text-ink">
            <CheckCircle2 aria-hidden="true" className="h-4 w-4 text-success" />
            Search complete
          </p>
          <p className="mt-0.5 break-words text-xs text-muted">
            Query: “{truncate(result.query, 140)}”
          </p>
        </div>
        <button
          type="button"
          onClick={onDismiss}
          className="rounded-md px-2 py-1 text-xs font-medium text-muted underline-offset-2 hover:text-ink hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50"
        >
          Dismiss summary
        </button>
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <SummaryStat label="New sources stored" value={formatNumber(result.new_sources)} />
        <SummaryStat label="Already stored" value={formatNumber(result.existing_sources)} />
        <SummaryStat label="Results returned" value={formatNumber(result.items.length)} />
        <SummaryStat label="Cache hits" value={formatNumber(result.cache_hits)} />
      </dl>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[12px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          Requested:{' '}
          <span className="font-medium text-ink-soft">
            {result.providers_requested.map((provider) => sourceProviderLabel(provider)).join(', ') || 'none'}
          </span>
        </span>
        {result.providers_succeeded.length > 0 ? (
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5 text-success" />
            Succeeded:{' '}
            <span className="font-medium text-ink-soft">
              {result.providers_succeeded.map((provider) => sourceProviderLabel(provider)).join(', ')}
            </span>
          </span>
        ) : null}
      </div>

      {result.providers_failed.length > 0 ? (
        <div className="mt-3 rounded-lg border border-warning/30 bg-warning-soft/60 px-3.5 py-3">
          <p className="flex items-center gap-1.5 text-[12.5px] font-medium text-ink">
            <AlertTriangle aria-hidden="true" className="h-3.5 w-3.5 text-warning" />
            Some providers could not be queried
          </p>
          <ul className="mt-1.5 space-y-1 text-[12.5px] leading-5 text-ink-soft">
            {result.providers_failed.map((failure: ProviderFailure) => (
              <li key={`${failure.provider}-${failure.code}`}>
                <span className="font-medium">{sourceProviderLabel(failure.provider)}</span>: {failure.message}{' '}
                <span className="font-mono text-[10.5px] text-muted">({failure.code})</span>
              </li>
            ))}
          </ul>
          <p className="mt-1.5 text-[11.5px] leading-5 text-muted">
            Results from the remaining providers were still returned and stored.
          </p>
        </div>
      ) : null}

      {result.warnings.length > 0 ? (
        <ul className="mt-3 space-y-1 text-[12.5px] leading-5 text-ink-soft">
          {result.warnings.map((warning, index) => (
            <li key={index} className="flex items-start gap-1.5">
              <Info aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted" />
              <span>{warning}</span>
            </li>
          ))}
        </ul>
      ) : null}

      {totals.length > 0 ? (
        <div className="mt-3 border-t border-success/20 pt-2.5">
          <p className="eyebrow">Provider-reported totals</p>
          <ul className="mt-1 space-y-0.5 text-[11.5px] leading-5 text-muted">
            {totals.map(([provider, total]) => (
              <li key={provider}>
                {sourceProviderLabel(provider)}:{' '}
                {total === null || total === undefined ? 'not reported' : formatNumber(total)} matching
                works
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[11px] leading-4 text-muted">
            These are provider totals for the query, not deduplicated, and do not imply ORION
            retrieved all of them.
          </p>
        </div>
      ) : null}
    </section>
  );
}

function SummaryStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-success/20 bg-surface/70 px-3 py-2">
      <dt className="text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">{label}</dt>
      <dd className="mt-1 font-serif text-xl font-semibold leading-none tracking-tight text-ink">{value}</dd>
    </div>
  );
}
