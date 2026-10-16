import os
"""Promo-capture wrapper around backend/tests/manual_run_fake_chat_server.py.

Same fake-AI backend, but the build streams the real generated bank-heist
resource (generated/rpf_bankheist, 9 files) and the plan reads like a real
planner's plan, so the recorded UI shows what a real run shows. Never touches
Anthropic: every model stream is a stand-in.
"""
import asyncio, os, sys
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "backend"))
sys.path.insert(0, os.path.join(REPO, "backend", "tests"))
os.chdir(os.path.join(REPO, "backend"))

import manual_run_fake_chat_server as fake  # noqa: E402
fake.EMAIL = os.getenv("DEMO_EMAIL", "owner@nightcity.gg")
import ai_generator, main, verify_pipeline  # noqa: E402
from resource_name import script_title  # noqa: E402

ORDER = ["fxmanifest.lua", "config.lua", "client.lua", "server.lua", "html/index.html",
         "html/style.css", "html/script.js", "sql/install.sql"]
RES = os.getenv("DEMO_RES", "rpf_mdt")
SRC = os.path.join(REPO, "generated", RES)
FILES = [(n, open(os.path.join(SRC, n), encoding="utf-8").read()) for n in ORDER]
LANG = {"lua": "lua", "html": "html", "css": "css", "js": "javascript", "sql": "sql", "json": "json", "md": "markdown"}
SPEED = float(os.getenv("DEMO_WPS", "130"))  # words per second while "writing"

PLAN = """Framework: QBCore. A bank heist at the city vault with a thermite door and a hacking minigame.

- Start: a crew member uses a thermite item on the vault door (ox_target when it is started, else qb-target).
- Minigame: a NUI grid hack — trace a path through the circuit before the timer runs out, 3 attempts.
- Police: at least 4 officers on duty to start; dispatch alert with the vault's location when the door burns.
- Payout: server-side, paid once per heist, only to players inside the vault (distance checked).
- Cooldown: global cooldown between heists, stored on the server.
- All values in config.lua.

Look & feel: NEON ESPORTS — dark glass panel, cyan grid, orange accents, Bahnschrift.

Files: fxmanifest.lua, config.lua, client.lua, server.lua, html/index.html, html/style.css, html/script.js, sql/install.sql
Events: rpf_bankheist:server:start, rpf_bankheist:client:openHack, rpf_bankheist:server:hackResult, rpf_bankheist:server:loot
Config options: Config.MinPolice = 4, Config.Cooldown = 3600, Config.HackTime = 45, Config.Payout = {min = 15000, max = 40000}
Dependencies: qb-core, ox_lib, oxmysql
"""


PLAN_MDT = """Framework: QBCore. A police MDT (mobile data terminal) opened with /mdt, for the police job only.

- Access: job 'police' and a minimum grade from config.lua, checked on the server.
- Citizens: search by name or citizen ID: licences, criminal record and registered vehicles.
- Vehicles: plate lookup with the owner and flags such as stolen.
- Reports: file incident reports with a title and description; list the latest ones.
- Warrants: list active warrants; serving one needs a higher grade.
- Every search and write is validated on the server (job, grade, input length, row limits).

Look & feel: tactical dark panel, sidebar tabs, cyan accents, Bahnschrift.

Files: fxmanifest.lua, config.lua, client.lua, server.lua, html/index.html, html/style.css, html/script.js, sql/install.sql
Events: mdt:canOpen, mdt:searchCitizens, mdt:searchVehicle, mdt:createReport, mdt:listReports, mdt:listWarrants, mdt:serveWarrant
Config options: Config.Command = 'mdt', Config.Job = 'police', Config.MinRank = 0, Config.WarrantRank = 2, Config.SearchLimit = 25
Dependencies: qb-core, ox_lib, oxmysql
"""


async def demo_plan(idea, framework, previous_plan=None, revision=None, classify_from=None, images=None):
    body = (PLAN_MDT if RES == "rpf_mdt" else PLAN) + ("\nChange requested: " + revision + "\n" if revision else "")
    async for chunk in fake._type(body, float(os.getenv("DEMO_PLAN_DELAY", "0.024"))):
        yield "chunk", chunk
    yield "done", {"prompt": fake._stored(body, idea, framework, previous_plan, revision, classify_from, images),
                   "model": "claude-sonnet-4-6", "usage": {"output_tokens": 420}}


async def _files(model, title, framework="QBCore"):
    delay = 1.0 / SPEED
    for i, (name, content) in enumerate(FILES, start=1):
        yield "chunk", f"=== {name} ===\n"
        yield "file_start", {"name": name, "index": i, "total": len(FILES)}
        # stream line by line so the code panel scrolls like a real build
        for line in content.split("\n"):
            await asyncio.sleep(delay * max(1, len(line.split())))
            yield "chunk", line + "\n"
    yield "committed", None
    await asyncio.sleep(float(os.getenv("DEMO_CHECK_SECONDS", "2.5")))
    files = [{"name": n, "language": LANG.get(n.rsplit(".", 1)[-1], "lua"), "content": c} for n, c in FILES]
    report = verify_pipeline.finalize(await verify_pipeline.verify(files, framework, [], title))
    yield "done", {"title": title, "framework": framework,
                   "files": ai_generator._with_readme(files, framework, title, "", report),
                   "truncated": False, "validated": True, "validation_errors": [],
                   "verification": report, "model": model, "usage": {"output_tokens": 9000}}


CONVERT_SRC = os.path.join(REPO, "generated", "rpf_bankheist_esx")
CONVERT_FILES = [(n, open(os.path.join(CONVERT_SRC, n), encoding="utf-8").read()) for n in ORDER
                 if os.path.exists(os.path.join(CONVERT_SRC, n))]


async def demo_convert(code, from_framework, to_framework, model=None, note=""):
    global FILES
    saved = FILES
    FILES = CONVERT_FILES
    try:
        async for event in _files(model, f"{from_framework} \u2192 {to_framework}", framework=to_framework):
            yield event
    finally:
        FILES = saved


async def demo_build(description, framework, features="", model=None, images=None, own_words="", plan_edits=()):
    async for event in _files(model, script_title(description)):
        yield event


async def demo_edit(files, plan, framework, model=None, images=None, own_words="", plan_edits=()):
    async for event in _files(model, script_title(plan)):
        yield event


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8010"))
    fake.seed_account()
    from models import SessionLocal, User
    db = SessionLocal(); u = db.query(User).filter(User.email == fake.EMAIL).first(); u.credits = int(os.getenv("DEMO_CREDITS", "24")); db.commit(); db.close()
    stand_ins = fake.fakes()
    stand_ins.update({"stream_expand_script_prompt": demo_plan, "stream_generate_script": demo_build,
                      "stream_edit_script": demo_edit,
                      "stream_convert_script": demo_convert})
    for name, fn in stand_ins.items():
        setattr(main, name, fn)
    ai_generator._anthropic_client = fake.ModelStandIn()
    print(f"demo backend on :{port} — {fake.EMAIL} / {fake.PASSWORD}", flush=True)
    uvicorn.run(main.app, host="127.0.0.1", port=port, log_level="warning")
