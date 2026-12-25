"""Run the real backend with the AI calls faked — for clicking through the
ScriptForge chat in a browser without an ANTHROPIC_API_KEY or spending money.

Not part of the automated suite (the test_*.py loop skips manual_* files).

    cd backend && python3 tests/manual_run_fake_chat_server.py [--port 8000]

FAKE_BUILD_SECONDS=30 stretches every build/convert to about that long — enough
to leave the page mid-build and come back to the "still building" state.
FAKE_CHECK_SECONDS=20 makes the checks after the code is written take that long:
leaving then no longer cancels — the build lands in the chat and is charged.
FAKE_VARIANT=insecure builds a server.lua that pays a client-supplied amount, so
the real verification pipeline (which runs on every fake build) has findings
to show in the files card and the README. FAKE_VARIANT=transfer builds a correct
give-cash resource (call-form manifest, CfxLua `?[`, a balance-checked transfer)
that the pipeline must pass without a critical/high finding.
FAKE_VARIANT=target_fallback writes plans the way the real planner does: the
picked framework on the first line and "ox_target when it is started, else
qb-target" — an ESX or Standalone plan must stay buildable in its framework.
FAKE_VARIANT=cut_off makes every build and update that runs as one generation
write its files and then end cut off at the tier's output budget, as the real
one does (category `truncated`, the real too_big_to_write message, uncharged):
the page then shows what it can be built as instead above the composer — in
parts, at the offer's price, or as a core first version — and both of those
are delivered here. The next build of about as much sent as one generation is
refused with the same offer (cut_off_before).
FAKE_VARIANT=refused_once makes every build's first attempt write a few lines
and end refused, as a real refusal can: the stream says `restart` (the page
drops what it showed) and the second attempt, the one sent with
ai_generator.REFUSAL_NOTE, writes the resource.

GTA VI (RPFORGE_GTA6=1, an admin account, `platform: "gta6-sixm"` in the turn):
the plan is a canned one and every build and update is
tests/fixtures/sixm/answer.txt through the real SixM checks and README.
FAKE_VARIANT=sixm_broken puts a FiveM call in its main.lua: refused, refunded.

Screenshots (Generate mode) go through as on the real server: the plan says
it was made from them, and a build sent them writes its SCREENSHOT NAMES line
first. FAKE_SCREENSHOT_NAMES="MEGAMART; Lab" makes it list those names, and
the real check (ai_generator.copied_screenshot_names, with what the user wrote)
judges the canned files: "Lab" is in them (lab:process), so that build fails
and is refunded, unless the user wrote the word. A real build would retry once
first; the canned files never change, so this one fails as a build still
copying after its retry does. Fix my script runs the real fixer — its
prompt, the edits, the checks, the retry, the charge — on ModelStandIn, which
adds a comment under the first line of the first code file it can comment
(a resource that still doesn't compile is refused, as a real fix would be).
FAKE_FIX=none answers with a diagnosis and no edit: the "nothing to change"
refusal, refunded. The stand-in answers nothing but a fix and the UI
Preview's jobs, and is this process's only client: the real key in
backend/.env is never used.

UI Preview: FAKE_VARIANT=nui builds a shop with a NUI page (the fixture in
tests/fixtures/ui/corner-shop), so the files card gets its "Open Design mode"
button. FAKE_NUI_DIR=<folder or .zip> builds that resource's code files
instead (a HUD, an MDT, frontend-react/public/showcase/hud2.zip …). An element edit runs the real pipeline (only the elements' files sent,
the SEARCH/REPLACE applied, the checks, the retry, the charge) on
ModelStandIn, which outlines every pinned element in green in the page's
stylesheet; a new
design appends a stand-in theme to every stylesheet (a big UI's restyle: to
the first one, as an edit). FAKE_UI=fail answers an
edit with a SEARCH that matches nothing: retried once, then refused uncharged.
FAKE_UI_SECONDS stretches a job's model call and FAKE_CHECK_SECONDS the checks
after it, either side of the commit point.

Guided first build: a vague first idea gets the Plan step's questions
(first_build.py) from fake_write_questions — in Bulgarian for an idea in
Cyrillic, a tournament question for an idea that says "tournament".
FAKE_QUESTIONS=fallback makes the question call fail (the fixed questions),
=no makes the model say the idea needs none (an idea of 20–59 words is then
planned directly). The seeded account has no delivered build, so the Plan
switch stays on until its first one; it has bought nothing, so it cannot skip
the questions.

Handling Tuner (/fivem-handling-tuner): the free checks are the real ones (they
call no model). A tune runs the real tuner — the request, the plan, the edit of
the file, its check, the charge — on ModelStandIn, which raises drive and brake
force a tenth, adds steering lock and lowers the centre of mass. FAKE_HANDLING=bad
answers with no JSON (asked once more, then refunded), =none with no changes
(the "nothing to change" refusal), =wild with a value far outside its range,
sliding grip above peak grip and a flags field (the page's "held to its range"
and "not used" lists). FAKE_HANDLING_SECONDS stretches the model call.

Creates/refreshes the account chat-demo@rpforge.local / ChatDemo!2026 (verified,
100 credits) in the configured DATABASE_URL (local SQLite by default — refuses
to run against Postgres so it can never touch production).
"""
import asyncio
import json
import os
import re
import sys
from contextvars import ContextVar

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import uvicorn

