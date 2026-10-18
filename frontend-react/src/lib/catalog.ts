export type PackKey = 'starter' | 'builder';
export const PACK_KEYS = ['starter', 'builder'] as const;

export interface CatalogPack {
  credits: number;
  /** What checkout charges right now — the server decides launch vs regular. */
  amount_cents: number;
  regular_cents: number;
  /** null once the launch promo has ended. */
  launch_cents: number | null;
  discount_pct: number | null;
  currency: string;
  label: string;
}

export interface PromoStatus {
  active: boolean;
  ends_at: string;
  server_now: string;
}

/** One size of the monthly plan, priced by the server (backend/pricing.py
 *  SUBSCRIPTION_PLAN): the page looks a price up, it never computes one. */
export interface PlanOption {
  credits: number;
  amount_cents: number;
  cents_per_credit: number;
}

export interface SubscriptionPlan {
  min_credits: number;
  max_credits: number;
  step: number;
  carry_over_pct: number;
  currency: string;
  options: PlanOption[];
}

/** What a generation costs on each model (backend model_tiers.py TIERS). */
export interface TierCost { label: string; credits: number }
export interface TierCosts { standard: TierCost; advanced: TierCost; pro: TierCost }
export const TIER_KEYS = ['standard', 'advanced', 'pro'] as const;

export type Catalog = Record<PackKey, CatalogPack> & {
  promo: PromoStatus;
  subscription: SubscriptionPlan;
  tiers: TierCosts;
};

const isCents = (v: unknown): v is number => Number.isSafeInteger(v) && (v as number) > 0;

/** "€3.49" — minor units in the pack's currency. */
export const formatPrice = (cents: number, currency: string) =>
  new Intl.NumberFormat('en', { style: 'currency', currency }).format(cents / 100);

/** "€3.49 for 10 credits": the Starter pack at the price checkout charges right
 *  now — launch while the promo runs, regular after. The server decides which
 *  (pricing.py, LAUNCH_PROMO_ENDS_AT); this only formats `amount_cents`. */
export function starterOffer(catalog: Catalog): string {
  const { amount_cents, currency, credits } = catalog.starter;
  return `${formatPrice(amount_cents, currency)} for ${credits} credits`;
}

export function parseCatalog(value: unknown): Catalog {
  const data = value as Catalog;
  for (const key of PACK_KEYS) {
    const pack = data?.[key];
    if (!pack || !isCents(pack.amount_cents) || !isCents(pack.regular_cents)
      || !isCents(pack.credits)
      || (pack.launch_cents !== null && !isCents(pack.launch_cents))
      || typeof pack.currency !== 'string' || !/^[A-Za-z]{3}$/.test(pack.currency)) {
      throw new Error('Invalid credit catalog');
    }
  }
  const promo = data.promo;
  if (!promo || typeof promo.active !== 'boolean'
    || Number.isNaN(Date.parse(promo.ends_at)) || Number.isNaN(Date.parse(promo.server_now))) {
    throw new Error('Invalid credit catalog');
  }
  const plan = data.subscription;
  if (!plan || ![plan.min_credits, plan.max_credits, plan.step].every(isCents)
    || !Number.isSafeInteger(plan.carry_over_pct) || typeof plan.currency !== 'string'
    || !Array.isArray(plan.options) || !plan.options.length) {
    throw new Error('Invalid credit catalog');
  }
  plan.options.forEach((o, i) => {
    if (!o || o.credits !== plan.min_credits + i * plan.step || !isCents(o.amount_cents) || !isCents(o.cents_per_credit)) {
      throw new Error('Invalid credit catalog');
    }
  });
  if (plan.options[plan.options.length - 1].credits !== plan.max_credits) throw new Error('Invalid credit catalog');
  for (const key of TIER_KEYS) {
    const tier = data.tiers?.[key];
    if (!tier || typeof tier.label !== 'string' || !tier.label || !isCents(tier.credits)) {
      throw new Error('Invalid credit catalog');
    }
  }
  return data;
}

/** The plan size nearest `credits` on the slider's grid, with its price. */
export function planOption(plan: SubscriptionPlan, credits: number): PlanOption {
  const i = Math.round((credits - plan.min_credits) / plan.step);
  return plan.options[Math.min(plan.options.length - 1, Math.max(0, Number.isFinite(i) ? i : 0))];
}

/** "≈ 50 Standard, ≈ 12 Advanced or ≈ 6 RPForge 2.0 generations": what
 *  `credits` buys on each model at the prices the server sent (never a number
 *  of our own). Rounded down — a generation is all or nothing. */
export function generationsText(credits: number, tiers: TierCosts): string {
  const n = (t: TierCost) => `≈ ${Math.floor(credits / t.credits)} ${t.label}`;
  return `${n(tiers.standard)}, ${n(tiers.advanced)} or ${n(tiers.pro)} generations`;
}

const PACK_FIELDS = ['credits', 'amount_cents', 'regular_cents', 'launch_cents', 'discount_pct', 'currency', 'label'] as const;

/** Whether two catalogs quote the same thing: every field a page shows or
 * checkout sends, for each pack, the promo's state and deadline, every plan
 * size's price and the tier costs. The server's clock (promo.server_now) is
 * not a price and is not compared. */
export function samePrices(a: Catalog, b: Catalog): boolean {
  return PACK_KEYS.every((key) => PACK_FIELDS.every((f) => a[key][f] === b[key][f]))
    && a.promo.active === b.promo.active
    && Date.parse(a.promo.ends_at) === Date.parse(b.promo.ends_at)
    && samePlan(a.subscription, b.subscription)
    && TIER_KEYS.every((k) =>
      a.tiers[k].label === b.tiers[k].label && a.tiers[k].credits === b.tiers[k].credits);
}

const PLAN_FIELDS = ['min_credits', 'max_credits', 'step', 'carry_over_pct', 'currency'] as const;
const OPTION_FIELDS = ['credits', 'amount_cents', 'cents_per_credit'] as const;

function samePlan(a: SubscriptionPlan, b: SubscriptionPlan): boolean {
  return PLAN_FIELDS.every((f) => a[f] === b[f]) && a.options.length === b.options.length
    && a.options.every((o, i) => OPTION_FIELDS.every((f) => o[f] === b.options[i][f]));
}

/** The catalog to keep once GET /credits/packs answers: the one already on
 * screen (the build-time prices, lib/buildCatalog.ts) while it quotes the same
 * prices — the same object, so nothing re-renders or moves — else the
 * server's. */
export function settleCatalog(shown: Catalog, fresh: Catalog): Catalog {
  return samePrices(shown, fresh) ? shown : fresh;
}
