import test from 'node:test';
import assert from 'node:assert/strict';
import {
  canStop, discardRefusedChat, failureLog, runningAction, scrollKey, settleTurn, stopRefusal, streamStatus,
  turnMessage, turnNotice, withoutPlaceholder, withTurnMessage,
} from '../src/lib/turn.ts';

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

test("a plan the client left mid-way: the server's note stands alone", () => {
  const thread = [...before, msg(3, 'user', 'text', 'add a cooldown'), msg(4, 'assistant', 'error',
    'The connection closed before this plan finished, so it was cancelled. Plans are free — nothing was charged.')];
  assert.equal(turnNotice(thread, known, { paid: false }), null);
});

test('a plan the client left, re-read before the server wrote its note: the page says it', () => {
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

// A turn that ended with its done/error event, whose re-read of the thread
// then failed (a dropped connection, the per-IP 429, a restart). The event
// carries the server's own message for the turn: a done with `chat_message`
// leaves `result` out (main.py), and until 2026-10-10 the page dropped it then
// — the build was delivered and charged, the page showed only the user's
// bubble and offered Generate again until a reload.

const shown = [...before, msg(-9, 'user', 'text', 'add a cooldown')];
const built = { ...msg(12, 'assistant', 'build'), generation_id: 7, files: [{ name: 'fxmanifest.lua', language: 'lua', content: '' }] };
const builtDone = { type: 'done', generation_id: 7, tier: 'standard', credits_charged: 1, chat_message: built };

test("a delivered build is shown from its done event when the thread can't be re-read", () => {
  assert.deepEqual(withTurnMessage(shown, turnMessage(builtDone)), [...shown, built]);
});

test("a plan and a saved failure are shown from their events too", () => {
  const plan = msg(17, 'assistant', 'plan', 'Build a speedometer HUD');
  assert.deepEqual(withTurnMessage(shown, turnMessage({ type: 'done', chat_message: plan })), [...shown, plan]);
  const failed = msg(18, 'assistant', 'error', 'AI generation failed: the resource is incomplete. No credit was charged.');
  const evt = { type: 'error', message: failed.content, chat_message: failed };
  assert.deepEqual(withTurnMessage(shown, turnMessage(evt)), [...shown, failed]);
});

test('a re-read that holds the turn shows its message once', () => {
  const thread = [...before, msg(11, 'user', 'text', 'add a cooldown'), built];
  assert.deepEqual(withTurnMessage(thread, turnMessage(builtDone)), thread);
  // A build whose message couldn't be saved: the page builds one from the
  // event's result, with a local id — the same generation is the same build.
  const local = { ...built, id: -4 };
  assert.deepEqual(withTurnMessage(thread, local), thread);
});

test('a lost stream has no message of its own', () => {
  assert.equal(turnMessage(null), null);
  assert.equal(turnMessage({ type: 'done', generation_id: 7, result: { files: [] } }), null);
  assert.deepEqual(withTurnMessage(shown, null), shown);
});

// The balance is re-read after the thread. A build left while its code was
// still being written is cancelled and refunded on the server only once it
// sees the client go: the page read the balance the moment its stream broke,
// got the held one, and the thread then showed "...No credits were charged."
// beside a navbar still one credit short (2026-10-10). The server refunds
// before it writes "cancelled" (test_chat ChatCommitPointTest), so a balance
// read after a thread that shows the outcome sees it too.

test('the balance is re-read after the thread, so a refunded cancel shows the refund', async () => {
  const calls = [];
  await settleTurn(async () => { await new Promise((r) => setTimeout(r, 5)); calls.push('thread'); },
    () => calls.push('balance'));
  assert.deepEqual(calls, ['thread', 'balance']);
});

test('the balance is re-read even when the thread re-read fails', async () => {
  const calls = [];
  await settleTurn(async () => { calls.push('thread'); throw new TypeError('Failed to fetch'); },
    () => calls.push('balance'));
  assert.deepEqual(calls, ['thread', 'balance']);
});

// A new chat's first turn creates the conversation before it is sent. When
// the server refuses that turn before its stream opens (402, 409
// framework_mismatch or price_changed, a plan's 429, 400 bad_images), it has
// written nothing in it: until 2026-10-10 the empty conversation stayed in the
// history as "New chat" once the user moved on, one per refused first turn.

test('a refused first turn discards the empty chat it created', () => {
  assert.equal(discardRefusedChat({ created: true, refused: true }, []), true);
});

test('a chat the user opened is kept, even an empty one', () => {
  assert.equal(discardRefusedChat({ created: false, refused: true }, []), false);
});

test('a lost stream keeps the chat: the server may have the turn', () => {
  assert.equal(discardRefusedChat({ created: true, refused: false }, []), false);
});

test('a refused turn the server still wrote something for keeps the chat', () => {
  // A failure after the hold resolves its placeholder to "This could not start…".
  const thread = [msg(1, 'user', 'text', 'drug lab'), msg(2, 'assistant', 'error', 'This could not start, so nothing ran.')];
  assert.equal(discardRefusedChat({ created: true, refused: true }, thread), false);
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

// The thread scrolls to its end whenever scrollKey changes. A turn the server
// refuses before its stream opens (409 framework_mismatch, a plan's 429,
// busy, price_changed, bad_images) has no row on the server: the re-read
// thread plus the error notice replaces the page's own bubble for the turn,
// and the count stays the same. Until 2026-10-10 the key was the count alone,
// so nothing scrolled and the notice — "…Nothing was charged." — sat half
// under the composer.

test('a refused turn, its bubble swapped for the error notice, scrolls to the end', () => {
  const sent = [...before, msg(-5, 'user', 'text', 'make it use ESX')];
  const refused = [...before, msg(-9, 'assistant', 'error', 'Your change asks for ESX, but QBCore is picked. Nothing was charged.')];
  assert.notEqual(scrollKey(refused, null), scrollKey(sent, null));
});

test("a re-read of an unchanged thread doesn't scroll, the live row's growth does", () => {
  assert.equal(scrollKey([...before], null), scrollKey(before, null));
  const live = { kind: 'build', text: 'local x', files: ['fxmanifest.lua'], written: false };
  assert.notEqual(scrollKey(before, { ...live, text: 'local x = 1' }), scrollKey(before, live));
  assert.notEqual(scrollKey(before, { ...live, files: [...live.files, 'server.lua'] }), scrollKey(before, live));
  assert.notEqual(scrollKey(before, null), scrollKey(before, live));
  // The row's label and note change once the code is written.
  assert.notEqual(scrollKey(before, { ...live, written: true }), scrollKey(before, live));
});

// The live row of a paid turn (streamStatus). The server sends `committed`
// once the code is written (main._sse_response's commit point): from then on
// the checks finish on the server and closing the tab no longer cancels the
// run. Until 2026-10-10 the page never knew: it said "Generating your
// script…" through the checks and the correction retry, kept the last file
// "being written", and left the user to guess which half of the note applied.

const files = ['fxmanifest.lua', 'client.lua', 'server.lua'];

test('while the code is being written, closing the tab ends nothing and Stop cancels it for free', () => {
  // A chat run is a job of the server's own (2026-11-30): until then a tab
  // closed while the code was being written cancelled it.
  const s = streamStatus({ kind: 'build', text: 'local x', files, written: false });
  assert.equal(s.label, 'Generating your script…');
  assert.equal(s.filesDone, 2);   // the last one is still being written
  assert.match(s.note, /close this tab: it keeps running on the server, and the result is saved in this chat/);
  assert.match(s.note, /Stop cancels it while the code is still being written, and nothing is charged/);
  assert.doesNotMatch(s.note, /Closing the tab .* cancels/);
  const fix = streamStatus({ kind: 'fix', text: '', files: [], written: false });
  assert.equal(fix.filesDone, 0);
  assert.match(fix.note, /Stop cancels it while the fix is still being written/);
});

test('canStop: a paid run whose code is not written yet', () => {
  assert.equal(canStop({ kind: 'build', text: '', files: [], written: false }), true);
  assert.equal(canStop({ kind: 'convert', text: 'x', files, written: false }), true);
  assert.equal(canStop({ kind: 'fix', text: 'x', files, written: false }), true);
  // Once it is written it finishes on the server whatever the page does.
  assert.equal(canStop({ kind: 'build', text: 'x', files, written: true }), false);
  assert.equal(canStop({ kind: 'plan', text: 'x', files: [], written: false }), false);   // free, and short
  assert.equal(canStop(null), false);
});

test('runningAction: the run a thread says is still in flight, to come back to', () => {
  assert.equal(runningAction([...before, msg(3, 'user', 'text', 'add a cooldown'), msg(4, 'assistant', 'pending', 'build')]), 'build');
  assert.equal(runningAction([msg(1, 'user', 'text', 'Convert ESX → QBCore'), msg(2, 'assistant', 'pending', 'convert')]), 'convert');
  assert.equal(runningAction([msg(1, 'user', 'fix_request', '{}'), msg(2, 'assistant', 'pending', 'fix')]), 'fix');
  assert.equal(runningAction([msg(1, 'user', 'text', 'x'), msg(2, 'assistant', 'pending', '')]), 'build');   // an older row
  assert.equal(runningAction(before), null);
  assert.equal(runningAction([]), null);
});

test('withoutPlaceholder: the live row stands in for the "still running" placeholder', () => {
  const thread = [...before, msg(3, 'user', 'text', 'add a cooldown'), msg(4, 'assistant', 'pending', 'build')];
  assert.deepEqual(withoutPlaceholder(thread, true).map((m) => m.id), [1, 2, 3]);
  assert.equal(withoutPlaceholder(thread, false), thread);       // not followed here: the placeholder says it runs
});

test('stopRefusal: why Stop did not stop it', () => {
  assert.match(stopRefusal('already_written'), /already written: the checks finish on the server/);
  assert.match(stopRefusal('already_written'), /charged only if it is delivered/);
  assert.equal(stopRefusal('not_running'), 'It has already finished.');
  assert.equal(stopRefusal(undefined), 'It has already finished.');
});

test('once it is written, the row says it is being checked and that leaving no longer cancels', () => {
  const labels = { build: 'Checking your script…', fix: 'Checking the fix…', convert: 'Checking the conversion…' };
  for (const [kind, label] of Object.entries(labels)) {
    const s = streamStatus({ kind, text: 'local x', files, written: true });
    assert.equal(s.label, label, kind);
    assert.equal(s.filesDone, files.length, kind);
    assert.match(s.note, /close this tab/, kind);
    assert.match(s.note, /charged only if it's delivered/, kind);
    assert.doesNotMatch(s.note, /cancel/, kind);
  }
});

test('a plan streams with its own label and no note', () => {
  const s = streamStatus({ kind: 'plan', text: 'Resource type: UTILITY', files: [], written: false });
  assert.equal(s.label, 'Writing a plan…');
  assert.equal(s.note, '');
});

test('readTurn: text, files, the commit point, a restart and the terminal event', async () => {
  const { readTurn } = await import('../src/lib/turn.ts');
  async function* events(list) { for (const e of list) yield e; }
  const seen = [];
  const on = { chunk: (t) => seen.push(['chunk', t]), file: (n) => seen.push(['file', n]),
    written: () => seen.push(['written']), restart: () => seen.push(['restart']) };
  const done = await readTurn(events([
    { type: 'chunk', text: '=== fxmanifest.lua ===' }, { type: 'file_start', name: 'fxmanifest.lua' },
    // The model's call was refused and is sent once more: what was shown is to go.
    { type: 'restart' },
    { type: 'chunk', text: '=== fxmanifest.lua ===' }, { type: 'file_start', name: 'fxmanifest.lua' },
    { type: 'committed' }, { type: 'done', generation_id: 7 },
  ]), on);
  assert.deepEqual(seen, [['chunk', '=== fxmanifest.lua ==='], ['file', 'fxmanifest.lua'], ['restart'],
    ['chunk', '=== fxmanifest.lua ==='], ['file', 'fxmanifest.lua'], ['written']]);
  assert.deepEqual(done, { type: 'done', generation_id: 7 });
  // A stream that ends without its done or error event: null. Unknown events and missing handlers are fine.
  assert.equal(await readTurn(events([{ type: 'chunk', text: 'x' }, { type: 'restart' }, { type: 'committed' },
    { type: 'something_new' }]), { chunk: () => {}, file: () => {} }), null);
  const failed = await readTurn(events([{ type: 'error', message: 'no' }]), on);
  assert.equal(failed.type, 'error');
});
