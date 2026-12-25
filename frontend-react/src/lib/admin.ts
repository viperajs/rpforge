import { ApiError, apiFetch } from './api';
import type { AdminCreditAdjustResult, AdminCreditAdjustments } from '../types';
import type { PriceSchedule } from './adminFormat';

// ─── Admin session (two-factor) ──────────────────────────────────────────────
//
// /admin routes need, next to the login token, an admin session opened with an
// authenticator code (backend main._require_admin). Its token lives in
// sessionStorage — this tab only, gone when the tab closes — and travels as
// X-Admin-Session. The server ends it after 15 idle minutes or 8 hours.

const SESSION_KEY = 'rpforge_admin_session';
type LockListener = (reason: 'required' | 'expired') => void;
const lockListeners = new Set<LockListener>();
let reauthHandler: (() => Promise<boolean>) | null = null;

export function adminToken(): string | null {
  try { return sessionStorage.getItem(SESSION_KEY); } catch { return null; }
}

export function setAdminToken(token: string | null): void {
  try {
    if (token) sessionStorage.setItem(SESSION_KEY, token);
    else sessionStorage.removeItem(SESSION_KEY);
  } catch { /* private mode: the session simply lasts as long as this page */ }
}

/** Called when the server says the admin session is missing or over. */
export function onAdminLocked(fn: LockListener): () => void {
  lockListeners.add(fn);
  return () => { lockListeners.delete(fn); };
}

/** The panel registers how to ask for a fresh code (the re-auth dialog). */
export function setReauthHandler(fn: (() => Promise<boolean>) | null): void {
  reauthHandler = fn;
}

function errorCode(err: unknown): string | undefined {
  return err instanceof ApiError ? err.body?.detail?.error : undefined;
}

/** Every admin API call goes through here: it sends the admin session, locks
 * the panel when the server ends the session, and — for money and access
 * actions — asks for a fresh code once and retries. */
export async function adminFetch<T = any>(path: string, init: RequestInit = {}, retried = false): Promise<T> {
  const token = adminToken();
  try {
    return await apiFetch<T>(path, {
      ...init,
      headers: { ...(init.headers || {}), ...(token ? { 'X-Admin-Session': token } : {}) },
    });
  } catch (err) {
    const code = errorCode(err);
    if (code === 'admin_2fa_required' || code === 'admin_session_expired') {
      setAdminToken(null);
      lockListeners.forEach((fn) => fn(code === 'admin_session_expired' ? 'expired' : 'required'));
    } else if (code === 'reauth_required' && !retried && reauthHandler && (await reauthHandler())) {
      return adminFetch<T>(path, init, true);
    }
    throw err;
  }
}

/** Add (positive `delta`) or remove (negative) an account's paid credits,
 * with the reason the audit log keeps. The server never takes the balance
 * below 0 and asks for a fresh code (adminFetch handles that). Admin → Users
 * → Review and the Users table's Credits dialog both send it. */
export function adjustCredits(userId: number, delta: number, reason: string): Promise<AdminCreditAdjustResult> {
  return adminFetch<AdminCreditAdjustResult>(`/admin/users/${userId}/adjust-credits`, {
    method: 'POST', body: JSON.stringify({ delta, reason }),
  });
}

/** The account's newest 20 admin credit adjustments. */
export function creditAdjustments(userId: number): Promise<AdminCreditAdjustments> {
  return adminFetch<AdminCreditAdjustments>(`/admin/users/${userId}/credit-adjustments`);
}

/** Close the admin session on the server too (lock button, logging out). */
export async function endAdminSession(): Promise<void> {
  if (!adminToken()) return;
  try { await adminFetch('/admin/2fa/logout', { method: 'POST' }); } catch { /* already over */ }
  setAdminToken(null);
}

export interface TwoFactorStatus {
  enrolled: boolean;
  enrolled_at: string | null;
  readable: boolean;
  backup_codes_left: number;
  session: { expires_at: string; idle_expires_at: string; reauth_until: string | null } | null;
  idle_minutes: number;
  max_hours: number;
  reauth_minutes: number;
}

