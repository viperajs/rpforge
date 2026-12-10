import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseCatalog, samePrices, settleCatalog } from '../src/lib/catalog.ts';
import { buildCatalog, parsePricingPy, parseTiersPy } from '../buildPricing.ts';
import { bonusLine, creditsBreakdown } from '../src/lib/blackFriday.ts';
import {
  CHRISTMAS_BANNER_CLOSED_KEY, CHRISTMAS_ENDS_AT, CHRISTMAS_PROMO_ID, CHRISTMAS_STARTS_AT,
  christmasBadge, christmasBonusEndsIn, christmasBonusOn, christmasLastDay, christmasOffer, christmasOn,
} from '../src/lib/christmas.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const PRICING_PY = read('../../backend/pricing.py');
const SOURCE = parsePricingPy(PRICING_PY);
const TIERS = parseTiersPy(read('../../backend/model_tiers.py'));
const PRICING_TSX = read('../src/pages/Pricing.tsx');
const DECOR_TSX = read('../src/components/Christmas.tsx');
const CSS = read('../src/index.css');
const START = Date.parse(CHRISTMAS_STARTS_AT);
const END = Date.parse(CHRISTMAS_ENDS_AT);
const DURING = Date.parse('2026-12-15T12:00:00Z');

/** GET /credits/packs as pricing.catalog() answers it at `when` with
 * CHRISTMAS_ENABLED on (live) or off. */
function apiAnswer(when, live) {
  const c = structuredClone(buildCatalog(SOURCE, new Date(when), undefined, TIERS));
  c.promo.server_now = new Date(when).toISOString();
  if (live) {
    c.christmas.status = 'live';
    c.christmas.active = true;
    for (const [key, bonus] of Object.entries(SOURCE.christmas.bonus)) {
      c[key].bonus_credits = bonus;
      c[key].total_credits = c[key].credits + bonus;
      c[key].promo = CHRISTMAS_PROMO_ID;
    }
  }
  return parseCatalog(c);
}

test('pricing.py: December in Sofia, +1 / +5 at the same prices, right after Black Friday', () => {
  assert.deepEqual(SOURCE.christmas.bonus, { starter: 1, builder: 5 });
  const sofia = (iso) => new Date(iso).toLocaleString('en-GB', { timeZone: 'Europe/Sofia' });
  assert.equal(sofia(SOURCE.christmas.startsAt), '01/12/2026, 00:00:00');
  assert.equal(sofia(SOURCE.christmas.endsAt), '01/01/2027, 00:00:00');
  assert.equal(Date.parse(SOURCE.christmas.startsAt), Date.parse(SOURCE.blackFriday.endsAt), 'no gap and no overlap');
  assert.match(PRICING_PY, /^CHRISTMAS_PROMO_ID = "christmas_2026"$/m);
  assert.equal(CHRISTMAS_PROMO_ID, 'christmas_2026');
  // Less than Black Friday on every pack: its last day really was the better deal.
  for (const key of ['starter', 'builder']) assert.ok(SOURCE.christmas.bonus[key] < SOURCE.blackFriday.bonus[key], key);
});

test("the decor's window is pricing.py's window", () => {
  assert.equal(START, Date.parse(SOURCE.christmas.startsAt));
  assert.equal(END, Date.parse(SOURCE.christmas.endsAt));
});

test('the decor is up from 1 December 00:00 in Sofia until the end of 31 December', () => {
  assert.equal(christmasOn(START - 1), false);
  assert.equal(christmasOn(START), true);
  assert.equal(christmasOn(DURING), true);
  assert.equal(christmasOn(END - 1), true);
  assert.equal(christmasOn(END), false);
  assert.equal(christmasOn(Date.parse('2027-12-15T12:00:00Z')), false);
  // Halloween's decor and this one never meet.
  assert.equal(christmasOn(Date.parse('2026-10-20T12:00:00Z')), false);
});

test('the build-time catalog never quotes the Christmas bonus: only the server knows the flag', () => {
  const built = parseCatalog(buildCatalog(SOURCE, new Date(DURING), undefined, TIERS));
  assert.deepEqual(built.christmas, {
    status: 'off', active: false, starts_at: '2026-11-30T22:00:00Z', ends_at: '2026-12-31T22:00:00Z',
    bonus: { starter: 1, builder: 5 },
  });
  for (const key of ['starter', 'builder']) {
    assert.equal(built[key].bonus_credits, 0);
    assert.equal(built[key].promo, null);
  }
  assert.equal(christmasBonusOn(DURING, built.christmas, [built.starter, built.builder]), false);
});

