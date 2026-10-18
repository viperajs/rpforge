import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { bonusOpen, trialAnswer } from '../src/lib/launchBonus.ts';
import { buildBonusOpen, readBuildLaunchBonus } from '../buildLaunchBonus.ts';

// GET /credits/launch-bonus as backend main.launch_bonus_status answers it.
const SLOTS_LEFT = { active: true, remaining: 4, bonus_credits: 3, limit: 10 };
const LIMIT_REACHED = { active: false, remaining: 0, bonus_credits: 3, limit: 10 };

// The real EN copy from i18n.tsx (a .tsx file node can't import).
const I18N = readFileSync(new URL('../src/lib/i18n.tsx', import.meta.url), 'utf8');
const EN = I18N.slice(0, I18N.indexOf('const BG'));
const copy = (key) => {
  const m = new RegExp(`'${key.replace(/\./g, '\\.')}':\\s*\\n?\\s*(["'])((?:(?!\\1).)*)\\1`).exec(EN);
  assert.ok(m, key);
  return m[2];
};
const t = (key) => copy(key);

test('slots remaining: the FAQ answer ends with the bonus sentence', () => {
  assert.equal(bonusOpen(SLOTS_LEFT), true);
  const answer = trialAnswer(t, bonusOpen(SLOTS_LEFT));
  assert.ok(answer.startsWith(copy('pricing.faq.trial.a')));
  assert.ok(answer.endsWith(' The first customers also get bonus credits on their first payment, for a pack or a monthly plan.'));
});

test('limit reached: the FAQ answer says nothing about a bonus', () => {
  assert.equal(bonusOpen(LIMIT_REACHED), false);
  const answer = trialAnswer(t, bonusOpen(LIMIT_REACHED));
  assert.equal(answer, copy('pricing.faq.trial.a'));
  assert.doesNotMatch(answer, /bonus/i);
});

test('the bonus is not tied to the launch promo in either language', () => {
  for (const key of ['pricing.faq.trial.a', 'pricing.faq.trial.bonus']) {
    assert.doesNotMatch(copy(key), /launch|promo/i, key);
  }
  assert.ok(!I18N.includes('промоцията за старта'));
  // BG carries the bonus sentence too, so the line can come back in both.
  assert.equal(I18N.match(/'pricing\.faq\.trial\.bonus':/g).length, 2);
});

test('anything but an explicit active: true reads as no slots', () => {
  for (const data of [null, undefined, 'active', {}, { active: 'true' }, { active: 1 }, { remaining: 3 }]) {
    assert.equal(bonusOpen(data), false, JSON.stringify(data));
  }
});

test('the build reads the API with the same rule as the page', () => {
  for (const data of [SLOTS_LEFT, LIMIT_REACHED, null, {}, { active: 'true' }]) {
    assert.equal(buildBonusOpen(data), bonusOpen(data), JSON.stringify(data));
  }
});

const fakeFetch = (respond) => {
  const calls = [];
  const fn = async (url, init) => { calls.push({ url, init }); return respond(); };
  fn.calls = calls;
  return fn;
};
const json = (status, body) => ({ ok: status < 400, status, json: async () => body });
const quiet = async (fn) => {
  const warn = console.warn;
  console.warn = () => {};
  try { return await fn(); } finally { console.warn = warn; }
};

test('build: slots remaining → the prerendered FAQ carries the sentence', async () => {
  const f = fakeFetch(() => json(200, SLOTS_LEFT));
  assert.equal(await readBuildLaunchBonus('https://api.example.com/', f), true);
  assert.equal(f.calls[0].url, 'https://api.example.com/credits/launch-bonus');
  assert.ok(f.calls[0].init.signal instanceof AbortSignal);
});

test('build: limit reached → the prerendered FAQ leaves it out', async () => {
  assert.equal(await readBuildLaunchBonus('https://api.example.com', fakeFetch(() => json(200, LIMIT_REACHED))), false);
});

test('build: an API it cannot read leaves the sentence out and never fails the build', async () => {
  assert.equal(await quiet(() => readBuildLaunchBonus('https://api.example.com', fakeFetch(() => json(503, SLOTS_LEFT)))), false);
  assert.equal(await quiet(() => readBuildLaunchBonus('https://api.example.com', fakeFetch(() => { throw new Error('offline'); }))), false);
  assert.equal(await quiet(() => readBuildLaunchBonus('https://api.example.com',
    fakeFetch(() => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('not json'); } })))), false);
});
