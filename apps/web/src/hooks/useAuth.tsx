import { useQueryClient } from '@tanstack/react-query';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import {
  TOKEN_STORAGE_KEY,
  clearToken,
  onAuthEvent,
  readToken,
  writeToken,
} from '@/services/tokenStore';

export const SESSION_REJECTED_NOTICE =
  'Your workspace token was rejected or has expired. Paste a valid token from `uv run orion-bootstrap` to reconnect.';

interface AuthContextValue {
  token: string | null;
  isAuthenticated: boolean;
  /** One-time explanation shown on the Connect screen (rejected session, sign-out). */
  notice: string | null;
  signIn: (token: string) => void;
  signOut: (notice?: string | null) => void;
  dismissNotice: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Owns the browser session. The token itself is only ever read from the token
 * store; components never receive it except through `isAuthenticated` or by
 * reading the store inside the API client.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string | null>(() => readToken());
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const unsubscribe = onAuthEvent((event) => {
      if (event.type === 'token-changed') {
        setToken(readToken());
      } else if (event.type === 'unauthorized') {
        setNotice(SESSION_REJECTED_NOTICE);
        // Drop cached research data immediately so it is not shown to the next user.
        queryClient.clear();
      }
    });
    const onStorage = (event: StorageEvent) => {
      if (event.key === TOKEN_STORAGE_KEY) setToken(readToken());
    };
    window.addEventListener('storage', onStorage);
    return () => {
      unsubscribe();
      window.removeEventListener('storage', onStorage);
    };
  }, [queryClient]);

  const signIn = useCallback((nextToken: string) => {
    const trimmed = nextToken.trim();
    setNotice(null);
    setToken(trimmed);
    writeToken(trimmed);
  }, []);

  const signOut = useCallback(
    (nextNotice: string | null = null) => {
      clearToken();
      setToken(null);
      setNotice(nextNotice);
      queryClient.clear();
    },
    [queryClient],
  );

  const dismissNotice = useCallback(() => setNotice(null), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      isAuthenticated: Boolean(token),
      notice,
      signIn,
      signOut,
      dismissNotice,
    }),
    [token, notice, signIn, signOut, dismissNotice],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
