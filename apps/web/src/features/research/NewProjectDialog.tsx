import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useEffect, useId, useState, type FormEvent } from 'react';

import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { ErrorState } from '@/components/ui/ErrorState';
import { Input } from '@/components/ui/Input';
import { Textarea } from '@/components/ui/Textarea';
import { invalidateCatalog } from '@/hooks/queries';
import { useToast } from '@/hooks/useToast';
import { serverFieldErrors } from '@/lib/errors';
import { createProject } from '@/services/endpoints';
import type { ProjectRead } from '@/types/api';

interface NewProjectDialogProps {
  open: boolean;
  onClose: () => void;
  /**
   * Called after a project is created. Providing it takes over closing the
   * dialog (the parent might immediately open the "new research" dialog).
   */
  onCreated?: (project: ProjectRead) => void;
}

interface FieldErrors {
  title?: string;
  description?: string;
}

export function NewProjectDialog({ open, onClose, onCreated }: NewProjectDialogProps) {
  const formId = useId();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [errors, setErrors] = useState<FieldErrors>({});

  const mutation = useMutation({
    mutationFn: createProject,
    onSuccess: (project) => {
      void invalidateCatalog(queryClient);
      toast.success('Project created', project.title);
      setTitle('');
      setDescription('');
      setErrors({});
      if (onCreated) onCreated(project);
      else onClose();
    },
  });

  useEffect(() => {
    if (open) {
      setTitle('');
      setDescription('');
      setErrors({});
      mutation.reset();
    }
    // Only reset when the dialog opens; mutation is stable enough for this purpose.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const serverErrors = serverFieldErrors(mutation.error);

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextErrors: FieldErrors = {};
    const trimmedTitle = title.trim();
    const trimmedDescription = description.trim();
    if (!trimmedTitle) nextErrors.title = 'A project needs a short title.';
    else if (trimmedTitle.length > 300) nextErrors.title = 'Keep the title to 300 characters or fewer.';
    if (trimmedDescription.length > 10_000) nextErrors.description = 'Keep the description to 10,000 characters or fewer.';
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;
    mutation.mutate({ title: trimmedTitle, description: trimmedDescription || null });
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      preventClose={mutation.isPending}
      title="New project"
      description="A project groups related research investigations. Research is always created inside a project."
      footer={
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
            Create project
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={handleSubmit} className="space-y-4" noValidate>
        {mutation.isError ? <ErrorState error={mutation.error} compact /> : null}
        <Input
          label="Project title"
          value={title}
          onChange={(event) => {
            setTitle(event.target.value);
            if (errors.title) setErrors((current) => ({ ...current, title: undefined }));
          }}
          placeholder="e.g. Reliability of retrieval-augmented answers"
          maxLength={300}
          required
          autoFocus
          autoComplete="off"
          error={errors.title ?? serverErrors.title}
          hint="A short label shown in lists and the research switcher."
        />
        <Textarea
          label="Description"
          optional
          value={description}
          onChange={(event) => {
            setDescription(event.target.value);
            if (errors.description) setErrors((current) => ({ ...current, description: undefined }));
          }}
          placeholder="Scope, motivation, or what a reader should know about this project."
          rows={4}
          maxLength={10_000}
          error={errors.description ?? serverErrors.description}
        />
      </form>
    </Dialog>
  );
}
