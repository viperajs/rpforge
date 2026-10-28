import test from 'node:test';
import assert from 'node:assert/strict';
import { eur, pct, niceScale, dayTicks, shortDay, GENERATION_KIND_FILTERS, changesOwnBalance, tierSubParts, failureParts } from '../src/lib/adminFormat.ts';

test('eur: whole amounts get cents and thousands separators', () => {
  assert.equal(eur(1234.5), '€1,234.50');
  assert.equal(eur(3.49), '€3.49');
});

test('eur: costs under one euro keep a third decimal', () => {
  assert.equal(eur(0.153), '€0.153');
  assert.equal(eur(0.0449), '€0.045');
});

test('eur: negative amounts carry a real minus sign', () => {
  assert.equal(eur(-0.09), '−€0.090');
  assert.equal(eur(-12), '−€12.00');
});

test('eur: no value reads as a dash', () => {
  assert.equal(eur(null), '—');
  assert.equal(eur(undefined), '—');
});

test('pct: one decimal, a dash when there is nothing to divide', () => {
  assert.equal(pct(88.825), '88.8%');
  assert.equal(pct(null), '—');
});

test('niceScale: round tick steps that cover the maximum', () => {
  assert.deepEqual(niceScale(0), { max: 1, ticks: [0, 0.5, 1] });
  assert.deepEqual(niceScale(7), { max: 8, ticks: [0, 2, 4, 6, 8] });
  assert.deepEqual(niceScale(19.48), { max: 20, ticks: [0, 5, 10, 15, 20] });
  assert.deepEqual(niceScale(0.45), { max: 0.5, ticks: [0, 0.1, 0.2, 0.3, 0.4, 0.5] });
});

test('dayTicks: first and last day always, evenly spaced between, at most max', () => {
  const days = Array.from({ length: 30 }, (_, i) => `2026-09-${String(i + 1).padStart(2, '0')}`);
  const ticks = dayTicks(days, 5);
  assert.equal(ticks[0], 0);
  assert.equal(ticks[ticks.length - 1], 29);
  assert.ok(ticks.length <= 5);
  assert.deepEqual(dayTicks(days.slice(0, 3), 5), [0, 1, 2]);
});

test('shortDay: a calendar date without a timezone shift', () => {
  assert.equal(shortDay('2026-10-06'), 'Oct 6');
});

test('GENERATION_KIND_FILTERS: the Generations tab can show only fixes', () => {
  // Every value is a generation type GET /admin/generations?type= filters on;
  // '' lists every kind but free plans, which only their own filter shows.
  assert.deepEqual(GENERATION_KIND_FILTERS.map((k) => k.value), ['', 'script', 'convert', 'fix', 'chat_plan']);
  assert.deepEqual(GENERATION_KIND_FILTERS.find((k) => k.value === 'fix'), { value: 'fix', label: 'Fixes' });
});

test("changesOwnBalance: a credit change or trial on the admin's own row moves the navbar badge", () => {
  // Admin → Users → Credits. The navbar badge (useCredits) re-reads
  // /user/credits only on mount and on notifyCreditsChanged(); until
  // 2026-10-10 a change to the admin's own balance left it stale until reload.
  assert.equal(changesOwnBalance(7, 7), true);
  assert.equal(changesOwnBalance(8, 7), false);
  // The signed-in user not known yet: nothing to refresh.
  assert.equal(changesOwnBalance(7, undefined), false);
  assert.equal(changesOwnBalance(7, null), false);
});

test("tierSubParts: the Tier cell's model, price and screenshots come as parts it can wrap between", () => {
  // Admin → Overview → cost per tier. Until 2026-10-10 the line was one
  // unbreakable string: "claude-sonnet-5-5 · 1 credit · 2 screenshots" made the
  // Tier column 349 px wide and pushed Ceiling out of the panel at 1280 px.
  assert.deepEqual(tierSubParts({ model: 'claude-sonnet-5-5', credits: 1, images: 2 }),
    ['claude-sonnet-5-5', '1 credit', '2 screenshots']);
  assert.deepEqual(tierSubParts({ model: 'claude-opus-5-5', credits: 8, images: 1 }),
    ['claude-opus-5-5', '8 credits', '1 screenshot']);
  // A fix row is priced by code size; a row without screenshots has no count.
  assert.deepEqual(tierSubParts({ model: 'claude-sonnet-5-5', credits: 1, credits_label: '1–2 credits', images: 0 }),
    ['claude-sonnet-5-5', '1–2 credits']);
  assert.deepEqual(tierSubParts({ model: 'claude-opus-4-8', credits: 4 }), ['claude-opus-4-8', '4 credits']);
});

test('failureParts: a failed row names its category and keeps the reason', () => {
  // generations.failure is "<category>: <reason>" (main._failure_record).
  assert.deepEqual(failureParts('validation: the generated code failed validation — client.lua: use X.'),
    { label: 'Validation', reason: 'the generated code failed validation — client.lua: use X.' });
  assert.deepEqual(failureParts('cancelled: the client left before the plan was written'),
    { label: 'Cancelled', reason: 'the client left before the plan was written' });
  assert.deepEqual(failureParts('lua_compile: x'), { label: 'Lua error', reason: 'x' });
});

test('failureParts: a crash names its exception class', () => {
  assert.deepEqual(failureParts('error:APIStatusError: Overloaded: try again'),
    { label: 'Crash (APIStatusError)', reason: 'Overloaded: try again' });
});

test('failureParts: an unknown category reads as itself, rows from before say nothing', () => {
  assert.deepEqual(failureParts('quota: over'), { label: 'quota', reason: 'over' });
  assert.deepEqual(failureParts('no category here'), { label: 'Failed', reason: 'no category here' });
  assert.equal(failureParts(null), null);
  assert.equal(failureParts(''), null);
});
