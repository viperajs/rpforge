"""A fake paid stream and a client that leaves it, for the commit-point tests
(test_streaming, test_chat, test_trial_credits). Not a test suite itself — the
`test_*.py` loop skips it.

The commit point (main._sse_response): once the model's first attempt has been
written to the client, leaving no longer cancels the run — the checks, the one
correction retry and the charge finish on the server. Before it, leaving
cancels and refunds, as a closed tab always did.
"""
import asyncio
import json
from types import SimpleNamespace

import ai_generator

# The first attempt, as the model streams it.
FIRST_DRAFT = ["=== fxmanifest.lua ===\n", "fx_version 'cerulean'\ngame 'gta5'\n",
               "=== client.lua ===\n", "print('hi')\n"]
FULL_TEXT = "".join(FIRST_DRAFT)


def result(model):
    return {"title": "Drug lab", "framework": "QBCore",
            "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'\ngame 'gta5'"},
                      {"name": "client.lua", "language": "lua", "content": "print('hi')"}],
            "truncated": False, "validated": True, "validation_errors": [],
            "model": model, "usage": {"output_tokens": 300}}


class Pipeline:
    """A fake stream_generate_script. It writes FIRST_DRAFT, marks the commit
    point, runs its checks and delivers — or raises UnusableOutputError when
    `fail`. It can wait at three places until the test releases it: `writing`
    (after the second chunk: the model is still writing), `finishing` (after
    the last chunk, before the model's stream has ended) and `checks` (after
    the commit point). Elsewhere it yields to the event loop between events,
    as network reads do."""

    GATES = ("writing", "finishing", "checks")

    def __init__(self, pause=(), fail=False, model="claude-sonnet-5-5"):
        self.pause = set(pause)
        self.fail = fail
        self.model = model
        self.gates = {}
        self.finished = False   # delivered its result
        self.cancelled = False  # stopped from outside (a cancelled model call)

    def release(self):
        for gate in self.gates.values():
            gate.set()

    async def _gate(self, name=None):
        if name in self.pause:
            await self.gates[name].wait()
        else:
            await asyncio.sleep(0)

    async def events(self, *args, **kwargs):
        self.gates = {name: asyncio.Event() for name in self.GATES}
        try:
            for i, text in enumerate(FIRST_DRAFT):
                yield "chunk", text
                if text.startswith("=== "):
                    yield "file_start", {"name": text.strip("= \n"), "index": i // 2 + 1, "total": None}
                await self._gate("writing" if i == 1 else "finishing" if i == len(FIRST_DRAFT) - 1 else None)
            yield "committed", None
            await self._gate("checks")
            if self.fail:
                raise ai_generator.UnusableOutputError("the generated code failed validation after the "
                                                       "correction attempt", usage={"output_tokens": 900},
                                                       model=self.model)
            yield "done", result(self.model)
            self.finished = True
        except (asyncio.CancelledError, GeneratorExit):
            self.cancelled = True
            raise


# What a real call reports, for the usage tests: message_start's counts (the
# input side and a token of output) as soon as the stream is open, the whole
# count once it ends.
START_USAGE = {"input_tokens": 1200, "output_tokens": 1, "cache_read_input_tokens": 30000,
               "cache_creation_input_tokens": 5000}
FINAL_USAGE = {"input_tokens": 1200, "output_tokens": 6000, "cache_read_input_tokens": 30000,
               "cache_creation_input_tokens": 5000}


class FakeMessageStream:
    """The Anthropic SDK's message stream, as far as the pipeline uses it:
    `text_stream`, `get_final_message()` and `current_message_snapshot`. It
    writes `chunks`; with `pause` (an asyncio.Event) it waits after the second
    one, with `error` it raises it there — a model call cut short. A caller
    that only awaits the final message (a correction retry) gets the error
    from that."""

    def __init__(self, chunks, stop_reason="end_turn", pause=None, error=None, usage=None):
        self.chunks, self.stop_reason, self.pause, self.error = list(chunks), stop_reason, pause, error
        self.usage = usage or FINAL_USAGE
        self.current_message_snapshot = SimpleNamespace(usage=SimpleNamespace(**START_USAGE), stop_reason=None)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    @property
    def text_stream(self):
        async def chunks():
            for i, chunk in enumerate(self.chunks):
                yield chunk
                if i == 1 and self.pause is not None:
                    await self.pause.wait()
                if i == 1 and self.error is not None:
                    raise self.error
        return chunks()

    async def get_final_message(self):
        if self.error is not None:
            raise self.error
        self.current_message_snapshot.usage = SimpleNamespace(**self.usage)
        self.current_message_snapshot.stop_reason = self.stop_reason
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="".join(self.chunks))],
                               stop_reason=self.stop_reason, usage=SimpleNamespace(**self.usage))


