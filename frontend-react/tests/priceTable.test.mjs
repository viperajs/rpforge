import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  buildCatalog, nextTable, parsePricingPy, parseTiersPy, planOptions, readBuildCatalog, sofiaInstant, tableAt,
} from '../buildPricing.ts';
import { parseCatalog, samePrices, settleCatalog } from '../src/lib/catalog.ts';
import { buildTableMayBeStale, msToTableSwitch, tableSwitchAt } from '../src/lib/priceTable.ts';
import { keptPriceLine } from '../src/lib/subscription.ts';
import { planRatesText, priceScheduleLine, priceScheduleNotes, tableDate } from '../src/lib/adminFormat.ts';

/* Price tables (backend/pricing.py PRICE_TABLES): prices that switch by
 * themselves on a set date. backend/tests/test_price_tables.py checks the
 * server at the same two moments with the same figures. */

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const PRICING_PY = read('../../backend/pricing.py');
const SOURCE = parsePricingPy(PRICING_PY);
const TIERS = parseTiersPy(read('../../backend/model_tiers.py'));
const ROOT = new URL('..', import.meta.url).pathname;
const PRICING_TSX = read('../src/pages/Pricing.tsx');
const HOME_TSX = read('../src/pages/Home.tsx');

// The two moments the switch is checked at: 31 December 2026 23:59:59 and
// 1 January 2027 00:00:00 on the Sofia clock (UTC+2 in winter).
const SWITCH = '2026-12-31T22:00:00Z';
const BEFORE = new Date('2026-12-31T21:59:59Z');
const AFTER = new Date(SWITCH);

/** pricing.py with the 2027 table holding the figures
 * backend/tests/test_price_tables.py uses — every one other than today's.
 * Whatever the table holds in pricing.py (a copy of today's until the owner
 * fills it in, their prices after), the switch is checked on these. */
function filledIn(src = PRICING_PY) {
  return src
    .replace(/("starter": \{"regular_cents": )\d+(,\s*"launch_cents": )\d+(\},)/, '$1599$2449$3')
    .replace(/("builder": \{"regular_cents": )\d+(,\s*"launch_cents": )\d+(\},)/, '$12399$21899$3')
    .replace(/("subscription_rates": )\(\(.*\)\),/, '$1((20, 40), (50, 37), (150, 36)),');
}
const FILLED = parsePricingPy(filledIn());
const NEW_PACKS = { starter: { regular_cents: 599, launch_cents: 449 }, builder: { regular_cents: 2399, launch_cents: 1899 } };
const NEW_RATES = [[20, 40], [50, 37], [150, 36]];
assert.deepEqual([FILLED.tables[1].packs, FILLED.tables[1].rates], [NEW_PACKS, NEW_RATES],
  'the 2027 table is where this test expects it in pricing.py');
/** And with a second table that is a copy of the first: a switch that changes no price. */
const COPY = { ...SOURCE, tables: [SOURCE.tables[0], { ...SOURCE.tables[1], packs: SOURCE.tables[0].packs, rates: SOURCE.tables[0].rates }] };

// ─── pricing.py ───────────────────────────────────────────────────────────────

