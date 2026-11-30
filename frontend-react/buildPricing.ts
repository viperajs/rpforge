/** The credit catalog as backend/pricing.py (and the tier costs as
 * backend/model_tiers.py) set it, read when the site is
 * built (vite.config.ts) — for the text that has to exist before any request
 * reaches the API: the prerendered Pricing and Home pages, the Pricing meta
 * description and the JSON-LD offers. What the browser shows once the page
 * runs, and what checkout charges, still come from GET /credits/packs.
 *
 * pricing.py stays the one place a price is written: this parses its
 * CREDIT_PACKS and _DEFAULT_PROMO_END and applies the same rule as
 * pricing.catalog() — launch prices before LAUNCH_PROMO_ENDS_AT, regular after
 * — at build time. A build after the deadline (or after a price change in
 * pricing.py) is what updates the static text; the build environment's own
 * LAUNCH_PROMO_ENDS_AT, if set, overrides the default exactly as the
 * backend's does.
 *
 * Pure apart from readBuildCatalog — tests/buildPricing.test.mjs loads it
 * straight in node. */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

/** Same shape as GET /credits/packs (src/lib/catalog.ts `Catalog`). */
export interface BuildPlan {
  min_credits: number;
  max_credits: number;
  step: number;
  carry_over_pct: number;
  currency: string;
  options: { credits: number; amount_cents: number; cents_per_credit: number }[];
}
export interface BuildTiers {
  standard: { label: string; credits: number };
  advanced: { label: string; credits: number };
  pro: { label: string; credits: number };
}
export interface BuildPack {
  credits: number;
  bonus_credits: number;
  total_credits: number;
  promo: string | null;
  amount_cents: number;
  regular_cents: number;
  launch_cents: number | null;
  discount_pct: number | null;
  label: string;
  currency: string;
}
export type BuildCatalog = Record<string, BuildPack> & {
  promo: { active: boolean; ends_at: string; server_now: string };
  /** Never live at build time: only the server knows whether
   *  BLACK_FRIDAY_ENABLED is set, so the prerendered page quotes no bonus and
   *  GET /credits/packs switches it on in the browser (settleCatalog). */
  black_friday: {
    status: 'off'; active: false; starts_at: string; ends_at: string; bonus: Record<string, number>;
    rollover_months: 0; rollover_pct: number; usual_rollover_pct: number;
  };
  /** Never live at build time either, like black_friday (CHRISTMAS_ENABLED). */
  christmas: { status: 'off'; active: false; starts_at: string; ends_at: string; bonus: Record<string, number> };
  subscription: BuildPlan;
  tiers: BuildTiers;
};

export interface PlanSource {
  min_credits: number;
  max_credits: number;
  step: number;
  carry_over_pct: number;
  /** [from credits a month, cents per credit], in order. */
  rates: [number, number][];
}

export interface PricingSource {
  currency: string;
  packs: Record<string, { credits: number; regular_cents: number; launch_cents: number; label: string }>;
  defaultPromoEnd: string;
  plan: PlanSource;
  /** pricing.py's Black Friday window (_DEFAULT_BLACK_FRIDAY_START / _END) and
   *  BLACK_FRIDAY_BONUS, for the catalog's black_friday block. */
  blackFriday: { startsAt: string; endsAt: string; bonus: Record<string, number>; rolloverPct: number };
  /** pricing.py's Christmas window (_DEFAULT_CHRISTMAS_START / _END) and
   *  CHRISTMAS_BONUS, for the catalog's christmas block and the decor's dates. */
  christmas: { startsAt: string; endsAt: string; bonus: Record<string, number> };
}

/** pricing.py's CURRENCY, CREDIT_PACKS and _DEFAULT_PROMO_END. Anything it
 * can't read is an error: a build must never ship prices it guessed. */
