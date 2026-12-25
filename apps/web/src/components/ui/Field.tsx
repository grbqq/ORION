import type { ReactNode } from 'react';

import { cn } from '@/lib/cn';

interface FieldProps {
  id: string;
  label: string;
  hint?: ReactNode;
  error?: string;
  required?: boolean;
  optional?: boolean;
  hideLabel?: boolean;
  labelClassName?: string;
  className?: string;
  children: ReactNode;
}

/**
 * Label + control wrapper. The control rendered by Input/Textarea/Select is
 * responsible for `aria-invalid` and connecting `aria-describedby` to the
 * same ids used here.
 */
export function Field({ id, label, hint, error, required, optional, hideLabel, labelClassName, className, children }: FieldProps) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  return (
    <div className={cn('flex flex-col gap-1.5', className)}>
      <label
        htmlFor={id}
        className={cn('text-[13px] font-medium leading-5 text-ink', hideLabel && 'sr-only', labelClassName)}
      >
        {label}
        {required ? (
          <span aria-hidden="true" className="ml-0.5 text-danger">
            *
          </span>
        ) : null}
        {optional ? <span className="ml-1.5 text-xs font-normal text-muted">Optional</span> : null}
      </label>
      {children}
      {error ? (
        <p id={errorId} className="text-xs font-medium leading-5 text-danger">
          {error}
        </p>
      ) : null}
      {hint ? (
        <p id={hintId} className="text-xs leading-5 text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function describedBy(...ids: unknown[]): string | undefined {
  const values = ids.filter((id): id is string => typeof id === 'string' && id.length > 0);
  return values.length > 0 ? values.join(' ') : undefined;
}
