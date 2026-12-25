export type PackKey = 'starter' | 'builder';
export const PACK_KEYS = ['starter', 'builder'] as const;

export interface CatalogPack {
  /** The pack's own credits — what checkout sends and the webhook checks. */
  credits: number;
  /** A pack promo's bonus (backend pricing.py BLACK_FRIDAY_* / CHRISTMAS_*):
   *  what the server grants on this pack bought right now, 0 outside the
   *  promos, and what the buyer gets in all. The server decides on its own
   *  clock. */
  bonus_credits: number;
  total_credits: number;
  /** The promo the bonus is under ("black_friday_2026", "christmas_2026"),
   *  null when none. */
  promo: string | null;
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

/** The Black Friday promo as the server sees it: `status` off (the flag is
 *  not set), scheduled, live or ended; `active` when a pack bought now gets
 *  its bonus; the window's ends; the bonus per pack. */
export interface BlackFridayStatus {
  status: 'off' | 'scheduled' | 'live' | 'ended';
  active: boolean;
  starts_at: string;
  ends_at: string;
  bonus: Record<string, number>;
  /** The monthly plan's perk: a plan started now carries unused credits over
   *  at `rollover_pct` for its first `rollover_months` renewals (0 outside the
   *  promo) instead of the plan's `usual_rollover_pct`. */
  rollover_months: number;
  rollover_pct: number;
  usual_rollover_pct: number;
}

/** The Christmas promo as the server sees it (pricing.py CHRISTMAS_*), like
 *  Black Friday's without the plan perk. An API from before it sends none:
 *  parseCatalog then fills in an `off` block. */
export interface ChristmasStatus {
  status: 'off' | 'scheduled' | 'live' | 'ended';
  active: boolean;
  starts_at: string;
  ends_at: string;
  bonus: Record<string, number>;
}

/** The 2027 prices as the server sees them (pricing.py PRICES_2027*): `off`
 *  (the flag is not set, or no cost basis), `scheduled` before `starts_at`,
 *  `live` from it — then the catalog's own prices are the 2027 ones, with no
 *  other price beside them. `rises` says the switch raises something on sale
 *  (false when it keeps every price). An API from before sends none:
 *  parseCatalog then fills in an `off` block. */
export interface Prices2027Status {
  status: 'off' | 'scheduled' | 'live';
  active: boolean;
  starts_at: string;
  rises: boolean;
}

/** The price table the catalog's prices are from (backend pricing.py
 *  PRICE_TABLES) and when the next one takes over on the server's clock —
 *  null when none is scheduled. The next table's prices are never sent: the
 *  page asks again at that moment (lib/priceTable.ts). An API from before
 *  sends no block: parseCatalog then fills in one with nothing scheduled. */
export interface PriceTableStatus {
  id: string;
  valid_from: string;
  next_change_at: string | null;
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
export interface TierCost {
  label: string;
  credits: number;
  /** The tier the site recommends. */
  recommended?: boolean;
  /** On the converter's two tiers (before credits v2): the least a conversion costs. */
  convert_credits?: number;
}
/** `plus` is the tier sold as Pro, `pro` RPForge 2.0. */
export interface TierCosts { standard: TierCost; plus: TierCost; pro: TierCost }
export const TIER_KEYS = ['standard', 'plus', 'pro'] as const;

/** The least a whole-resource conversion costs: its own price, not its tier's build. */
export const resourceCredits = (tiers: TierCosts): number => tiers.plus.convert_credits ?? tiers.plus.credits;

export type Catalog = Record<PackKey, CatalogPack> & {
  promo: PromoStatus;
  price_table: PriceTableStatus;
  black_friday: BlackFridayStatus;
  christmas: ChristmasStatus;
  prices_2027: Prices2027Status;
  subscription: SubscriptionPlan;
  tiers: TierCosts;
};

const isCents = (v: unknown): v is number => Number.isSafeInteger(v) && (v as number) > 0;

/** "€3.49" — minor units in the pack's currency. */
export const formatPrice = (cents: number, currency: string) =>
  new Intl.NumberFormat('en', { style: 'currency', currency }).format(cents / 100);

/** "€3.49 for 10 credits": the Starter pack at the price checkout charges right
 *  now — launch while the promo runs, regular after — for every credit it
 *  brings (its Black Friday bonus included while that runs). The server
 *  decides both (pricing.py); this only formats what it sent. */
export function starterOffer(catalog: Catalog): string {
  const { amount_cents, currency, total_credits } = catalog.starter;
  return `${formatPrice(amount_cents, currency)} for ${total_credits} credits`;
}

const BLACK_FRIDAY_STATUSES = ['off', 'scheduled', 'live', 'ended'] as const;
const PRICES_2027_STATUSES = ['off', 'scheduled', 'live'] as const;

export function parseCatalog(value: unknown): Catalog {
  const data = value as Catalog;
  for (const key of PACK_KEYS) {
    const pack = data?.[key];
    if (!pack || !isCents(pack.amount_cents) || !isCents(pack.regular_cents)
      || !isCents(pack.credits)
      || !Number.isSafeInteger(pack.bonus_credits) || pack.bonus_credits < 0
      || pack.total_credits !== pack.credits + pack.bonus_credits
      || (pack.promo !== null && (typeof pack.promo !== 'string' || !pack.promo))
      || (pack.bonus_credits > 0) !== (pack.promo !== null)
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
  // An API from before the price tables has no block: nothing is scheduled there.
  if (data.price_table === undefined) {
    data.price_table = { id: '', valid_from: promo.server_now, next_change_at: null };
  }
  const table = data.price_table;
  if (!table || typeof table.id !== 'string' || Number.isNaN(Date.parse(table.valid_from))
    || (table.next_change_at !== null && (typeof table.next_change_at !== 'string'
      || Number.isNaN(Date.parse(table.next_change_at))
      // The next table has not started: its moment is after this one's.
      || Date.parse(table.next_change_at) <= Date.parse(table.valid_from)))) {
    throw new Error('Invalid credit catalog');
  }
  const bf = data.black_friday;
  if (!bf || !BLACK_FRIDAY_STATUSES.includes(bf.status) || typeof bf.active !== 'boolean'
    || Number.isNaN(Date.parse(bf.starts_at)) || Number.isNaN(Date.parse(bf.ends_at))
    || (bf.active && bf.status !== 'live')
    || !bf.bonus || typeof bf.bonus !== 'object'
    || !Object.values(bf.bonus).every((n) => Number.isSafeInteger(n) && n >= 0)
    || ![bf.rollover_months, bf.rollover_pct, bf.usual_rollover_pct].every((n) => Number.isSafeInteger(n) && n >= 0)
    || (bf.rollover_months > 0 && !bf.active)) {
    throw new Error('Invalid credit catalog');
  }
  // An API from before the Christmas promo has no block: it is off there.
  if (data.christmas === undefined) {
    data.christmas = { status: 'off', active: false, starts_at: promo.server_now, ends_at: promo.server_now, bonus: {} };
  }
  const xmas = data.christmas;
  if (!xmas || !BLACK_FRIDAY_STATUSES.includes(xmas.status) || typeof xmas.active !== 'boolean'
    || Number.isNaN(Date.parse(xmas.starts_at)) || Number.isNaN(Date.parse(xmas.ends_at))
    || (xmas.active && xmas.status !== 'live')
    || !xmas.bonus || typeof xmas.bonus !== 'object'
    || !Object.values(xmas.bonus).every((n) => Number.isSafeInteger(n) && n >= 0)
    || (bf.active && xmas.active)) {
    throw new Error('Invalid credit catalog');
  }
  // A bonus is only ever quoted while a promo is live.
  if (!bf.active && !xmas.active && PACK_KEYS.some((key) => data[key].bonus_credits > 0)) throw new Error('Invalid credit catalog');
  // An API from before the 2027 prices has no block: they are off there.
  if (data.prices_2027 === undefined) {
    data.prices_2027 = { status: 'off', active: false, starts_at: promo.server_now, rises: false };
  }
  const p27 = data.prices_2027;
  if (!p27 || !PRICES_2027_STATUSES.includes(p27.status) || p27.active !== (p27.status === 'live')
    || typeof p27.rises !== 'boolean' || Number.isNaN(Date.parse(p27.starts_at))
    // Live, a pack has one price: no launch price or discount to set beside
    // it, and no promo bonus on top of it.
    || (p27.active && (promo.active || bf.active || xmas.active || PACK_KEYS.some((key) =>
      data[key].launch_cents !== null || data[key].discount_pct != null
      || data[key].regular_cents !== data[key].amount_cents)))) {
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
    if (!tier || typeof tier.label !== 'string' || !tier.label || !isCents(tier.credits)
      || (tier.convert_credits !== undefined && !isCents(tier.convert_credits))) {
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

/** Whether a bigger plan costs less per credit, on the prices the server
 *  sent: the largest size's rate against the smallest's. The page says
 *  "bigger plans cost less per credit" only while this holds — the 2027 rates
 *  come out of a formula and can be one rate for every size. */
export const planGetsCheaper = (plan: SubscriptionPlan): boolean =>
  plan.options[plan.options.length - 1].cents_per_credit < plan.options[0].cents_per_credit;

/** "≈ 50 Standard, ≈ 25 Pro or ≈ 6 RPForge 2.0 generations": what
 *  `credits` buys on each model at the prices the server sent (never a number
 *  of our own). Rounded down — a generation is all or nothing. */
export function generationsText(credits: number, tiers: TierCosts): string {
  const n = (t: TierCost) => `≈ ${Math.floor(credits / t.credits)} ${t.label}`;
  return `${n(tiers.standard)}, ${n(tiers.plus)} or ${n(tiers.pro)} generations`;
}

const PACK_FIELDS = ['credits', 'bonus_credits', 'total_credits', 'promo', 'amount_cents', 'regular_cents',
  'launch_cents', 'discount_pct', 'currency', 'label'] as const;

/** Whether two catalogs quote the same thing: every field a page shows or
 * checkout sends, for each pack (a promo's bonus included), the promo's
 * state and deadline, the Black Friday and Christmas promos' state and window,
 * the 2027 prices' state and start, the price table and when the next one
 * takes over, every plan size's price and the tier costs. The server's clock
 * (promo.server_now) is not a price and is not compared. */
export function samePrices(a: Catalog, b: Catalog): boolean {
  return PACK_KEYS.every((key) => PACK_FIELDS.every((f) => a[key][f] === b[key][f]))
    && a.promo.active === b.promo.active
    && Date.parse(a.promo.ends_at) === Date.parse(b.promo.ends_at)
    && a.price_table.id === b.price_table.id
    && sameMoment(a.price_table.next_change_at, b.price_table.next_change_at)
    && a.black_friday.status === b.black_friday.status
    && a.black_friday.active === b.black_friday.active
    && Date.parse(a.black_friday.starts_at) === Date.parse(b.black_friday.starts_at)
    && Date.parse(a.black_friday.ends_at) === Date.parse(b.black_friday.ends_at)
    && a.black_friday.rollover_months === b.black_friday.rollover_months
    && a.black_friday.rollover_pct === b.black_friday.rollover_pct
    && a.christmas.status === b.christmas.status
    && a.christmas.active === b.christmas.active
    && Date.parse(a.christmas.starts_at) === Date.parse(b.christmas.starts_at)
    && Date.parse(a.christmas.ends_at) === Date.parse(b.christmas.ends_at)
    && a.prices_2027.status === b.prices_2027.status
    && a.prices_2027.rises === b.prices_2027.rises
    && Date.parse(a.prices_2027.starts_at) === Date.parse(b.prices_2027.starts_at)
    && samePlan(a.subscription, b.subscription)
    && TIER_KEYS.every((k) =>
      a.tiers[k].label === b.tiers[k].label && a.tiers[k].credits === b.tiers[k].credits
      && a.tiers[k].recommended === b.tiers[k].recommended && a.tiers[k].convert_credits === b.tiers[k].convert_credits);
}

const sameMoment = (a: string | null, b: string | null): boolean =>
  (a === null || b === null ? a === b : Date.parse(a) === Date.parse(b));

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
