import { useMutation, useQueryClient } from '@tanstack/react-query';
import { BookOpen, Info, Plus, Trash2 } from 'lucide-react';
import { useEffect, useId, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';

import { SourceVerificationChip } from '@/components/common/badges';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Skeleton } from '@/components/ui/Skeleton';
import { Textarea } from '@/components/ui/Textarea';
import { invalidateResearchQueries, useResearchSources } from '@/hooks/queries';
import { useToast } from '@/hooks/useToast';
import { cn } from '@/lib/cn';
import { serverFieldErrors } from '@/lib/errors';
import { formatNumber, truncate } from '@/lib/format';
import { VARIABLE_ROLE } from '@/lib/status';
import { createHypothesis } from '@/services/endpoints';
import type {
  HypothesisCreate,
  HypothesisRead,
  SourceRead,
  VariableRole,
} from '@/types/api';

interface NewHypothesisDialogProps {
  open: boolean;
  researchId: string;
  onClose: () => void;
  onCreated: (hypothesis: HypothesisRead) => void;
}

const MAX_LIST_ITEMS = 10;
const MAX_SOURCES = 10;

const ROLE_OPTIONS = (Object.keys(VARIABLE_ROLE) as VariableRole[]).map((role) => ({
  value: role,
  label: VARIABLE_ROLE[role].label,
}));

interface VariableDraft {
  name: string;
  role: VariableRole;
  data_type: string;
  description: string;
  operationalization: string;
}

interface Draft {
  statement: string;
  assumptions: string[];
  expectedObservations: string[];
  falsificationCriteria: string[];
  proposedExperiment: string;
  variables: VariableDraft[];
  sourceIds: string[];
}

interface DraftErrors {
  statement?: string;
  assumptions?: string;
  observations?: string;
  falsification?: string;
  proposedExperiment?: string;
  variables?: string;
  sources?: string;
}

type ListKey = 'assumptions' | 'expectedObservations' | 'falsificationCriteria';

function emptyVariable(): VariableDraft {
  return { name: '', role: 'INDEPENDENT', data_type: 'unknown', description: '', operationalization: '' };
}

function initialDraft(): Draft {
  return {
    statement: '',
    assumptions: [],
    expectedObservations: [''],
    falsificationCriteria: [''],
    proposedExperiment: '',
    variables: [emptyVariable()],
    sourceIds: [],
  };
}

function cleanList(items: string[]): string[] {
  return items.map((item) => item.trim()).filter(Boolean);
}

/**
 * Create a testable hypothesis.
 *
 * The form mirrors the API's validation contract (orion_hypotheses.schemas):
 * statement 10–2000 chars, 1–10 expected observations, 1–10 falsification
 * criteria, 1–10 uniquely named variables, 1–10 supporting source IDs from
 * this research, optional assumptions (≤10), optional proposed experiment.
 * At least one stored source is required, so the dialog explains what to do
 * first when the research has no sources yet.
 */