test('the server saying "live" replaces what the page shows; "off" keeps it', () => {
  const shown = parseCatalog(buildCatalog(SOURCE, new Date(DURING), undefined, TIERS));
  const live = apiAnswer(DURING, true);
  assert.equal(samePrices(shown, live), false);
  assert.equal(settleCatalog(shown, live), live);
  assert.equal(settleCatalog(shown, apiAnswer(DURING, false)), shown);
});

test('the bonus is announced only in the season, from the server, on a Christmas bonus', () => {
  const live = apiAnswer(DURING, true);
  const packs = [live.starter, live.builder];
  assert.equal(christmasBonusOn(DURING, live.christmas, packs), true);
  assert.equal(christmasBonusOn(END, live.christmas, packs), false);                         // the season is over
  assert.equal(christmasBonusOn(DURING, { ...live.christmas, active: false }, packs), false); // the flag is off
  assert.equal(christmasBonusOn(DURING, live.christmas, [{ bonus_credits: 0, promo: null }]), false);
  // A Black Friday bonus is not a Christmas one.
  assert.equal(christmasBonusOn(DURING, live.christmas, [{ bonus_credits: 10, promo: 'black_friday_2026' }]), false);
});

test('parseCatalog: a Christmas bonus needs the Christmas promo live; never both promos at once', () => {
  const live = apiAnswer(DURING, true);
  const broken = [
    (c) => { c.christmas.active = false; },                     // a bonus while neither promo is active
    (c) => { c.christmas.status = 'ended'; },                   // active but not live
    (c) => { c.christmas.status = 'soon'; },
    (c) => { c.christmas.ends_at = 'new year'; },
    (c) => { c.christmas.bonus = { builder: 'five' }; },
    (c) => { c.christmas = null; },
    (c) => { c.black_friday.status = 'live'; c.black_friday.active = true; },   // both live
  ];
  for (const change of broken) {
    const c = structuredClone(live);
    change(c);
    assert.throws(() => parseCatalog(c), String(change));
  }
  // An API from before the Christmas promo sends no block: it reads as off.
  const old = structuredClone(apiAnswer(DURING, false));
  delete old.christmas;
  const parsed = parseCatalog(old);
  assert.equal(parsed.christmas.status, 'off');
  assert.equal(parsed.christmas.active, false);
  assert.equal(christmasBonusOn(DURING, parsed.christmas, [parsed.starter, parsed.builder]), false);
});

test('the pack lines name the Christmas bonus', () => {
  const live = apiAnswer(DURING, true);
  assert.equal(bonusLine(live.starter), 'includes +1 Christmas bonus');
  assert.equal(bonusLine(live.builder), 'includes +5 Christmas bonus');
  assert.equal(creditsBreakdown(live.builder), '50 + 5 Christmas bonus');
  assert.equal((live.builder.amount_cents / live.builder.total_credits / 100).toFixed(3), '0.363');
  assert.equal(bonusLine({ bonus_credits: 3, promo: 'spring_2027' }), 'includes +3 bonus');   // a promo the page doesn't know
  assert.equal(bonusLine({ bonus_credits: 2, promo: 'black_friday_2026' }), 'includes +2 Black Friday bonus');
});

test('the badge and the banner say the last day and the Builder offer', () => {
  const live = apiAnswer(DURING, true);
  assert.equal(christmasOffer(live), '55 credits for €19.99');
  for (const tz of ['Europe/Sofia', 'Europe/London', 'America/New_York', 'UTC']) {
    assert.equal(christmasLastDay(live.christmas.ends_at, tz), 'December 31', tz);
    assert.equal(christmasLastDay(live.christmas.ends_at, tz, 'short'), 'Dec 31', tz);
    assert.equal(christmasBadge(live.christmas, tz), 'Christmas bonus on credit packs until December 31', tz);
  }
  // East of Sofia it really does run into 1 January.
  assert.equal(christmasLastDay(live.christmas.ends_at, 'Asia/Tokyo'), 'January 1');
  assert.equal(CHRISTMAS_BANNER_CLOSED_KEY, 'rpforge_christmas_2026_banner');
});

