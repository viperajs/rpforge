import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch, ApiError } from './api';
import { useAuth } from './auth';
import type { ModelTiers } from '../types';
import { isFramework, type Framework } from '../components/FrameworkPicker';
import { planStatusRecheckMs } from './plan';
import { readTiers, type Platform } from './platform';

/** Shared by ScriptForge and the Converter (2026-10 redesign). */

export const DISCORD_URL = 'https://discord.gg/rfcWARKgpc';

/** The model tiers a ScriptForge build can pick, cheapest first. `plus` is the
 * one sold as Pro: `pro` was already RPForge 2.0's key (backend model_tiers.TIERS). */
export const SCRIPT_TIERS = ['standard', 'plus', 'pro'] as const;

// The empty chat's build ideas and mode cards (lib/emptyState.ts).
export { EXAMPLES, emptyState } from './emptyState';

/** Credit prices come only from GET /models/tiers (backend model_tiers.py).
 * `null` until it answers — nothing is priced from a local copy. `games` are
 * the ones the signed-in account can build for, empty when that is GTA V only
 * (lib/platform.ts), so the answer is read again when the login changes. */
export function useTiers(): { tiers: ModelTiers | null; games: Platform[]; failed: boolean; reload: () => void } {
  const { token } = useAuth();
  const [tiers, setTiers] = useState<ModelTiers | null>(null);
  const [offered, setOffered] = useState<{ token: string | null; games: Platform[] }>({ token: null, games: [] });
  const [failed, setFailed] = useState(false);
  const asked = useRef(0);
  const reload = useCallback(() => {
    const mine = ++asked.current;    // a slower answer to an older login changes nothing
    apiFetch<Record<string, unknown>>('/models/tiers')
      .then((t) => {
        if (mine !== asked.current) return;
        const read = readTiers(t);
        setTiers(read.tiers);
        setOffered({ token, games: read.games });
        setFailed(false);
      })
      .catch(() => { if (mine === asked.current) setFailed(true); });
  }, [token]);
  useEffect(reload, [reload]);
  return { tiers, games: offered.token === token ? offered.games : NO_GAMES, failed, reload };
}

const NO_GAMES: Platform[] = [];

export interface PlanStatus {
  hourly_limit: number;
  used_this_hour: number;
  daily_limit: number;
  used_today: number;
  left: number;
  /** Seconds until a free plan is left again, while none is. */
  next_free_in: number | null;
  /** No delivered build yet: the Plan switch stays on (lib/guided.ts planLocked). */
  first_build?: boolean;
  /** The questions card offers "Plan anyway" (the account bought credits). */
  can_skip_questions?: boolean;
  /** A first build would use the signup credit: the plan card says so. */
  free_credit?: boolean;
  /** What that first build costs on Pro — a Standard build's price, once per
   * account (backend main._first_pro_credits); null when Pro costs its own. */
  first_pro_credits?: number | null;
}

/** Free plans left (GET /chat/plan-status). null when logged out or unknown.
 * With none left it asks again when one is free (lib/plan planStatusRecheckMs)
 * and when the tab is shown again, since a timer sleeps with the computer. */
export function usePlanStatus(): { status: PlanStatus | null; refresh: () => void } {
  const { token } = useAuth();
  const [status, setStatus] = useState<PlanStatus | null>(null);
  const refresh = useCallback(() => {
    if (!token) { setStatus(null); return; }
    apiFetch<PlanStatus>('/chat/plan-status').then(setStatus).catch(() => setStatus(null));
  }, [token]);
  useEffect(refresh, [refresh]);
  useEffect(() => {
    if (status?.left !== 0) return;
    const wait = planStatusRecheckMs(status);
    const timer = wait === null ? undefined : window.setTimeout(refresh, wait);
    const onShown = () => { if (document.visibilityState === 'visible') refresh(); };
    document.addEventListener('visibilitychange', onShown);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', onShown);
    };
  }, [status, refresh]);
  return { status, refresh };
}

export const creditsText = (n: number) => `${n} ${n === 1 ? 'credit' : 'credits'}`;

// The Plan step hides the lines a plan carries for the build and reads the
// framework it is written for (lib/plan.ts).
export {
  MAX_PLAN_CHARS, activePlanId, joinPlan, planCardEditing, planControls, planEditOverBy, planFrameworkConflict,
  planTurn, splitPlan,
} from './plan';

const LAST_FRAMEWORK_KEY = 'rpforge_last_framework';

/** The framework picked last time — a convenience, so it can fail silently. */
export function readLastFramework(): Framework | null {
  try {
    const v = localStorage.getItem(LAST_FRAMEWORK_KEY);
    return isFramework(v) ? v : null;
  } catch {
    return null;
  }
}

export function saveLastFramework(fw: Framework): void {
  try { localStorage.setItem(LAST_FRAMEWORK_KEY, fw); } catch { /* private mode */ }
}

/** A user-facing sentence for a failed request. */
export function errorMessage(e: unknown, fallback = 'Connection lost — no credits were charged.'): string {
  return e instanceof ApiError ? e.message : fallback;
}
