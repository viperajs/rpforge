import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parsePricingPy } from '../buildPricing.ts';
import {
  HALLOWEEN_ENDS_AT, halloweenOn, promoLastDay, promoLastDayShort, saleBannerOn,
} from '../src/lib/halloween.ts';

const SOURCE = parsePricingPy(readFileSync(new URL('../../backend/pricing.py', import.meta.url), 'utf8'));
const END = Date.parse(HALLOWEEN_ENDS_AT);

test('the decor ends when pricing.py ends the sale: the end of 31 October in Sofia', () => {
  assert.equal(END, Date.parse(SOURCE.defaultPromoEnd));
  assert.equal(new Date(END).toLocaleString('en-GB', { timeZone: 'Europe/Sofia' }), '01/11/2026, 00:00:00');
});

test('the decor is up until the deadline and gone from it on', () => {
  assert.equal(halloweenOn(Date.parse('2026-10-18T09:00:00Z')), true);
  assert.equal(halloweenOn(END - 1), true);
  assert.equal(halloweenOn(END), false);
  assert.equal(halloweenOn(Date.parse('2027-10-31T12:00:00Z')), false);
});

test('the sale banner needs a running promo, not just the season', () => {
  const now = Date.parse('2026-10-20T12:00:00Z');
  assert.equal(saleBannerOn(now, { active: true, ends_at: HALLOWEEN_ENDS_AT }), true);
  // A build made after LAUNCH_PROMO_ENDS_AT was moved into the past.
  assert.equal(saleBannerOn(now, { active: false, ends_at: '2026-10-02T12:00:00Z' }), false);
  // The build saw it running, but it has ended since.
  assert.equal(saleBannerOn(now, { active: true, ends_at: '2026-10-19T00:00:00Z' }), false);
  assert.equal(saleBannerOn(END, { active: true, ends_at: HALLOWEEN_ENDS_AT }), false);
});

test("the sale's last day is 31 October in Sofia, London and New York", () => {
  for (const tz of ['Europe/Sofia', 'Europe/London', 'America/New_York', 'UTC']) {
    assert.equal(promoLastDay(HALLOWEEN_ENDS_AT, tz), 'October 31, 2026', tz);
    assert.equal(promoLastDayShort(HALLOWEEN_ENDS_AT, tz), 'October 31', tz);
    assert.equal(promoLastDayShort(HALLOWEEN_ENDS_AT, tz, 'short'), 'Oct 31', tz);
  }
  // East of Sofia the sale really does run into 1 November.
  assert.equal(promoLastDayShort(HALLOWEEN_ENDS_AT, 'Asia/Tokyo'), 'November 1');
});
