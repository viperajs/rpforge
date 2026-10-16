import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { buildCatalog, parsePricingPy, readBuildCatalog } from '../buildPricing.ts';
import { parseCatalog, starterOffer } from '../src/lib/catalog.ts';

const PRICING_PY = readFileSync(new URL('../../backend/pricing.py', import.meta.url), 'utf8');
const ROOT = new URL('..', import.meta.url).pathname;

test('reads every pack of the real pricing.py', () => {
  const source = parsePricingPy(PRICING_PY);
  assert.equal(source.currency, 'eur');
  assert.deepEqual(Object.keys(source.packs), ['starter', 'builder', 'studio']);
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
  const before = buildCatalog(source, new Date(end - 1000));
  const after = buildCatalog(source, new Date(end));
  for (const key of Object.keys(source.packs)) {
    const p = source.packs[key];
    assert.equal(before[key].amount_cents, p.launch_cents);
    assert.equal(before[key].launch_cents, p.launch_cents);
    assert.equal(after[key].amount_cents, p.regular_cents);
    assert.equal(after[key].launch_cents, null);
    assert.equal(after[key].discount_pct, null);
  }
  assert.deepEqual([before.starter.discount_pct, before.builder.discount_pct, before.studio.discount_pct], [30, 20, 16]);
  assert.equal(before.promo.active, true);
  assert.equal(after.promo.active, false);
  assert.equal(after.promo.ends_at, '2026-10-02T12:00:00Z');
  // The page code reads it like the API's answer.
  assert.doesNotThrow(() => parseCatalog(before));
  assert.doesNotThrow(() => parseCatalog(after));
  assert.equal(starterOffer(before), '€3.49 for 10 credits');
  assert.equal(starterOffer(after), '€4.99 for 10 credits');
});

test("the build environment's LAUNCH_PROMO_ENDS_AT overrides the default, naive = UTC", () => {
  const source = parsePricingPy(PRICING_PY);
  const now = new Date('2026-11-01T00:00:00Z');
  assert.equal(buildCatalog(source, now).promo.active, false);
  const extended = buildCatalog(source, now, '2026-12-01T00:00:00');
  assert.equal(extended.promo.active, true);
  assert.equal(extended.promo.ends_at, '2026-12-01T00:00:00Z');
  assert.equal(buildCatalog(source, now, '2026-11-01T01:00:00+02:00').promo.ends_at, '2026-10-31T23:00:00Z');
  assert.equal(readBuildCatalog(ROOT, { LAUNCH_PROMO_ENDS_AT: '2026-12-01T00:00:00Z' }, now).starter.amount_cents, 349);
});

test('a pricing.py it cannot read fails the build instead of guessing', () => {
  assert.throws(() => parsePricingPy(PRICING_PY.replace(/^CURRENCY.*$/m, '')), /CURRENCY/);
  assert.throws(() => parsePricingPy(PRICING_PY.replace(/"launch_cents": 349,\s*/, '')), /starter/);
  assert.throws(() => parsePricingPy(PRICING_PY.replace('"starter": {', '"starter": dict(')), /unreadable/);
  assert.throws(() => parsePricingPy(PRICING_PY.replace(/_DEFAULT_PROMO_END = "[^"]+"/, '_DEFAULT_PROMO_END = "soon"')), /not a date/);
  assert.throws(() => readBuildCatalog('/nonexistent/frontend-react', {}), /cannot read/);
});