import ai_generator
import main
import verify_pipeline
from auth import hash_password
from models import SessionLocal, User, DATABASE_URL, create_tables
from model_tiers import model_max_tokens
from resource_name import script_title
from stream_client import FakeMessageStream

EMAIL = "chat-demo@rpforge.local"
PASSWORD = "ChatDemo!2026"

FILES = [
    ("fxmanifest.lua", "fx_version 'cerulean'\ngame 'gta5'\n\nclient_script 'client.lua'\nserver_script 'server.lua'\n"),
    ("client.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n\nRegisterCommand('lab', function()\n    TriggerServerEvent('lab:process')\nend)\n"),
    ("server.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n\nRegisterNetEvent('lab:process', function()\n    local src = source\n    print(('processing for %s'):format(src))\nend)\n"),
]


async def _type(text, delay=0.03):
    for word in text.split(" "):
        await asyncio.sleep(delay)
        yield word + " "


# The names a build sent screenshots says it read in them (FAKE_SCREENSHOT_NAMES),
# filtered as the real SCREENSHOT NAMES line is.
SCREENSHOT_NAMES = ai_generator.screenshot_names(f"SCREENSHOT NAMES: {os.getenv('FAKE_SCREENSHOT_NAMES', 'none')}")


def _look(images):
    """The Look & feel line a plan made from screenshots carries."""
    if not images:
        return ""
    return (f"Look & feel: as in the {len(images)} screenshot{'s' if len(images) > 1 else ''} attached — "
            "dark sidebar of categories, item grid, cart on the right; neutral placeholder names.\n")


def _stored(body, idea, framework, previous_plan, revision, classify_from, images):
    """The plan as the real planner stores it: its type on the first line
    (ai_generator._plan_result) — Python's type, or for a screenshot turn the
    pick a real planner makes (ECONOMIC here, never below the words' type)."""
    _, _, rtype, floor = ai_generator._plan_request(idea, framework, previous_plan, revision, classify_from, images)
    spec = ai_generator._prompt_builder_spec()
    return spec.with_type_line(body, rtype or spec.at_least(spec.ECONOMIC, floor))


async def fake_write_questions(idea, framework):
    """The Plan step's question model (ai_generator.write_questions)."""
    import first_build
    await asyncio.sleep(0.6)
    if os.getenv("FAKE_QUESTIONS") == "fallback":
        raise RuntimeError("question model unavailable (FAKE_QUESTIONS=fallback)")
    bg = bool(re.search("[\u0400-\u04FF]", idea))
    answer = dict(first_build.FALLBACK["bg" if bg else "en"])
    answer["needs_clarification"] = os.getenv("FAKE_QUESTIONS") != "no"
    answer["does_options"] = []
    if "tournament" in idea.lower() or "турнир" in idea.lower():
        answer["does_options"] = ["/tur opens a menu to join a 1v1 PvP tournament",
                                  "An admin starts a bracket and players sign up"]
        answer["topic_question"] = "1v1 or teams, and what does the winner get?"
        answer["topic_options"] = ["1v1, winner gets cash", "Teams of 2, winner gets cash", "1v1, no reward"]
    return answer, {"input_tokens": 1150, "output_tokens": 310}


# A GTA VI (SixM) turn (platform="gta6-sixm", RPFORGE_GTA6=1, an admin): the
# sample answer of the SixM checks, through the real checks, README and gate.
_SIXM_ANSWER = os.path.join(os.path.dirname(__file__), "fixtures", "sixm", "answer.txt")


