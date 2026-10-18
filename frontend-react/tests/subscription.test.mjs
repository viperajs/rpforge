import test from 'node:test';
import assert from 'node:assert/strict';
import { carryLine, creditsLine, isLive, renewalLine, statusBadge } from '../src/lib/subscription.ts';

// GET /subscription as backend main._subscription_view answers it.
const date = (iso) => iso.slice(0, 10);
const money = (c) => `€${(c / 100).toFixed(2)}`;
const sub = (over = {}) => ({
  status: 'active', credits_per_month: 100, amount_cents: 3200, currency: 'eur',
  current_period_end: '2026-11-18T10:00:00', cancel_at_period_end: false,
  renews_at: '2026-11-18T10:00:00', ends_at: null, changes_next_renewal: false,
  payment_failed: false, invoice_url: null, ...over,
});
const credits = (over = {}) => ({
  this_month: 60, carried: 5, total: 65, expires_at: '2026-11-18T10:00:00', plan_credits: 100, carry_cap: 50, ...over,
});

test('the badge says what state the plan is in', () => {
  assert.deepEqual(statusBadge(sub(), date), { text: 'Active', tone: 'green' });
  assert.deepEqual(statusBadge(sub({ status: 'past_due', payment_failed: true }), date), { text: 'Payment failed', tone: 'red' });
  assert.deepEqual(statusBadge(sub({ cancel_at_period_end: true, renews_at: null, ends_at: '2026-11-18T10:00:00' }), date),
    { text: 'Ends 2026-11-18', tone: 'amber' });
  assert.deepEqual(statusBadge(sub({ status: 'incomplete' }), date), { text: 'Waiting for payment', tone: 'amber' });
  assert.deepEqual(statusBadge(sub({ status: 'canceled', renews_at: null }), date), { text: 'Ended', tone: 'neutral' });
  assert.equal(isLive(sub({ status: 'canceled' })), false);
  assert.equal(isLive(null), false);
});

test('renewal: when, how much, or when it ends', () => {
  assert.equal(renewalLine(sub(), date, money), 'Renews on 2026-11-18 for €32.00 (100 credits).');
  assert.equal(renewalLine(sub({ credits_per_month: 200, amount_cents: 6200, changes_next_renewal: true }), date, money),
    'Renews on 2026-11-18 for €62.00 (200 credits), the new size.');
  assert.equal(renewalLine(sub({ cancel_at_period_end: true, renews_at: null, ends_at: '2026-11-18T10:00:00' }), date, money),
    'Ends on 2026-11-18. Nothing more is charged.');
  assert.equal(renewalLine(sub({ status: 'canceled', renews_at: null, ends_at: '2026-11-18T10:00:00' }), date, money),
    'Ended. Its credits last until 2026-11-18.');
});

test('credits left say when they expire and what carried over', () => {
  assert.equal(creditsLine(credits(), date),
    '65 subscription credits left · they expire on 2026-11-18 (5 carried over from last month).');
  assert.equal(creditsLine(credits({ total: 1, this_month: 1, carried: 0 }), date),
    '1 subscription credit left · it expires on 2026-11-18.');
  assert.equal(creditsLine(credits({ total: 0, this_month: 0, carried: 0, expires_at: null }), date),
    'No subscription credits left this month.');
});

test('carry-over is promised only while the plan renews', () => {
  assert.equal(carryLine({ subscription: sub(), credits: credits() }),
    'When it renews, up to 50 unused credits from this month carry over for one more month; the rest expire.');
  assert.equal(carryLine({ subscription: sub({ cancel_at_period_end: true }), credits: credits() }), null);
  assert.equal(carryLine({ subscription: sub({ status: 'canceled' }), credits: credits() }), null);
  assert.equal(carryLine({ subscription: sub(), credits: credits({ carry_cap: 0 }) }), null);
});