export function parsePricingPy(src: string): PricingSource {
  const currency = /^CURRENCY\s*=\s*"([a-z]{3})"/m.exec(src)?.[1];
  const defaultPromoEnd = /^_DEFAULT_PROMO_END\s*=\s*"([^"]+)"/m.exec(src)?.[1];
  const block = /^CREDIT_PACKS\s*:\s*dict\s*=\s*\{([\s\S]*?)^\}/m.exec(src)?.[1];
  if (!currency || !defaultPromoEnd || !block) throw new Error('buildPricing: pricing.py has no CURRENCY, _DEFAULT_PROMO_END or CREDIT_PACKS');
  const packs: PricingSource['packs'] = {};
  for (const line of block.split('\n')) {
    if (!line.trim()) continue;
    const m = /^\s*"(\w+)"\s*:\s*\{(.*)\},?\s*$/.exec(line);
    if (!m) throw new Error(`buildPricing: unreadable CREDIT_PACKS line: ${line.trim()}`);
    const field = (name: string) => new RegExp(`"${name}"\\s*:\\s*(\\d+|"[^"]*")`).exec(m[2])?.[1];
    const credits = Number(field('credits'));
    const regular = Number(field('regular_cents'));
    const launch = Number(field('launch_cents'));
    const label = field('label');
    if (![credits, regular, launch].every((n) => Number.isSafeInteger(n) && n > 0) || !label?.startsWith('"')) {
      throw new Error(`buildPricing: pack "${m[1]}" lacks credits, regular_cents, launch_cents or label`);
    }
    packs[m[1]] = { credits, regular_cents: regular, launch_cents: launch, label: label.slice(1, -1) };
  }
  if (!Object.keys(packs).length) throw new Error('buildPricing: CREDIT_PACKS is empty');
  if (Number.isNaN(Date.parse(defaultPromoEnd))) throw new Error(`buildPricing: _DEFAULT_PROMO_END is not a date: ${defaultPromoEnd}`);
  return {
    currency, packs, defaultPromoEnd, plan: parsePlan(src),
    blackFriday: parseBlackFriday(src, Object.keys(packs)), christmas: parseChristmas(src, Object.keys(packs)),
  };
}

/** pricing.py's _DEFAULT_CHRISTMAS_START / _END and CHRISTMAS_BONUS. */
function parseChristmas(src: string, packKeys: string[]): PricingSource['christmas'] {
  const startsAt = /^_DEFAULT_CHRISTMAS_START\s*=\s*"([^"]+)"/m.exec(src)?.[1];
  const endsAt = /^_DEFAULT_CHRISTMAS_END\s*=\s*"([^"]+)"/m.exec(src)?.[1];
  const bonusLine = /^CHRISTMAS_BONUS\s*:\s*dict\s*=\s*\{([^}]*)\}/m.exec(src)?.[1];
  if (!startsAt || !endsAt || bonusLine === undefined) throw new Error('buildPricing: pricing.py has no Christmas window or bonus');
  for (const raw of [startsAt, endsAt]) {
    if (Number.isNaN(Date.parse(raw))) throw new Error(`buildPricing: not a date: ${raw}`);
  }
  if (Date.parse(startsAt) >= Date.parse(endsAt)) throw new Error('buildPricing: the Christmas window ends before it starts');
  const bonus: Record<string, number> = {};
  for (const m of bonusLine.matchAll(/"(\w+)"\s*:\s*(\d+)/g)) bonus[m[1]] = Number(m[2]);
  for (const key of packKeys) {
    if (!Number.isSafeInteger(bonus[key])) throw new Error(`buildPricing: CHRISTMAS_BONUS has no "${key}"`);
  }
  return { startsAt, endsAt, bonus };
}

