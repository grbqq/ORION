import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Info, Microscope, Plus, Trash2 } from 'lucide-react';
import { useEffect, useId, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';

import { Button, buttonClass } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Skeleton } from '@/components/ui/Skeleton';
import { Textarea } from '@/components/ui/Textarea';
import { invalidateCatalog } from '@/hooks/queries';
import { useToast } from '@/hooks/useToast';
import { serverFieldErrors } from '@/lib/errors';
import { createResearch, listProjects } from '@/services/endpoints';
import { qk } from '@/services/queryKeys';
import type { ResearchRead } from '@/types/api';

interface NewResearchDialogProps {
  open: boolean;
  onClose: () => void;
  /** Preselect a project (e.g. when launched from a project card). */
  initialProjectId?: string | null;
  /** Called after creation; takes over closing the dialog. */
  onCreated: (research: ResearchRead) => void;
  /** Offered in the "no projects yet" state: switch to the project dialog. */
  onRequestProject?: () => void;
}

interface FieldErrors {
  projectId?: string;
  title?: string;
  question?: string;
  objectives?: string;
}

export function NewResearchDialog({
  open,
  onClose,
  initialProjectId,
  onCreated,
  onRequestProject,
}: NewResearchDialogProps) {
  const formId = useId();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [projectId, setProjectId] = useState('');
  const [title, setTitle] = useState('');
  const [question, setQuestion] = useState('');
  const [objectives, setObjectives] = useState<string[]>([]);
  const [errors, setErrors] = useState<FieldErrors>({});

  const projectsQuery = useQuery({
    queryKey: qk.projects(100),
    queryFn: ({ signal }) => listProjects({ limit: 100 }, { signal }),
    enabled: open,
    staleTime: 20_000,
  });

  const mutation = useMutation({
    mutationFn: ({ project, payload }: { project: string; payload: Parameters<typeof createResearch>[1] }) =>
      createResearch(project, payload),
    onSuccess: (research) => {
      void invalidateCatalog(queryClient);
      toast.success('Research created', 'Start the workflow from the workspace when you are ready.');
      onCreated(research);
    },
  });

  useEffect(() => {
    if (open) {
      setProjectId(initialProjectId ?? '');
      setTitle('');
      setQuestion('');
      setObjectives([]);
      setErrors({});
      mutation.reset();
    }
    // Reset only when the dialog opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialProjectId]);

  const projects = projectsQuery.data?.items ?? [];
  const effectiveProjectId = projects.some((project) => project.id === projectId)
    ? projectId
    : initialProjectId && projects.some((project) => project.id === initialProjectId)
      ? initialProjectId
      : (projects[0]?.id ?? '');

  const serverErrors = serverFieldErrors(mutation.error);

  const updateObjective = (index: number, value: string) => {
    setObjectives((current) => current.map((item, itemIndex) => (itemIndex === index ? value : item)));
    if (errors.objectives) setErrors((current) => ({ ...current, objectives: undefined }));
  };

  const removeObjective = (index: number) => {
    setObjectives((current) => current.filter((_, itemIndex) => itemIndex !== index));
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextErrors: FieldErrors = {};
    const trimmedQuestion = question.trim();
    if (!effectiveProjectId) nextErrors.projectId = 'Choose a project for this research.';
    if (title.trim().length > 300) nextErrors.title = 'Keep the title to 300 characters or fewer.';
    if (trimmedQuestion.length < 5) nextErrors.question = 'A research question needs at least 5 characters.';
    else if (trimmedQuestion.length > 5000) nextErrors.question = 'Keep the question to 5,000 characters or fewer.';
    const tooLong = objectives.some((objective) => objective.trim().length > 500);
    if (tooLong) nextErrors.objectives = 'Each objective must be 500 characters or fewer.';
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    const cleanedObjectives = objectives.map((item) => item.trim()).filter(Boolean);
    mutation.mutate({
      project: effectiveProjectId,
      payload: {
        question: trimmedQuestion,
        ...(title.trim() ? { title: title.trim() } : {}),
        objectives: cleanedObjectives,
      },
    });
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      preventClose={mutation.isPending}
      title="New research"
      description="A research investigation is anchored by one focused question. The workflow will search literature, form hypotheses, and design experiments."
      size="lg"
      footer={
        projects.length > 0 ? (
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
              Create research
            </Button>
          </>
        ) : (
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        )
      }
    >
      {projectsQuery.isPending ? (
        <div role="status" aria-live="polite" className="space-y-3">
          <span className="sr-only">Loading projects…</span>
          <Skeleton className="h-4 w-28" />
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-4 w-28" />
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : projectsQuery.isError ? (
        <ErrorState error={projectsQuery.error} onRetry={() => void projectsQuery.refetch()} />
      ) : projects.length === 0 ? (
        <EmptyState
          icon={Microscope}
          title="A research needs a project"
          description="Projects group related investigations. Create a project first, then return here to add the research question."
          action={
            onRequestProject ? (
              <Button variant="primary" onClick={onRequestProject} leftIcon={<Plus />}>
                Create a project
              </Button>
            ) : (
              <Link to="/" className={buttonClass({ variant: 'primary' })}>
                Go to overview
              </Link>
            )
          }
        />
      ) : (
        <form id={formId} onSubmit={handleSubmit} className="space-y-5" noValidate>
          {mutation.isError ? <ErrorState error={mutation.error} compact /> : null}

          <Select
            label="Project"
            value={effectiveProjectId}
            onChange={(event) => {
              setProjectId(event.target.value);
              if (errors.projectId) setErrors((current) => ({ ...current, projectId: undefined }));
            }}
            required
            error={errors.projectId ?? serverErrors.project}
            hint="Research is scoped to one project. This determines the project that becomes active."
          >
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.title}
              </option>
            ))}
          </Select>

          <Textarea
            label="Research question"
            value={question}
            onChange={(event) => {
              setQuestion(event.target.value);
              if (errors.question) setErrors((current) => ({ ...current, question: undefined }));
            }}
            placeholder="e.g. Does repeated sampling change a model's answer to the same retrieval-augmented prompt?"
            rows={3}
            required
            error={errors.question ?? serverErrors.question}
            hint="Be specific and answerable. 5–5,000 characters. The question anchors every later step."
            autoFocus
          />
          <div className="-mt-3 flex justify-end">
            <span className="meta-mono">{question.trim().length.toLocaleString()} / 5,000</span>
          </div>

          <Input
            label="Short title"
            optional
            value={title}
            onChange={(event) => {
              setTitle(event.target.value);
              if (errors.title) setErrors((current) => ({ ...current, title: undefined }));
            }}
            placeholder="Derived from the question when left empty"
            maxLength={300}
            error={errors.title ?? serverErrors.title}
          />

          <fieldset>
            <legend className="text-[13px] font-medium leading-5 text-ink">
              Objectives <span className="ml-1.5 text-xs font-normal text-muted">Optional</span>
            </legend>
            <p className="mt-1 text-xs leading-5 text-muted">
              What should this investigation achieve? Each objective is one short, testable statement.
            </p>
            <div className="mt-2.5 space-y-2">
              {objectives.map((objective, index) => (
                <div key={index} className="flex items-end gap-2">
                  <Input
                    label={`Objective ${index + 1}`}
                    hideLabel
                    value={objective}
                    onChange={(event) => updateObjective(index, event.target.value)}
                    placeholder={`Objective ${index + 1}`}
                    maxLength={500}
                    containerClassName="flex-1"
                    autoComplete="off"
                  />
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => removeObjective(index)}
                    aria-label={`Remove objective ${index + 1}`}
                    title="Remove objective"
                  >
                    <Trash2 aria-hidden="true" className="h-4 w-4" />
                  </Button>
                </div>
              ))}
            </div>
            {errors.objectives ? (
              <p className="mt-1.5 text-xs font-medium text-danger">{errors.objectives}</p>
            ) : null}
            <Button
              variant="secondary"
              size="sm"
              className="mt-3"
              onClick={() => setObjectives((current) => [...current, ''])}
              leftIcon={<Plus />}
              disabled={objectives.length >= 20}
            >
              Add objective
            </Button>
            {objectives.length >= 20 ? (
              <span className="ml-2 text-xs text-muted">Up to 20 objectives.</span>
            ) : null}
          </fieldset>

          <div className="flex items-start gap-2 rounded-lg border border-accent/20 bg-accent-soft/50 px-3.5 py-3 text-[13px] leading-5 text-ink-soft">
            <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
            <p>
              Next: open the workspace and start the workflow. Literature search, hypothesis
              generation, and experiment design run in the background — you approve experiments
              before they run.
            </p>
          </div>
        </form>
      )}
    </Dialog>
  );
}
