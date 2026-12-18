import { createContext, useCallback, useContext, useEffect, useState, ReactNode } from 'react';
import { apiFetch } from './api';
import { deviceHeaders } from './device';
import { endAdminSession } from './admin';
import { metaTrack } from './metaTracking';
import { trackEvent } from './presence';

export interface User {
  id: number;
  email: string;
  credits: number;
  generations_used: number;
  is_admin: boolean;
  email_verified?: boolean;
  /** The signup credit was withheld (a network or device that already had
   * one): the Account page says lib/antiFarming BONUS_WITHHELD_MESSAGE. */
  signup_bonus_withheld?: boolean;
  created_at: string | null;
}

interface AuthContextValue {
  token: string | null;
  user: User | null;
  login: (email: string, password: string) => Promise<User>;
  register: (email: string, password: string) => Promise<User>;
  loginWithGoogle: (credential: string) => Promise<User>;
  forgotPassword: (email: string) => Promise<void>;
  resetPassword: (token: string, newPassword: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  // Storage can throw (blocked site data, a private window) and the stored
  // user can be damaged JSON; either one, unguarded here, left every route a
  // blank page. A visitor we can't read a login for is signed out.
  const [token, setToken] = useState<string | null>(() => {
    try { return localStorage.getItem('rpforge_token'); } catch { return null; }
  });
  const [user, setUser] = useState<User | null>(() => {
    try {
      const raw = localStorage.getItem('rpforge_user');
      const parsed = raw ? JSON.parse(raw) : null;
      return parsed && typeof parsed === 'object' ? parsed : null;
    } catch {
      try { localStorage.removeItem('rpforge_user'); } catch { /* storage is unavailable */ }
      return null;
    }
  });

  const persist = (t: string, u: User) => {
    localStorage.setItem('rpforge_token', t);
    localStorage.setItem('rpforge_user', JSON.stringify(u));
    setToken(t);
    setUser(u);
  };

  const login = useCallback(async (email: string, password: string): Promise<User> => {
    const data = await apiFetch<{ access_token: string; user: User }>('/auth/login', {
      method: 'POST',
      headers: deviceHeaders(),
      body: JSON.stringify({ email, password }),
    });
    persist(data.access_token, data.user);
    trackEvent('action', 'Logged in');
    return data.user;
  }, []);

  const register = useCallback(async (email: string, password: string): Promise<User> => {
    const data = await apiFetch<{ access_token: string; user: User }>('/auth/register', {
      method: 'POST',
      headers: deviceHeaders(),
      body: JSON.stringify({ email, password }),
    });
    persist(data.access_token, data.user);
    trackEvent('action', 'Signed up');
    return data.user;
  }, []);

  const loginWithGoogle = useCallback(async (credential: string): Promise<User> => {
    const data = await apiFetch<{ access_token: string; user: User; new_account?: boolean }>('/auth/google', {
      method: 'POST',
      headers: deviceHeaders(),
      body: JSON.stringify({ credential }),
    });
    persist(data.access_token, data.user);
    trackEvent('action', 'Signed in with Google');
    // A new account (Google verified its address): the Meta Pixel's
    // CompleteRegistration, with consent only (lib/metaTracking.ts).
    if (data.new_account) metaTrack('CompleteRegistration', { content_name: 'google', status: true });
    return data.user;
  }, []);

  const forgotPassword = useCallback(async (email: string): Promise<void> => {
    await apiFetch('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    });
  }, []);

  const resetPassword = useCallback(async (token: string, newPassword: string): Promise<void> => {
    await apiFetch('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, new_password: newPassword }),
    });
  }, []);

  const logout = useCallback(() => {
    // Close the admin session first: its request still needs the login token.
    void endAdminSession();
    localStorage.removeItem('rpforge_token');
    localStorage.removeItem('rpforge_user');
    setToken(null);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    if (!token) return;
    try {
      const me = await apiFetch<User>('/auth/me');
      if (localStorage.getItem('rpforge_token') !== token) return;
      localStorage.setItem('rpforge_user', JSON.stringify(me));
      setUser(me);
    } catch {
      /* ignore — stale token will get caught on next protected call */
    }
  }, [token]);

  useEffect(() => {
    void refreshUser();
    const onFocus = () => { void refreshUser(); };
    window.addEventListener('focus', onFocus);
    return () => window.removeEventListener('focus', onFocus);
  }, [refreshUser]);

  // Cross-tab auth sync
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === 'rpforge_token') setToken(e.newValue);
      if (e.key === 'rpforge_user')  setUser(e.newValue ? JSON.parse(e.newValue) : null);
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, []);

  return (
    <AuthContext.Provider value={{ token, user, login, register, loginWithGoogle, forgotPassword, resetPassword, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within <AuthProvider>');
  return ctx;
}
