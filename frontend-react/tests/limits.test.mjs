import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEFAULT_LIMITS, NO_GUARD, charCount, contactText, counterText, counterVisible, guardFor, guardRefusal, nextGuardEnd,
  overBy, parseLimits, pauseText, stillRefused, waitText, withRefusal,
} from '../src/lib/limits.ts';

test('charCount counts code points of the trimmed text, as the server does', () => {
  assert.equal(charCount('  hello  '), 5);
  assert.equal(charCount('😀😀'), 2);          // two code points, four UTF-16 units
  assert.equal(charCount(''), 0);
});

test('overBy and the counter', () => {
  assert.equal(overBy(3999, 4000), 0);
  assert.equal(overBy(4212, 4000), 212);
  assert.equal(counterVisible(3199, 4000), false);
  assert.equal(counterVisible(3200, 4000), true);
  assert.equal(counterText(3412, 4000), '3,412 / 4,000');
  assert.equal(counterText(4212, 4000), '4,212 / 4,000 · 212 over');
});

test('parseLimits takes positive whole numbers only and keeps the defaults otherwise', () => {
  assert.deepEqual(parseLimits(null), DEFAULT_LIMITS);
  const live = parseLimits({ message_chars: 5000, convert_chars: -1, plan_chars: '9', note_chars: 1.5, extra: 3 });
  assert.equal(live.message_chars, 5000);
  assert.equal(live.convert_chars, DEFAULT_LIMITS.convert_chars);
  assert.equal(live.plan_chars, DEFAULT_LIMITS.plan_chars);
  assert.equal(live.note_chars, DEFAULT_LIMITS.note_chars);
  assert.equal('extra' in live, false);
});

test('guardRefusal: a 429 from the guard pauses sending for its retry_after', () => {
  const now = 1_000_000;
  const r = guardRefusal(429, { error: 'rate_limited', message: 'Try again in 4 minutes. Nothing was charged.',
    retry_after: 240 }, now);
  assert.deepEqual(r, { kind: 'paused', code: 'rate_limited', message: 'Try again in 4 minutes. Nothing was charged.',
    until: now + 240_000, scope: 'all' });
  assert.equal(guardRefusal(429, { error: 'one_at_a_time', message: 'x' }, now).until, now + 60_000);
  for (const code of ['too_many_running', 'free_budget', 'refunded_budget', 'cancel_limit']) {
    assert.equal(guardRefusal(429, { error: code, message: 'x', retry_after: 5 }, now).kind, 'paused');
  }
});

test('guardRefusal: other 429s and errors are not the guard', () => {
  assert.equal(guardRefusal(429, { error: 'plan_limit', message: 'x' }, 0), null);
  assert.equal(guardRefusal(429, 'Too many requests', 0), null);
  assert.equal(guardRefusal(403, { error: 'email_unverified', message: 'x' }, 0), null);
  assert.equal(guardRefusal(413, { error: 'input_too_large', message: 'x' }, 0), null);
});

test('guardRefusal: a 403 block keeps its end and a safe contact link only', () => {
  const r = guardRefusal(403, { error: 'account_suspended', message: 'Paused.', until: '2026-11-16T14:05:00Z',
    contact: 'mailto:rpforgeai@proton.me' }, 0);
  assert.equal(r.kind, 'blocked');
  assert.equal(r.until, Date.parse('2026-11-16T14:05:00Z'));
  assert.equal(r.contact, 'mailto:rpforgeai@proton.me');
  const review = guardRefusal(403, { error: 'account_under_review', message: 'x', until: null,
    contact: 'javascript:alert(1)' }, 0);
  assert.equal(review.until, null);
  assert.equal(review.contact, null);
});

test('stillRefused: a pause ends at its time, a block without an end does not', () => {
  const pause = { kind: 'paused', code: 'rate_limited', message: '', until: 100 };
  assert.equal(stillRefused(pause, 99), true);
  assert.equal(stillRefused(pause, 100), false);
  assert.equal(stillRefused({ kind: 'blocked', code: 'account_under_review', message: '', until: null, contact: null },
    1e15), true);
  assert.equal(stillRefused(null, 0), false);
});

