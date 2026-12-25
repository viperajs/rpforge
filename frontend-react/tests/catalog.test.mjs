import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseCatalog, samePrices, settleCatalog, starterOffer } from '../src/lib/catalog.ts';
import { buildCatalog, parsePricingPy, parseTiersPy } from '../buildPricing.ts';

const PROMO = { active: false, ends_at: '2026-10-02T12:00:00Z', server_now: '2026-10-01T12:00:00Z' };
const PLAN = () => ({
  min_credits: 20, max_credits: 40, step: 10, carry_over_pct: 50, currency: 'eur',
  options: [20, 30, 40].map((c) => ({ credits: c, amount_cents: c * 35, cents_per_credit: 35 })),
});
const BLACK_FRIDAY = {
  status: 'off', active: false, starts_at: '2026-11-26T22:00:00Z', ends_at: '2026-11-30T22:00:00Z',
  bonus: { starter: 2, builder: 10 }, rollover_months: 0, rollover_pct: 100, usual_rollover_pct: 50,
};
const valid = () => ({
  ...Object.fromEntries(['starter', 'builder'].map(key => [key, {
    credits: 10, bonus_credits: 0, total_credits: 10, promo: null,
    amount_cents: 500, regular_cents: 500, launch_cents: null, discount_pct: null, currency: 'EUR', label: key,
  }])),
  promo: { ...PROMO },
  black_friday: structuredClone(BLACK_FRIDAY),
  subscription: PLAN(),
  tiers: { standard: { label: 'Standard', credits: 1 }, plus: { label: 'Pro', credits: 2, recommended: true, convert_credits: 4 }, pro: { label: 'RPForge 2.0', credits: 8 } },
});

// What GET /credits/packs returns for Starter either side of LAUNCH_PROMO_ENDS_AT
// (backend pricing.catalog; tests/test_pricing.py checks the switch itself).
function catalogAt(promoActive) {
  const data = valid();
  data.starter = {
    credits: 10, bonus_credits: 0, total_credits: 10, promo: null, regular_cents: 499, currency: 'eur', label: 'Starter — 10 credits',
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
  for (const data of [null, {}, { ...valid(), builder: null }]) assert.throws(() => parseCatalog(data));
  for (const [field, values] of Object.entries({ currency: ['', null, 'EURO'], credits: [0, -1, 1.5, '10'], amount_cents: [0, -1, NaN, '500'] })) {
    for (const value of values) {
      const data = valid(); data.starter[field] = value;
      assert.throws(() => parseCatalog(data));
    }
  }
});

test('rejects a monthly plan or tier costs it cannot trust', () => {
  const breaks = [
    (c) => { delete c.subscription; },
    (c) => { c.subscription.options = []; },
    (c) => { c.subscription.options[1].credits = 35; },        // off the step grid
    (c) => { c.subscription.options[2].amount_cents = 0; },
    (c) => { c.subscription.options.pop(); },                  // stops short of max_credits
    (c) => { c.subscription.step = 0; },
    (c) => { delete c.tiers; },
    (c) => { c.tiers.pro.credits = 0; },
    (c) => { c.tiers.standard.label = ''; },
    (c) => { delete c.tiers.plus; },
    (c) => { c.tiers.plus.convert_credits = 0; },
  ];
  for (const change of breaks) {
    const data = valid();
    change(data);
    assert.throws(() => parseCatalog(data), String(change));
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
const TIERS = parseTiersPy(readFileSync(new URL('../../backend/model_tiers.py', import.meta.url), 'utf8'));
const END = Date.parse(SOURCE.defaultPromoEnd);
const atBuild = (when) => parseCatalog(buildCatalog(SOURCE, new Date(when), undefined, TIERS));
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
    regular: (c) => { c.builder.regular_cents -= 100; },
    plan: (c) => { c.subscription.options[3].amount_cents += 1; },
    carry: (c) => { c.subscription.carry_over_pct = 40; },
    tier: (c) => { c.tiers.pro.credits = 9; },
    plus: (c) => { c.tiers.plus.credits = 5; },
    recommended: (c) => { c.tiers.plus.recommended = false; },
    resource: (c) => { c.tiers.plus.convert_credits = 5; },
    launch: (c) => { c.starter.launch_cents = 299; c.starter.discount_pct = 40; },
    credits: (c) => { c.starter.credits = 12; },
    currency: (c) => { c.starter.currency = 'usd'; },
    label: (c) => { c.builder.label = 'Builder — 60 credits'; },
    promo: (c) => { c.promo.active = true; },
    deadline: (c) => { c.promo.ends_at = '2026-12-01T00:00:00Z'; },
    blackFriday: (c) => {
      c.black_friday.status = 'live'; c.black_friday.active = true;
      c.starter.bonus_credits = 2; c.starter.total_credits = 12; c.starter.promo = 'black_friday_2026';
      c.builder.bonus_credits = 10; c.builder.total_credits = 60; c.builder.promo = 'black_friday_2026';
    },
    blackFridayScheduled: (c) => { c.black_friday.status = 'scheduled'; },
    blackFridayPerk: (c) => { c.black_friday.status = 'live'; c.black_friday.active = true; c.black_friday.rollover_months = 3; },
    blackFridayWindow: (c) => { c.black_friday.ends_at = '2026-12-02T00:00:00Z'; },
    christmas: (c) => {
      c.christmas.status = 'live'; c.christmas.active = true;
      c.starter.bonus_credits = 1; c.starter.total_credits = 11; c.starter.promo = 'christmas_2026';
      c.builder.bonus_credits = 5; c.builder.total_credits = 55; c.builder.promo = 'christmas_2026';
    },
    christmasScheduled: (c) => { c.christmas.status = 'scheduled'; },
    christmasWindow: (c) => { c.christmas.ends_at = '2027-01-02T00:00:00Z'; },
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
  // Picking a pack or the plan and checkout need the server's answer; the deadline timer runs on its clock.
  assert.equal(page.match(/disabled=\{busy \|\| !serverPromo\}/g)?.length, 2, 'both the packs and the plan wait');
  assert.match(page, /if \(!selected \|\| !accepted \|\| !serverPromo \|\| busy\) return;/);
  // The plan's checkout sends the server's own price for the size, never one of its own.
  assert.match(page, /const option = planOption\(catalog\.subscription, selected\.credits\);/);
  assert.match(page, /Date\.parse\(serverPromo\.server_now\)/);
});