test('pricing.py: two tables — today\'s prices as they are, and one from 1 January 2027 00:00 in Sofia', () => {
  assert.deepEqual(SOURCE.tables.map((t) => t.id), ['2026', '2027-01']);
  const [first, second] = SOURCE.tables;
  // The first table writes nothing: it is CREDIT_PACKS and SUBSCRIPTION_PLAN.
  assert.deepEqual(first.packs, { starter: { regular_cents: 499, launch_cents: 349 }, builder: { regular_cents: 1999, launch_cents: 1599 } });
  assert.deepEqual(first.rates, [[20, 35], [50, 32], [150, 31]]);
  assert.deepEqual(first.rates, SOURCE.plan.rates);
  for (const [key, p] of Object.entries(SOURCE.packs)) {
    assert.deepEqual(first.packs[key], { regular_cents: p.regular_cents, launch_cents: p.launch_cents });
  }
  assert.equal(first.validFrom, '2025-12-31T22:00:00Z');
  // The second starts with 2027 in Bulgaria: the moment the Christmas bonus ends.
  assert.match(PRICING_PY, /"valid_from": datetime\(2027, 1, 1, 0, 0, tzinfo=SOFIA\)/);
  assert.equal(second.validFrom, SWITCH);
  assert.equal(Date.parse(second.validFrom), Date.parse(SOURCE.christmas.endsAt));
  // It prices every pack on sale and the plan from its smallest size.
  assert.deepEqual(Object.keys(second.packs), Object.keys(SOURCE.packs));
  assert.equal(second.rates[0][0], SOURCE.plan.min_credits);
  // Each figure is the one its line in pricing.py writes.
  for (const [key, p] of Object.entries(second.packs)) {
    assert.match(PRICING_PY, new RegExp(`"${key}": \\{"regular_cents": ${p.regular_cents},\\s*"launch_cents": ${p.launch_cents}\\},`), key);
  }
  assert.ok(PRICING_PY.includes(`"subscription_rates": (${second.rates.map(([a, b]) => `(${a}, ${b})`).join(', ')}),`));
});

test('sofiaInstant: a wall time on the Sofia clock as Python reads datetime(..., tzinfo=SOFIA)', () => {
  assert.equal(sofiaInstant(2027, 1, 1), '2026-12-31T22:00:00Z');            // winter, UTC+2
  assert.equal(sofiaInstant(2026, 12, 31, 23, 59, 59), '2026-12-31T21:59:59Z');
  assert.equal(sofiaInstant(2027, 7, 1), '2027-06-30T21:00:00Z');            // summer, UTC+3
  assert.equal(sofiaInstant(2027, 3, 28, 2, 59, 59), '2027-03-28T00:59:59Z'); // the last second of winter time
  assert.equal(sofiaInstant(2027, 3, 28, 4), '2027-03-28T01:00:00Z');        // the first of summer time
  assert.throws(() => sofiaInstant(2027, 3, 28, 3, 30), /does not exist/);    // the hour the clocks skip
  assert.equal(sofiaInstant(2027, 10, 31, 3, 30), '2027-10-31T00:30:00Z');   // shown twice: the first, as fold=0
});

test('the table in force is the latest that has started', () => {
  assert.equal(tableAt(SOURCE.tables, BEFORE).id, '2026');
  assert.equal(tableAt(SOURCE.tables, AFTER).id, '2027-01');
  assert.equal(tableAt(SOURCE.tables, new Date('2026-12-10T12:00:00Z')).id, '2026');
  assert.equal(tableAt(SOURCE.tables, new Date('2030-01-01T00:00:00Z')).id, '2027-01');
  assert.equal(tableAt(SOURCE.tables, new Date('2020-01-01T00:00:00Z')).id, '2026', 'before every table: the first');
  assert.equal(nextTable(SOURCE.tables, BEFORE).id, '2027-01');
  assert.equal(nextTable(SOURCE.tables, AFTER), null);
});

