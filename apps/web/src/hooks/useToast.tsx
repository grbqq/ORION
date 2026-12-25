import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { CheckCircle2, Info, X, XCircle } from 'lucide-react';

import { errorToMessage } from '@/lib/errors';
import { cn } from '@/lib/cn';

type ToastTone = 'success' | 'error' | 'info';

interface ToastItem {
  id: number;
  tone: ToastTone;
  title: string;
  description?: string;
}

interface ToastApi {
  success: (title: string, description?: string) => void;
  info: (title: string, description?: string) => void;
  /** Accepts an API error (formatted automatically) or a plain title. */
  error: (errorOrTitle: unknown, description?: string) => void;
  dismiss: (id: number) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

const TONE_STYLES: Record<ToastTone, { border: string; icon: string }> = {
  success: { border: 'border-l-success', icon: 'text-success' },
  error: { border: 'border-l-danger', icon: 'text-danger' },
  info: { border: 'border-l-accent', icon: 'text-accent' },
};

function ToastIcon({ tone }: { tone: ToastTone }) {
  if (tone === 'success') return <CheckCircle2 aria-hidden="true" className="h-5 w-5" />;
  if (tone === 'error') return <XCircle aria-hidden="true" className="h-5 w-5" />;
  return <Info aria-hidden="true" className="h-5 w-5" />;
}

/**
 * Lightweight toast host. Feedback for mutations is announced via an
 * aria-live region; errors never replace inline error states, they only
 * confirm what just happened.
 */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const counter = useRef(0);
  const timers = useRef(new Map<number, number>());

  const dismiss = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
    const timer = timers.current.get(id);
    if (timer) {
      window.clearTimeout(timer);
      timers.current.delete(id);
    }
  }, []);

  const push = useCallback(
    (tone: ToastTone, title: string, description?: string) => {
      counter.current += 1;
      const id = counter.current;
      setToasts((current) => [...current.slice(-3), { id, tone, title, description }]);
      const timeout = window.setTimeout(() => dismiss(id), tone === 'error' ? 8000 : 5000);
      timers.current.set(id, timeout);
    },
    [dismiss],
  );

  useEffect(
    () => () => {
      for (const timer of timers.current.values()) window.clearTimeout(timer);
      timers.current.clear();
    },
    [],
  );

  const api = useMemo<ToastApi>(
    () => ({
      success: (title, description) => push('success', title, description),
      info: (title, description) => push('info', title, description),
      error: (errorOrTitle, description) => {
        if (typeof errorOrTitle === 'string') push('error', errorOrTitle, description);
        else push('error', errorToMessage(errorOrTitle));
      },
      dismiss,
    }),
    [push, dismiss],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="pointer-events-none fixed inset-x-0 bottom-0 z-[90] flex flex-col items-center gap-2 p-4 sm:items-end sm:p-6"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role={toast.tone === 'error' ? 'alert' : 'status'}
            className={cn(
              'pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-lg border border-l-[3px] border-line bg-surface-raised p-3.5 pl-3 shadow-raised animate-rise-in',
              TONE_STYLES[toast.tone].border,
            )}
          >
            <span className={cn('mt-0.5 shrink-0', TONE_STYLES[toast.tone].icon)}>
              <ToastIcon tone={toast.tone} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-ink">{toast.title}</p>
              {toast.description ? (
                <p className="mt-0.5 text-[13px] leading-5 text-ink-soft">{toast.description}</p>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => dismiss(toast.id)}
              aria-label="Dismiss notification"
              className="-mr-1 -mt-1 rounded p-1 text-muted transition-colors hover:bg-surface-subtle hover:text-ink"
            >
              <X aria-hidden="true" className="h-4 w-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const context = useContext(ToastContext);
  if (!context) throw new Error('useToast must be used inside ToastProvider');
  return context;
}
