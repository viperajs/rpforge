import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseCatalog, samePrices, settleCatalog, starterOffer } from '../src/lib/catalog.ts';
import { buildCatalog, parsePricingPy, parseTiersPy } from '../buildPricing.ts';
import {
  BLACK_FRIDAY_NAME, blackFridayOn, bonusLine, countdownLine, countdownText, creditsBreakdown, lastDayShort, secondsLeft,
  serverTime, subscriptionPerkLine, subscriptionPerkOn,
} from '../src/lib/blackFriday.ts';
import { carryLine } from '../src/lib/subscription.ts';

const PRICING_PY = readFileSync(new URL('../../backend/pricing.py', import.meta.url), 'utf8');
const SOURCE = parsePricingPy(PRICING_PY);
const TIERS = parseTiersPy(readFileSync(new URL('../../backend/model_tiers.py', import.meta.url), 'utf8'));
const PRICING_TSX = readFileSync(new URL('../src/pages/Pricing.tsx', import.meta.url), 'utf8');
const HOME_TSX = readFileSync(new URL('../src/pages/Home.tsx', import.meta.url), 'utf8');
const DURING = Date.parse('2026-11-28T12:00:00Z');

/** GET /credits/packs as pricing.catalog() answers it at `when` with the flag
 * on: the build-time catalog plus the bonus the server grants in the window. */
function apiAnswer(when, live) {
  const c = structuredClone(buildCatalog(SOURCE, new Date(when), undefined, TIERS));
  c.promo.server_now = new Date(when).toISOString();
  if (live) {
    c.black_friday.status = 'live';
    c.black_friday.active = true;
    c.black_friday.rollover_months = 3;
    for (const [key, bonus] of Object.entries(SOURCE.blackFriday.bonus)) {
      c[key].bonus_credits = bonus;
      c[key].total_credits = c[key].credits + bonus;
      c[key].promo = 'black_friday_2026';
    }
  }
  return parseCatalog(c);
}

test('pricing.py: the window is 27–30 November in Sofia and the bonus is +2 / +10 at the same prices', () => {
  assert.deepEqual(SOURCE.blackFriday.bonus, { starter: 2, builder: 10 });
  assert.equal(new Date(SOURCE.blackFriday.startsAt).toLocaleString('en-GB', { timeZone: 'Europe/Sofia' }), '27/11/2026, 00:00:00');
  assert.equal(new Date(SOURCE.blackFriday.endsAt).toLocaleString('en-GB', { timeZone: 'Europe/Sofia' }), '01/12/2026, 00:00:00');
  assert.ok(Date.parse(SOURCE.defaultPromoEnd) <= Date.parse(SOURCE.blackFriday.startsAt), 'the launch prices end before it');
  // The prices in pricing.py are the ones from before.
  assert.deepEqual(Object.fromEntries(Object.entries(SOURCE.packs).map(([k, p]) => [k, [p.credits, p.regular_cents, p.launch_cents]])),
    { starter: [10, 499, 349], builder: [50, 1999, 1599] });
  assert.deepEqual(SOURCE.plan.rates, [[20, 35], [50, 32], [150, 31], [300, 30]]);
});

test('the build-time catalog never quotes a bonus: only the server knows the flag', () => {
  const built = parseCatalog(buildCatalog(SOURCE, new Date(DURING), undefined, TIERS));
  assert.equal(built.black_friday.status, 'off');
  assert.equal(built.black_friday.active, false);
  assert.deepEqual([built.black_friday.rollover_months, built.black_friday.rollover_pct, built.black_friday.usual_rollover_pct], [0, 100, 50]);
  assert.equal(subscriptionPerkOn(built.black_friday), false);
  assert.equal(built.black_friday.starts_at, '2026-11-26T22:00:00Z');
  assert.equal(built.black_friday.ends_at, '2026-11-30T22:00:00Z');
  for (const key of ['starter', 'builder']) {
    assert.equal(built[key].bonus_credits, 0);
    assert.equal(built[key].total_credits, built[key].credits);
    assert.equal(built[key].promo, null);
  }
  assert.equal(starterOffer(built), '€4.99 for 10 credits');
});

