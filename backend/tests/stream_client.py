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
