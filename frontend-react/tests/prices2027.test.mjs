import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  buildCatalog, fetchServerCatalog, parsePricingPy, parseTiersPy, planOptions, readBuildCatalog, serverPrices,
} from '../buildPricing.ts';
import { parseCatalog, planGetsCheaper, samePrices, settleCatalog } from '../src/lib/catalog.ts';
import { buildPricesMayBeStale, riseDay, riseNotice, switchAt } from '../src/lib/prices2027.ts';
import { keptPriceLine, planForChange } from '../src/lib/subscription.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const PRICING_PY = read('../../backend/pricing.py');
const REAL = parsePricingPy(PRICING_PY);
// The 2027 formula prices are checked on today's price table alone: these
// tests read the same whatever a later table in pricing.py holds
// (PRICE_TABLES; the tables themselves are tests/priceTable.test.mjs).
const SOURCE = { ...REAL, tables: [REAL.tables[0]] };
const TIERS = parseTiersPy(read('../../backend/model_tiers.py'));
/** pricing.py's own list at `now`, as readBuildCatalog (which reads the file
 * itself, every table in it) quotes it when the API said nothing usable. */
const listAt = (now) => buildCatalog(REAL, now, undefined, TIERS);
const ROOT = new URL('..', import.meta.url).pathname;
const PRICING_TSX = read('../src/pages/Pricing.tsx');
const START = Date.parse('2026-12-31T22:00:00Z');          // 1 January 2027 00:00 in Sofia
const BEFORE = new Date('2026-12-20T12:00:00Z');
const AFTER = new Date('2027-01-05T12:00:00Z');
// The worked example of backend/tests/test_prices_2027.py: €0.25 a credit at p90, VAT 0.
const NEW_PACKS = { starter: 599, builder: 2199 };
const NEW_RATES = [[20, 41], [50, 40], [150, 40], [300, 40]];

/** GET /credits/packs as pricing.catalog() answers it at `when`: the 2027
 * prices off (no flag), scheduled, or live with the worked example's prices. */
function apiAnswer(when, status) {
  const c = structuredClone(buildCatalog(SOURCE, new Date(when), undefined, TIERS));
  c.promo.server_now = new Date(when).toISOString();
  c.prices_2027 = { status, active: status === 'live', starts_at: '2026-12-31T22:00:00Z', rises: status !== 'off' };
  if (status === 'live') {
    for (const [key, cents] of Object.entries(NEW_PACKS)) {
      Object.assign(c[key], { amount_cents: cents, regular_cents: cents, launch_cents: null, discount_pct: null });
    }
    c.subscription.options = planOptions({ ...SOURCE.plan, rates: NEW_RATES });
  }
  return c;
}

const quiet = async (fn) => {
  const { warn, log } = console;
  const said = [];
  console.warn = (m) => said.push(String(m));
  console.log = (m) => said.push(String(m));
  try { return [await fn(), said]; } finally { console.warn = warn; console.log = log; }
};

// ─── pricing.py ───────────────────────────────────────────────────────────────

test('pricing.py: the 2027 prices start with 2027 in Sofia, the moment the Christmas bonus ends', () => {
  assert.equal(SOURCE.prices2027.startsAt, '2027-01-01T00:00:00+02:00');
  assert.match(PRICING_PY, /^_DEFAULT_PRICES_2027_START = "2027-01-01T00:00:00\+02:00"$/m);
  assert.equal(Date.parse(SOURCE.prices2027.startsAt), START);
  assert.equal(Date.parse(SOURCE.prices2027.startsAt), Date.parse(SOURCE.christmas.endsAt));
  assert.throws(() => parsePricingPy(PRICING_PY.replace('_DEFAULT_PRICES_2027_START', '_OTHER')), /_DEFAULT_PRICES_2027_START/);
});

// ─── The build ────────────────────────────────────────────────────────────────