test('the server saying "live" replaces what the page shows; "off" at the same prices keeps it', () => {
  const shown = parseCatalog(buildCatalog(SOURCE, new Date(DURING), undefined, TIERS));
  const live = apiAnswer(DURING, true);
  assert.equal(samePrices(shown, live), false);
  assert.equal(settleCatalog(shown, live), live);
  assert.equal(live.starter.total_credits, 12);
  assert.equal(live.builder.total_credits, 60);
  assert.equal(live.starter.amount_cents, 499, 'the price did not change');
  assert.equal(live.builder.amount_cents, 1999);
  assert.equal(starterOffer(live), '€4.99 for 12 credits');
  const off = apiAnswer(DURING, false);
  assert.equal(settleCatalog(shown, off), shown, 'before the start and after the end the page is the everyday one');
  // Once it is over, the server's everyday answer replaces the live one.
  assert.equal(settleCatalog(live, off), off);
});

test('parseCatalog refuses a bonus the promo does not back', () => {
  const live = structuredClone(apiAnswer(DURING, true));
  const broken = [
    (c) => { c.black_friday.active = false; },                         // a bonus while not active
    (c) => { c.starter.total_credits = 13; },                          // total ≠ credits + bonus
    (c) => { c.starter.promo = null; },                                // a bonus with no promo
    (c) => { c.builder.bonus_credits = -1; c.builder.total_credits = 49; c.builder.promo = null; },
    (c) => { c.black_friday.status = 'ended'; },                       // active but not live
    (c) => { c.black_friday.status = 'soon'; },
    (c) => { c.black_friday.ends_at = 'tomorrow'; },
    (c) => { delete c.black_friday; },
    (c) => { c.black_friday.bonus = { starter: 'two' }; },
  ];
  for (const change of broken) {
    const c = structuredClone(live);
    change(c);
    assert.throws(() => parseCatalog(c), String(change));
  }
  const off = structuredClone(apiAnswer(DURING, false));
  off.starter.promo = 'black_friday_2026';                             // a promo with no bonus
  assert.throws(() => parseCatalog(off));
});

test('the pack lines: total credits, the bonus named, the price per credit over every credit', () => {
  const live = apiAnswer(DURING, true);
  assert.equal(blackFridayOn(live.black_friday, [live.starter, live.builder]), true);
  assert.equal(bonusLine(live.starter), 'includes +2 Black Friday bonus');
  assert.equal(bonusLine(live.builder), 'includes +10 Black Friday bonus');
  assert.equal(creditsBreakdown(live.starter), '10 + 2 Black Friday bonus');
  assert.equal(creditsBreakdown(live.builder), '50 + 10 Black Friday bonus');
  assert.equal((live.starter.amount_cents / live.starter.total_credits / 100).toFixed(3), '0.416');
  assert.equal((live.builder.amount_cents / live.builder.total_credits / 100).toFixed(3), '0.333');
  const off = apiAnswer(DURING, false);
  assert.equal(blackFridayOn(off.black_friday, [off.starter, off.builder]), false);
  assert.equal(bonusLine(off.starter), null);
  assert.equal(creditsBreakdown(off.starter), '10');
  // A "live" status with no bonus on any pack shows nothing either.
  assert.equal(blackFridayOn({ active: true }, [{ bonus_credits: 0 }]), false);
});

test('the countdown runs on the server clock, the same for every visitor', () => {
  const serverNow = '2026-11-28T12:00:00Z';
  const receivedAt = 1_000_000;                                        // the visitor's clock, whatever it says
  // Ten seconds after the answer arrived, the server's time is 12:00:10.
  assert.equal(serverTime(serverNow, receivedAt, receivedAt + 10_000), Date.parse('2026-11-28T12:00:10Z'));
  const end = '2026-11-30T22:00:00Z';
  const left = secondsLeft(end, serverTime(serverNow, receivedAt, receivedAt + 10_000));
  assert.equal(left, 2 * 86_400 + 10 * 3600 - 10);
  assert.equal(countdownText(left), '2d 09h 59m 50s');
  assert.equal(countdownLine(left), 'Black Friday bonus ends in 2d 09h 59m 50s');
  assert.equal(countdownText(13 * 3600 + 5 * 60 + 9), '13h 05m 09s');
  assert.equal(countdownText(5 * 60 + 9), '05m 09s');
  assert.equal(countdownText(0), '00m 00s');
  assert.equal(secondsLeft(end, Date.parse(end) + 5000), 0, 'never negative');
  assert.equal(secondsLeft(end, Date.parse(end) - 1500), 1, 'whole seconds, rounded down');
  assert.equal(BLACK_FRIDAY_NAME, 'Black Friday');
});

