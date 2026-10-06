import { useCallback, useEffect, useState } from 'react';
import { apiFetch, ApiError } from './api';
import { useAuth } from './auth';
import type { ModelTiers } from '../types';
import { isFramework, type Framework } from '../components/FrameworkPicker';

/** Shared by ScriptForge and the Converter (2026-10 redesign). */

export const DISCORD_URL = 'https://discord.gg/rfcWARKgpc';

/** The two tiers ScriptForge offers. Advanced still exists (a whole-resource
 * conversion runs on it) but is not a choice here. */
export const SCRIPT_TIERS = ['standard', 'pro'] as const;

export const EXAMPLES = [
  'Drug lab with 3 stations and police alerts',
  'Mechanic job with an NUI repair menu',
  'Bank heist with a hacking minigame',
  'Player-owned shops with stock management',
  'Speedometer and fuel HUD',
  '/report command that pings online admins',
];

/** Credit prices come only from GET /models/tiers (backend model_tiers.py).
 * `null` until it answers — nothing is priced from a local copy. */
export function useTiers(): { tiers: ModelTiers | null; failed: boolean; reload: () => void } {
  const [tiers, setTiers] = useState<ModelTiers | null>(null);
  const [failed, setFailed] = useState(false);
  const reload = useCallback(() => {
    apiFetch<ModelTiers>('/models/tiers')
      .then((t) => { setTiers(t); setFailed(false); })
      .catch(() => setFailed(true));
  }, []);
  useEffect(reload, [reload]);
  return { tiers, failed, reload };
}

export interface PlanStatus {
  hourly_limit: number;
  used_this_hour: number;
  daily_limit: number;
  used_today: number;
  left: number;
}

/** Free plans left (GET /chat/plan-status). null when logged out or unknown. */
export function usePlanStatus(): { status: PlanStatus | null; refresh: () => void } {
  const { token } = useAuth();
  const [status, setStatus] = useState<PlanStatus | null>(null);
  const refresh = useCallback(() => {
    if (!token) { setStatus(null); return; }
    apiFetch<PlanStatus>('/chat/plan-status').then(setStatus).catch(() => setStatus(null));
  }, [token]);
  useEffect(refresh, [refresh]);
  return { status, refresh };
}

export const creditsText = (n: number) => `${n} ${n === 1 ? 'credit' : 'credits'}`;

// Every planner prompt ends with these format lines (ai/prompt_builder_spec
// OUTPUT_FORMAT_RULES). They are instructions for the build, not something to
// read or edit, so the Plan step hides them and sends them back unchanged.
const FORMAT_TAIL_RE = /\n*Output every file with a === filename\.ext === delimiter line above it\.[\s\S]*$/;

export function splitPlan(plan: string): { body: string; tail: string } {
  const m = plan.match(FORMAT_TAIL_RE);
  if (!m || m.index === undefined) return { body: plan.trim(), tail: '' };
  return { body: plan.slice(0, m.index).trim(), tail: plan.slice(m.index).trim() };
}

export function joinPlan(body: string, tail: string): string {
  return tail ? `${body.trim()}\n\n${tail}` : body.trim();
}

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