async def _sixm_plan(idea, revision):
    body = ("Coffee Stand\n\n" + f"{idea}\n" + (f"Change: {revision}\n" if revision else "")
            + "\n- The player walks to the stand and presses the key, or opens the page.\n"
              "- The server checks the distance and takes the money before it gives the coffee.\n\n"
              "Resource id: forge.coffee\n"
              "Files: resource.toml, config.toml, main.lua, test.lua, ui/coffee/index.html\n"
              "Commands: forge-coffee buys a coffee\nConfig: price = 500, cooldown_s = 30\n"
              "Permissions: commands.register, economy.admin")
    async for chunk in _type(body):
        yield "chunk", chunk
    yield "done", {"prompt": body, "platform": "gta6-sixm", "model": "claude-sonnet-4-6",
                   "usage": {"output_tokens": 120}}


async def _sixm_files(model, description, update=False):
    with open(_SIXM_ANSWER, encoding="utf-8") as fh:
        raw = fh.read()
    if os.getenv("FAKE_VARIANT") == "sixm_broken":      # a FiveM call the correction can't fix: refunded
        raw = raw.replace("local serial = 0", "CreateThread(function() end)\nlocal serial = 0")
    words = len(raw.split(" "))
    async for chunk in _type(raw, BUILD_SECONDS / words if BUILD_SECONDS else 0.002):
        yield "chunk", chunk
    yield "committed", None
    await asyncio.sleep(CHECK_SECONDS)
    with ai_generator._prompt_profile("SixM", False, platform=ai_generator.PlatformRequest("gta6-sixm", description)):
        yield "done", await ai_generator._finish_script([], raw, False, {"output_tokens": 900}, "SixM", description,
                                                        model, update=update)


async def fake_plan(idea, framework, previous_plan=None, revision=None, classify_from=None, images=None,
                    recent_looks=(), platform=None):
    if platform:
        async for event in _sixm_plan(idea, revision):
            yield event
        return
    body = (f"Build a {framework} FiveM resource: {idea}.\n\n"
            + (f"Change requested: {revision}\n\n" if revision else "")
            + "- Stations: harvest → process → pack\n- Global cooldown between batches\n"
              "- Police alert on processing\n- All values in config.lua\n"
            + _look(images) + "\n"
              "Files: fxmanifest.lua, config.lua, client.lua, server.lua\n"
              "Events: lab:process (client -> server), lab:alert (server -> client)\n"
              "Config options: Config.Cooldown = 300, Config.AlertChance = 20\n"
              "Dependencies: qb-core, ox_lib\n\n"
              "Output every file with a === filename.ext === delimiter line above it.\n"
              "fxmanifest.lua must declare game 'gta5' (never 'gtav').\n"
              "No markdown code fences anywhere in the output.")
    async for chunk in _type(body):
        yield "chunk", chunk
    yield "done", {"prompt": _stored(body, idea, framework, previous_plan, revision, classify_from, images),
                   "model": "claude-sonnet-4-6", "usage": {"output_tokens": 120}}


async def fake_plan_target_fallback(idea, framework, previous_plan=None, revision=None, classify_from=None,
                                    images=None, recent_looks=(), platform=None):
    """A plan the way the real planner writes it: the framework on its first
    line, one interaction method picked at runtime (UNIVERSAL_RULES)."""
    body = (f"Framework: {framework}. A pawn shop: {idea}.\n"
            + (f"Change requested: {revision}\n" if revision else "")
            + "- Interaction: ox_target when it is started, else qb-target, else ox_lib's lib.showTextUI "
              "with E, detected at runtime.\n"
              "- The server checks the player is within 3.0 m of the counter before paying.\n"
              "- All values in config.lua\n"
            + _look(images) + "\n"
              "Files: fxmanifest.lua, config.lua, client.lua, server.lua\n"
              "Events: pawn:sell (client -> server)\n"
              "Config options: Config.Distance = 3.0\n"
              "Dependencies: ox_lib, oxmysql\n\n"
              "Output every file with a === filename.ext === delimiter line above it.\n"
              "fxmanifest.lua must declare game 'gta5' (never 'gtav').\n"
              "No markdown code fences anywhere in the output.")
    async for chunk in _type(body):
        yield "chunk", chunk
    yield "done", {"prompt": _stored(body, idea, framework, previous_plan, revision, classify_from, images),
                   "model": "claude-sonnet-4-6", "usage": {"output_tokens": 120}}


_RESOURCE_EXTENSIONS = (".lua", ".js", ".html", ".htm", ".css", ".json", ".sql", ".md", ".cfg")


