import { QueryClient } from '@tanstack/react-query';

import { ApiError } from '@/lib/errors';

/**
 * Retry policy: only transient failures (network, 429, 5xx) are retried once.
 * Client errors (401/404/409/422) surface immediately — retrying a 404 on a
 * planned endpoint would only delay the "not available yet" state.
 */
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (failureCount >= 1) return false;
  if (error instanceof ApiError) {
    if (error.offline) return true;
    return error.status === 0 || error.status === 429 || error.status >= 500;
  }
  return false;
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      gcTime: 5 * 60_000,
      retry: shouldRetryQuery,
      refetchOnWindowFocus: true,
      refetchOnReconnect: true,
    },
    mutations: {
      retry: false,
    },
  },
});