test('the monthly plan: one perk line while live, the plan itself unchanged', () => {
  const live = apiAnswer(DURING, true);
  assert.equal(subscriptionPerkOn(live.black_friday), true);
  assert.equal(subscriptionPerkLine(live.black_friday, 'Europe/Sofia'),
    'Black Friday: subscribe by 30.11 and unused credits roll over 100% for your first 3 months (normally 50%).');
  assert.equal(lastDayShort(live.black_friday.ends_at, 'Europe/Sofia'), '30.11');
  assert.equal(lastDayShort(live.black_friday.ends_at, 'America/New_York'), '30.11');
  assert.equal(lastDayShort('2026-11-30T22:00:00Z', 'Asia/Tokyo'), '01.12', "the visitor's own calendar");
  const off = apiAnswer(DURING, false);
  assert.equal(subscriptionPerkOn(off.black_friday), false);
  assert.deepEqual(live.subscription, off.subscription, 'the same grid either way');
  assert.deepEqual(live.subscription.options.map((o) => o.cents_per_credit).filter((v, i, a) => a.indexOf(v) === i), [35, 32, 31, 30]);
  // A "live" promo with no perk months shows no line; perk months while not live are refused.
  assert.equal(subscriptionPerkOn({ active: true, rollover_months: 0 }), false);
  const bad = structuredClone(off);
  bad.black_friday.rollover_months = 3;
  assert.throws(() => parseCatalog(bad));
  // The page renders it in the monthly card and the plan's review box only.
  assert.match(PRICING_TSX, /perkLine && <p className="mt-4 text-sm font-semibold text-accent">\{perkLine\}<\/p>/);
  assert.match(PRICING_TSX, /\{perkLine\} Carried credits still carry over only once, and cancelling ends the perk\./);
});

test("the Account card says what a perk plan's renewal carries", () => {
  const sub = { status: 'active', cancel_at_period_end: false, full_rollover_months_left: 2, promo: 'black_friday_2026' };
  const credits = { this_month: 60, carried: 5, total: 65, expires_at: '2026-12-27T10:00:00', plan_credits: 100, carry_cap: 100, carry_pct: 100 };
  assert.equal(carryLine({ subscription: sub, credits }),
    'When it renews, every unused credit from this month carries over for one more month — your Black Friday perk, 2 renewals left. Carried credits don’t carry again.');
  assert.match(carryLine({ subscription: { ...sub, full_rollover_months_left: 1 }, credits }), /1 renewal left/);
  // The usual rule once the perk is spent or on any other plan.
  assert.equal(carryLine({ subscription: { ...sub, full_rollover_months_left: 0 }, credits: { ...credits, carry_cap: 50, carry_pct: 50 } }),
    'When it renews, up to 50 unused credits from this month carry over for one more month; the rest expire.');
  assert.equal(carryLine({ subscription: { status: 'active', cancel_at_period_end: false }, credits: { ...credits, carry_cap: 50 } }),
    'When it renews, up to 50 unused credits from this month carry over for one more month; the rest expire.');
  assert.equal(carryLine({ subscription: { ...sub, cancel_at_period_end: true }, credits }), null);
});

test('the Pricing page shows no strikethrough, no "was" price and no fake urgency', () => {
  for (const [name, src] of [['Pricing.tsx', PRICING_TSX], ['Home.tsx', HOME_TSX]]) {
    assert.doesNotMatch(src, /line-through|<s[\s>]|<del[\s>]|<strike/i, `${name}: a struck-out price`);
    assert.doesNotMatch(src, /\bwas\s+(\{formatPrice|\{money|[€$]\d)|\bwas:?\s*<\/?s[\s>]/i, `${name}: a "was" price`);
    assert.doesNotMatch(src, /hurry|only \d+ left|last chance|don.t miss|limited time/i, `${name}: fake urgency`);
  }
  // What it does show: every credit the pack brings, the bonus line, the
  // countdown to the server's end time, and the bonus sent back to checkout.
  assert.match(PRICING_TSX, /pack\.total_credits\} credits/);
  assert.match(PRICING_TSX, /pack\.amount_cents \/ pack\.total_credits/);
  assert.match(PRICING_TSX, /bonusLine\(pack\)/);
  assert.match(PRICING_TSX, /countdownLine\(bfSeconds\)/);
  assert.match(PRICING_TSX, /secondsLeft\(catalog\.black_friday\.ends_at, serverTime\(serverPromo\.server_now/);
  assert.match(PRICING_TSX, /bonus_credits: catalog\[pack\]\.bonus_credits/);
  assert.match(PRICING_TSX, /creditsBreakdown\(selectedPack\)/);
  assert.doesNotMatch(PRICING_TSX, /\{pack\.credits\} credits/, 'never the pack count alone while a bonus runs');
  assert.match(HOME_TSX, /pack\.total_credits\} credits/);
});
