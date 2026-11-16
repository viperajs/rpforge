import { useEffect, useState } from 'react';
import { apiFetch } from './api';
import { DEFAULT_LIMITS, parseLimits, type InputLimits } from './limits';

// GET /limits once per page load: the caps change only with the server's env.
let cached: InputLimits | null = null;
let pending: Promise<InputLimits> | null = null;

export function loadLimits(): Promise<InputLimits> {
  if (cached) return Promise.resolve(cached);
  pending ??= apiFetch('/limits').then(
    (body) => (cached = parseLimits(body)),
    () => { pending = null; return DEFAULT_LIMITS; },  // the defaults; the next page asks again
  );
  return pending;
}

/** The input caps the server enforces (lib/limits.ts), the defaults until
 * GET /limits has answered. */
export function useLimits(): InputLimits {
  const [limits, setLimits] = useState<InputLimits>(cached ?? DEFAULT_LIMITS);
  useEffect(() => {
    let live = true;
    void loadLimits().then((l) => { if (live) setLimits(l); });
    return () => { live = false; };
  }, []);
  return limits;
}
