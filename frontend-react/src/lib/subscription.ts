/** The monthly plan as the Account page and Pricing show it: GET /subscription's
 * shape and the sentences built from it. Pure — no fetch, no React — so node's
 * test runner covers it (tests/subscription.test.mjs). The API calls are in
 * lib/subscriptionApi.ts. */
import type { PlanOption, SubscriptionPlan } from './catalog';

export interface SubscriptionInfo {
  /** pending | expired | incomplete | active | past_due | unpaid | canceled | … (Stripe's) */
  status: string;
  /** What the next invoice bills (a size change takes effect at the next renewal). */
  credits_per_month: number;
  amount_cents: number;
  currency: string;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  /** Set while the plan renews; else `ends_at`. */
  renews_at: string | null;
  ends_at: string | null;
  /** The next invoice bills another size than this month's grant. */
  changes_next_renewal: boolean;
  payment_failed: boolean;
  /** Stripe's hosted page to pay a failed invoice, with another card if need be. */
  invoice_url: string | null;
  /** The Black Friday rollover perk: the promo the plan came with and the
   *  renewals still carrying unused credits over in full (0 = the usual rule). */
  promo?: string | null;
  full_rollover_months_left?: number;
  /** The 2027 prices (backend pricing.py PRICES_2027*): set while a plan from
   *  before them keeps its earlier rate — the first moment after that grace. */
  price_kept_until?: string | null;
  /** Price tables (backend pricing.py PRICE_TABLES): true while the plan is
   *  priced on an earlier table than a new plan would be — it keeps that
   *  table's rates, with no end date. */
  price_kept?: boolean;
  /** Credits v2: the plan's key (basic | pro | max); null for a plan from
   *  before the switch (`legacy`), which keeps its price and terms until
   *  `legacy_until` and then goes to `legacy_move` — or ends, when null. */
  plan_key?: string | null;
  legacy?: boolean;
  legacy_until?: string | null;
  legacy_move?: { plan_key: string; label: string; credits: number; amount_cents: number } | null;
}

export interface SubscriptionCredits {
  this_month: number;
  carried: number;
  total: number;
  expires_at: string | null;
  plan_credits: number | null;
  /** The most a renewal carries over from this month (0 when it won't renew). */
  carry_cap: number;
  /** The share of the plan that carry is capped at: the plan's usual 50, or
   *  100 while a Black Friday plan's perk lasts. */
  carry_pct?: number;
}

export interface SubscriptionState {
  subscription: SubscriptionInfo | null;
  credits: SubscriptionCredits;
  /** Every size of THIS plan as the server prices a change of it — another
   *  list than the catalog's (a new plan's prices) while the plan keeps an
   *  earlier rate. Absent from an API from before it, null without a plan. */
  options?: PlanOption[] | null;
}

/** The slider's plan for "Change size": the catalog's grid with this plan's
 * own prices when the server sent them for exactly that grid, else the
 * catalog's as it is. The server prices the change either way and refuses any
 * other amount; this only keeps the button from quoting a new plan's price. */
export function planForChange(catalogPlan: SubscriptionPlan, options: PlanOption[] | null | undefined): SubscriptionPlan {
  const fits = Array.isArray(options) && options.length === catalogPlan.options.length
    && options.every((o, i) => o && o.credits === catalogPlan.options[i].credits
      && Number.isSafeInteger(o.amount_cents) && o.amount_cents > 0
      && Number.isSafeInteger(o.cents_per_credit) && o.cents_per_credit > 0);
  return fits ? { ...catalogPlan, options: options as PlanOption[] } : catalogPlan;
}

/** "New plans now cost more. Yours keeps its price until
 * March 31, 2027, also when you change its size. We’ll email you before it
 * changes." — only while the server says the plan is keeping an earlier rate.
 * A plan from before a price-table switch (`price_kept`) has no such date:
 * "Prices for new plans have changed. Yours keeps its price, also when you
 * change its size."
 * `price_kept_until` is the first moment after the grace, so the day named is
 * one millisecond earlier. */