def _resource_files(path: str) -> "list[tuple[str, str]]":
    """Every code file of a resource folder or zip (FAKE_NUI_DIR), named from
    the resource's root: a zip's wrapper folder is taken off."""
    import zipfile
    found: "list[tuple[str, str]]" = []
    if os.path.isfile(path) and path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if not name.endswith("/") and name.lower().endswith(_RESOURCE_EXTENSIONS):
                    found.append((name, z.read(name).decode("utf-8", "replace")))
    else:
        for base, _dirs, names in os.walk(path):
            for n in sorted(names):
                if n.lower().endswith(_RESOURCE_EXTENSIONS):
                    full = os.path.join(base, n)
                    with open(full, encoding="utf-8", errors="replace") as fh:
                        found.append((os.path.relpath(full, path).replace(os.sep, "/"), fh.read()))
    root = os.path.commonprefix([n for n, _ in found])
    root = root[:root.rfind("/") + 1] if not any(n == "fxmanifest.lua" for n, _ in found) else ""
    files = sorted(((n[len(root):], c) for n, c in found), key=lambda f: (f[0] != "fxmanifest.lua", f[0]))
    if not any(n == "fxmanifest.lua" for n, _ in files):
        sys.exit(f"FAKE_NUI_DIR={path}: no fxmanifest.lua at the resource's root")
    return files


BUILD_SECONDS = float(os.getenv("FAKE_BUILD_SECONDS", "0"))
CHECK_SECONDS = float(os.getenv("FAKE_CHECK_SECONDS", "0"))
UI_SECONDS = float(os.getenv("FAKE_UI_SECONDS", "0"))
HANDLING_SECONDS = float(os.getenv("FAKE_HANDLING_SECONDS", "0"))

if os.getenv("FAKE_VARIANT") == "insecure":
    FILES[2] = ("server.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n\n"
                "RegisterNetEvent('lab:process', function(amount)\n"
                "    local Player = QBCore.Functions.GetPlayer(source)\n"
                "    Player.Functions.AddMoney('cash', amount, 'lab')\n"
                "end)\n")
elif os.getenv("FAKE_VARIANT") == "nui" and os.getenv("FAKE_NUI_DIR"):
    FILES[:] = _resource_files(os.getenv("FAKE_NUI_DIR"))
elif os.getenv("FAKE_VARIANT") == "nui":
    _SHOP = os.path.join(os.path.dirname(__file__), "fixtures", "ui", "corner-shop")
    FILES[:] = [(name, open(os.path.join(_SHOP, name)).read())
                for name in ("fxmanifest.lua", "config.lua", "client.lua", "html/index.html", "html/style.css",
                             "html/script.js")]
elif os.getenv("FAKE_VARIANT") == "transfer":
    # A correct give-cash resource in shapes the verifier once got wrong: a
    # call-form manifest (esx_core's style), CfxLua `?[` safe indexing, and a
    # player-funded transfer behind a balance check — all should pass clean.
    FILES[0] = ("fxmanifest.lua", 'fx_version("cerulean")\ngame("gta5")\n\n'
                'client_scripts({ "client.lua" })\nserver_scripts({ "server.lua" })\n'
                'dependencies({ "qb-core" })\n')
    FILES[1] = ("client.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n\n"
                "RegisterCommand('givecash', function(_, args)\n"
                "    local amount = tonumber(args?[2])\n"
                "    TriggerServerEvent('lab:giveCash', tonumber(args?[1]), amount)\n"
                "end)\n")
    FILES[2] = ("server.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n\n"
                "RegisterNetEvent('lab:giveCash', function(targetId, amount)\n"
                "    local src = source\n"
                "    local Player = QBCore.Functions.GetPlayer(src)\n"
                "    local Target = QBCore.Functions.GetPlayer(tonumber(targetId))\n"
                "    amount = tonumber(amount)\n"
                "    if not Player or not Target or not amount or amount <= 0 then return end\n"
                "    local targetPed = GetPlayerPed(Target.PlayerData.source)\n"
                "    if #(GetEntityCoords(GetPlayerPed(src)) - GetEntityCoords(targetPed)) > 3.0 then return end\n"
                "    if Player.PlayerData.money.cash < amount then return end\n"
                "    Player.Functions.RemoveMoney('cash', amount, 'give-cash')\n"
                "    Target.Functions.AddMoney('cash', amount, 'give-cash')\n"
                "end)\n")


_LANGUAGES = {"lua": "lua", "html": "html", "css": "css", "js": "javascript"}


CUT_OFF = os.getenv("FAKE_VARIANT") == "cut_off"
REFUSED_ONCE = os.getenv("FAKE_VARIANT") == "refused_once"