test('a build that asked no one quotes pricing.py, before and after the start', () => {
  for (const now of [BEFORE, AFTER]) {
    const c = buildCatalog(SOURCE, now, undefined, TIERS);
    assert.deepEqual(c.prices_2027, { status: 'off', active: false, starts_at: '2026-12-31T22:00:00Z', rises: false });
    assert.deepEqual([c.starter.amount_cents, c.builder.amount_cents], [499, 1999]);
    assert.deepEqual(c.subscription.options, planOptions(SOURCE.plan));
    assert.doesNotThrow(() => parseCatalog(structuredClone(c)));
  }
  // The dev server and the tests never ask: readBuildCatalog without an answer is the same.
  assert.deepEqual(readBuildCatalog(ROOT, {}, AFTER).prices_2027.status, 'off');
});

test('an API from before the block, or with the prices off or scheduled, changes no price', () => {
  const old = apiAnswer(BEFORE, 'off');
  delete old.prices_2027;
  assert.equal(serverPrices(old, SOURCE), null);
  for (const status of ['off', 'scheduled']) {
    const server = serverPrices(apiAnswer(BEFORE, status), SOURCE);
    assert.deepEqual(server, {
      prices_2027: { status, active: false, starts_at: '2026-12-31T22:00:00Z', rises: status === 'scheduled' },
      packs: {}, options: [],
    });
    const c = buildCatalog(SOURCE, BEFORE, undefined, TIERS, server);
    assert.equal(c.prices_2027.status, status);
    assert.deepEqual([c.starter.amount_cents, c.builder.amount_cents], [499, 1999]);
    assert.deepEqual(c.subscription.options, planOptions(SOURCE.plan));
  }
});

test('only when the API says live does the build quote the 2027 prices — the server’s own', () => {
  const server = serverPrices(apiAnswer(AFTER, 'live'), SOURCE);
  assert.deepEqual(server.packs, NEW_PACKS);
  const c = buildCatalog(SOURCE, AFTER, undefined, TIERS, server);
  assert.deepEqual(c.prices_2027, { status: 'live', active: true, starts_at: '2026-12-31T22:00:00Z', rises: true });
  for (const [key, cents] of Object.entries(NEW_PACKS)) {
    assert.deepEqual(
      [c[key].amount_cents, c[key].regular_cents, c[key].launch_cents, c[key].discount_pct, c[key].bonus_credits],
      [cents, cents, null, null, 0]);
    // No field of the pack holds a 2026 price a page could set beside the new one.
    assert.ok(!Object.values(c[key]).includes(SOURCE.packs[key].regular_cents), key);
    assert.ok(!Object.values(c[key]).includes(SOURCE.packs[key].launch_cents), key);
  }
  assert.deepEqual(c.subscription.options[0], { credits: 20, amount_cents: 820, cents_per_credit: 41 });
  assert.deepEqual(c.subscription.options.at(-1), { credits: 500, amount_cents: 20000, cents_per_credit: 40 });
  assert.doesNotThrow(() => parseCatalog(structuredClone(c)));
  // The page keeps the build's catalog when the server then says the same.
  const shown = parseCatalog(structuredClone(c));
  assert.equal(settleCatalog(shown, parseCatalog(apiAnswer(AFTER, 'live'))), shown);
});

test('live, the launch prices are never beside a 2027 price — as pricing.catalog() has it', () => {
  const server = serverPrices(apiAnswer(AFTER, 'live'), SOURCE);
  const c = buildCatalog(SOURCE, AFTER, '2027-06-01T00:00:00Z', TIERS, server);   // a launch promo still "running"
  assert.equal(c.promo.active, false);
  assert.deepEqual([c.starter.amount_cents, c.starter.launch_cents], [599, null]);
  assert.equal(buildCatalog(SOURCE, AFTER, '2027-06-01T00:00:00Z', TIERS).starter.amount_cents, 349);
});