/** pricing.py's _DEFAULT_BLACK_FRIDAY_START / _END and BLACK_FRIDAY_BONUS. */
function parseBlackFriday(src: string, packKeys: string[]): PricingSource['blackFriday'] {
  const startsAt = /^_DEFAULT_BLACK_FRIDAY_START\s*=\s*"([^"]+)"/m.exec(src)?.[1];
  const endsAt = /^_DEFAULT_BLACK_FRIDAY_END\s*=\s*"([^"]+)"/m.exec(src)?.[1];
  const bonusLine = /^BLACK_FRIDAY_BONUS\s*:\s*dict\s*=\s*\{([^}]*)\}/m.exec(src)?.[1];
  const rolloverPct = Number(/^BLACK_FRIDAY_ROLLOVER_PCT\s*=\s*(\d+)/m.exec(src)?.[1]);
  if (!startsAt || !endsAt || bonusLine === undefined) throw new Error('buildPricing: pricing.py has no Black Friday window or bonus');
  if (!Number.isSafeInteger(rolloverPct) || rolloverPct <= 0) throw new Error('buildPricing: pricing.py has no BLACK_FRIDAY_ROLLOVER_PCT');
  for (const raw of [startsAt, endsAt]) {
    if (Number.isNaN(Date.parse(raw))) throw new Error(`buildPricing: not a date: ${raw}`);
  }
  if (Date.parse(startsAt) >= Date.parse(endsAt)) throw new Error('buildPricing: the Black Friday window ends before it starts');
  const bonus: Record<string, number> = {};
  for (const m of bonusLine.matchAll(/"(\w+)"\s*:\s*(\d+)/g)) bonus[m[1]] = Number(m[2]);
  for (const key of packKeys) {
    if (!Number.isSafeInteger(bonus[key])) throw new Error(`buildPricing: BLACK_FRIDAY_BONUS has no "${key}"`);
  }
  return { startsAt, endsAt, bonus, rolloverPct };
}

/** pricing.py's SUBSCRIPTION_PLAN: the slider's grid and the rate brackets. */
function parsePlan(src: string): PlanSource {
  const block = /^SUBSCRIPTION_PLAN\s*:\s*dict\s*=\s*\{([\s\S]*?)^\}/m.exec(src)?.[1];
  if (!block) throw new Error('buildPricing: pricing.py has no SUBSCRIPTION_PLAN');
  const int = (name: string) => {
    const v = Number(new RegExp(`"${name}"\\s*:\\s*(\\d+)`).exec(block)?.[1]);
    if (!Number.isSafeInteger(v) || v <= 0) throw new Error(`buildPricing: SUBSCRIPTION_PLAN lacks ${name}`);
    return v;
  };
  const ratesText = /"rates"\s*:\s*\(([^\n]*)\)\s*,?\s*$/m.exec(block)?.[1] ?? '';
  const rates = [...ratesText.matchAll(/\((\d+)\s*,\s*(\d+)\)/g)].map((m) => [Number(m[1]), Number(m[2])] as [number, number]);
  if (!rates.length) throw new Error('buildPricing: SUBSCRIPTION_PLAN has no rates');
  return { min_credits: int('min_credits'), max_credits: int('max_credits'), step: int('step'),
    carry_over_pct: int('carry_over_pct'), rates };
}

/** pricing.subscription_options(): every plan size, priced by the last bracket
 *  its credits reach (subscription_rate_cents). */
export function planOptions(plan: PlanSource): BuildPlan['options'] {
  const out: BuildPlan['options'] = [];
  for (let c = plan.min_credits; c <= plan.max_credits; c += plan.step) {
    let rate = 0;
    for (const [from, cents] of plan.rates) if (c >= from) rate = cents;
    out.push({ credits: c, amount_cents: c * rate, cents_per_credit: rate });
  }
  return out;
}

/** model_tiers.py's TIERS: the label and credit price of every model. */
export function parseTiersPy(src: string): BuildTiers {
  const tier = (key: string) => {
    const line = new RegExp(`^\\s*"${key}"\\s*:\\s*\\{([^\\n]*)\\}`, 'm').exec(src)?.[1] ?? '';
    const credits = Number(/"credits"\s*:\s*(\d+)/.exec(line)?.[1]);
    const label = /"label"\s*:\s*"([^"]+)"/.exec(line)?.[1];
    if (!Number.isSafeInteger(credits) || credits <= 0 || !label) throw new Error(`buildPricing: model_tiers.py TIERS lacks ${key}`);
    return { label, credits };
  };
  return { standard: tier('standard'), advanced: tier('advanced'), pro: tier('pro') };
}

