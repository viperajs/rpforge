import test from 'node:test';
import assert from 'node:assert/strict';
import { turnNotice } from '../src/lib/turn.ts';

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