export function NewHypothesisDialog({ open, researchId, onClose, onCreated }: NewHypothesisDialogProps) {
  const formId = useId();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();

  const [draft, setDraft] = useState<Draft>(initialDraft);
  const [errors, setErrors] = useState<DraftErrors>({});
  const [variableErrors, setVariableErrors] = useState<Record<number, string>>({});

  const sourcesQuery = useResearchSources(
    researchId,
    { limit: 100, offset: 0 },
    { enabled: open },
  );

  const mutation = useMutation({
    mutationFn: (payload: HypothesisCreate) => createHypothesis(researchId, payload),
    onSuccess: (hypothesis) => {
      void invalidateResearchQueries(queryClient, researchId);
      toast.success('Hypothesis created', truncate(hypothesis.statement, 90));
      onCreated(hypothesis);
    },
  });

  useEffect(() => {
    if (open) {
      setDraft(initialDraft());
      setErrors({});
      setVariableErrors({});
      mutation.reset();
    }
    // Reset only on open; mutation identity is intentionally omitted.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const serverErrors = serverFieldErrors(mutation.error);
  const sources = sourcesQuery.data?.items ?? [];
  const selectedSources = new Set(draft.sourceIds);

  const patch = (update: Partial<Draft>) => setDraft((current) => ({ ...current, ...update }));

  const setList = (key: ListKey, values: string[]) => {
    patch({ [key]: values } as Partial<Draft>);
    if (key === 'assumptions' && errors.assumptions) setErrors((current) => ({ ...current, assumptions: undefined }));
    if (key === 'expectedObservations' && errors.observations) setErrors((current) => ({ ...current, observations: undefined }));
    if (key === 'falsificationCriteria' && errors.falsification) setErrors((current) => ({ ...current, falsification: undefined }));
  };

  const updateListItem = (key: ListKey, index: number, value: string) => {
    setList(key, draft[key].map((item, itemIndex) => (itemIndex === index ? value : item)));
  };

  const addListItem = (key: ListKey) => {
    if (draft[key].length >= MAX_LIST_ITEMS) return;
    setList(key, [...draft[key], '']);
  };

  const removeListItem = (key: ListKey, index: number) => {
    setList(key, draft[key].filter((_, itemIndex) => itemIndex !== index));
  };

  const updateVariable = (index: number, update: Partial<VariableDraft>) => {
    patch({
      variables: draft.variables.map((variable, variableIndex) =>
        variableIndex === index ? { ...variable, ...update } : variable,
      ),
    });
    if (update.name !== undefined && variableErrors[index]) {
      setVariableErrors((current) => {
        const next = { ...current };
        delete next[index];
        return next;
      });
    }
    if (errors.variables) setErrors((current) => ({ ...current, variables: undefined }));
  };

  const addVariable = () => {
    if (draft.variables.length >= MAX_LIST_ITEMS) return;
    patch({ variables: [...draft.variables, emptyVariable()] });
  };

  const removeVariable = (index: number) => {
    patch({ variables: draft.variables.filter((_, variableIndex) => variableIndex !== index) });
    setVariableErrors({});
  };

  const toggleSource = (sourceId: string) => {
    if (selectedSources.has(sourceId)) {
      patch({ sourceIds: draft.sourceIds.filter((id) => id !== sourceId) });
      if (errors.sources) setErrors((current) => ({ ...current, sources: undefined }));
    } else if (draft.sourceIds.length >= MAX_SOURCES) {
      setErrors((current) => ({
        ...current,
        sources: `You can link at most ${MAX_SOURCES} supporting sources to one hypothesis.`,
      }));
    } else {
      patch({ sourceIds: [...draft.sourceIds, sourceId] });
      if (errors.sources) setErrors((current) => ({ ...current, sources: undefined }));
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextErrors: DraftErrors = {};
    const nextVariableErrors: Record<number, string> = {};

    const statement = draft.statement.trim();
    if (statement.length < 10) nextErrors.statement = 'A hypothesis needs at least 10 characters.';
    else if (statement.length > 2000) nextErrors.statement = 'Keep the statement to 2,000 characters or fewer.';

    const observations = cleanList(draft.expectedObservations);
    if (observations.length === 0) {
      nextErrors.observations = 'Add at least one expected observation.';
    } else if (draft.expectedObservations.length > MAX_LIST_ITEMS) {
      nextErrors.observations = `Use at most ${MAX_LIST_ITEMS} expected observations.`;
    }

    const falsification = cleanList(draft.falsificationCriteria);
    if (falsification.length === 0) {
      nextErrors.falsification = 'Add at least one falsification criterion — what result would refute this hypothesis?';
    } else if (draft.falsificationCriteria.length > MAX_LIST_ITEMS) {
      nextErrors.falsification = `Use at most ${MAX_LIST_ITEMS} falsification criteria.`;
    }

    const assumptions = cleanList(draft.assumptions);
    if (draft.assumptions.length > MAX_LIST_ITEMS) {
      nextErrors.assumptions = `Use at most ${MAX_LIST_ITEMS} assumptions.`;
    }

    const variables = draft.variables.map((variable) => ({
      name: variable.name.trim(),
      role: variable.role,
      data_type: variable.data_type.trim() || 'unknown',
      description: variable.description.trim() || null,
      operationalization: variable.operationalization.trim() || null,
    }));
    const seenNames = new Map<string, number>();
    variables.forEach((variable, index) => {
      if (!variable.name) {
        nextVariableErrors[index] = 'A variable needs a name.';
      } else if (variable.name.length > 160) {
        nextVariableErrors[index] = 'Keep the name to 160 characters or fewer.';
      } else if (variable.data_type.length > 60) {
        nextVariableErrors[index] = 'Keep the data type to 60 characters or fewer.';
      } else {
        const key = variable.name.toLowerCase();
        if (seenNames.has(key)) nextVariableErrors[index] = 'Variable names must be unique within a hypothesis.';
        else seenNames.set(key, index);
      }
    });
    if (draft.variables.length === 0) nextErrors.variables = 'Add at least one variable.';
    else if (Object.keys(nextVariableErrors).length > 0) nextErrors.variables = 'Fix the highlighted variables.';
    else if (draft.variables.length > MAX_LIST_ITEMS) nextErrors.variables = `Use at most ${MAX_LIST_ITEMS} variables.`;

    if (draft.sourceIds.length === 0) nextErrors.sources = 'Select at least one supporting source.';
    else if (draft.sourceIds.length > MAX_SOURCES) nextErrors.sources = `Select at most ${MAX_SOURCES} supporting sources.`;

    setErrors(nextErrors);
    setVariableErrors(nextVariableErrors);
    if (Object.keys(nextErrors).length > 0 || Object.keys(nextVariableErrors).length > 0) return;

    const payload: HypothesisCreate = {
      statement,
      assumptions,
      expected_observations: observations,
      falsification_criteria: falsification,
      proposed_experiment: draft.proposedExperiment.trim() || null,
      variables,
      source_ids: draft.sourceIds,
    };
    mutation.mutate(payload);
  };

  const noSources = !sourcesQuery.isPending && !sourcesQuery.isError && sources.length === 0;
  const formDisabled = noSources || sourcesQuery.isPending || sourcesQuery.isError;

  return (
    <Dialog
      open={open}
      onClose={onClose}
      preventClose={mutation.isPending}
      title="New hypothesis"
      description="Write a falsifiable statement and the evidence that would count for or against it. Everything is stored against the selected research."
      size="xl"
      footer={
        formDisabled ? (
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        ) : (
          <>
            <Button variant="ghost" onClick={onClose} disabled={mutation.isPending}>
              Cancel
            </Button>
            <Button
              type="submit"
              form={formId}
              variant="primary"
              loading={mutation.isPending}
              leftIcon={<Plus />}
            >
              Create hypothesis
            </Button>
          </>
        )
      }
    >
      {sourcesQuery.isPending ? (
        <div role="status" aria-live="polite" className="space-y-3">
          <span className="sr-only">Loading supporting sources…</span>
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : sourcesQuery.isError ? (
        <ErrorState error={sourcesQuery.error} onRetry={() => void sourcesQuery.refetch()} />
      ) : noSources ? (
        <EmptyState
          icon={BookOpen}
          title="Add a supporting source first"
          description="A hypothesis must be linked to at least one stored source. Search OpenAlex and Crossref in the Literature explorer to add sources to this research, then come back to write the hypothesis."
          action={
            <Button
              variant="primary"
              onClick={() => {
                onClose();
                navigate('/literature');
              }}
            >
              Open literature explorer
            </Button>
          }
        />
      ) : (
        <form id={formId} onSubmit={handleSubmit} className="space-y-6" noValidate>
          {mutation.isError ? <ErrorState error={mutation.error} compact /> : null}

          <div className="flex items-start gap-2 rounded-lg border border-accent/20 bg-accent-soft/50 px-3.5 py-3 text-[12.5px] leading-5 text-ink-soft">
            <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
            <p>
              Fields as marked. Up to 10 entries are allowed per list. Origin is recorded as{' '}
              <span className="font-medium text-ink">user</span> for hypotheses created here.
            </p>
          </div>

          <Textarea
            label="Hypothesis statement"
            value={draft.statement}
            onChange={(event) => {
              patch({ statement: event.target.value });
              if (errors.statement) setErrors((current) => ({ ...current, statement: undefined }));
            }}
            placeholder="e.g. Repeated sampling at temperature 0.7 produces stable answers for retrieval-augmented prompts at least 90% of the time."
            rows={3}
            required
            maxLength={2000}
            autoFocus
            error={errors.statement ?? serverErrors.statement}
            hint={`A single, testable claim. 10–2,000 characters (${draft.statement.trim().length.toLocaleString()} entered).`}
          />

          {/* Variables */}
          <fieldset>
            <legend className="text-[13px] font-medium leading-5 text-ink">
              Variables
              <span aria-hidden="true" className="ml-0.5 text-danger">
                *
              </span>
            </legend>
            <p className="mt-1 text-xs leading-5 text-muted">
              Define 1–10 variables. Names must be unique. Role describes how a variable functions in
              the test; data type and operationalization help the experiment designer.
            </p>
            <div className="mt-2.5 space-y-3">
              {draft.variables.map((variable, index) => (
                <div key={index} className="rounded-lg border border-line bg-surface-subtle/40 p-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <p className="eyebrow pt-1">Variable {index + 1}</p>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => removeVariable(index)}
                      aria-label={`Remove variable ${index + 1}`}
                      title="Remove variable"
                      disabled={draft.variables.length <= 1}
                    >
                      <Trash2 aria-hidden="true" className="h-4 w-4" />
                    </Button>
                  </div>
                  <div className="mt-1 grid gap-3 sm:grid-cols-2">
                    <Input
                      label={`Variable ${index + 1} name`}
                      hideLabel
                      value={variable.name}
                      onChange={(event) => updateVariable(index, { name: event.target.value })}
                      placeholder="Name (e.g. sampling temperature)"
                      maxLength={160}
                      error={variableErrors[index]}
                      autoComplete="off"
                    />
                    <Select
                      label={`Variable ${index + 1} role`}
                      hideLabel
                      value={variable.role}
                      onChange={(event) => updateVariable(index, { role: event.target.value as VariableRole })}
                    >
                      {ROLE_OPTIONS.map((role) => (
                        <option key={role.value} value={role.value}>
                          {role.label}
                        </option>
                      ))}
                    </Select>
                    <Input
                      label={`Variable ${index + 1} data type`}
                      hideLabel
                      value={variable.data_type}
                      onChange={(event) => updateVariable(index, { data_type: event.target.value })}
                      placeholder="Data type (e.g. float, string)"
                      maxLength={60}
                      autoComplete="off"
                    />
                    <Input
                      label={`Variable ${index + 1} description`}
                      hideLabel
                      value={variable.description}
                      onChange={(event) => updateVariable(index, { description: event.target.value })}
                      placeholder="Short description (optional)"
                      maxLength={1000}
                      autoComplete="off"
                    />
                    <Input
                      label={`Variable ${index + 1} operationalization`}
                      hideLabel
                      value={variable.operationalization}
                      onChange={(event) => updateVariable(index, { operationalization: event.target.value })}
                      placeholder="How it is measured or manipulated (optional)"
                      maxLength={1000}
                      autoComplete="off"
                      containerClassName="sm:col-span-2"
                    />
                  </div>
                </div>
              ))}
            </div>
            {errors.variables ?? serverErrors.variables ? (
              <p className="mt-1.5 text-xs font-medium text-danger">
                {errors.variables ?? serverErrors.variables}
              </p>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              className="mt-2.5"
              leftIcon={<Plus />}
              onClick={addVariable}
              disabled={draft.variables.length >= MAX_LIST_ITEMS}
            >
              Add variable
            </Button>
            {draft.variables.length >= MAX_LIST_ITEMS ? (
              <span className="ml-2 text-xs text-muted">Up to {MAX_LIST_ITEMS} variables.</span>
            ) : null}
          </fieldset>

          <div className="grid gap-6 lg:grid-cols-2">
            <StringListEditor
              legend="Expected observations"
              description="What should be observed if the hypothesis holds? At least one is required."
              required
              items={draft.expectedObservations}
              onChange={(index, value) => updateListItem('expectedObservations', index, value)}
              onAdd={() => addListItem('expectedObservations')}
              onRemove={(index) => removeListItem('expectedObservations', index)}
              addLabel="observation"
              placeholder="e.g. At least 90% of repeated answers agree on the key conclusion."
              error={errors.observations ?? serverErrors.expected_observations}
            />
            <StringListEditor
              legend="Falsification criteria"
              description="What result would count against the hypothesis? At least one is required."
              required
              items={draft.falsificationCriteria}
              onChange={(index, value) => updateListItem('falsificationCriteria', index, value)}
              onAdd={() => addListItem('falsificationCriteria')}
              onRemove={(index) => removeListItem('falsificationCriteria', index)}
              addLabel="criterion"
              placeholder="e.g. Answer agreement falls below 90% across repeated samples."
              error={errors.falsification ?? serverErrors.falsification_criteria}
            />
          </div>

          <StringListEditor
            legend="Assumptions"
            description="What must be true for the test to be meaningful? Optional, up to 10."
            items={draft.assumptions}
            onChange={(index, value) => updateListItem('assumptions', index, value)}
            onAdd={() => addListItem('assumptions')}
            onRemove={(index) => removeListItem('assumptions', index)}
            addLabel="assumption"
            placeholder="e.g. The evaluation rubric remains fixed across samples."
            error={errors.assumptions ?? serverErrors.assumptions}
          />

          {/* Supporting sources */}
          <fieldset>
            <legend className="text-[13px] font-medium leading-5 text-ink">
              Supporting sources
              <span aria-hidden="true" className="ml-0.5 text-danger">
                *
              </span>
            </legend>
            <p className="mt-1 text-xs leading-5 text-muted">
              Link 1–10 stored sources that motivate or inform this hypothesis. A stored source is not
              verified evidence; its verification status is shown here.
            </p>
            <div className="mt-2.5 max-h-60 space-y-1.5 overflow-y-auto rounded-lg border border-line p-2">
              {sources.map((source: SourceRead) => {
                const selected = selectedSources.has(source.id);
                return (
                  <label
                    key={source.id}
                    className={cn(
                      'flex cursor-pointer items-start gap-2.5 rounded-md border px-2.5 py-2 transition-colors',
                      selected
                        ? 'border-accent/40 bg-accent-soft/50'
                        : 'border-transparent hover:bg-surface-subtle',
                    )}
                  >
                    <input
                      type="checkbox"
                      checked={selected}
                      onChange={() => toggleSource(source.id)}
                      className="mt-1 h-4 w-4 shrink-0 rounded border-line-strong accent-[rgb(var(--accent))]"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13px] font-medium leading-5 text-ink">{source.title}</span>
                      <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-muted">
                        {source.publication_year ? <span>{source.publication_year}</span> : null}
                        <SourceVerificationChip status={source.verification_status} />
                        {source.doi ? <span className="truncate">{source.doi}</span> : null}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>
            <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-muted">
                {draft.sourceIds.length} of {MAX_SOURCES} selected
                {sourcesQuery.data && sourcesQuery.data.total > sources.length
                  ? ` · showing the first ${sources.length} of ${formatNumber(sourcesQuery.data.total)} sources`
                  : ''}
              </p>
            </div>
            {errors.sources ?? serverErrors.source_ids ? (
              <p className="mt-1 text-xs font-medium text-danger">
                {errors.sources ?? serverErrors.source_ids}
              </p>
            ) : null}
          </fieldset>

          <Textarea
            label="Proposed experiment"
            optional
            value={draft.proposedExperiment}
            onChange={(event) => {
              patch({ proposedExperiment: event.target.value });
              if (errors.proposedExperiment) setErrors((current) => ({ ...current, proposedExperiment: undefined }));
            }}
            placeholder="Describe an experiment that could test this hypothesis. The workflow may use this as a starting point."
            rows={3}
            maxLength={2000}
            error={errors.proposedExperiment ?? serverErrors.proposed_experiment}
          />
        </form>
      )}
    </Dialog>
  );
}

interface StringListEditorProps {
  legend: string;
  description: string;
  required?: boolean;
  items: string[];
  onChange: (index: number, value: string) => void;
  onAdd: () => void;
  onRemove: (index: number) => void;
  addLabel: string;
  placeholder: string;
  error?: string;
}

/** Editable list of short statements (observations, criteria, assumptions). */
function StringListEditor({
  legend,
  description,
  required,
  items,
  onChange,
  onAdd,
  onRemove,
  addLabel,
  placeholder,
  error,
}: StringListEditorProps) {
  return (
    <fieldset>
      <legend className="text-[13px] font-medium leading-5 text-ink">
        {legend}
        {required ? (
          <span aria-hidden="true" className="ml-0.5 text-danger">
            *
          </span>
        ) : (
          <span className="ml-1.5 text-xs font-normal text-muted">Optional</span>
        )}
      </legend>
      <p className="mt-1 text-xs leading-5 text-muted">{description}</p>
      <div className="mt-2.5 space-y-2">
        {items.length === 0 ? (
          <p className="rounded-lg border border-dashed border-line px-3 py-2.5 text-xs text-muted">
            None added yet.
          </p>
        ) : null}
        {items.map((item, index) => (
          <div key={index} className="flex items-end gap-2">
            <Input
              label={`${legend} ${index + 1}`}
              hideLabel
              value={item}
              onChange={(event) => onChange(index, event.target.value)}
              placeholder={placeholder}
              maxLength={1000}
              autoComplete="off"
              containerClassName="flex-1"
            />
            <Button
              variant="ghost"
              size="icon"
              onClick={() => onRemove(index)}
              aria-label={`Remove ${legend.toLowerCase()} ${index + 1}`}
              title={`Remove ${addLabel}`}
            >
              <Trash2 aria-hidden="true" className="h-4 w-4" />
            </Button>
          </div>
        ))}
      </div>
      {error ? <p className="mt-1.5 text-xs font-medium text-danger">{error}</p> : null}
      <Button
        variant="secondary"
        size="sm"
        className="mt-2.5"
        leftIcon={<Plus />}
        onClick={onAdd}
        disabled={items.length >= MAX_LIST_ITEMS}
      >
        Add {addLabel}
      </Button>
      {items.length >= MAX_LIST_ITEMS ? (
        <span className="ml-2 text-xs text-muted">Up to {MAX_LIST_ITEMS}.</span>
      ) : null}
    </fieldset>
  );
}
