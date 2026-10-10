import test from 'node:test';
import assert from 'node:assert/strict';
import { PAIR_POLL_MS, newlyPaired, pairingPollDelay } from '../src/lib/pairing.ts';

// The "Pair a server" modal on the Account page (src/lib/pairing.ts, used by
// components/PairedServers.tsx). The pairing happens on the game server — the
// companion calls /deploy/exchange — so the page has no event to wait for.
// Until 2026-10-10 it read the list once, on mount: a server paired while the
// modal said "the server appears below once it pairs" showed up only after a
// full reload.

const t = Date.parse('2026-10-10T12:00:00Z');
const live = { issuedAt: t, expiresInMinutes: 10 };
const server = (server_id, name = server_id) => ({ server_id, name, last_seen: null, created_at: null });

test('the list is re-read while a live code is shown', () => {
  assert.equal(pairingPollDelay({ ...live, now: t + 5000 }), PAIR_POLL_MS);
  assert.ok(PAIR_POLL_MS > 0 && PAIR_POLL_MS <= 5000, 'a user who just ran rpforge_pair waits seconds, not minutes');
});

test('nothing is polled before a code is issued', () => {
  assert.equal(pairingPollDelay({ ...live, issuedAt: null, now: t + 5000 }), null);
});

test('polling goes on after Done: the code still works, and copying it is the last step in the modal', () => {
  // The delay depends on the code alone, never on the modal being open.
  assert.equal(pairingPollDelay({ ...live, now: t + 4 * 60_000 }), PAIR_POLL_MS);
});

test('polling stops when the code expires: nothing can pair with it after that', () => {
  assert.equal(pairingPollDelay({ ...live, now: t + 10 * 60_000 - 1 }), PAIR_POLL_MS);
  assert.equal(pairingPollDelay({ ...live, now: t + 10 * 60_000 }), null);
  assert.equal(pairingPollDelay({ ...live, expiresInMinutes: 5, now: t + 6 * 60_000 }), null);
});

test('a server that was not there when the code was issued is the one that paired', () => {
  const before = [server('a', 'Old server')];
  assert.deepEqual(newlyPaired(before, [server('b', 'QA server'), ...before]), [server('b', 'QA server')]);
  assert.deepEqual(newlyPaired([], [server('b')]), [server('b')]);
});

test('no new server, a re-paired one or an unknown starting list announces nothing', () => {
  const before = [server('a'), server('b')];
  assert.deepEqual(newlyPaired(before, before), []);
  // Re-pairing the same server_id rotates its token on the same row.
  assert.deepEqual(newlyPaired(before, [server('a', 'Renamed'), server('b')]), []);
  // A server revoked meanwhile is gone, not new.
  assert.deepEqual(newlyPaired(before, [server('a')]), []);
  // The list had not loaded when the code was issued: every server would look new.
  assert.deepEqual(newlyPaired(null, before), []);
});
