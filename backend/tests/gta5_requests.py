"""Everything a GTA V (FiveM) run gives the model to read, as hashes.

A helper, not a suite: tests/test_gta6_chat.py compares what requests() gives
now with fixtures/gta5_requests.json, which was recorded from main (289f99a0)
before GTA VI builds were added. GTA VI must not change a byte of them.

Changed a GTA V prompt on purpose? Record it again and commit the file:

    cd backend && python3 tests/gta5_requests.py --record
"""
import asyncio
import hashlib
import json
import logging
import os
import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import ai_generator as ai  # noqa: E402
import model_tiers  # noqa: E402
from stream_client import FakeMessageStream  # noqa: E402

RECORDED = HERE / "fixtures" / "gta5_requests.json"
FRAMEWORKS = ("QBCore", "ESX", "Qbox", "Standalone")

_RESOURCE = ("=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n"
             "server_script 'server.lua'\n=== client.lua ===\nprint('hi')\n=== server.lua ===\nprint('hi')\n")
_BROKEN = _RESOURCE.replace("=== server.lua ===\nprint('hi')\n", "=== server.lua ===\nlocal = = 1\n")
_IMAGE = [{"media_type": "image/png", "data": b"not really a png"}]


class RecordingClient:
    """Answers each call with the next of `streams` and keeps its request."""

    def __init__(self, *streams):
        self.streams, self.requests = list(streams), []
        client = self

        class Messages:
            def stream(self, **kwargs):
                client.requests.append(json.loads(json.dumps(kwargs)))
                return client.streams.pop(0)

            async def create(self, **kwargs):
                client.requests.append(json.loads(json.dumps(kwargs)))
                raise RuntimeError("not streamed: the request is all this run is for")

        self.messages = Messages()


def answer(text: str, stop_reason: str = "end_turn") -> FakeMessageStream:
    return FakeMessageStream([text], stop_reason=stop_reason)


def run(events, *streams) -> "tuple[list[dict], object, Exception | None]":
    """(the requests, the done event's result, what the run raised)."""
    client = RecordingClient(*streams)

    async def read():
        result = None
        async for kind, payload in events():
            if kind == "done":
                result = payload
        return result

    with mock.patch.object(ai, "_get_anthropic_client", return_value=client):
        try:
            return client.requests, asyncio.run(read()), None
        except (ai.UnusableOutputError, RuntimeError, IndexError) as e:
            return client.requests, None, e


def _cases() -> dict:
    standard, pro = model_tiers.tier_model("standard"), model_tiers.tier_model("pro")
    files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\nserver_script 'server.lua'"},
             {"name": "server.lua", "content": "print('shop')"}]
    page = files + [{"name": "html/index.html", "content": "<!DOCTYPE html><html><body>shop</body></html>"}]
    ok = lambda: (answer(_RESOURCE),)  # noqa: E731
    out = {}
    for fw in FRAMEWORKS:
        out[f"build {fw}"] = (lambda fw=fw: ai.stream_generate_script(
            "A /report command that sends staff a message, no UI", fw, model=standard), ok)
        out[f"build with a UI {fw}"] = (lambda fw=fw: ai.stream_generate_script(
            "A shop menu with a cart and bank payments", fw, model=pro), ok)
        out[f"build from a screenshot {fw}"] = (lambda fw=fw: ai.stream_generate_script(
            "Rebuild this shop menu", fw, model=standard, images=_IMAGE), ok)
        out[f"update {fw}"] = (lambda fw=fw: ai.stream_edit_script(
            files, "A shop.\n\nRequested change: add a cooldown", fw, model=standard), ok)
        out[f"update of an old page {fw}"] = (lambda fw=fw: ai.stream_edit_script(
            page, "A shop menu.\n\nRequested change: bigger buttons", fw, model=standard), ok)
        out[f"plan {fw}"] = (lambda fw=fw: ai.stream_expand_script_prompt("a coffee shop job with a menu", fw),
                             lambda: (answer("Framework: QBCore. A coffee shop."),))
        out[f"plan revision {fw}"] = (lambda fw=fw: ai.stream_expand_script_prompt(
            "a /report command", fw, previous_plan="- /report sends staff a message", revision="add a cooldown",
            classify_from=["a /report command", "add a cooldown"]), lambda: (answer("- /report with a cooldown"),))
        out[f"in parts {fw}"] = (lambda fw=fw: ai.stream_build_in_parts(
            "A mechanic job with a garage, a shop and a boss menu", fw, model=standard, credits=6), ok)
    out["build in Bulgarian"] = (lambda: ai.stream_generate_script(
        "Магазин за кафе с меню и плащане от банката", "QBCore", model=standard), ok)
    out["core first version"] = (lambda: ai.stream_generate_script(
        "A mechanic job with a garage", "ESX", model=standard, core=True), ok)
    out["correction retry"] = (lambda: ai.stream_generate_script(
        "A /report command, no UI", "QBCore", model=standard), lambda: (answer(_BROKEN), answer(_RESOURCE)))
    for name, model in (("standard", standard), ("pro", pro)):
        out[f"refused once on {name}"] = (lambda model=model: ai.stream_generate_script(
            "A bank heist, no UI", "QBCore", model=model), lambda: (answer("No.", "refusal"), answer(_RESOURCE)))
    out["continued"] = (lambda: ai.stream_generate_script("A /report command, no UI", "ESX", model=standard),
                        lambda: (answer(_RESOURCE, "max_tokens"), answer(_RESOURCE)))
    out["convert one file"] = (lambda: ai.stream_convert_script(
        "ESX = exports['es_extended']:getSharedObject()", "ESX", "QBCore", model=standard), ok)
    out["fix"] = (lambda: ai.stream_fix_script(
        files, "attempt to call a nil value", "", "QBCore", model=standard, tier="standard", credits=1), ok)
    return out


def _sha(value) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def captured() -> "dict[str, list[dict]]":
    """{case: the requests it sent}."""
    out = {}
    logging.disable(logging.CRITICAL)   # refusals, retries and cut-offs are the point of some cases
    try:
        for name, (events, streams) in _cases().items():
            out[name] = run(events, *streams())[0]
    finally:
        logging.disable(logging.NOTSET)
    ai._system_blocks = None
    out["the whole system prompt"] = [{"system": ai._load_system_prompt(), "messages": []}]
    return out


def requests() -> dict:
    """{case: [{"system": a hash per block, "messages": their hash}]} — what the
    model reads; not the model, its budget or its effort, which are not prompts."""
    return {name: [{"system": [_sha(b) for b in ([r["system"]] if isinstance(r["system"], str) else r["system"])],
                    "messages": _sha(r["messages"])} for r in sent]
            for name, sent in captured().items()}


if __name__ == "__main__":
    if sys.argv[1:] != ["--record"]:
        sys.exit(__doc__)
    if os.environ.get("RPFORGE_GTA6"):
        sys.exit("Unset RPFORGE_GTA6 first.")
    RECORDED.write_text(json.dumps(requests(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"recorded {RECORDED}")
