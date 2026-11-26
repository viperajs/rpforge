/**
 * The abuse guard as the page sees it (backend abuse_config.py / abuse_guard.py,
 * 2026-11-15): the input caps every model endpoint enforces, counted the way the
 * server counts them, and the guard's refusals turned into what the page shows.
 *
 * Pure — no React, no fetch — so it is tested on its own (tests/limits.test.mjs).
 * The live caps come from GET /limits (lib/useLimits.ts); DEFAULT_LIMITS is what
 * the page uses until then, kept equal to the backend's defaults by
 * backend/tests/test_abuse_guard.py (FrontendParityTest).
 */

export interface InputLimits {
  message_chars: number;
  plan_chars: number;
  convert_chars: number;
  note_chars: number;
  fix_code_bytes: number;
  fix_error_chars: number;
  ui_instruction_chars: number;
  ui_instructions_chars: number;
  screenshot_bytes: number;
  handling_meta_bytes: number;
  handling_note_chars: number;
}

export const DEFAULT_LIMITS: InputLimits = {
  message_chars: 6000,
  plan_chars: 16000,
  convert_chars: 250000,
  note_chars: 2000,
  fix_code_bytes: 250000,
  fix_error_chars: 8000,
  ui_instruction_chars: 2000,
  ui_instructions_chars: 4000,
  screenshot_bytes: 5242880,
  handling_meta_bytes: 300000,
  handling_note_chars: 500,
};

/** Every field of a /limits answer that is a positive whole number, the rest
 * from the defaults: a broken answer never lifts or zeroes a cap. */
export function parseLimits(body: unknown): InputLimits {
  const out = { ...DEFAULT_LIMITS };
  if (body && typeof body === 'object') {
    for (const key of Object.keys(out) as (keyof InputLimits)[]) {
      const value = (body as Record<string, unknown>)[key];
      if (typeof value === 'number' && Number.isInteger(value) && value > 0) out[key] = value;
    }
  }
  return out;
}

/** Characters as the server counts them: code points of the trimmed text
 * (an emoji is one, as in Python's len). */
export function charCount(text: string): number {
  return Array.from(text.trim()).length;
}

/** How far over its cap a count is (0 when it fits). */
export function overBy(count: number, cap: number): number {
  return Math.max(0, count - cap);
}

/** The counter appears once a field is at 80 % of its cap. */
export function counterVisible(count: number, cap: number): boolean {
  return count >= cap * 0.8;
}

/** "3,412 / 4,000" — or, over the cap, "4,212 / 4,000 · 212 over". */
export function counterText(count: number, cap: number): string {
  const base = `${count.toLocaleString('en-US')} / ${cap.toLocaleString('en-US')}`;
  const over = overBy(count, cap);
  return over ? `${base} · ${over.toLocaleString('en-US')} over` : base;
}

// ── The guard's refusals ─────────────────────────────────────────────────────

/** A 429 that pauses sending until `Retry-After`; the page keeps its buttons
 * disabled so a person clicking cannot collect the strikes a script would. */
export const PAUSE_CODES = ['rate_limited', 'too_many_running', 'one_at_a_time', 'free_budget',
  'refunded_budget', 'cancel_limit'] as const;
/** A 403: the account may not run models until its end (or an admin). */
export const BLOCK_CODES = ['account_suspended', 'account_under_review', 'account_banned'] as const;

/** Which requests a refusal stops, as the server says in `scope`: plans
 * ("free"), the runs that hold credits — builds, conversions, fixes ("paid") —
 * or both ("all"). A free-budget pause of a paying account's plans had locked
 * its builds too, for up to a day. */
export type GuardScope = 'all' | 'free' | 'paid';
export type GuardKind = 'free' | 'paid';
const SCOPES: readonly string[] = ['all', 'free', 'paid'];

export type GuardRefusal =
  | { kind: 'paused'; code: string; message: string; until: number; scope: GuardScope }
  | { kind: 'blocked'; code: string; message: string; until: number | null; contact: string | null; scope: 'all' };

const DEFAULT_PAUSE_SECONDS = 60;

