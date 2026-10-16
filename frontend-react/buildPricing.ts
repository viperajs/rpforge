/** The credit catalog as backend/pricing.py sets it, read when the site is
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
export interface BuildPack {
  credits: number;
  amount_cents: number;
  regular_cents: number;
  launch_cents: number | null;
  discount_pct: number | null;
  label: string;
  currency: string;
}
export type BuildCatalog = Record<string, BuildPack> & {
  promo: { active: boolean; ends_at: string; server_now: string };
};

export interface PricingSource {
  currency: string;
  packs: Record<string, { credits: number; regular_cents: number; launch_cents: number; label: string }>;
  defaultPromoEnd: string;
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
  return { currency, packs, defaultPromoEnd };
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

/** pricing.catalog(now) for the parsed source. `promoEnd` is the
 * LAUNCH_PROMO_ENDS_AT override, when the environment has one. */
export function buildCatalog(source: PricingSource, now: Date, promoEnd?: string): BuildCatalog {
  const endsAt = isoUtc(promoEnd || source.defaultPromoEnd);
  const active = now.getTime() < Date.parse(endsAt);
  const out: Record<string, unknown> = {};
  for (const [key, p] of Object.entries(source.packs)) {
    out[key] = {
      credits: p.credits,
      amount_cents: active ? p.launch_cents : p.regular_cents,
      regular_cents: p.regular_cents,
      launch_cents: active ? p.launch_cents : null,
      discount_pct: active ? pyRound(((p.regular_cents - p.launch_cents) * 100) / p.regular_cents) : null,
      label: p.label,
      currency: source.currency,
    } satisfies BuildPack;
  }
  out.promo = { active, ends_at: endsAt, server_now: now.toISOString() };
  return out as BuildCatalog;
}

/** The catalog from ../backend/pricing.py at `now`. Throws when the file is
 * missing — on Vercel that means the build can't see outside frontend-react
 * ("Include files outside the root directory in the Build Step"). */
export function readBuildCatalog(root: string, env: Record<string, string | undefined>, now = new Date()): BuildCatalog {
  const file = resolve(root, '../backend/pricing.py');
  let src: string;
  try {
    src = readFileSync(file, 'utf8');
  } catch {
    throw new Error(`buildPricing: cannot read ${file} — the prerendered prices come from it`);
  }
  return buildCatalog(parsePricingPy(src), now, env.LAUNCH_PROMO_ENDS_AT);
}
