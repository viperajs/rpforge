import { apiFetch } from './api';

/** Every admin API call goes through here, so the admin session (2FA) header
 * has one place to live. */
export function adminFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  return apiFetch<T>(path, init);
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

export type TierKey = 'standard' | 'advanced' | 'pro';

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
  tier: TierKey;
  label: string;
  model: string;
  credits: number;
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
  retried: boolean;
  credits_charged: number;
  api_cost_eur: number;
  conversation_id: number | null;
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
  status: 'paid' | 'pending' | string;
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

export const TIER_ORDER: TierKey[] = ['standard', 'advanced', 'pro'];
export const TIER_COLORS: Record<TierKey, string> = {
  standard: 'var(--viz-tier-standard)',
  advanced: 'var(--viz-tier-advanced)',
  pro: 'var(--viz-tier-pro)',
};
