import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from 'react';

import { cn } from '@/lib/cn';

import { Field, describedBy } from './Field';

export interface InputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'className'> {
  label: string;
  hint?: ReactNode;
  error?: string;
  optional?: boolean;
  hideLabel?: boolean;
  /** Wrapper (label + control + messages) class. */
  containerClassName?: string;
  /** The input element class. */
  className?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { label, hint, error, optional, hideLabel, containerClassName, className, id, required, ...props },
  ref,
) {
  const autoId = useId();
  const inputId = id ?? `input-${autoId}`;
  return (
    <Field
      id={inputId}
      label={label}
      hint={hint}
      error={error}
      required={required}
      optional={optional}
      hideLabel={hideLabel}
      className={containerClassName}
    >
      <input
        ref={ref}
        id={inputId}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(hint && `${inputId}-hint`, error && `${inputId}-error`)}
        className={cn('field-base h-9', error && 'border-danger/70 focus:border-danger focus:ring-danger/20', className)}
        {...props}
      />
    </Field>
  );
});