test('Pricing announces the bonus only from the server and re-reads at its edges', () => {
  assert.match(PRICING_TSX, /const xmasOn = !!serverPromo && christmasBonusOn\(Date\.now\(\), catalog\.christmas/);
  assert.match(PRICING_TSX, /\{xmasOn && \(/);
  assert.match(PRICING_TSX, /christmasBadge\(catalog\.christmas\)/);
  assert.match(PRICING_TSX, /xmas\.status === 'scheduled' \? Date\.parse\(xmas\.starts_at\)/);
  assert.match(PRICING_TSX, /xmas\.status === 'live' \? Date\.parse\(xmas\.ends_at\)/);
  assert.doesNotMatch(PRICING_TSX, /christmasBonusOn\([^)]*BUILD_CATALOG/);
});

test('christmasBonusEndsIn: the banner comes down at the bonus\'s end on the server\'s clock', () => {
  const ends = '2026-12-31T22:00:00Z';
  const at = Date.parse('2026-12-31T21:00:00Z');
  // The visitor's clock agrees with the server's: an hour to go, then none.
  assert.equal(christmasBonusEndsIn(at, at, '2026-12-31T21:00:00Z', ends), 3_600_000);
  assert.equal(christmasBonusEndsIn(at + 3_599_000, at, '2026-12-31T21:00:00Z', ends), 1000);
  assert.equal(christmasBonusEndsIn(at + 3_600_000, at, '2026-12-31T21:00:00Z', ends), 0);
  assert.ok(christmasBonusEndsIn(at + 3_600_001, at, '2026-12-31T21:00:00Z', ends) < 0);
  // A visitor's clock ten minutes slow, or a day fast: the server's moment decides.
  const slow = at - 600_000;
  assert.equal(christmasBonusEndsIn(slow + 3_600_000, slow, '2026-12-31T21:00:00Z', ends), 0);
  const fast = at + 86_400_000;
  assert.equal(christmasBonusEndsIn(fast, fast, '2026-12-31T21:00:00Z', ends), 3_600_000);
  // The bonus ends with the price table it opened under: an `ends_at` the
  // server moved to the switch is the one the banner waits for.
  const c = apiAnswer('2026-12-31T21:59:30Z', true);
  assert.equal(c.christmas.ends_at, c.price_table.next_change_at);
  assert.equal(christmasBonusEndsIn(at, at, c.promo.server_now, c.christmas.ends_at), 30_000);
  // The component: the catalog with the moment it arrived, a timer to the end, nothing after it.
  assert.match(DECOR_TSX, /\.then\(\(data\) => \(\{ catalog: parseCatalog\(data\), readAt: Date\.now\(\) \}\)\)/);
  assert.match(DECOR_TSX, /christmasBonusEndsIn\(Date\.now\(\), live\.readAt, live\.catalog\.promo\.server_now, live\.catalog\.christmas\.ends_at\)/);
  assert.match(DECOR_TSX, /window\.setTimeout\(\(\) => setTick\(\(n\) => n \+ 1\), Math\.min\(left \+ 250, 2_147_000_000\)\)/);
  assert.match(DECOR_TSX, /if \(closed \|\| !catalog \|\| endsIn\(\) <= 0\s+\|\| !christmasBonusOn\(/);
});

test('the banner reads GET /credits/packs and the decor stays out of the way', () => {
  assert.match(DECOR_TSX, /apiFetch<unknown>\('\/credits\/packs'\)/);
  assert.match(DECOR_TSX, /christmasBonusOn\(Date\.now\(\), catalog\.christmas/);
  assert.doesNotMatch(DECOR_TSX, /BUILD_CATALOG/, 'the build never knows the flag');
  // Every decor wrapper ignores the pointer and is hidden from screen readers.
  for (const m of DECOR_TSX.matchAll(/className="pointer-events-none[^"]*"(?<rest>[^>]*)>/g)) {
    assert.match(m.groups.rest, /aria-hidden="true"/, m[0]);
  }
  assert.match(read('../src/components/Layout.tsx'), /<ChristmasBanner \/>/);
  assert.match(read('../src/pages/Home.tsx'), /<ChristmasHero \/>/);
  assert.match(read('../src/components/Navbar.tsx'), /christmas && <SantaHat/);
  // Motion stops for those who ask; no copy promises what checkout won't charge.
  assert.match(CSS, /@media \(prefers-reduced-motion: reduce\) \{\n  \.xm-anim, \.xm-crystal svg, \.xm-star \{ animation: none !important; \}/);
  assert.doesNotMatch(DECOR_TSX, /hurry|only \d+ left|last chance|don.t miss|limited time|free/i);
});