export function keptPriceLine(sub: SubscriptionInfo, date: (iso: string) => string): string | null {
  const until = sub.price_kept_until ? Date.parse(sub.price_kept_until) : NaN;
  if (!isLive(sub) || sub.cancel_at_period_end) return null;
  if (Number.isNaN(until)) {
    // A plan from before a price-table switch: no date, and no claim about
    // which way the prices went — the server only says they differ.
    return sub.price_kept === true
      ? 'Prices for new plans have changed. Yours keeps its price, also when you change its size.'
      : null;
  }
  return `New plans now cost more. Yours keeps its price until ${date(new Date(until - 1).toISOString())}, `
    + 'also when you change its size. We’ll email you before it changes.';
}

/** backend subscriptions.LIVE_STATUSES: still billing, or may bill again. */
export const LIVE_STATUSES = ['active', 'past_due', 'unpaid', 'incomplete', 'trialing', 'paused'];

export const isLive = (sub: SubscriptionInfo | null | undefined): sub is SubscriptionInfo =>
  !!sub && LIVE_STATUSES.includes(sub.status);

export type Tone = 'green' | 'amber' | 'red' | 'neutral';

/** The badge next to the plan. */
export function statusBadge(sub: SubscriptionInfo, date: (iso: string) => string): { text: string; tone: Tone } {
  if (sub.payment_failed && isLive(sub)) return { text: 'Payment failed', tone: 'red' };
  if (sub.status === 'incomplete') return { text: 'Waiting for payment', tone: 'amber' };
  if (isLive(sub) && sub.cancel_at_period_end) {
    return { text: sub.ends_at ? `Ends ${date(sub.ends_at)}` : 'Ending', tone: 'amber' };
  }
  if (isLive(sub)) return { text: 'Active', tone: 'green' };
  return { text: 'Ended', tone: 'neutral' };
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** "65 subscription credits left · they expire on Nov 7 (5 carried over from last month)". */
export function creditsLine(c: SubscriptionCredits, date: (iso: string) => string): string {
  if (!c.total || !c.expires_at) return 'No subscription credits left this month.';
  const carried = c.carried ? ` (${c.carried} carried over from last month)` : '';
  return `${plural(c.total, 'subscription credit')} left · ${c.total === 1 ? 'it expires' : 'they expire'} on ${date(c.expires_at)}${carried}.`;
}

/** What renewing does with what's left — said only while the plan renews. */
export function carryLine(state: SubscriptionState): string | null {
  const sub = state.subscription;
  if (!isLive(sub) || sub.cancel_at_period_end || !state.credits.carry_cap) return null;
  const perkLeft = sub.full_rollover_months_left ?? 0;
  if ((state.credits.carry_pct ?? 0) >= 100 && perkLeft > 0) {
    return `When it renews, every unused credit from this month carries over for one more month — your Black Friday perk, `
      + `${plural(perkLeft, 'renewal')} left. Carried credits don’t carry again.`;
  }
  return `When it renews, up to ${plural(state.credits.carry_cap, 'unused credit')} from this month carry over for one more month; the rest expire.`;
}

/** "Renews on Nov 7 for €32.00 (100 credits)." / "Ends on Nov 7. Nothing more is charged." */
export function renewalLine(sub: SubscriptionInfo, date: (iso: string) => string, money: (cents: number) => string): string {
  if (isLive(sub) && sub.renews_at) {
    return `Renews on ${date(sub.renews_at)} for ${money(sub.amount_cents)} (${plural(sub.credits_per_month, 'credit')})${sub.changes_next_renewal ? ', the new size' : ''}.`;
  }
  if (isLive(sub) && sub.ends_at) return `Ends on ${date(sub.ends_at)}. Nothing more is charged.`;
  return sub.ends_at || sub.current_period_end
    ? `Ended. Its credits last until ${date((sub.ends_at || sub.current_period_end) as string)}.`
    : 'Ended.';
}