test('a live answer that does not fit pricing.py is refused, and the build keeps pricing.py’s list', async () => {
  const bad = (change) => { const c = apiAnswer(AFTER, 'live'); change(c); return c; };
  const cases = [
    (c) => { c.starter.amount_cents = 399; c.starter.regular_cents = 399; },   // lower than today's: never a 2027 price
    (c) => { c.builder.launch_cents = 1599; },                                 // a second price
    (c) => { c.builder.regular_cents = 1999; },                                // an old price beside the new
    (c) => { c.starter.bonus_credits = 1; },                                   // a promo bonus on a 2027 price
    (c) => { c.starter.credits = 12; },
    (c) => { c.builder.currency = 'usd'; },
    (c) => { delete c.builder; },
    (c) => { c.subscription.options.pop(); },                                  // another grid
    (c) => { c.subscription.options[3].amount_cents += 1; },                   // not credits × rate
    (c) => { c.subscription.options[3] = { credits: 50, amount_cents: 1500, cents_per_credit: 30 }; },  // below today's
    (c) => { c.prices_2027.status = 'scheduled'; },                            // active without live
    (c) => { c.prices_2027.starts_at = 'soon'; },
    (c) => { c.prices_2027.rises = 'yes'; },
    (c) => { c.prices_2027 = null; },
  ];
  for (const [i, change] of cases.entries()) {
    assert.throws(() => serverPrices(bad(change), SOURCE), /buildPricing/, `case ${i}`);
    const [c, said] = await quiet(() => readBuildCatalog(ROOT, {}, AFTER, bad(change)));
    assert.deepEqual([c.starter.amount_cents, c.builder.amount_cents, c.prices_2027.status],
      [listAt(AFTER).starter.amount_cents, listAt(AFTER).builder.amount_cents, 'off'], `case ${i}`);
    assert.match(said.join('\n'), /\[prices-2027\].*pricing\.py's prices/, `case ${i}`);
  }
});

test('readBuildCatalog takes the API’s answer and says in the build log what it did', async () => {
  const [live, saidLive] = await quiet(() => readBuildCatalog(ROOT, {}, AFTER, apiAnswer(AFTER, 'live')));
  assert.deepEqual([live.starter.amount_cents, live.builder.amount_cents], [599, 2199]);
  assert.match(saidLive.join('\n'), /2027 prices are live/);
  const [scheduled, saidScheduled] = await quiet(() => readBuildCatalog(ROOT, {}, BEFORE, apiAnswer(BEFORE, 'scheduled')));
  assert.deepEqual([scheduled.starter.amount_cents, scheduled.prices_2027.status], [listAt(BEFORE).starter.amount_cents, 'scheduled']);
  assert.match(saidScheduled.join('\n'), /scheduled for 2026-12-31T22:00:00Z: build again after that/);
  const [off, saidOff] = await quiet(() => readBuildCatalog(ROOT, {}, AFTER, apiAnswer(AFTER, 'off')));
  assert.deepEqual([off.builder.amount_cents, off.prices_2027.status, saidOff], [listAt(AFTER).builder.amount_cents, 'off', []]);
});

test('fetchServerCatalog: the API’s JSON, a second try, and null — never a failed build', async () => {
  const urls = [];
  const ok = async (url) => { urls.push(url); return { ok: true, json: async () => ({ hello: 1 }) }; };
  assert.deepEqual(await fetchServerCatalog('https://api.example.com/', ok), { hello: 1 });
  assert.deepEqual(urls, ['https://api.example.com/credits/packs']);

  let calls = 0;
  const wakes = async () => { calls += 1; if (calls === 1) throw new Error('timeout'); return { ok: true, json: async () => ({ up: true }) }; };
  assert.deepEqual(await fetchServerCatalog('http://localhost:8000', wakes), { up: true });
  assert.equal(calls, 2);

  for (const down of [async () => { throw new Error('fetch failed'); }, async () => ({ ok: false, status: 503 })]) {
    let tries = 0;
    const [answer, said] = await quiet(() => fetchServerCatalog('http://localhost:8000', async () => { tries += 1; return down(); }));
    assert.equal(answer, null);
    assert.equal(tries, 2);
    assert.match(said.join('\n'), /\[prices-2027\] http:\/\/localhost:8000\/credits\/packs: (fetch failed|HTTP 503)/);
  }
});

test('vite.config.ts asks the API on a build only and hands the answer to the catalog', () => {
  const config = read('../vite.config.ts');
  assert.match(config, /const serverCatalog = command === 'build' \? await fetchServerCatalog\(apiUrl\) : null;/);
  assert.match(config, /readBuildCatalog\(fileURLToPath\(new URL\('\.', import\.meta\.url\)\), env, new Date\(\), serverCatalog\)/);
});

// ─── The catalog in the browser ───────────────────────────────────────────────

test('parseCatalog: an API from before the 2027 prices has them off', () => {
  const old = apiAnswer(BEFORE, 'off');
  delete old.prices_2027;
  const parsed = parseCatalog(old);
  assert.deepEqual([parsed.prices_2027.status, parsed.prices_2027.active, parsed.prices_2027.rises], ['off', false, false]);
  assert.equal(buildPricesMayBeStale(parsed.prices_2027, START + 1), false);
  assert.equal(riseNotice(parsed.prices_2027), null);
});

test('parseCatalog refuses a live catalog with a second price, a bonus or a promo beside it', () => {
  assert.doesNotThrow(() => parseCatalog(apiAnswer(AFTER, 'live')));
  const bad = (change) => { const c = apiAnswer(AFTER, 'live'); change(c); return c; };
  const cases = [
    (c) => { c.starter.launch_cents = 349; },
    (c) => { c.starter.discount_pct = 30; },
    (c) => { c.builder.regular_cents = 1999; },
    (c) => { c.promo.active = true; },
    (c) => { c.christmas.status = 'live'; c.christmas.active = true; },
    (c) => { c.christmas.status = 'live'; c.christmas.active = true; Object.assign(c.builder, { bonus_credits: 5, total_credits: 55, promo: 'christmas_2026' }); },
    (c) => { c.prices_2027.status = 'scheduled'; },                    // active, yet not live
    (c) => { c.prices_2027.active = false; },                          // live, yet not active
    (c) => { c.prices_2027.status = 'ended'; },
    (c) => { c.prices_2027.starts_at = ''; },
    (c) => { delete c.prices_2027.rises; },
  ];
  for (const [i, change] of cases.entries()) {
    assert.throws(() => parseCatalog(bad(change)), /Invalid credit catalog/, `case ${i}`);
  }
  // Before the switch the Christmas bonus is quoted as ever.
  const xmas = apiAnswer(BEFORE, 'scheduled');
  xmas.christmas.status = 'live'; xmas.christmas.active = true;
  Object.assign(xmas.builder, { bonus_credits: 5, total_credits: 55, promo: 'christmas_2026' });
  assert.doesNotThrow(() => parseCatalog(xmas));
});

test('samePrices: the switch’s state is part of what a page shows', () => {
  const off = parseCatalog(apiAnswer(BEFORE, 'off'));
  const scheduled = parseCatalog(apiAnswer(BEFORE, 'scheduled'));
  const live = parseCatalog(apiAnswer(AFTER, 'live'));
  assert.equal(samePrices(off, parseCatalog(apiAnswer(BEFORE, 'off'))), true);
  assert.equal(samePrices(off, scheduled), false, 'the notice appears with the server’s scheduled');
  assert.equal(settleCatalog(off, scheduled), scheduled);
  assert.equal(samePrices(scheduled, live), false);
  assert.equal(settleCatalog(scheduled, live), live, 'the page takes the server’s prices at the switch');
  const moved = parseCatalog(apiAnswer(BEFORE, 'scheduled'));
  moved.prices_2027.starts_at = '2027-01-31T22:00:00Z';
  assert.equal(samePrices(scheduled, moved), false);
  const flat = parseCatalog(apiAnswer(BEFORE, 'scheduled'));
  flat.prices_2027.rises = false;
  assert.equal(samePrices(scheduled, flat), false);
});

// ─── The page's own three decisions ───────────────────────────────────────────

test('buildPricesMayBeStale: only a build the API told "scheduled", once that moment has passed', () => {
  const block = (status) => ({ status, starts_at: '2026-12-31T22:00:00Z' });
  assert.equal(buildPricesMayBeStale(block('scheduled'), START - 1), false);
  assert.equal(buildPricesMayBeStale(block('scheduled'), START), true);
  assert.equal(buildPricesMayBeStale(block('scheduled'), START + 86_400_000), true);
  // Off (the flag is not set, or the build could not ask) and live paint as always.
  for (const status of ['off', 'live']) {
    assert.equal(buildPricesMayBeStale(block(status), START + 86_400_000), false, status);
  }
});

test('switchAt: the page asks the server again when the scheduled moment comes', () => {
  assert.equal(switchAt({ status: 'scheduled', starts_at: '2026-12-31T22:00:00Z' }), START);
  assert.ok(Number.isNaN(switchAt({ status: 'off', starts_at: '2026-12-31T22:00:00Z' })));
  assert.ok(Number.isNaN(switchAt({ status: 'live', starts_at: '2026-12-31T22:00:00Z' })));
  assert.match(PRICING_TSX, /switchAt\(catalog\.prices_2027\),/);
  // (v2StartsAt: credits v2's own scheduled start, tests/creditsV2.test.mjs;
  // catalog.price_table: the next price table's, tests/priceTable.test.mjs.)
  assert.match(PRICING_TSX, /\[serverPromo, catalog\.black_friday, catalog\.christmas, catalog\.prices_2027, catalog\.price_table, v2StartsAt, loadCatalog\]/);
});

test('riseNotice: said before the switch, on the server’s word, in the visitor’s own date', () => {
  const p = { status: 'scheduled', active: false, starts_at: '2026-12-31T22:00:00Z', rises: true };
  assert.equal(riseNotice(p, 'Europe/Sofia'),
    'Prices go up on January 1. Pack credits you buy before then keep working and never expire.');
  assert.equal(riseDay(p.starts_at, 'Europe/Sofia'), 'January 1');
  assert.equal(riseDay(p.starts_at, 'America/New_York'), 'December 31', 'west of Bulgaria the switch is on the 31st');
  assert.equal(riseDay(p.starts_at, 'Asia/Tokyo'), 'January 1');
  // Nothing to announce: no rise, the flag off, or already live.
  assert.equal(riseNotice({ ...p, rises: false }), null);
  assert.equal(riseNotice({ ...p, status: 'off' }), null);
  assert.equal(riseNotice({ ...p, status: 'live', active: true }), null);
  // It names no price, and "never expire" is said of pack credits only.
  const text = riseNotice(p, 'Europe/Sofia');
  assert.doesNotMatch(text, /[€$]|\d{2,}/);
  assert.match(text, /Pack credits/);
});

test('Pricing: the notice and the prices wait for the server; nothing crossed out, no "was"', () => {
  assert.match(PRICING_TSX, /const riseLine = serverPromo \? riseNotice\(catalog\.prices_2027\) : null;/);
  // (Beside the price tables' own reason to wait, tests/priceTable.test.mjs.)
  assert.match(PRICING_TSX, /const pricesPending = !serverPromo && \(buildTableMayBeStale\(BUILD_CATALOG\.price_table, Date\.now\(\)\)\s*\|\| buildPricesMayBeStale\(BUILD_CATALOG\.prices_2027, Date\.now\(\)\)\);/);
  assert.match(PRICING_TSX, /\{pricesPending \? \(/);
  assert.doesNotMatch(PRICING_TSX, /line-through|<s>|<del>|<strike>/);
  assert.doesNotMatch(PRICING_TSX, /\b(was|were|previously|instead of|old price)\b[^\n]*formatPrice/i);
  assert.doesNotMatch(PRICING_TSX, /2026 price|old_cents|new_cents/);
});

test('"bigger plans cost less per credit" is said only while the server’s prices make it true', () => {
  const today = parseCatalog(apiAnswer(BEFORE, 'off')).subscription;            // 35c → 31c
  const live = parseCatalog(apiAnswer(AFTER, 'live')).subscription;             // 41c → 40c
  assert.equal(planGetsCheaper(today), true);
  assert.equal(planGetsCheaper(live), true);
  // A formula that lands every band on one rate: the sentence goes.
  const flat = { ...live, options: planOptions({ ...SOURCE.plan, rates: [[20, 40]] }) };
  assert.equal(planGetsCheaper(flat), false);
  assert.match(PRICING_TSX, /\{planGetsCheaper\(plan\) \? ' and costs less per credit as it grows' : ''\}/);
  assert.match(PRICING_TSX, /\{planGetsCheaper\(plan\) \? ' Bigger plans cost less per credit\.' : ''\}/);
  assert.equal((PRICING_TSX.match(/less per credit/g) || []).length, 2, 'every such claim is behind the check');
});

// ─── A plan from before the switch ────────────────────────────────────────────

test('planForChange: the slider quotes this plan’s own prices when the server sent them', () => {
  const catalogPlan = parseCatalog(apiAnswer(AFTER, 'live')).subscription;      // a new plan's prices
  const own = planOptions(SOURCE.plan);                                         // the 2026 grid the plan keeps
  const plan = planForChange(catalogPlan, own);
  assert.equal(plan.options, own);
  assert.deepEqual([plan.min_credits, plan.max_credits, plan.step, plan.currency],
    [catalogPlan.min_credits, catalogPlan.max_credits, catalogPlan.step, catalogPlan.currency]);
  assert.equal(plan.options[8].amount_cents, 3200);
  assert.equal(catalogPlan.options[8].amount_cents, 4000);
  // An API from before, no plan, or a list that is not this grid: the catalog's.
  for (const other of [undefined, null, [], own.slice(1), own.map((o) => ({ ...o, credits: o.credits + 5 })),
    own.map((o) => ({ ...o, amount_cents: 0 })), own.map(() => null)]) {
    assert.equal(planForChange(catalogPlan, other), catalogPlan);
  }
});

test('keptPriceLine: said while the server says the plan keeps an earlier rate, with its last day', () => {
  const date = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric', timeZone: 'Europe/Sofia' });
  const sub = {
    status: 'active', credits_per_month: 50, amount_cents: 1600, currency: 'eur', current_period_end: '2027-01-20T10:00:00Z',
    cancel_at_period_end: false, renews_at: '2027-01-20T10:00:00Z', ends_at: null, changes_next_renewal: false,
    payment_failed: false, invoice_url: null, price_kept_until: '2027-04-01T00:00:00+03:00',
  };
  assert.equal(keptPriceLine(sub, date),
    'New plans now cost more. Yours keeps its price until March 31, 2027, also when you change its size. We’ll email you before it changes.');
  assert.equal(keptPriceLine({ ...sub, price_kept_until: null }, date), null);
  assert.equal(keptPriceLine({ ...sub, price_kept_until: undefined }, date), null);
  assert.equal(keptPriceLine({ ...sub, price_kept_until: 'later' }, date), null);
  assert.equal(keptPriceLine({ ...sub, cancel_at_period_end: true }, date), null, 'an ending plan has no next price');
  assert.equal(keptPriceLine({ ...sub, status: 'canceled' }, date), null);
  // pricing.py's own grace end is that date.
  assert.match(PRICING_PY, /^_DEFAULT_PRICES_2027_GRACE_END = "2027-04-01T00:00:00\+03:00"$/m);
  const card = read('../src/components/SubscriptionCard.tsx');
  assert.match(card, /planForChange\(catalog\.subscription, state\.options\)/);
  assert.match(card, /\{kept && <p>\{kept\}<\/p>\}/);
});

// ─── Admin ────────────────────────────────────────────────────────────────────

test('admin: RPForge 2.0’s red limit is its credits at the floor, and the panel is on the Overview', () => {
  const floor = Number(/^COST_FLOOR_PER_CREDIT\s*=\s*([\d.]+)/m.exec(PRICING_PY)[1]);
  const overview = read('../src/components/admin/Overview.tsx');
  assert.equal(floor, 0.30);
  assert.ok(overview.includes(`RPForge 2.0 builds: €${(TIERS.pro.credits * floor).toFixed(2)} per generation`));
  assert.doesNotMatch(overview, /€1\.20 per generation/);
  assert.match(overview, /\{data\.prices_2027 && <Prices2027 p=\{data\.prices_2027\} \/>\}/);
  assert.match(overview, /Flag off \(PRICES_2027_ENABLED\)/);
});
