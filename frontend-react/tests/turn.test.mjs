import test from 'node:test';
import assert from 'node:assert/strict';
import { failureLog, turnNotice } from '../src/lib/turn.ts';

// A chat turn whose stream was lost (src/lib/turn.ts). The page re-reads the
// thread from the server; when the server has already written its own
// message for the turn — a build's "still running" placeholder, its result,
// or "...so it was cancelled. No credits were charged." — that is the one
// message to show. Until 2026-10-09 the page put its own "Connection lost..."
// bubble under it: two errors, saying different things.

const msg = (id, role, kind, content = '') => ({ id, role, kind, content, generation_id: null, created_at: '' });
const before = [msg(1, 'user', 'text', 'drug lab'), msg(2, 'assistant', 'build', '')];
const known = new Set(before.map((m) => m.id));
const LOST = { paid: true };

test("the server's cancelled message stands alone", () => {
  const thread = [...before, msg(3, 'user', 'text', 'add a cooldown'),
    msg(4, 'assistant', 'error', 'The connection closed before this finished, so it was cancelled. No credits were charged.')];
  assert.equal(turnNotice(thread, known, LOST), null);
});

test('a build still finishing on the server shows its placeholder, not an error', () => {
  const thread = [...before, msg(3, 'user', 'text', 'add a cooldown'), msg(4, 'assistant', 'pending', 'build')];
  assert.equal(turnNotice(thread, known, LOST), null);
});

test('a build that landed meanwhile shows its result alone', () => {
  const thread = [...before, msg(3, 'assistant', 'build', '')];   // a build of an edited plan: no user message
  assert.equal(turnNotice(thread, known, LOST), null);
});

test('a turn the server never got says so: nothing was charged', () => {
  const notice = turnNotice(before, known, LOST);
  assert.match(notice, /before the server got/);
  assert.match(notice, /Nothing was charged/);
  assert.doesNotMatch(notice, /still finishes/);
});

test('a plan the client left mid-way: the server writes nothing, the page says it', () => {
  const thread = [...before, msg(3, 'user', 'text', 'add a cooldown')];
  assert.equal(turnNotice(thread, known, { paid: false }), 'Connection lost — no credits were charged.');
});

test("an earlier build's placeholder (another tab) is not this turn's answer", () => {
  const running = [...before, msg(3, 'assistant', 'pending', 'build')];
  const thread = [...running, msg(4, 'user', 'text', 'add a cooldown')];
  assert.equal(turnNotice(thread, new Set(running.map((m) => m.id)), { paid: false }),
    'Connection lost — no credits were charged.');
});

test("messages the page only shows locally don't count as the server's", () => {
  const thread = [...before, msg(-5, 'assistant', 'error', 'local')];
  assert.notEqual(turnNotice(thread, known, LOST), null);
});

// What a failed turn logs to the admin visit journey (lib/presence.ts
// trackEvent): fixed labels and our own messages, never user content. A fix or
// a conversion works on the user's own resource, so its failures name that
// resource's files, and a fix's can quote the AI's diagnosis of their code.

test("a build's failure is logged with the server's message", () => {
  assert.equal(failureLog('Build · Standard', 'build', 'AI generation failed. No credit was charged.'),
    'Build · Standard failed: AI generation failed. No credit was charged.');
});

test("a fix's or a conversion's failure logs our own sentence, never the user's files", () => {
  const unapplied = 'AI generation failed: the fix could not be applied or still fails the checks — '
    + 'client/heist_admin.lua: a SEARCH block matches nothing. No credit was charged.';
  assert.equal(failureLog('Fix · Standard', 'fix', unapplied),
    'Fix · Standard failed: AI generation failed: the fix could not be applied or still fails the checks');
  const nothing = 'AI generation failed: the AI found nothing to change in the code (its diagnosis: '
    + 'Config.VaultCode in heist_admin.lua is nil). No credit was charged.';
  assert.equal(failureLog('Fix · Standard', 'fix', nothing),
    'Fix · Standard failed: AI generation failed: the AI found nothing to change in the code');
  const cut = "AI generation failed: the converted resource is incomplete — declared file 'html/heist.png' was "
    + 'never produced. Truncated output is not charged. No credit was charged.';
  assert.equal(failureLog('Convert', 'convert', cut), 'Convert failed: AI generation failed: the converted resource is incomplete');
  // A refusal before the run names the file first: its code is logged.
  assert.equal(failureLog('Fix · Standard', 'fix', 'client/heist_admin.lua is in the resource twice. Nothing was charged.',
    'duplicate'), 'Fix · Standard failed: duplicate');
});