export interface AdminAuditRow {
  id: number;
  actor_id: number;
  actor_email: string | null;
  target_user_id: number | null;
  target_email: string | null;
  action: string;
  amount: number | null;
  reason: string | null;
  ip: string | null;
  user_agent: string | null;
  created_at: string | null;
}

export interface AdminSessionRow {
  id: number;
  current: boolean;
  ip: string | null;
  user_agent: string | null;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  idle_expires_at: string;
}

// ─── /admin/overview ─────────────────────────────────────────────────────────

export interface OverviewPeriod {
  key: 'today' | '7d' | '30d';
  label: string;
  since: string;
  revenue_eur: number;
  stripe_fees_eur: number;
  api_cost_eur: number;
  profit_eur: number;
  margin_pct: number | null;
  purchases: number;
  new_users: number;
  paying_users: number;
  credits_sold: number;
  credits_used: number;
  generations: number;
}

/** `plus` is Pro, `pro` RPForge 2.0; `advanced` is retired and only in old data. */
export type TierKey = 'standard' | 'plus' | 'advanced' | 'pro';

export interface OverviewDay {
  date: string;
  revenue_eur: number;
  api_cost_eur: number;
  by_tier: Record<TierKey, number>;
  other: number;
  ok_first_try: number;
  ok_after_retry: number;
  failed: number;
}

export interface TierCostRow {
  /** A tier key for its builds; 'fix:<tier>' / 'screenshot:<tier>' for its
   * Fix my script runs and its builds sent with screenshots. */
  tier: TierKey | string;
  kind?: 'build' | 'fix' | 'screenshot';
  label: string;
  model: string;
  credits: number;
  /** '1 credit', or '1–2 credits' for a fix (priced by code size). */
  credits_label?: string;
  images?: number;
  generations: number;
  failed: number;
  api_cost_eur: number | null;
  avg_cost_eur: number | null;
  worst_cost_eur: number | null;
  worst_generation_id: number | null;
  worst_per_credit_eur: number | null;
  ceiling_eur: number | null;
  limit_eur: number | null;
  limit_basis: 'per_credit' | 'per_generation' | null;
  over_limit: boolean;
}

export interface Overview {
  currency: 'EUR';
  usd_to_eur: number;
  generated_at: string;
  days: number;
  window_start: string;
  periods: OverviewPeriod[];
  daily: OverviewDay[];
  frameworks: { framework: string; generations: number; share: number }[];
  reliability: {
    attempts: number;
    delivered: number;
    retried: number;
    failed: number;
    failure_rate: number | null;
    retry_rate: number | null;
  };
  cost_split: { key: string; label: string; cost_eur: number; share: number }[];
  tiers: TierCostRow[];
  plans: {
    calls: number;
    cost_eur: number | null;
    avg_cost_eur: number | null;
    attributed: number;
    unattributed: number;
    unattributed_cost_eur: number | null;
  };
  /** The Black Friday promo (backend pricing.py BLACK_FRIDAY_*): its state on
   *  the server's clock and, over all time, the paid packs bought under it
   *  and the bonus credits they granted. */
  black_friday: {
    status: 'off' | 'scheduled' | 'live' | 'ended';
    active: boolean;
    enabled: boolean;
    starts_at: string;
    ends_at: string;
    bonus: Record<string, number>;
    rollover_months: number;
    rollover_pct: number;
    usual_rollover_pct: number;
    purchases: number;
    bonus_credits: number;
    /** Monthly plans started under the promo and paid at least once. */
    subscriptions: number;
    /** The perk's length as configured (rollover_months is 0 outside the window). */
    rollover_months_total: number;
  };
  /** The Christmas promo (backend pricing.py CHRISTMAS_*), like Black Friday's
   *  without plans; absent from a backend from before it. */
  christmas?: {
    status: 'off' | 'scheduled' | 'live' | 'ended';
    active: boolean;
    enabled: boolean;
    starts_at: string;
    ends_at: string;
    bonus: Record<string, number>;
    purchases: number;
    bonus_credits: number;
  };
  /** The 2027 prices (backend pricing.py PRICES_2027*): the switch's state on
   *  the server's clock, what it is computed from and the old → new table at
   *  the server's VAT rate; absent from a backend from before it. */
  prices_2027?: Prices2027Admin;
  /** The guided first build (backend first_build.py): the Down rate of first
   *  builds vs every other build, and what became of the Plan step's
   *  questions; absent from a backend from before it. */
  first_builds?: FirstBuildsAdmin;
  /** The price tables (backend pricing.py PRICE_TABLES): the one in force on
   *  the server's clock and the next change; absent from a backend from
   *  before them. */
  price_schedule?: PriceSchedule;
  /** Meta Pixel + Conversions API (backend meta_tracking.admin_summary);
   *  absent from a backend from before it. */
  meta_tracking?: MetaTrackingAdmin;
}