/** The guard's refusal in an API error's `detail`, or null for anything else.
 * `now` in ms; a pause lasts its `retry_after` seconds (60 when missing) and
 * stops what its `scope` names (both kinds when it names none we know); a
 * block stops both. */
export function guardRefusal(status: number, detail: unknown, now: number): GuardRefusal | null {
  if (!detail || typeof detail !== 'object') return null;
  const d = detail as Record<string, unknown>;
  const code = typeof d.error === 'string' ? d.error : '';
  const message = typeof d.message === 'string' ? d.message : '';
  if (status === 429 && (PAUSE_CODES as readonly string[]).includes(code)) {
    const seconds = typeof d.retry_after === 'number' && d.retry_after > 0 ? d.retry_after : DEFAULT_PAUSE_SECONDS;
    const scope = typeof d.scope === 'string' && SCOPES.includes(d.scope) ? d.scope as GuardScope : 'all';
    return { kind: 'paused', code, message, until: now + seconds * 1000, scope };
  }
  if (status === 403 && (BLOCK_CODES as readonly string[]).includes(code)) {
    const until = typeof d.until === 'string' ? Date.parse(d.until) : NaN;
    const contact = typeof d.contact === 'string' && /^(mailto:|https:\/\/)/i.test(d.contact) ? d.contact : null;
    return { kind: 'blocked', code, message, until: Number.isNaN(until) ? null : until, contact, scope: 'all' };
  }
  return null;
}

/** The refusals in force, one for each kind of request. */
export interface GuardState { free: GuardRefusal | null; paid: GuardRefusal | null }
export const NO_GUARD: GuardState = { free: null, paid: null };

/** The state after a refusal: it takes the place of every kind its scope stops. */
export function withRefusal(state: GuardState, refusal: GuardRefusal): GuardState {
  return {
    free: refusal.scope === 'paid' ? state.free : refusal,
    paid: refusal.scope === 'free' ? state.paid : refusal,
  };
}

/** The refusal that stops this kind of request at `now`, if any. */
export function guardFor(state: GuardState, kind: GuardKind, now: number): GuardRefusal | null {
  const refusal = state[kind];
  return stillRefused(refusal, now) ? refusal : null;
}

/** When the next refusal in force ends — the page looks again then — or null
 * (none, or only a block that lasts until an admin lifts it). */
export function nextGuardEnd(state: GuardState, now: number): number | null {
  const ends = [state.free, state.paid].flatMap((r) => (r && r.until !== null && r.until > now ? [r.until] : []));
  return ends.length ? Math.min(...ends) : null;
}

/** The line above the composer while a pause is in force. */
export function pauseText(refusal: GuardRefusal, now: number): string {
  const wait = waitText(refusal.until ?? now, now);
  if (refusal.scope === 'free') {
    return `Planning is paused — you can plan again ${wait}. Turn Plan off to build straight from your description.`;
  }
  if (refusal.scope === 'paid') {
    return `Builds, conversions and fixes are paused — you can start one again ${wait}. The message above says why.`;
  }
  return `Sending is paused — you can send again ${wait}. The message above says why.`;
}

/** Whether a refusal still stops sending at `now`. A block with no end lasts
 * until an admin lifts it (a reload asks the server again). */
export function stillRefused(refusal: GuardRefusal | null, now: number): boolean {
  if (!refusal) return false;
  if (refusal.kind === 'blocked') return refusal.until === null || refusal.until > now;
  return refusal.until > now;
}

/** The contact link as text: the address of a mailto:, else the URL. */
export function contactText(contact: string): string {
  return contact.toLowerCase().startsWith('mailto:') ? contact.slice(7) : contact;
}

/** "in 12 minutes" / "in about 3 hours", for a pause's end. */
export function waitText(until: number, now: number): string {
  const seconds = Math.max(1, Math.ceil((until - now) / 1000));
  if (seconds < 60) return 'in a minute';
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return `in ${minutes} minute${minutes === 1 ? '' : 's'}`;
  const hours = Math.round(minutes / 60);
  return `in about ${hours} hour${hours === 1 ? '' : 's'}`;
}