/** "2026-10-02T12:00:00Z" — the backend's isoformat() with +00:00 as Z. A
 * naive value is UTC, as pricing._parse_iso takes it. */
function isoUtc(value: string): string {
  const v = value.trim();
  const ms = Date.parse(/(?:[zZ]|[+-]\d\d:?\d\d)$/.test(v) ? v : `${v}Z`);
  if (Number.isNaN(ms)) throw new Error(`buildPricing: not a date: ${value}`);
  return new Date(ms).toISOString().replace('.000Z', 'Z');
}

/** Python's round(): halves go to the even neighbour (pricing.discount_pct). */
function pyRound(x: number): number {
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

/** pricing.catalog(now) plus GET /credits/packs' `tiers`, for the parsed
 * sources. `promoEnd` is the LAUNCH_PROMO_ENDS_AT override, when the
 * environment has one. */
export function buildCatalog(source: PricingSource, now: Date, promoEnd: string | undefined,
  tiers: BuildTiers): BuildCatalog {
  const endsAt = isoUtc(promoEnd || source.defaultPromoEnd);
  const active = now.getTime() < Date.parse(endsAt);
  const out: Record<string, unknown> = {};
  for (const [key, p] of Object.entries(source.packs)) {
    out[key] = {
      credits: p.credits,
      bonus_credits: 0,
      total_credits: p.credits,
      promo: null,
      amount_cents: active ? p.launch_cents : p.regular_cents,
      regular_cents: p.regular_cents,
      launch_cents: active ? p.launch_cents : null,
      discount_pct: active ? pyRound(((p.regular_cents - p.launch_cents) * 100) / p.regular_cents) : null,
      label: p.label,
      currency: source.currency,
    } satisfies BuildPack;
  }
  out.subscription = {
    min_credits: source.plan.min_credits,
    max_credits: source.plan.max_credits,
    step: source.plan.step,
    carry_over_pct: source.plan.carry_over_pct,
    currency: source.currency,
    options: planOptions(source.plan),
  } satisfies BuildPlan;
  out.tiers = tiers;
  out.promo = { active, ends_at: endsAt, server_now: now.toISOString() };
  out.black_friday = {
    status: 'off', active: false,
    starts_at: isoUtc(source.blackFriday.startsAt), ends_at: isoUtc(source.blackFriday.endsAt),
    bonus: { ...source.blackFriday.bonus },
    rollover_months: 0, rollover_pct: source.blackFriday.rolloverPct, usual_rollover_pct: source.plan.carry_over_pct,
  };
  out.christmas = {
    status: 'off', active: false,
    starts_at: isoUtc(source.christmas.startsAt), ends_at: isoUtc(source.christmas.endsAt),
    bonus: { ...source.christmas.bonus },
  };
  return out as BuildCatalog;
}

/** The catalog from ../backend/pricing.py at `now`. Throws when the file is
 * missing — on Vercel that means the build can't see outside frontend-react
 * ("Include files outside the root directory in the Build Step"). */
export function readBuildCatalog(root: string, env: Record<string, string | undefined>, now = new Date()): BuildCatalog {
  const read = (name: string) => {
    const file = resolve(root, `../backend/${name}`);
    try {
      return readFileSync(file, 'utf8');
    } catch {
      throw new Error(`buildPricing: cannot read ${file} — the prerendered prices come from it`);
    }
  };
  return buildCatalog(parsePricingPy(read('pricing.py')), now, env.LAUNCH_PROMO_ENDS_AT, parseTiersPy(read('model_tiers.py')));
}
