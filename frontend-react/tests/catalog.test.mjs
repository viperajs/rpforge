import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseCatalog, samePrices, settleCatalog, starterOffer } from '../src/lib/catalog.ts';
import { buildCatalog, parsePricingPy } from '../buildPricing.ts';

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

// /pricing starts from the build-time catalog (buildPricing.ts) and settles on
// GET /credits/packs: the API's answer at the same moment, as pricing.catalog()
// would give it, differs only in its clock.
const SOURCE = parsePricingPy(readFileSync(new URL('../../backend/pricing.py', import.meta.url), 'utf8'));
const END = Date.parse(SOURCE.defaultPromoEnd);
const atBuild = (when) => parseCatalog(buildCatalog(SOURCE, new Date(when)));
const apiAnswer = (when, later = 3_600_000) => {
  const c = structuredClone(atBuild(when));
  c.promo.server_now = new Date(when + later).toISOString();
  return c;
};

test('the API answer with the same prices keeps what /pricing already shows', () => {
  for (const when of [END - 86_400_000, END + 86_400_000]) {
    const shown = atBuild(when);
    const fresh = apiAnswer(when);
    assert.ok(samePrices(shown, fresh));
    assert.equal(settleCatalog(shown, fresh), shown, 'the same object: nothing re-renders');
  }
  // The deadline written either way is the same deadline.
  const shown = atBuild(END + 1000);
  const fresh = apiAnswer(END + 1000);
  fresh.promo.ends_at = new Date(END).toISOString(); // "…12:00:00.000Z" vs the build's "…12:00:00Z"
  assert.equal(settleCatalog(shown, fresh), shown);
});

test('any price the API quotes differently replaces the build-time catalog', () => {
  const shown = atBuild(END + 1000);
  const changes = {
    amount: (c) => { c.builder.amount_cents += 100; },
    regular: (c) => { c.studio.regular_cents -= 100; },
    launch: (c) => { c.starter.launch_cents = 299; c.starter.discount_pct = 40; },
    credits: (c) => { c.starter.credits = 12; },
    currency: (c) => { c.starter.currency = 'usd'; },
    label: (c) => { c.builder.label = 'Builder — 60 credits'; },
    promo: (c) => { c.promo.active = true; },
    deadline: (c) => { c.promo.ends_at = '2026-12-01T00:00:00Z'; },
  };
  for (const [what, change] of Object.entries(changes)) {
    const fresh = apiAnswer(END + 1000);
    change(fresh);
    assert.equal(samePrices(shown, fresh), false, what);
    assert.equal(settleCatalog(shown, fresh), fresh, what);
  }
  // A build before the deadline, read after it: the API's regular prices win.
  const stale = atBuild(END - 1000);
  const now = apiAnswer(END + 1000);
  assert.equal(settleCatalog(stale, now), now);
  assert.equal(starterOffer(settleCatalog(stale, now)), '€4.99 for 10 credits');
});

test('/pricing renders the build-time prices first and waits for the API before checkout', () => {
  const page = readFileSync(new URL('../src/pages/Pricing.tsx', import.meta.url), 'utf8');
  assert.match(page, /useState<Catalog>\(BUILD_CATALOG\)/);
  assert.match(page, /setCatalog\(\(shown\) => settleCatalog\(shown, fresh\)\)/);
  assert.ok(!page.includes("'—'"), 'no placeholder price left to flash');
  // Picking a pack and checkout need the server's answer; the deadline timer runs on its clock.
  assert.match(page, /disabled=\{busy !== null \|\| !serverPromo\}/);
  assert.match(page, /if \(!selectedPack \|\| !accepted \|\| !serverPromo \|\| busy\) return;/);
  assert.match(page, /Date\.parse\(serverPromo\.server_now\)/);
});