async def _fake_files(model, title, images=None, own_words="", plan_edits=(), update=False, whole=True,
                      extra=None):
    """The canned resource, written and checked. `whole`: it runs as one
    generation, which FAKE_VARIANT=cut_off cuts off; a build in parts and a
    core first version are delivered. `extra`: more fields for the result."""
    words = sum(len(c.split(" ")) for _, c in FILES)
    # A resource from FAKE_NUI_DIR (hud2 is ~30 000 words) is written at once
    # unless FAKE_BUILD_SECONDS asks for a pace.
    delay = max(0.02, BUILD_SECONDS / words) if BUILD_SECONDS else (0 if os.getenv("FAKE_NUI_DIR") else 0.02)
    if images:
        # A build sent screenshots lists the names it reads in them first.
        yield "chunk", f"SCREENSHOT NAMES: {'; '.join(SCREENSHOT_NAMES) or 'none'}\n\n"
    if REFUSED_ONCE:
        # The first attempt: a file started, then refused. It is sent once more.
        yield "chunk", "=== fxmanifest.lua ===\n"
        yield "file_start", {"name": "fxmanifest.lua", "index": 1, "total": None}
        async for chunk in _type("fx_version 'cerulean' -- THE REFUSED ATTEMPT, NEVER PART OF THE RESULT\n", 0.05):
            yield "chunk", chunk
        await asyncio.sleep(1.0)
        yield "restart", None
    for i, (name, content) in enumerate(FILES, start=1):
        yield "chunk", f"=== {name} ===\n"
        yield "file_start", {"name": name, "index": i, "total": len(FILES)}
        async for chunk in _type(content, delay):
            yield "chunk", chunk
    yield "committed", None  # the code is written; the checks finish even if the client leaves
    await asyncio.sleep(CHECK_SECONDS)
    if CUT_OFF and model and whole:
        raise ai_generator.UnusableOutputError(ai_generator.too_big_to_write(model, update),
                                               usage={"output_tokens": model_max_tokens(model)}, model=model,
                                               category="truncated")
    files = [{"name": n, "language": _LANGUAGES.get(n.rsplit(".", 1)[-1], "lua"), "content": c} for n, c in FILES]
    copied = ai_generator.copied_screenshot_names(files, SCREENSHOT_NAMES, own_words, plan_edits) if images else []
    if copied:
        raise ai_generator.UnusableOutputError(ai_generator.failed_validation(copied),
                                               usage={"output_tokens": 900}, model=model)
    # The real verification pipeline, as a real build would run it (no model call).
    report = verify_pipeline.finalize(await verify_pipeline.verify(files, "QBCore", [], title))
    yield "done", {"title": title, "framework": "QBCore",
                   "files": ai_generator._with_readme(files, "QBCore", title, "", report),
                   "truncated": False, "validated": True, "validation_errors": [],
                   "verification": report,
                   "model": model, "usage": {"output_tokens": 900}, **(extra or {})}


async def fake_build(description, framework, features="", model=None, images=None, own_words="", plan_edits=(),
                     core=False, cap_usd=None, recent_looks=(), platform=None):
    if platform:
        async for event in _sixm_files(model, description):
            yield event
        return
    # The title the real build gives it (a plan's type and framework lines are no title).
    extra = {"core": True, "left_out": "the boss menu; the delivery missions"} if core else None
    async for event in _fake_files(model, script_title(description), images, own_words, plan_edits,
                                   whole=not core, extra=extra):
        yield event


async def fake_edit(files, plan, framework, model=None, images=None, own_words="", plan_edits=(), cap_usd=None,
                    platform=None):
    if platform:
        async for event in _sixm_files(model, plan, update=True):
            yield event
        return
    # As stream_edit_script: titled from the spec like a build (so an update keeps
    # its README heading and resources/ folder), and a name already in the
    # resource being updated is not a copy.
    async for event in _fake_files(model, script_title(plan), images,
                                   f"{own_words}\n{ai_generator.resource_blocks(files)}", plan_edits,
                                   update=True):
        yield event


async def fake_parts(description, framework, *, model=None, credits=None, files=None, images=None, own_words="",
                     plan_edits=(), recent_looks=()):
    # As stream_build_in_parts: the same files, announced one by one, delivered.
    if files:
        own_words = f"{own_words}\n{ai_generator.resource_blocks(files)}"
    async for event in _fake_files(model, script_title(description), images, own_words, plan_edits,
                                   update=bool(files), whole=False,
                                   extra={"parts": len(FILES), "left_out": ""}):
        yield event


async def fake_convert(code, from_framework, to_framework, model=None, note="", credits=None, in_parts=False, cap_usd=None):
    async for event in _fake_files(model, f"{from_framework} → {to_framework}"):
        yield event


