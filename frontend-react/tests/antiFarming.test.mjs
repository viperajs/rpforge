import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  ACCOUNT_BANNED_CODE, BONUS_WITHHELD_MESSAGE, banCandidates, banConfirmText, bonusText, isAccountBanned,
  linkReasonText, showsBonusWithheld, signsOutOnBan, verifyResultText,
} from '../src/lib/antiFarming.ts';

const MAIN_PY = readFileSync(new URL('../../backend/main.py', import.meta.url), 'utf8');
const AUTH_PY = readFileSync(new URL('../../backend/auth.py', import.meta.url), 'utf8');

test('the withheld-credit sentence is the brief, word for word, and the server says the same', () => {
  assert.equal(BONUS_WITHHELD_MESSAGE,
    'The free credit was already claimed from this network or device. You can still buy credits.');
  const [first, second] = BONUS_WITHHELD_MESSAGE.split('. ');
  assert.match(MAIN_PY, new RegExp(`BONUS_WITHHELD_MESSAGE = \\("${first}\\. "\\n\\s+"${second.replace('.', '\\.')}"\\)`));
});

test('a ban is told apart from every other 403', () => {
  assert.equal(ACCOUNT_BANNED_CODE, 'banned');
  assert.match(AUTH_PY, new RegExp(`"error": "${ACCOUNT_BANNED_CODE}", "message": "Account suspended"`));
  assert.ok(isAccountBanned(403, { detail: { error: 'banned', message: 'Account suspended' } }));
  assert.equal(isAccountBanned(401, { detail: { error: 'banned' } }), false);
  assert.equal(isAccountBanned(403, { detail: 'Admin only' }), false);
  assert.equal(isAccountBanned(403, { detail: { error: 'admin_2fa_required' } }), false);
  // PR #55's generate-only block is not a ban of the whole account.
  assert.equal(isAccountBanned(403, { detail: { error: 'account_banned' } }), false);
  assert.equal(isAccountBanned(403, null), false);
});

test('only a ban of the signed-in account signs the page out', () => {
  const banned = { detail: { error: 'banned', message: 'Account suspended' } };
  assert.ok(signsOutOnBan('/auth/me', 403, banned, 'tok', 'tok'));
  assert.ok(signsOutOnBan('/chat/conversations/4/message', 403, banned, 'tok', 'tok'));
  // The answer is about the account in the request body, not the signed-in one.
  for (const path of ['/auth/login', '/auth/google', '/auth/register', '/auth/verify', '/auth/verify?token=x']) {
    assert.equal(signsOutOnBan(path, 403, banned, 'tok', 'tok'), false, path);
  }
  assert.equal(signsOutOnBan('/auth/me', 403, banned, null, 'tok'), false);       // sent without a login
  assert.equal(signsOutOnBan('/auth/me', 403, banned, 'old', 'new'), false);      // another login since
  assert.equal(signsOutOnBan('/auth/me', 403, { detail: 'Admin only' }, 'tok', 'tok'), false);
});

test('the Account page says it while the balance is empty', () => {
  assert.ok(showsBonusWithheld({ signup_bonus_withheld: true }, 0));
  assert.equal(showsBonusWithheld({ signup_bonus_withheld: true }, 10), false);   // bought credits since
  assert.equal(showsBonusWithheld({ signup_bonus_withheld: false }, 0), false);
  assert.equal(showsBonusWithheld(null, 0), false);
  assert.equal(showsBonusWithheld({ signup_bonus_withheld: true }, null), false);  // balance not loaded yet
});

test('the verify page says what happened to the credit', () => {
  assert.equal(verifyResultText({ signup_bonus: 1, bonus_withheld: false }), '1 free credit was added to your balance.');
  assert.equal(verifyResultText({ signup_bonus: 2, bonus_withheld: false }), '2 free credits were added to your balance.');
  assert.equal(verifyResultText({ signup_bonus: 0, bonus_withheld: true, message: 'x' }), BONUS_WITHHELD_MESSAGE);
  assert.equal(verifyResultText({ signup_bonus: 0, bonus_withheld: false }), '');
});

test('admin labels for the bonus and the links', () => {
  assert.equal(bonusText('granted'), 'Got the free credit');
  assert.equal(bonusText('revoked'), 'Free credit removed');
  assert.equal(bonusText('withheld', 'network'), 'Withheld · network');
  assert.equal(bonusText('withheld', 'banned_device'), 'Withheld · banned device');
  assert.equal(bonusText('withheld', 'email'), 'Withheld · same email');
  assert.equal(bonusText('none'), 'No free credit');
  assert.deepEqual(['email', 'network', 'device'].map(linkReasonText), ['Same email', 'Same network', 'Same device']);
});

const linked = [
  { id: 2, email: 'b@gmail.com', is_admin: false, banned_at: null },
  { id: 3, email: 'admin@rpforge.co', is_admin: true, banned_at: null },
  { id: 4, email: 'old@gmail.com', is_admin: false, banned_at: '2026-11-01T00:00:00' },
  { id: 5, email: 'c@gmail.com', is_admin: false, banned_at: null },
];

test('Ban + linked lists the accounts it will ban: never an admin or one already banned', () => {
  assert.deepEqual(banCandidates(linked).map((a) => a.id), [2, 5]);
  const text = banConfirmText({ email: 'a@gmail.com' }, banCandidates(linked));
  assert.match(text, /^Ban 3 accounts\?/);
  for (const email of ['a@gmail.com', 'b@gmail.com', 'c@gmail.com']) assert.ok(text.includes(email), email);
  assert.ok(!text.includes('admin@rpforge.co'));
  assert.ok(!text.includes('old@gmail.com'));
  assert.match(banConfirmText({ email: 'a@gmail.com' }, []), /^Ban a@gmail\.com\?/);
});
