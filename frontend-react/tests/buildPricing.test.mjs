import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { buildCatalog, parsePricingPy, parseTiersPy, planOptions, readBuildCatalog } from '../buildPricing.ts';
import { generationsText, parseCatalog, planOption, starterOffer } from '../src/lib/catalog.ts';

const PRICING_PY = readFileSync(new URL('../../backend/pricing.py', import.meta.url), 'utf8');
const TIERS_PY = readFileSync(new URL('../../backend/model_tiers.py', import.meta.url), 'utf8');
const TIERS = parseTiersPy(TIERS_PY);
const ROOT = new URL('..', import.meta.url).pathname;

test('reads every pack of the real pricing.py', () => {
  const source = parsePricingPy(PRICING_PY);
  assert.equal(source.currency, 'eur');
  assert.deepEqual(Object.keys(source.packs), ['starter', 'builder']);
  // Each pack exactly as its line in CREDIT_PACKS writes it.
  for (const [key, p] of Object.entries(source.packs)) {
    const line = new RegExp(`"${key}":\\s*\\{"credits": ${p.credits},\\s*"regular_cents": ${p.regular_cents},\\s*"launch_cents": ${p.launch_cents},\\s*"label": "${p.label}"\\}`);
    assert.match(PRICING_PY, line, key);
  }
  assert.match(PRICING_PY, new RegExp(`_DEFAULT_PROMO_END = "${source.defaultPromoEnd.replace(/[+]/g, '\\+')}"`));
});

test('launch prices before the deadline, regular after — as pricing.catalog()', () => {
  const source = parsePricingPy(PRICING_PY);
  const end = Date.parse(source.defaultPromoEnd);
  const before = buildCatalog(source, new Date(end - 1000), undefined, TIERS);
  const after = buildCatalog(source, new Date(end), undefined, TIERS);
  for (const key of Object.keys(source.packs)) {
    const p = source.packs[key];
    assert.equal(before[key].amount_cents, p.launch_cents);
    assert.equal(before[key].launch_cents, p.launch_cents);
    assert.equal(after[key].amount_cents, p.regular_cents);
    assert.equal(after[key].launch_cents, null);
    assert.equal(after[key].discount_pct, null);
  }
  assert.deepEqual([before.starter.discount_pct, before.builder.discount_pct], [30, 20]);
  assert.equal(before.studio, undefined, 'the 150-credit pack is off sale');
  assert.equal(before.promo.active, true);
  assert.equal(after.promo.active, false);
  assert.equal(after.promo.ends_at, '2026-10-31T22:00:00Z');
  // The page code reads it like the API's answer.
  assert.doesNotThrow(() => parseCatalog(before));
  assert.doesNotThrow(() => parseCatalog(after));
  assert.equal(starterOffer(before), '€3.49 for 10 credits');
  assert.equal(starterOffer(after), '€4.99 for 10 credits');
});

test("the build environment's LAUNCH_PROMO_ENDS_AT overrides the default, naive = UTC", () => {
  const source = parsePricingPy(PRICING_PY);
  const now = new Date('2026-11-01T00:00:00Z');
  assert.equal(buildCatalog(source, now, undefined, TIERS).promo.active, false);
  const extended = buildCatalog(source, now, '2026-12-01T00:00:00', TIERS);
  assert.equal(extended.promo.active, true);
  assert.equal(extended.promo.ends_at, '2026-12-01T00:00:00Z');
  assert.equal(buildCatalog(source, now, '2026-11-01T01:00:00+02:00', TIERS).promo.ends_at, '2026-10-31T23:00:00Z');
  assert.equal(readBuildCatalog(ROOT, { LAUNCH_PROMO_ENDS_AT: '2026-12-01T00:00:00Z' }, now).starter.amount_cents, 349);
});