# Fix my script runs the real fixer — its prompt, the edits, the checks, the one
# retry, the charge — with ModelStandIn as the model: it adds a comment under the
# first line of the first code file it can comment. FAKE_FIX=none answers with a
# diagnosis and no edit (the real "nothing to change" refusal, refunded).
_FIX_COMMENTS = {"lua": "-- {}", "js": "// {}", "css": "/* {} */", "html": "<!-- {} -->", "htm": "<!-- {} -->"}
_FIX_NOTE = "RP Forge stand-in fixer: no model was called"
_FILE_HEADER_RE = re.compile(r"^=== (.+) ===$", re.MULTILINE)


def _fix_answer(request: str) -> str:
    code = request.split("The resource's code", 1)[-1]
    headers = list(_FILE_HEADER_RE.finditer(code))
    files = [(h.group(1), code[h.end() + 1:(headers[i + 1].start() if i + 1 < len(headers) else len(code))])
             for i, h in enumerate(headers)]
    files.sort(key=lambda f: not f[0].endswith(".lua"))
    wrong = "WHAT WAS WRONG\n- The stand-in model read the error; it cannot tell what causes it.\n"
    for name, content in files:
        comment = _FIX_COMMENTS.get(name.rsplit(".", 1)[-1].lower())
        line = next((line for line in content.split("\n") if line.strip()), None)
        if os.getenv("FAKE_FIX") == "none" or comment is None or line is None:
            continue
        return (f"{wrong}\nWHAT I CHANGED\n- {name}: added a comment under its first line.\n\n"
                f"=== {name} ===\n<<<<<<< SEARCH\n{line}\n=======\n{line}\n{comment.format(_FIX_NOTE)}\n"
                ">>>>>>> REPLACE\n")
    return wrong


def _ui_edit_answer(request: str) -> str:
    """Outline every picked element in green: rules after the last line of the
    first stylesheet the request carries (else a <style> before </head>)."""
    head = request.split("The files you may edit", 1)[0]
    # One section per pinned element ("Element 1:" …), or the whole head for one.
    sections = re.split(r"^Element \d+:$", head, flags=re.MULTILINE)[1:] or [head]
    rules, picked = [], []
    for section in sections:
        def field(name):
            m = re.search(rf"^- {name}: (.+)$", section, re.MULTILINE)
            return m.group(1).strip() if m else ""
        selector = (f".{field('classes').split()[0]}" if field("classes") else f"#{field('id')}" if field("id")
                    else field("tag") or "body")
        blocks = re.findall(r"<<<\n(.*?)\n>>>", section, re.DOTALL)   # its HTML, then what to change
        wish = re.sub(r"[^\w .,!?'-]", " ", blocks[1] if len(blocks) > 1 else "")[:80].strip()
        rules.append(f"{selector} {{ outline: 3px solid #22c55e; background: #14532d; }} /* RP Forge stand-in: {wish} */")
        picked.append(selector)
    rule = "\n".join(rules)
    what = ", ".join(picked)
    if os.getenv("FAKE_UI") == "fail":
        return f"WHAT I CHANGED\n- nothing that matches\n\n=== html/style.css ===\n<<<<<<< SEARCH\n.no-such-rule {{}}\n=======\n{rule}\n>>>>>>> REPLACE\n"
    code = request.split("The files you may edit", 1)[-1]
    headers = list(_FILE_HEADER_RE.finditer(code))
    for i, h in enumerate(headers):
        name, end = h.group(1), (headers[i + 1].start() if i + 1 < len(headers) else len(code))
        lines = [line for line in code[h.end() + 1:end].split("\n") if line.strip()]
        if name.endswith(".css") and lines:
            return (f"WHAT I CHANGED\n- {name}: outlined {what} (stand-in model).\n\n=== {name} ===\n"
                    f"<<<<<<< SEARCH\n{lines[-1]}\n=======\n{lines[-1]}\n{rule}\n>>>>>>> REPLACE\n")
    page = headers[0].group(1) if headers else "html/index.html"
    return (f"WHAT I CHANGED\n- {page}: outlined {what} (stand-in model).\n\n=== {page} ===\n"
            f"<<<<<<< SEARCH\n</head>\n=======\n<style>{rule}</style>\n</head>\n>>>>>>> REPLACE\n")


_STAND_IN_THEME = """
/* RP Forge stand-in redesign (no model was called) */
body { font-family: 'Bahnschrift', 'Segoe UI', sans-serif; filter: hue-rotate(160deg) saturate(1.5); }
* { border-radius: 0 !important; }
"""


def _ui_redesign_answer(request: str) -> str:
    code = request.split("The NUI files to rewrite", 1)[-1]
    headers = list(_FILE_HEADER_RE.finditer(code))
    blocks = []
    for i, h in enumerate(headers):
        name, end = h.group(1), (headers[i + 1].start() if i + 1 < len(headers) else len(code))
        content = code[h.end() + 1:end].rstrip("\n") + "\n"
        blocks.append(f"=== {name} ===\n{content}{_STAND_IN_THEME if name.endswith('.css') else ''}")
    return "\n".join(blocks)


