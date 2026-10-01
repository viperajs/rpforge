import test from 'node:test';
import assert from 'node:assert/strict';
import { parseCatalog, starterOffer } from '../src/lib/catalog.ts';

const PROMO = { active: false, ends_at: '2026-10-02T12:00:00Z', server_now: '2026-10-01T12:00:00Z' };
const valid = () => ({
  ...Object.fromEntries(['starter', 'builder', 'studio'].map(key => [key, {
    credits: 10, amount_cents: 500, regular_cents: 500, launch_cents: null, discount_pct: null, currency: 'EUR', label: key,
  }])),
  promo: { ...PROMO },
});

// What GET /credits/packs returns for Starter either side of LAUNCH_PROMO_ENDS_AT
// (backend pricing.catalog; tests/test_pricing.py checks the switch itself).
function catalogAt(promoActive) {
  const data = valid();
  data.starter = {
    credits: 10, regular_cents: 499, currency: 'eur', label: 'Starter — 10 credits',
    amount_cents: promoActive ? 349 : 499,
    launch_cents: promoActive ? 349 : null,
    discount_pct: promoActive ? 30 : null,
  };
  data.promo = { ...PROMO, active: promoActive };
  return parseCatalog(data);
}

test('accepts a complete catalog', () => assert.equal(parseCatalog(valid()).starter.currency, 'EUR'));
test('rejects old backend catalog without currency', () => {
  const data = valid(); delete data.starter.currency;
  assert.throws(() => parseCatalog(data));
});
test('rejects missing packs, invalid currency, and invalid amounts', () => {
  for (const data of [null, {}, { ...valid(), studio: null }]) assert.throws(() => parseCatalog(data));
  for (const [field, values] of Object.entries({ currency: ['', null, 'EURO'], credits: [0, -1, 1.5, '10'], amount_cents: [0, -1, NaN, '500'] })) {
    for (const value of values) {
      const data = valid(); data.starter[field] = value;
      assert.throws(() => parseCatalog(data));
    }
  }
});

test('home CTA shows the launch Starter price before the deadline', () => {
  assert.equal(starterOffer(catalogAt(true)), '€3.49 for 10 credits');
});
test('home CTA shows the regular Starter price after the deadline', () => {
  assert.equal(starterOffer(catalogAt(false)), '€4.99 for 10 credits');
});