export interface MetaTrackingAdmin {
  /** META_TRACKING_ENABLED and a Pixel id: the site asks for consent and may load the Pixel. */
  enabled: boolean;
  /** …and a Conversions API token: the webhook sends Purchase events. */
  server_events: boolean;
  flag: boolean;
  pixel_id_set: boolean;
  token_set: boolean;
  /** META_TEST_EVENT_CODE is set: events go to Events Manager → Test events. */
  test_mode: boolean;
  graph_version: string;
  last_event: {
    at: string;
    event_name: string;
    status: 'sent' | 'failed' | string;
    http_status: number | null;
    error: string | null;
    test: boolean;
  } | null;
  purchases_sent_7d: number;
  purchases_failed_7d: number;
  /** Checkouts with consent whose payment has not come in (yet). */
  waiting: number;
}

export interface DownRate { builds: number; rated: number; down: number; down_rate: number | null }

export interface FirstBuildsAdmin {
  /** When the change went live on this server (null: not marked). */
  since: string | null;
  days: number;
  windows: { key: 'last_30_days' | 'before' | 'since'; start: string; end: string; first: DownRate; other: DownRate }[];
  questions: {
    asked: number; answered: number; composer: number; skipped: number; open: number;
    built: number; rated: number; down: number;
  };
}

export interface Prices2027Row {
  product: 'starter' | 'builder' | 'subscription';
  label: string;
  credits: number;
  old_cents: number;
  new_cents: number;
  /** What the formula alone gives; a price is never set below today's. */
  formula_cents: number;
  raised: boolean;
  old_net_per_credit_eur: number;
  net_per_credit_eur: number;
  old_margin_avg: number | null;
  old_margin_p90: number | null;
  margin_avg: number | null;
  margin_p90: number | null;
}

export interface Prices2027Admin {
  status: 'off' | 'scheduled' | 'live';
  active: boolean;
  starts_at: string;
  rises: boolean;
  /** PRICES_2027_ENABLED is set. */
  enabled: boolean;
  /** The cost basis is filled in pricing.py — without it the flag turns nothing on. */
  ready: boolean;
  vat_rate: number;
  grace_ends_at: string;
  margins: Record<string, number>;
  cost_avg_eur: number | null;
  cost_p90_eur: number | null;
  rows: Prices2027Row[];
  /** Whether RPForge 2.0's credits cover a build at the 2027 prices; null unmeasured. */
  pro_build: {
    credits: number;
    revenue_eur: number;
    cost_avg_eur: number;
    cost_p90_eur: number;
    margin_avg: number;
    margin_p90: number;
    profitable_at_avg: boolean;
    profitable_at_p90: boolean;
    credits_to_break_even: number;
    target_margin: number;
    credits_for_margin: number;
  } | null;
  /** Live plans started before the switch: on the 2026 rate until the grace ends. */
  subscriptions_on_2026_rate: number;
}

// ─── Lists ───────────────────────────────────────────────────────────────────