def _ui_restyle_answer(request: str) -> str:
    """A big UI's new design: the stand-in theme after the last line of the
    first stylesheet, as a SEARCH/REPLACE edit."""
    code = request.split("The NUI files you may edit", 1)[-1]
    headers = list(_FILE_HEADER_RE.finditer(code))
    for i, h in enumerate(headers):
        name, end = h.group(1), (headers[i + 1].start() if i + 1 < len(headers) else len(code))
        lines = [line for line in code[h.end() + 1:end].split("\n") if line.strip()]
        if name.endswith(".css") and lines:
            return (f"WHAT I CHANGED\n- {name}: a stand-in theme (no model was called).\n\n=== {name} ===\n"
                    f"<<<<<<< SEARCH\n{lines[-1]}\n=======\n{lines[-1]}\n{_STAND_IN_THEME.strip()}\n>>>>>>> REPLACE\n")
    return "WHAT I CHANGED\n- nothing: the page has no stylesheet\n"


def _handling_answer(request: str) -> str:
    """A stand-in tune, read off the request's "Current values": a tenth more
    drive force and brake force, more steering lock and a lower centre of
    mass. FAKE_HANDLING=bad answers with no JSON (the one retry, then the
    refund), =none with no changes (the "nothing to change" refusal), =wild
    with a value far outside its range, sliding grip above peak grip and a
    field the tuner never edits (the page's "held to" and "not used" lists)."""
    mode = os.getenv("FAKE_HANDLING")
    if mode == "bad":
        return "The stand-in model has no opinion on this car."
    if mode == "none":
        return json.dumps({"changes": [], "notes": ["Stand-in answer: nothing to change."]})
    values = {key: float(value) for key, value in re.findall(r"^([A-Za-z][\w.]*) = (-?[\d.]+)$", request, re.MULTILINE)}
    changes = []

    def change(key, new, reason):
        if key in values:
            changes.append({"field": key, "old": values[key], "new": round(new, 4), "reason": reason})

    change("fInitialDriveForce", values.get("fInitialDriveForce", 0) * 1.1, "More pull out of slow corners.")
    change("fBrakeForce", values.get("fBrakeForce", 0) * 1.1, "Shorter stops to match the extra power.")
    change("fSteeringLock", values.get("fSteeringLock", 0) + 2, "Turns in a little tighter.")
    change("vecCentreOfMassOffset.z", values.get("vecCentreOfMassOffset.z", 0) - 0.03, "Less body roll in corners.")
    target = re.search(r"fInitialDriveMaxFlatVel near ([\d.]+)", request)
    if target:
        change("fInitialDriveMaxFlatVel", float(target.group(1)), "Geared for the top speed asked for, approx.")
    if mode == "wild":
        change("fHandBrakeForce", 40, "A very strong handbrake.")
        change("fTractionCurveMin", values.get("fTractionCurveMax", 2) + 0.5, "Forgiving once it slides.")
        changes.append({"field": "strHandlingFlags", "old": 0, "new": 20000, "reason": "Flags."})
    return json.dumps({"changes": changes, "notes": ["Stand-in answer: no model was called."]})


_ANSWERS = {
    "# RP Forge script fixer": _fix_answer,
    "You edit the NUI page of a FiveM resource": _ui_edit_answer,
    "You redesign the NUI page of a FiveM resource": _ui_redesign_answer,
    "You restyle the NUI page of a FiveM resource": _ui_restyle_answer,
    "You tune one vehicle of a GTA V / FiveM handling.meta file": _handling_answer,
}