test('a pricing.py whose tables it cannot read fails the build instead of guessing', () => {
  const broken = (from, to, why) => {
    const src = PRICING_PY.replace(from, to);
    assert.notEqual(src, PRICING_PY, `nothing replaced for: ${why}`);
    assert.throws(() => parsePricingPy(src), /buildPricing/, why);
  };
  broken(/^PRICE_TABLES\s*:\s*tuple/m, 'OTHER_TABLES: tuple', 'no PRICE_TABLES');
  broken('datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA)', 'datetime(2027, 1, 1, 0, 0)', 'a naive valid_from');
  broken('datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA)', 'datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)', 'UTC, not Sofia');
  broken('datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA)', 'datetime(2025, 6, 1, 0, 0, tzinfo=SOFIA)', 'out of order');
  broken('datetime(2027, 1, 1, 0, 0, tzinfo=SOFIA)', 'datetime(2027, 3, 28, 3, 30, tzinfo=SOFIA)', 'an hour the clock skips');
  broken('"id": "2027-01"', '"id": "2026"', 'an id used twice');
  broken(/"builder": \{"regular_cents": \d+,\s*"launch_cents": \d+\},\s*#[^\n]*\n(\s*\},\n\s*"subscription_rates")/, '$1', 'a pack on sale is missing');
  broken(/("starter": \{"regular_cents": )\d+(,\s*"launch_cents": \d+\},)/, '$15.99$2', 'euros, not cents');
  broken(/("starter": \{"regular_cents": \d+,\s*)"launch_cents": \d+(\},\s*#)/, '$1$2', 'no launch price');
  broken(/("starter": \{"regular_cents": )\d+(,\s*"launch_cents": )\d+(\},\s*#)/, '$1449$2599$3', 'a sale price above the list price');
  broken(/"subscription_rates": \(\(.*\)\),/, '"subscription_rates": ((50, 37), (150, 36)),', 'no rate for the smallest plans');
  broken(/"subscription_rates": \(\(.*\)\),/, '"subscription_rates": (),', 'no rates');
  broken('{"id": "2026", "valid_from": datetime(2026, 1, 1, 0, 0, tzinfo=SOFIA)}',
    '{"id": "2026", "valid_from": datetime(2026, 1, 1, 0, 0, tzinfo=SOFIA), "subscription_rates": ((20, 1),)}',
    'the first table with prices of its own');
});

// ─── The build, either side of the switch ─────────────────────────────────────

test('31 December 23:59:59 in Sofia: today\'s prices; 1 January 00:00:00: the 2027 table\'s', () => {
  const before = buildCatalog(FILLED, BEFORE, undefined, TIERS);
  const after = buildCatalog(FILLED, AFTER, undefined, TIERS);
  assert.deepEqual([before.starter.amount_cents, before.builder.amount_cents], [499, 1999]);
  assert.deepEqual([before.starter.regular_cents, before.builder.regular_cents], [499, 1999]);
  assert.deepEqual([after.starter.amount_cents, after.builder.amount_cents], [599, 2399]);
  assert.deepEqual([after.starter.regular_cents, after.builder.regular_cents], [599, 2399]);
  for (const c of [before, after]) {
    assert.deepEqual([c.starter.credits, c.builder.credits], [10, 50], 'credits are not a price');
    assert.deepEqual([c.starter.launch_cents, c.starter.discount_pct, c.starter.bonus_credits], [null, null, 0]);
    assert.doesNotThrow(() => parseCatalog(structuredClone(c)));
  }
  const price = (c, credits) => c.subscription.options.find((o) => o.credits === credits);
  assert.deepEqual(price(before, 100), { credits: 100, amount_cents: 3200, cents_per_credit: 32 });
  assert.deepEqual(price(after, 100), { credits: 100, amount_cents: 3700, cents_per_credit: 37 });
  assert.deepEqual(before.subscription.options, planOptions(FILLED.plan));
  assert.deepEqual(after.subscription.options, planOptions({ ...FILLED.plan, rates: NEW_RATES }));
  assert.deepEqual(before.price_table, { id: '2026', valid_from: '2025-12-31T22:00:00Z', next_change_at: SWITCH });
  assert.deepEqual(after.price_table, { id: '2027-01', valid_from: SWITCH, next_change_at: null });
  // One millisecond earlier is still the old table.
  assert.equal(buildCatalog(FILLED, new Date(Date.parse(SWITCH) - 1), undefined, TIERS).starter.amount_cents, 499);
  assert.deepEqual(FILLED.tables[1].packs, NEW_PACKS);
});

test('the build never carries the next table\'s prices', () => {
  const text = JSON.stringify(buildCatalog(FILLED, BEFORE, undefined, TIERS));
  for (const figure of ['599', '2399', '449', '1899', '3700']) assert.ok(!text.includes(figure), figure);
});

test('a sale price is the table\'s own', () => {
  const during = '2027-02-01T00:00:00Z';                                   // LAUNCH_PROMO_ENDS_AT moved past the switch
  const before = buildCatalog(FILLED, BEFORE, during, TIERS);
  const after = buildCatalog(FILLED, AFTER, during, TIERS);
  assert.deepEqual([before.starter.amount_cents, before.starter.regular_cents, before.starter.discount_pct], [349, 499, 30]);
  assert.deepEqual([after.starter.amount_cents, after.starter.launch_cents, after.starter.regular_cents, after.starter.discount_pct],
    [449, 449, 599, 25]);
  assert.deepEqual([after.builder.amount_cents, after.builder.regular_cents, after.builder.discount_pct], [1899, 2399, 21]);
});

test('pricing.py as it stands: its second table takes over at that moment, with whatever it holds', () => {
  const before = buildCatalog(SOURCE, BEFORE, undefined, TIERS);
  const after = buildCatalog(SOURCE, AFTER, undefined, TIERS);
  assert.deepEqual([before.price_table.id, after.price_table.id], ['2026', '2027-01']);
  for (const key of Object.keys(SOURCE.packs)) {
    assert.equal(before[key].amount_cents, SOURCE.packs[key].regular_cents);
    assert.equal(after[key].amount_cents, SOURCE.tables[1].packs[key].regular_cents);
  }
  assert.deepEqual(before.subscription.options, planOptions(SOURCE.plan));
  assert.deepEqual(after.subscription.options, planOptions({ ...SOURCE.plan, rates: SOURCE.tables[1].rates }));
  // A table that is a copy of today's (the placeholder) changes no price.
  const copied = buildCatalog(COPY, AFTER, undefined, TIERS);
  assert.equal(copied.price_table.id, '2027-01');
  for (const key of Object.keys(SOURCE.packs)) assert.equal(copied[key].amount_cents, before[key].amount_cents);
  assert.deepEqual(copied.subscription.options, before.subscription.options);
  assert.equal(readBuildCatalog(ROOT, {}, BEFORE).price_table.next_change_at, SWITCH);
  assert.equal(readBuildCatalog(ROOT, {}, AFTER).price_table.id, '2027-01');
});

test('the December bonus ends at the switch, whatever its own end date says', () => {
  assert.equal(buildCatalog(SOURCE, BEFORE, undefined, TIERS).christmas.ends_at, SWITCH);
  const stretched = parsePricingPy(PRICING_PY.replace(/^_DEFAULT_CHRISTMAS_END = "[^"]+"/m, '_DEFAULT_CHRISTMAS_END = "2027-01-15T00:00:00+02:00"'));
  assert.equal(stretched.christmas.endsAt, '2027-01-15T00:00:00+02:00');
  assert.equal(buildCatalog(stretched, BEFORE, undefined, TIERS).christmas.ends_at, SWITCH);
  const shorter = parsePricingPy(PRICING_PY.replace(/^_DEFAULT_CHRISTMAS_END = "[^"]+"/m, '_DEFAULT_CHRISTMAS_END = "2026-12-24T00:00:00+02:00"'));
  assert.equal(buildCatalog(shorter, BEFORE, undefined, TIERS).christmas.ends_at, '2026-12-23T22:00:00Z');
  // Black Friday ran and ended under the first table: its own window stands.
  const bf = buildCatalog(SOURCE, BEFORE, undefined, TIERS).black_friday;
  assert.equal(Date.parse(bf.ends_at), Date.parse(SOURCE.blackFriday.endsAt));
});

// ─── The page ─────────────────────────────────────────────────────────────────

const apiAnswer = (source, when) => {
  const c = structuredClone(buildCatalog(source, new Date(when), undefined, TIERS));
  c.promo.server_now = new Date(when).toISOString();
  return c;
};

test('parseCatalog: the block as the API sends it, and an API from before it', () => {
  const sent = parseCatalog(apiAnswer(FILLED, BEFORE));
  assert.deepEqual(sent.price_table, { id: '2026', valid_from: '2025-12-31T22:00:00Z', next_change_at: SWITCH });
  const old = apiAnswer(FILLED, BEFORE);
  delete old.price_table;
  assert.deepEqual(parseCatalog(old).price_table, { id: '', valid_from: old.promo.server_now, next_change_at: null },
    'nothing scheduled, so the page neither waits nor re-reads');
  const bad = (change, why) => {
    const c = apiAnswer(FILLED, BEFORE);
    change(c);
    assert.throws(() => parseCatalog(c), /Invalid credit catalog/, why);
  };
  bad((c) => { c.price_table = null; }, 'null');
  bad((c) => { c.price_table.id = 7; }, 'an id that is not text');
  bad((c) => { c.price_table.valid_from = 'yesterday'; }, 'valid_from not a date');
  bad((c) => { c.price_table.next_change_at = 'soon'; }, 'next_change_at not a date');
  bad((c) => { c.price_table.next_change_at = 0; }, 'next_change_at a number');
  bad((c) => { c.price_table.next_change_at = c.price_table.valid_from; }, 'the next table starting with this one');
});

test('the page keeps the build\'s catalog while the server quotes the same, and takes the server\'s at the switch', () => {
  const built = parseCatalog(structuredClone(buildCatalog(FILLED, new Date('2026-12-20T09:00:00Z'), undefined, TIERS)));
  const same = parseCatalog(apiAnswer(FILLED, '2026-12-28T09:00:00Z'));
  assert.ok(samePrices(built, same));
  assert.equal(settleCatalog(built, same), built, 'the same object: nothing re-renders');
  const switched = parseCatalog(apiAnswer(FILLED, AFTER));
  assert.ok(!samePrices(built, switched));
  assert.equal(settleCatalog(built, switched), switched);
  assert.equal(settleCatalog(built, switched).starter.amount_cents, 599);
  // A switch to a table that prices everything the same is still the server's
  // to report: the page must stop waiting for a change that has happened.
  const placeholder = parseCatalog(apiAnswer(COPY, AFTER));
  const builtOnOld = parseCatalog(structuredClone(buildCatalog(COPY, BEFORE, undefined, TIERS)));
  assert.equal(placeholder.starter.amount_cents, builtOnOld.starter.amount_cents);
  assert.ok(!samePrices(builtOnOld, placeholder));
  assert.equal(settleCatalog(builtOnOld, placeholder).price_table.next_change_at, null);
  // A server that moved the date: the page takes its word for when to ask again.
  const moved = parseCatalog(apiAnswer(FILLED, BEFORE));
  moved.price_table.next_change_at = '2027-02-01T00:00:00Z';
  assert.ok(!samePrices(built, moved));
});

test('buildTableMayBeStale: past the next table\'s start the page waits for the server', () => {
  const built = buildCatalog(FILLED, new Date('2026-12-20T09:00:00Z'), undefined, TIERS).price_table;
  assert.equal(buildTableMayBeStale(built, BEFORE.getTime()), false);
  assert.equal(buildTableMayBeStale(built, AFTER.getTime()), true);
  assert.equal(buildTableMayBeStale(built, Date.parse('2027-03-01T00:00:00Z')), true);
  // A build made after the switch has nothing scheduled: it paints as always.
  const later = buildCatalog(FILLED, new Date('2027-01-02T09:00:00Z'), undefined, TIERS).price_table;
  assert.equal(later.next_change_at, null);
  assert.equal(buildTableMayBeStale(later, Date.parse('2027-06-01T00:00:00Z')), false);
});

test('tableSwitchAt: the moment the page asks the server again', () => {
  assert.equal(tableSwitchAt({ next_change_at: SWITCH }), Date.parse(SWITCH));
  assert.ok(Number.isNaN(tableSwitchAt({ next_change_at: null })));
});

test('msToTableSwitch: how long until the switch, on the server\'s clock', () => {
  const table = { next_change_at: SWITCH };
  const at = Date.parse('2026-12-31T21:00:00Z');
  // The visitor's clock agrees with the server's: an hour to go, then none.
  assert.equal(msToTableSwitch(table, '2026-12-31T21:00:00Z', at, at), 3_600_000);
  assert.equal(msToTableSwitch(table, '2026-12-31T21:00:00Z', at, at + 3_599_000), 1000);
  assert.equal(msToTableSwitch(table, '2026-12-31T21:00:00Z', at, at + 3_600_000), 0);
  assert.ok(msToTableSwitch(table, '2026-12-31T21:00:00Z', at, at + 3_600_001) < 0);
  // A visitor's clock ten minutes slow, or a day fast: the server's moment decides.
  const slow = at - 600_000;
  assert.equal(msToTableSwitch(table, '2026-12-31T21:00:00Z', slow, slow + 3_600_000), 0);
  const fast = at + 86_400_000;
  assert.equal(msToTableSwitch(table, '2026-12-31T21:00:00Z', fast, fast), 3_600_000);
  // Nothing scheduled: no number to wait for.
  assert.ok(Number.isNaN(msToTableSwitch({ next_change_at: null }, '2026-12-31T21:00:00Z', at, at)));
  // The catalog as the server sends it half a minute before the switch.
  const c = apiAnswer(COPY, '2026-12-31T21:59:30Z');
  assert.equal(msToTableSwitch(c.price_table, c.promo.server_now, at, at), 30_000);
});

test('Home: a page left open across the switch asks the server again at that moment', () => {
  assert.match(HOME_TSX, /setCatalog\(parseCatalog\(data\)\);\s+setReadAt\(Date\.now\(\)\);/);
  assert.match(HOME_TSX, /const left = msToTableSwitch\(catalog\.price_table, catalog\.promo\.server_now, readAt, Date\.now\(\)\);/);
  assert.match(HOME_TSX, /if \(!\(left > 0\) \|\| left > 2_147_000_000\) return;\s+const id = window\.setTimeout\(loadCatalog, left \+ 1000\);/);
  // In the browser it starts without the build's catalog, so no price of an old build is painted by the running page.
  assert.match(HOME_TSX, /useState<Catalog \| null>\(useContext\(PrerenderCatalog\)\)/);
  assert.match(read('../src/lib/prerenderCatalog.ts'), /createContext<Catalog \| null>\(null\)/);
});

test('Pricing: the build\'s prices are not painted past the switch, and the catalog is re-read at it', () => {
  assert.match(PRICING_TSX, /buildTableMayBeStale\(BUILD_CATALOG\.price_table, Date\.now\(\)\)/);
  assert.match(PRICING_TSX, /tableSwitchAt\(catalog\.price_table\)/);
  // The re-read's effect runs again when the server names another next change.
  assert.match(PRICING_TSX, /\[serverPromo,[^\]]*catalog\.price_table,[^\]]*loadCatalog\]/);
  // No page works a price out of a table: there is none in the bundle to read.
  assert.doesNotMatch(PRICING_TSX, /PRICE_TABLES|tableAt\(/);
});

// ─── A running plan ───────────────────────────────────────────────────────────

test('keptPriceLine: a plan from before a table switch keeps its price, with no date', () => {
  const date = (iso) => new Date(iso).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
  const sub = { status: 'active', cancel_at_period_end: false, price_kept: true, price_kept_until: null };
  assert.equal(keptPriceLine(sub, date), 'Prices for new plans have changed. Yours keeps its price, also when you change its size.');
  assert.equal(keptPriceLine({ ...sub, price_kept: false }, date), null);
  assert.equal(keptPriceLine({ ...sub, price_kept: undefined }, date), null, 'a backend from before the flag');
  assert.equal(keptPriceLine({ ...sub, cancel_at_period_end: true }, date), null, 'an ending plan has no next price');
  assert.equal(keptPriceLine({ ...sub, status: 'canceled' }, date), null);
  // The 2027 formula's grace has a date and its own sentence.
  assert.match(keptPriceLine({ ...sub, price_kept_until: '2027-03-31T21:00:00Z' }, date), /until March 31, 2027/);
});

// ─── Admin → Overview ─────────────────────────────────────────────────────────

const row = (id, local, packs, rates) => ({ id, valid_from: '2026-12-31T22:00:00Z', valid_from_local: local, packs, subscription_rates: rates });
const OLD = row('2026', '2026-01-01 00:00', { starter: { regular_cents: 499, launch_cents: 349 }, builder: { regular_cents: 1999, launch_cents: 1599 } }, [[20, 35], [50, 32], [150, 31]]);
const NEXT = row('2027-01', '2027-01-01 00:00', NEW_PACKS, NEW_RATES);
const schedule = (over = {}) => ({
  timezone: 'Europe/Sofia', server_now: '2026-12-10T10:00:00Z', active: OLD, next: { ...NEXT, changes: true },
  tables: [{ ...OLD, state: 'active' }, { ...NEXT, state: 'scheduled' }], overridden_by: null,
  subscriptions_on_earlier_table: 0, ...over,
});

test('admin: "Active prices: <table>, next change: <date>"', () => {
  assert.equal(priceScheduleLine(schedule()), 'Active prices: 2026, next change: 1 Jan 2027, 00:00 (Europe/Sofia)');
  assert.equal(priceScheduleLine(schedule({ active: NEXT, next: null })), 'Active prices: 2027-01, next change: none scheduled');
  assert.equal(tableDate('2027-01-01 00:00'), '1 Jan 2027, 00:00');
  assert.equal(tableDate('2027-07-15 09:30'), '15 Jul 2027, 09:30');
  assert.equal(tableDate('whenever'), 'whenever');
  assert.equal(tableDate('2027-13-01 00:00'), '2027-13-01 00:00');
  assert.equal(planRatesText([[20, 35], [50, 32], [150, 31]]), '20+ €0.35 · 50+ €0.32 · 150+ €0.31');
});

test('admin: the notes beside the line', () => {
  assert.deepEqual(priceScheduleNotes(schedule()), []);
  const copy = priceScheduleNotes(schedule({ next: { ...NEXT, changes: false } }));
  assert.equal(copy.length, 1);
  assert.equal(copy[0].tone, 'warn');
  assert.equal(copy[0].text, 'Table 2027-01 is still a copy of table 2026: the switch on 1 Jan 2027, 00:00 changes no price until it is filled in (backend/pricing.py PRICE_TABLES).');
  assert.match(priceScheduleNotes(schedule({ overridden_by: 'prices_2027' }))[0].text, /2027 formula prices are live \(PRICES_2027_ENABLED\)/);
  assert.match(priceScheduleNotes(schedule({ overridden_by: 'credits_v2' }))[0].text, /Credits v2 is live \(CREDITS_V2_ENABLED\)/);
  const one = priceScheduleNotes(schedule({ active: NEXT, next: null, subscriptions_on_earlier_table: 1 }));
  assert.deepEqual(one, [{ tone: 'info', text: '1 live monthly plan started under an earlier table and keeps its price, also for a size change. Nothing moves it automatically.' }]);
  assert.match(priceScheduleNotes(schedule({ subscriptions_on_earlier_table: 1234 }))[0].text, /^1,234 live monthly plans .* keep its price/);
  // Most urgent first.
  const all = priceScheduleNotes(schedule({ overridden_by: 'credits_v2', next: { ...NEXT, changes: false }, subscriptions_on_earlier_table: 2 }));
  assert.deepEqual(all.map((n) => n.tone), ['warn', 'warn', 'info']);
});