export interface AdminGenerationRow {
  id: number;
  created_at: string | null;
  user_id: number;
  user_email: string;
  type: string;
  kind: string;
  title: string;
  tier: TierKey | null;
  tier_label: string | null;
  model: string | null;
  framework: string | null;
  status: 'ok' | 'failed';
  /** Why a failed one delivered nothing ("<category>: <reason>"); null otherwise. */
  failure: string | null;
  /** How the run went (2026-11-30; null on rows from before): every model
   * call's stop reason in order, the output tokens billed, the model calls
   * made and the stage it ended in. */
  stop_reason?: string | null;
  output_tokens?: number | null;
  attempts?: number | null;
  last_stage?: string | null;
  /** Which tool ran (2026-12-06): generate, screenshot, convert, fix, design,
   * handling or plan; the stage it ended in — generate, validate or correct —
   * read off last_stage; every input token billed (sent + cache). */
  flow?: string | null;
  stage?: string | null;
  input_tokens?: number | null;
  retried: boolean;
  /** Sent past the size gate with "Build anyway" (input_params.confirm_large, until 2026-11-30). */
  confirm_large: boolean;
  /** A build too big for one generation: written in parts, or a core first version. */
  parts?: boolean;
  core?: boolean;
  credits_charged: number;
  api_cost_eur: number;
  /** Money per generation (2026-12-07; null on rows from before): the size
   * quote's estimate when the run had one, what a credit of the buyer's own
   * pack or plan nets (`revenue_source`: pack, subscription, mixed, or floor
   * when nobody is known to have paid for it), and revenue − cost. A failed
   * run's revenue is 0 and its margin the cost it left. */
  est_cost_eur?: number | null;
  est_input_tokens?: number | null;
  est_output_tokens?: number | null;
  net_per_credit_eur?: number | null;
  revenue_source?: string | null;
  revenue_eur?: number | null;
  margin_eur?: number | null;
  margin_pct?: number | null;
  conversation_id: number | null;
}

/** GET /admin/costs' margin block (backend size_quote.margin_table): one row
 * per flow × tier over the last `days` days. */
export interface MarginRow {
  flow: string;
  tier: string | null;
  tier_label: string | null;
  runs: number;
  delivered: number;
  failed: number;
  credits_charged: number;
  revenue_eur: number;
  cost_eur: number;
  margin_eur: number;
  failed_cost_eur: number;
  avg_margin_pct: number | null;
  net_margin_pct: number | null;
  worst_margin_eur: number | null;
  worst_margin_pct: number | null;
  worst_id: number | null;
  quoted_runs: number;
  accuracy_avg: number | null;
  accuracy_p90: number | null;
}

/** A flow's OUTPUT_RATIO as configured and as its last delivered runs
 * suggest (the median of output ÷ input; null under `min_runs`). Shown only. */
export interface OutputRatioRow {
  flow: string;
  configured: number;
  suggested: number | null;
  runs: number;
  min_runs: number;
  last_runs: number;
}

export interface AdminCosts {
  margins: { days: number; rows: MarginRow[]; credit_floor_eur: number; target_margin: number };
  output_ratios: OutputRatioRow[];
}

export interface AdminPaymentRow {
  id: string;
  created_at: string | null;
  paid_at: string | null;
  user_id: number;
  user_email: string | null;
  pack: string;
  pack_label: string;
  credits_purchased: number;
  bonus_credits: number;
  credits_granted: number;
  amount_eur: number;
  currency: string;
  presentment: { amount: number; currency: string } | null;
  status: 'paid' | 'pending' | 'refunded' | 'disputed' | string;
  /** What a refund or dispute took back (its credit_ledger rows); null when none names the purchase. */
  credits_removed: number | null;
  stripe_session_id: string | null;
  stripe_payment_intent_id: string | null;
}

export interface Page<T> {
  items: T[];
  has_more: boolean;
}

export function listQuery(params: Record<string, string | number | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== '') q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : '';
}

export const TIER_ORDER: TierKey[] = ['standard', 'plus', 'advanced', 'pro'];
export const TIER_COLORS: Record<TierKey, string> = {
  standard: 'var(--viz-tier-standard)',
  plus: 'var(--viz-tier-plus)',
  advanced: 'var(--viz-tier-advanced)',
  pro: 'var(--viz-tier-pro)',
};