test('a pricing.py it cannot read fails the build instead of guessing', () => {
  assert.throws(() => parsePricingPy(PRICING_PY.replace(/^CURRENCY.*$/m, '')), /CURRENCY/);
  assert.throws(() => parsePricingPy(PRICING_PY.replace(/"launch_cents": 349,\s*/, '')), /starter/);
  assert.throws(() => parsePricingPy(PRICING_PY.replace('"starter": {', '"starter": dict(')), /unreadable/);
  assert.throws(() => parsePricingPy(PRICING_PY.replace(/_DEFAULT_PROMO_END = "[^"]+"/, '_DEFAULT_PROMO_END = "soon"')), /not a date/);
  assert.throws(() => readBuildCatalog('/nonexistent/frontend-react', {}), /cannot read/);
  assert.throws(() => parsePricingPy(PRICING_PY.replace(/"step": \d+,/, '')), /step/);
  assert.throws(() => parsePricingPy(PRICING_PY.replace(/"rates": \(.*\),/, '"rates": (),')), /rates/);
  assert.throws(() => parseTiersPy(TIERS_PY.replace(/"pro":\s*\{/, '"pro_": {')), /pro/);
  assert.throws(() => parseTiersPy(TIERS_PY.replace(/"plus":\s*\{/, '"plus_": {')), /plus/);
  assert.throws(() => parseTiersPy(TIERS_PY.replace(/^RECOMMENDED_TIER.*$/m, '')), /RECOMMENDED_TIER/);
  assert.throws(() => parseTiersPy(TIERS_PY.replace(/^CONVERT_RESOURCE_CREDITS.*$/m, '')), /CONVERT_RESOURCE_CREDITS/);
});

test("the monthly plan's grid and prices as pricing.py sets them", () => {
  const source = parsePricingPy(PRICING_PY);
  assert.deepEqual(source.plan, { min_credits: 20, max_credits: 500, step: 10, carry_over_pct: 50,
    rates: [[20, 35], [50, 32], [150, 31]] });
  const price = Object.fromEntries(planOptions(source.plan).map((o) => [o.credits, o.amount_cents]));
  // The same numbers backend/tests/test_pricing.py asserts for subscription_price_cents.
  assert.deepEqual([20, 40, 50, 100, 140, 150, 290, 300, 500].map((c) => price[c]),
    [700, 1400, 1600, 3200, 4480, 4650, 8990, 9300, 15500]);
  assert.equal(Object.keys(price).length, 49);
  const catalog = parseCatalog(buildCatalog(source, new Date(), undefined, TIERS));
  assert.equal(planOption(catalog.subscription, 137).credits, 140);
  assert.equal(planOption(catalog.subscription, 5).credits, 20);
  assert.equal(planOption(catalog.subscription, 9999).credits, 500);
});

test('the tier costs come from model_tiers.py', () => {
  const match = (key) => new RegExp(`"${key}":\\s*\\{[^\\n]*"credits": ${TIERS[key].credits}, "label": "${TIERS[key].label}"`);
  assert.deepEqual(Object.keys(TIERS), ['standard', 'plus', 'pro'], 'a retired tier is not on sale');
  for (const key of ['standard', 'plus', 'pro']) assert.match(TIERS_PY, match(key));
  const n = (t) => `≈ ${Math.floor(50 / t.credits)} ${t.label}`;
  assert.equal(generationsText(50, TIERS), `${n(TIERS.standard)}, ${n(TIERS.plus)} or ${n(TIERS.pro)} generations`);
  const today = { standard: { label: 'Standard', credits: 1 }, plus: { label: 'Pro', credits: 2 },
    pro: { label: 'RPForge 2.0', credits: 8 } };
  assert.equal(generationsText(10, today), '≈ 10 Standard, ≈ 5 Pro or ≈ 1 RPForge 2.0 generations');
  assert.equal(generationsText(50, today), '≈ 50 Standard, ≈ 25 Pro or ≈ 6 RPForge 2.0 generations');
  assert.equal(generationsText(7, { standard: { label: 'S', credits: 2 }, plus: { label: 'A', credits: 4 },
    pro: { label: 'P', credits: 8 } }), '≈ 3 S, ≈ 1 A or ≈ 0 P generations', 'rounded down: a generation is all or nothing');
});

test('Pro is the recommended tier, and a whole-resource conversion has its own price', () => {
  assert.deepEqual(Object.entries(TIERS).filter(([, t]) => t.recommended).map(([k]) => k), ['plus']);
  assert.deepEqual([TIERS.plus.label, TIERS.plus.credits], ['Pro', 2]);
  assert.equal(TIERS.standard.convert_credits, TIERS.standard.credits);
  assert.equal(TIERS.plus.convert_credits, Number(/^CONVERT_RESOURCE_CREDITS = (\d+)/m.exec(TIERS_PY)[1]));
  assert.equal(TIERS.pro.convert_credits, undefined, 'no conversion runs on RPForge 2.0');
});
