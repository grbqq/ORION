import { forwardRef, useId, type ReactNode, type TextareaHTMLAttributes } from 'react';

import { cn } from '@/lib/cn';

import { Field, describedBy } from './Field';

export interface TextareaProps extends Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, 'className'> {
  label: string;
  hint?: ReactNode;
  error?: string;
  optional?: boolean;
  hideLabel?: boolean;
  containerClassName?: string;
  className?: string;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(function Textarea(
  { label, hint, error, optional, hideLabel, containerClassName, className, id, required, rows = 4, ...props },
  ref,
) {
  const autoId = useId();
  const textareaId = id ?? `textarea-${autoId}`;
  return (
    <Field
      id={textareaId}
      label={label}
      hint={hint}
      error={error}
      required={required}
      optional={optional}
      hideLabel={hideLabel}
      className={containerClassName}
    >
      <textarea
        ref={ref}
        id={textareaId}
        rows={rows}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(hint && `${textareaId}-hint`, error && `${textareaId}-error`)}
        className={cn('field-base min-h-[80px] resize-y leading-6', error && 'border-danger/70 focus:border-danger focus:ring-danger/20', className)}
        {...props}
      />
    </Field>
  );
});