test('contactText and waitText', () => {
  assert.equal(contactText('mailto:rpforgeai@proton.me'), 'rpforgeai@proton.me');
  assert.equal(contactText('https://discord.gg/x'), 'https://discord.gg/x');
  assert.equal(waitText(30_000, 0), 'in a minute');
  assert.equal(waitText(12 * 60_000, 0), 'in 12 minutes');
  assert.equal(waitText(3 * 3600_000, 0), 'in about 3 hours');
});

// ── which requests a refusal stops (the server's `scope`) ───────────────────

const pause = (code, retry, scope) => guardRefusal(429, { error: code, message: code, retry_after: retry,
  ...(scope ? { scope } : {}) }, 0);

test('guardRefusal keeps the scope the server sent; none, or one it does not know, stops both kinds', () => {
  assert.equal(pause('free_budget', 5, 'free').scope, 'free');
  assert.equal(pause('one_at_a_time', 5, 'paid').scope, 'paid');
  assert.equal(pause('rate_limited', 5).scope, 'all');
  assert.equal(pause('rate_limited', 5, 'everything').scope, 'all');
  assert.equal(guardRefusal(403, { error: 'account_suspended', message: 'x', until: null, scope: 'free' }, 0).scope,
    'all');  // a block stops everything, whatever it says
});

test('a plan paused by the free budget leaves builds open; a paid pause leaves plans open', () => {
  const plans = pause('free_budget', 3600, 'free');
  let g = withRefusal(NO_GUARD, plans);
  assert.equal(guardFor(g, 'free', 0), plans);
  assert.equal(guardFor(g, 'paid', 0), null);
  const runs = pause('one_at_a_time', 60, 'paid');
  g = withRefusal(g, runs);
  assert.equal(guardFor(g, 'free', 0), plans);         // still paused
  assert.equal(guardFor(g, 'paid', 0), runs);
  assert.equal(guardFor(g, 'paid', 60_000), null);     // over at its own end
  assert.equal(guardFor(g, 'free', 60_000), plans);
});

test('a pause of everything, and a block, stop both kinds', () => {
  const all = pause('rate_limited', 240);
  const g = withRefusal(NO_GUARD, all);
  assert.equal(guardFor(g, 'free', 0), all);
  assert.equal(guardFor(g, 'paid', 0), all);
  const block = guardRefusal(403, { error: 'account_banned', message: 'x', until: null }, 0);
  const b = withRefusal(withRefusal(NO_GUARD, pause('free_budget', 60, 'free')), block);
  assert.equal(guardFor(b, 'free', 1e15), block);
  assert.equal(guardFor(b, 'paid', 1e15), block);
});

test('nextGuardEnd: the soonest end still ahead; a block without an end needs no timer', () => {
  const g = withRefusal(withRefusal(NO_GUARD, pause('one_at_a_time', 60, 'paid')), pause('free_budget', 3600, 'free'));
  assert.equal(nextGuardEnd(g, 0), 60_000);
  assert.equal(nextGuardEnd(g, 60_000), 3_600_000);
  assert.equal(nextGuardEnd(g, 3_600_000), null);
  assert.equal(nextGuardEnd(NO_GUARD, 0), null);
  const block = guardRefusal(403, { error: 'account_under_review', message: '', until: null }, 0);
  assert.equal(nextGuardEnd(withRefusal(NO_GUARD, block), 0), null);
});

test('pauseText says what is paused and when it opens again', () => {
  const plans = pauseText(pause('free_budget', 2 * 3600, 'free'), 0);
  assert.match(plans, /plan again in about 2 hours/);
  assert.match(plans, /Plan off/);                      // the way that still works
  const runs = pauseText(pause('one_at_a_time', 60, 'paid'), 0);
  assert.match(runs, /^Builds, conversions and fixes are paused/);
  assert.match(runs, /in 1 minute/);
  assert.doesNotMatch(runs, /Plan off/);
  const all = pauseText(pause('rate_limited', 240), 0);
  assert.match(all, /^Sending is paused — you can send again in 4 minutes/);
});