class ModelStandIn:
    """The Anthropic client as the fixer, the UI Preview and the Handling
    Tuner use it. It answers a fix request, an element edit, a new design and
    a handling tune, and nothing else, so no other call in this process can
    reach a model."""

    def __init__(self):
        class Messages:
            def stream(self, **kwargs):
                system = "".join(block["text"] for block in kwargs.get("system") or [])
                answer_for = next((fn for start, fn in _ANSWERS.items() if system.startswith(start)), None)
                if answer_for is None:
                    raise RuntimeError("only Fix my script, the UI Preview and the Handling Tuner have a model "
                                       "stand-in on this server")
                request = kwargs["messages"][0]["content"]
                answer = answer_for(request)
                return FakeMessageStream(answer.splitlines(keepends=True),
                                         usage={"input_tokens": (len(system) + len(request)) // 4,
                                                "output_tokens": len(answer) // 3})

        self.messages = Messages()


# The run that set it (a fix: each paid stream runs in its own task) gets
# ModelStandIn; every other caller keeps the client it would have had. Kept on
# ai_generator so importing this file twice (as __main__ and by a test) wraps once.
if not hasattr(ai_generator, "model_stand_in"):
    ai_generator.model_stand_in = ContextVar("model_stand_in", default=None)
    _real_client = ai_generator._get_anthropic_client
    ai_generator._get_anthropic_client = lambda: ai_generator.model_stand_in.get() or _real_client()


async def fake_fix(files, error_text, note, framework, *, model, tier, credits, other_files=(),
                   detected_reason="", source_name="", name_prefix="", cap_usd=None):
    ai_generator.model_stand_in.set(ModelStandIn())
    async for event in ai_generator.stream_fix_script(
            files, error_text, note, framework, model=model, tier=tier, credits=credits, other_files=other_files,
            detected_reason=detected_reason, source_name=source_name, name_prefix=name_prefix,
            cap_usd=cap_usd):
        yield event


async def _timed_ui_job(events):
    """FAKE_UI_SECONDS stretches a UI job's model call (leaving then cancels
    it), FAKE_CHECK_SECONDS the checks after it (leaving no longer does)."""
    ai_generator.model_stand_in.set(ModelStandIn())
    await asyncio.sleep(UI_SECONDS)
    async for event in events:
        yield event
        if event[0] == "committed":
            await asyncio.sleep(CHECK_SECONDS)


async def fake_ui_edit(files, targets, instruction, framework, *, title=""):
    async for event in _timed_ui_job(ai_generator.stream_ui_edit(files, targets, instruction, framework, title=title)):
        yield event


async def fake_ui_redesign(files, note, framework, *, title="", look=None):
    async for event in _timed_ui_job(ai_generator.stream_ui_redesign(files, note, framework, title=title, look=look)):
        yield event


async def fake_ui_restyle(files, note, framework, *, title="", look=None):
    async for event in _timed_ui_job(ai_generator.stream_ui_restyle(files, note, framework, title=title, look=look)):
        yield event


async def fake_tune_handling(doc, item, request, *, file_name="handling.meta"):
    """The real tuner — its prompt, the plan, the edit, the check, the charge
    — on ModelStandIn. FAKE_HANDLING_SECONDS stretches the model call (leaving
    then cancels the tune, uncharged)."""
    ai_generator.model_stand_in.set(ModelStandIn())
    await asyncio.sleep(HANDLING_SECONDS)
    async for event in ai_generator.stream_tune_handling(doc, item, request, file_name=file_name):
        yield event


def fakes():
    """main's model streams → their stand-ins (what __main__ installs)."""
    return {
        "stream_tune_handling": fake_tune_handling,
        "stream_ui_edit": fake_ui_edit,
        "stream_ui_redesign": fake_ui_redesign,
        "stream_ui_restyle": fake_ui_restyle,
        "stream_expand_script_prompt": (fake_plan_target_fallback if os.getenv("FAKE_VARIANT") == "target_fallback"
                                        else fake_plan),
        "stream_generate_script": fake_build,
        "stream_edit_script": fake_edit,
        "stream_build_in_parts": fake_parts,
        "stream_convert_script": fake_convert,
        "stream_fix_script": fake_fix,
        "write_questions": fake_write_questions,
    }


def seed_account():
    if not DATABASE_URL.startswith("sqlite"):
        sys.exit("Refusing to run: DATABASE_URL is not SQLite (never point this at production).")
    create_tables()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == EMAIL).first()
        if user is None:
            user = User(email=EMAIL, password_hash=hash_password(PASSWORD), credits=100,
                        generations_used=0, email_verified=True)
            db.add(user)
        else:
            user.password_hash = hash_password(PASSWORD)
            user.credits = 100
            user.email_verified = True
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8000
    seed_account()
    for name, stand_in in fakes().items():
        setattr(main, name, stand_in)
    # The real key in backend/.env is never used: every Claude call this server
    # makes goes to the stand-in, which refuses all but a fix and the UI Preview's jobs.
    ai_generator._anthropic_client = ModelStandIn()
    print(f"Fake-AI backend on http://localhost:{port} — log in as {EMAIL} / {PASSWORD}")
    # As production starts it (render.yaml): open responses get this long after
    # SIGTERM, then the app's own shutdown drains its jobs (JOB_DRAIN_SECONDS).
    uvicorn.run(main.app, host="127.0.0.1", port=port,
                timeout_graceful_shutdown=int(os.getenv("FAKE_GRACEFUL_SECONDS", "200")))