class FakeAnthropic:
    """Answers each call with the next of `streams` (FakeMessageStream)."""

    def __init__(self, *streams):
        self.streams = list(streams)
        client = self

        class Messages:
            def stream(self, **kwargs):
                return client.streams.pop(0)

        self.messages = Messages()


def sse_events(items):
    return [json.loads(item[len("data: "):]) for item in items]


def text_of(items):
    return "".join(e["text"] for e in sse_events(items) if e["type"] == "chunk")


async def leave(body, until, how):
    """Read the SSE body until `until(received)` holds, then leave. `how`:
    'close' — stop reading and close the body at its yield (what Starlette
    leaves behind when the client goes while an event is being sent);
    'cancel' — let the reader take everything already sent, then cancel it
    while it waits for the next event (what Starlette's cancel scope does when
    the client goes between events). Returns the SSE strings received."""
    received = []
    if how == "close":
        while not until(received):
            try:
                received.append(await body.__anext__())
            except StopAsyncIteration:
                break
        await body.aclose()
        return received

    async def read():
        async for item in body:
            received.append(item)

    reader = asyncio.ensure_future(read())
    for _ in range(10_000):
        if until(received) or reader.done():
            break
        await asyncio.sleep(0)
    else:
        raise AssertionError(f"the client never got what it waited for: {received}")
    for _ in range(20):
        await asyncio.sleep(0)
    reader.cancel()
    try:
        await reader
    except asyncio.CancelledError:
        pass
    return received


async def settle():
    """Let every task the stream left behind run to its end."""
    me = asyncio.current_task()
    for _ in range(3):
        rest = [t for t in asyncio.all_tasks() if t is not me]
        if not rest:
            return
        await asyncio.wait(rest, timeout=5)
    raise AssertionError("tasks still running")


async def asgi_post(app, path, payload, until):
    """POST `payload` to `path` through the whole ASGI app as uvicorn serves it
    (ASGI spec 2.3, so Starlette watches for the client leaving), read the SSE
    events until `until(received)` holds, then disconnect. Returns the SSE
    strings received and the app call's task, which ends once FastAPI has torn
    the request down (get_db's finally included)."""
    body = json.dumps(payload).encode()
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
             "method": "POST", "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": b"",
             "root_path": "", "client": ("127.0.0.1", 5555), "server": ("127.0.0.1", 8000),
             "headers": [(b"host", b"127.0.0.1:8000"), (b"content-type", b"application/json"),
                         (b"content-length", str(len(body)).encode())]}
    sent, gone, received = [False], asyncio.Event(), []

    async def receive():
        if not sent[0]:
            sent[0] = True
            return {"type": "http.request", "body": body, "more_body": False}
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.body":
            received.extend(f"{part}\n\n" for part in message.get("body", b"").decode().split("\n\n") if part)

    call = asyncio.ensure_future(app(scope, receive, send))
    for _ in range(10_000):
        if until(received) or call.done():
            break
        await asyncio.sleep(0)
    else:
        raise AssertionError(f"the client never got what it waited for: {received}")
    gone.set()
    return received, call
