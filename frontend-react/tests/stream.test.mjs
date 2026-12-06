import test from 'node:test';
import assert from 'node:assert/strict';

// A chat turn's stream (src/lib/api.ts streamSSE). Once the server answered
// 200 it has the turn — the message and its screenshots are in the thread —
// even when the connection breaks before the done event. Until 2026-10-09 a
// stream that broke mid-build looked like a request that never arrived: the
// composer handed the sent screenshots back (a resend was refused: "no longer
// available") or deleted them, though the server keeps them for the next try.

Object.defineProperty(globalThis, 'localStorage', {
  value: { getItem: () => null }, configurable: true, writable: true,
});
const { ApiError, streamSSE } = await import('../src/lib/api.ts');
const { readUiJob } = await import('../src/lib/uiEdit.ts');

function broken(after) {
  // A 200 event stream that sends `after` and then loses its connection.
  let sent = !after;
  return new ReadableStream({
    pull(controller) {
      if (sent) controller.error(new TypeError('network error'));
      else controller.enqueue(new TextEncoder().encode(after));
      sent = true;
    },
  });
}

async function consume(body) {
  const events = [];
  let opened = false;
  let error = null;
  try {
    for await (const evt of streamSSE('/chat/conversations/1/message', body, () => { opened = true; })) {
      events.push(evt);
    }
  } catch (e) {
    error = e;
  }
  return { events, opened, error };
}

test('a stream that broke after the server took the turn says it opened', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(
    broken('data: {"type": "chunk", "text": "=== fxmanifest.lua ===\\n"}\n\n'),
    { status: 200, headers: { 'Content-Type': 'text/event-stream' } }));
  const { events, opened, error } = await consume({ action: 'build' });
  assert.deepEqual(events.map((e) => e.type), ['chunk']);
  assert.ok(error instanceof TypeError);
  assert.ok(!(error instanceof ApiError));
  assert.equal(opened, true);
});

test('it opens before the first event arrives', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(broken(''), { status: 200 }));
  const { events, opened, error } = await consume({ action: 'build' });
  assert.deepEqual(events, []);
  assert.ok(error instanceof TypeError);
  assert.equal(opened, true);
});

test('a refused turn never opened', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(
    JSON.stringify({ detail: { error: 'bad_images', message: 'Attach it again.' } }), { status: 400 }));
  const { opened, error } = await consume({ action: 'build' });
  assert.ok(error instanceof ApiError);
  assert.equal(error.status, 400);
  assert.equal(opened, false);
});

test('an unreachable server never opened', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => { throw new TypeError('Failed to fetch'); });
  const { opened, error } = await consume({ action: 'build' });
  assert.ok(error instanceof TypeError);
  assert.equal(opened, false);
});

// FastAPI's own 422 lists what the schema refused, each with the input it
// refused: an edited plan over the cap came back whole as the turn's error,
// and the start of it was logged as that error's label.
test('a request the schema refused says why without echoing it', async (t) => {
  const plan = 'Resource type: ECONOMIC\nA drying rack per station';
  t.mock.method(globalThis, 'fetch', async () => new Response(JSON.stringify({ detail: [{
    type: 'string_too_long', loc: ['body', 'plan'], msg: 'String should have at most 16000 characters',
    input: plan, ctx: { max_length: 16000 },
  }] }), { status: 422 }));
  const { opened, error } = await consume({ action: 'build', plan });
  assert.ok(error instanceof ApiError);
  assert.equal(error.status, 422);
  assert.equal(opened, false);
  assert.equal(error.message, 'The request was refused: String should have at most 16000 characters (plan).');
  assert.ok(!error.message.includes('drying rack'));
});

test('a signal reaches the request, and leaving ends the stream', async () => {
  const real = globalThis.fetch;
  let seen = null;
  const leave = new AbortController();
  globalThis.fetch = async (_url, init) => {
    seen = init.signal;
    const body = new ReadableStream({
      start(controller) {
        init.signal.addEventListener('abort', () => controller.error(init.signal.reason));
        controller.enqueue(new TextEncoder().encode('data: {"type":"chunk","text":"a"}\n\n'));
      },
    });
    return new Response(body, { status: 200 });
  };
  try {
    const stream = streamSSE('/x', {}, undefined, leave.signal);
    assert.equal((await stream.next()).value.type, 'chunk');
    assert.equal(seen, leave.signal);
    leave.abort();
    await assert.rejects(stream.next(), { name: 'AbortError' });
  } finally {
    globalThis.fetch = real;
  }
});

test('a UI job left on purpose is cancelled, not a lost connection', async () => {
  async function* left() {
    yield { type: 'chunk', text: 'a' };
    throw new DOMException('left', 'AbortError');
  }
  const outcome = await readUiJob(left());
  assert.equal(outcome.ok, false);
  assert.equal(outcome.cancelled, true);
  assert.ok(!outcome.lost);
});

test('a keep-alive comment is no event', async () => {
  const real = globalThis.fetch;
  globalThis.fetch = async () => new Response(': keep-alive\n\ndata: {"type":"done"}\n\n', { status: 200 });
  try {
    const seen = [];
    for await (const evt of streamSSE('/x', {})) seen.push(evt.type);
    assert.deepEqual(seen, ['done']);
  } finally {
    globalThis.fetch = real;
  }
});

test('without a body it is a GET: a stream that is only read', async (t) => {
  // Coming back to a chat run in flight (lib/chat.ts followRun): nothing is sent, nothing starts.
  const calls = [];
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push([String(url), init]);
    return new Response('data: {"type":"chunk","text":"local x"}\n\ndata: {"type":"done","generation_id":7}\n\n',
      { status: 200 });
  });
  const events = [];
  for await (const e of streamSSE('/chat/conversations/5/stream', undefined)) events.push(e);
  assert.deepEqual(events.map((e) => e.type), ['chunk', 'done']);
  const [url, init] = calls[0];
  assert.match(url, /\/chat\/conversations\/5\/stream$/);
  assert.equal(init.method, 'GET');
  assert.equal(init.body, undefined);
  assert.equal(init.headers['Content-Type'], undefined);
  // A turn that is sent stays a POST with its JSON.
  for await (const _ of streamSSE('/chat/conversations/5/message', { action: 'build' })) { /* read it */ }
  assert.equal(calls[1][1].method, 'POST');
  assert.equal(calls[1][1].body, '{"action":"build"}');
});

test('nothing running there is the 404 the page falls back on', async (t) => {
  t.mock.method(globalThis, 'fetch', async () => new Response(
    JSON.stringify({ detail: { error: 'not_running', message: 'Nothing is running in this chat right now.' } }),
    { status: 404, headers: { 'Content-Type': 'application/json' } }));
  await assert.rejects(async () => { for await (const _ of streamSSE('/chat/conversations/5/stream', undefined)) { /* */ } },
    (e) => e instanceof ApiError && e.status === 404 && e.body.detail.error === 'not_running');
});
