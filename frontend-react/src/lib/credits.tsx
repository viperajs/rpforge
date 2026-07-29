import { useCallback, useEffect, useState } from 'react';
import { useAuth } from './auth';
import { apiFetch } from './api';

const CREDITS_EVENT = 'rpforge:credits-changed';

/** Call after anything that changes the balance (generation, purchase return)
 *  so every mounted useCredits() refetches. */
export function notifyCreditsChanged() {
  window.dispatchEvent(new Event(CREDITS_EVENT));
}

/** Live credit balance. null while loading or logged out. */
export function useCredits(): { credits: number | null; refresh: () => void } {
  const { token } = useAuth();
  const [credits, setCredits] = useState<number | null>(null);

  const refresh = useCallback(() => {
    if (!token) { setCredits(null); return; }
    apiFetch<{ credits: number }>('/user/credits')
      .then((d) => setCredits(d.credits))
      .catch(() => { /* silent — badge just stays stale */ });
  }, [token]);

  useEffect(() => {
    refresh();
    window.addEventListener(CREDITS_EVENT, refresh);
    return () => window.removeEventListener(CREDITS_EVENT, refresh);
  }, [refresh]);

  return { credits, refresh };
}
