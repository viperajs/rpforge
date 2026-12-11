"""UI Preview (2026-10-26): what the preview reads from a resource
(nui_preview), the element edit and new-design pipelines
(ai_generator.stream_ui_edit / stream_ui_redesign), the versions
(ui_versions) and the endpoints that charge for them
(/generations/{id}/ui, /ui/edit, /ui/redesign, /ui/undo).

The Anthropic client is faked — nothing here calls the API.

Run directly:  python3 tests/test_ui_preview.py
"""
import asyncio
import json
import os
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import inspect as sa_inspect

import admin_metrics
import ai_generator
import main
import model_tiers
import nui_lua
import nui_preview
import nui_samples
import rate_limit
import ui_versions
from admin_session import trust_admin_session
from auth import get_current_user
from models import ChatMessage, Conversation, CreditHold, Generation, GenerationVersion, User, get_db
from pricing import COST_FLOOR_PER_CREDIT
from test_fix_chat import FakeClient, FakeStream, make_session, parse_sse, response
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ui" / "corner-shop"
_LANGUAGES = {"lua": "lua", "html": "html", "css": "css", "js": "javascript"}


def _read(name):
    return (FIXTURE / name).read_text()


CLIENT, HTML, CSS, JS = _read("client.lua"), _read("html/index.html"), _read("html/style.css"), _read("html/script.js")


def resource():
    """A QBCore shop with a NUI page: the Lua opens it with action 'open'
    (Config.Title, Config.Items and a run-time cash value) and closes it with
    'close'; the page posts 'buy' and 'close'."""
    return [{"name": name, "language": _LANGUAGES[name.rsplit(".", 1)[-1]], "content": _read(name)}
            for name in ("fxmanifest.lua", "config.lua", "client.lua", "html/index.html", "html/style.css",
                         "html/script.js")]


CLOSE_BUTTON = {"selector": "#app > button.btn.close-btn", "tag": "button", "id": None,
                "classes": ["btn", "close-btn"], "text": "Close",
                "html": '<button class="btn close-btn">Close</button>', "file": "html/index.html"}

GOOD_EDIT = """WHAT I CHANGED
- html/style.css: the close button is red.

=== html/style.css ===
<<<<<<< SEARCH
.close-btn { background: #000; color: #fff; }
=======
.close-btn { background: #c0392b; color: #fff; }
>>>>>>> REPLACE
"""
TITLE = {"selector": "#app > h1.title", "tag": "h1", "id": None, "classes": ["title"], "text": "Corner Shop",
         "html": '<h1 class="title">Corner Shop</h1>', "file": "html/index.html"}
# Two pins in one answer: the close button and the title.
TWO_PIN_EDIT = """WHAT I CHANGED
- html/style.css: the title is bigger and the close button is red.

=== html/style.css ===
<<<<<<< SEARCH
.title { font-size: 2vh; }
=======
.title { font-size: 3vh; }
>>>>>>> REPLACE
<<<<<<< SEARCH
.close-btn { background: #000; color: #fff; }
=======
.close-btn { background: #c0392b; color: #fff; }
>>>>>>> REPLACE
"""
NO_MATCH_EDIT = GOOD_EDIT.replace(".close-btn { background: #000; color: #fff; }\n=======",
                                  ".close-btn { background: #fff; }\n=======")
NEW_FILE_EDIT = """WHAT I CHANGED
- html/red.css: a new stylesheet.

=== html/red.css ===
.close-btn { background: red; }
"""
# Drops the page's handler for the 'open' message the Lua sends.
UNWIRED_EDIT = """WHAT I CHANGED
- html/script.js: simpler message handling.

=== html/script.js ===
<<<<<<< SEARCH
    if (data.action === 'open') {
        document.querySelector('.title').textContent = data.title;
        renderItems(data.items);
        document.getElementById('app').classList.remove('hidden');
    } else if (data.action === 'close') {
=======
    if (data.action === 'close') {
>>>>>>> REPLACE
"""

NEW_CSS = """body { margin: 0; font-family: 'Rajdhani', 'Bahnschrift', sans-serif; }
.hidden { display: none; }
.shop { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); width: 40vw;
        background: #0b0f1a; border: 1px solid #00e5ff; color: #e6f7ff; }
.title { font-size: 3vh; letter-spacing: .2vh; text-transform: uppercase; }
.items { display: grid; grid-template-columns: repeat(2, 1fr); gap: 1vh; }
.item { padding: 1.5vh; background: #111a2b; cursor: pointer; }
.btn { padding: 1vh 2vh; border: 0; }
.close-btn { background: #00e5ff; color: #0b0f1a; }
"""


def redesign_answer(js=JS, css=NEW_CSS, html=HTML, extra=""):
    return (f"=== html/index.html ===\n{html}\n=== html/style.css ===\n{css}\n=== html/script.js ===\n{js}\n"
            + extra)


GOOD_REDESIGN = redesign_answer()
# The items can no longer be bought: 'buy' is never posted.
NO_BUY_JS = JS.replace("        row.addEventListener('click', () => buy(item.name));\n", "").replace(
    "function buy(name) {\n    fetch(`https://${GetParentResourceName()}/buy`, { method: 'POST', body: "
    "JSON.stringify({ item: name }) });\n}\n\n", "")
NO_BUY_REDESIGN = redesign_answer(js=NO_BUY_JS)
WRONG_CALLBACK_REDESIGN = redesign_answer(js=JS.replace("/close`", "/exit`"))
MISSING_FILE_REDESIGN = f"=== html/index.html ===\n{HTML}\n=== html/style.css ===\n{NEW_CSS}\n"
LUA_REDESIGN = GOOD_REDESIGN + "\n=== client.lua ===\nprint('hi')\n"


async def _collect(gen):
    return [event async for event in gen]


def run_job(client, gen):
    with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
        return asyncio.run(_collect(gen))


def edit(client, element=CLOSE_BUTTON, instruction="make it red", files=None):
    return run_job(client, ai_generator.stream_ui_edit(files or resource(), element, instruction, "QBCore",
                                                       title="Corner Shop"))


def redesign(client, note="", files=None):
    return run_job(client, ai_generator.stream_ui_redesign(files or resource(), note, "QBCore", title="Corner Shop"))


# ─── What the preview reads ───────────────────────────────────────────────────

def with_client_lua(code):
    return [{**f, "content": code} if f["name"] == "client.lua" else f for f in resource()]


class NuiPreviewTest(unittest.TestCase):
    def test_tables_built_from_tables_stay_small(self):
        # A few lines of Lua once took 20 s and 2 GB here, on a 512 MB server:
        # a name copied a whole table, 50 times a line. Tables are shared now
        # (as in Lua) and a payload is cut at nui_lua.MAX_PAYLOAD_NODES values.
        lines = ["a0 = {" + ",".join(["1"] * 50) + "}"]
        lines += [f"a{i} = {{" + ",".join([f"a{i - 1}"] * 50) + "}" for i in range(1, 7)]
        lines.append("SendNUIMessage({ action = 'open', big = a6 })")
        files = with_client_lua("\n".join(lines))
        started = time.perf_counter()
        (event,) = nui_preview.events(files)
        self.assertLess(time.perf_counter() - started, 5)
        self.assertEqual(event["value"], "open")
        self.assertLess(len(json.dumps(event["payload"])), nui_preview.MAX_PAYLOAD_BYTES)

    def test_a_string_doubled_over_and_over_stays_small(self):
        lines = ['s0 = "' + "x" * 100 + '"'] + [f"s{i} = s{i - 1} .. s{i - 1}" for i in range(1, 40)]
        lines.append("SendNUIMessage({ action = 'open', s = s39 })")
        (event,) = nui_preview.events(with_client_lua("\n".join(lines)))
        self.assertLessEqual(len(event["payload"]["s"]), nui_lua.MAX_STRING)

    def test_a_table_nested_past_what_json_reads_is_left_out(self):
        lines = ["a0 = { 1 }"] + [f"a{i} = {{ a{i - 1} }}" for i in range(1, 3000)]
        lines.append("SendNUIMessage({ action = 'open', deep = a2999 })")
        self.assertEqual([e["value"] for e in nui_preview.events(with_client_lua("\n".join(lines)))], ["open"])

    def test_the_page_and_its_files(self):
        files = resource()
        self.assertEqual(nui_preview.page_name(files), "html/index.html")
        self.assertEqual(nui_preview.nui_files(files), ["html/index.html", "html/script.js", "html/style.css"])

    def test_a_js_client_script_is_not_part_of_the_page(self):
        files = resource() + [{"name": "html/client.js", "content": "RegisterNuiCallback('x', () => {})"}]
        files[0] = {**files[0], "content": files[0]["content"].replace("client_script 'client.lua'",
                                                            "client_scripts { 'client.lua', 'html/client.js' }")}
        self.assertNotIn("html/client.js", nui_preview.nui_files(files))

    def test_page_references(self):
        self.assertEqual(nui_preview.local_path("style.css", "html"), "html/style.css")
        self.assertEqual(nui_preview.local_path("./js/app.js?v=2", "html"), "html/js/app.js")
        self.assertEqual(nui_preview.local_path("nui://corner_shop/html/a.js", "html/x"), "html/a.js")
        self.assertEqual(nui_preview.local_path("https://cfx-nui-corner_shop/html/a.css", ""), "html/a.css")
        self.assertEqual(nui_preview.local_path("/html/a.css", "html"), "html/a.css")
        self.assertIsNone(nui_preview.local_path("https://code.jquery.com/jquery.min.js", "html"))
        self.assertIsNone(nui_preview.local_path("//fonts.googleapis.com/css", "html"))
        self.assertIsNone(nui_preview.local_path("../../secret.lua", "html"))
        self.assertIsNone(nui_preview.local_path("data:text/css,a", "html"))

    def test_no_page_without_html(self):
        files = [f for f in resource() if not f["name"].endswith(".html")]
        self.assertIsNone(nui_preview.page_name(files))
        self.assertEqual(nui_preview.nui_files(files), [])

    def test_events_carry_literal_and_config_fields(self):
        events = nui_preview.events(resource())
        # Played in this order (2026-11-23): the screen, then the closer — which is never sent by itself.
        self.assertEqual([(e["key"], e["value"]) for e in events], [("action", "open"), ("action", "close")])
        open_, close = events
        self.assertEqual((open_["role"], close["role"]), ("screen", "close"))
        self.assertFalse(close["opens"])
        self.assertTrue(open_["opens"])
        self.assertEqual(open_["payload"]["title"], "Corner Shop")                     # Config.Title
        self.assertEqual(open_["payload"]["items"][0], {"name": "water", "label": "Water", "price": 5})
        # cash comes from a function call at run time: a sample value, said so
        self.assertEqual(open_["sample"], ["cash"])
        self.assertEqual(open_["payload"]["cash"], 1000)
        self.assertEqual((open_["file"], open_["line"]), ("client.lua", 12))

    def test_a_sample_follows_how_the_page_reads_the_field(self):
        self.assertEqual(nui_preview.sample_value("rows", "data.rows.forEach(r => r)"), [])
        self.assertEqual(nui_preview.sample_value("thing", "for (const t of data.thing) {}"), [])
        self.assertIsInstance(nui_preview.sample_value("thing", "x = data.thing.toFixed(2)"), (int, float))
        self.assertEqual(nui_preview.sample_value("health", ""), 75)
        self.assertIs(nui_preview.sample_value("visible", ""), True)
        # Readable text, never "Sample", for a name the samples know (2026-11-23).
        self.assertEqual(nui_preview.sample_value("label", ""), "Water")
        self.assertEqual(nui_preview.sample_value("street", ""), "Vinewood Blvd")

    def test_an_open_field_marks_the_event_that_shows_the_ui(self):
        files = resource()
        files[2] = {**files[2], "content": "RegisterCommand('a', function()\n"
                    "  SendNUIMessage({ type = 'ui', status = true })\nend)\n"}
        (event,) = nui_preview.events(files)
        self.assertEqual((event["key"], event["value"], event["opens"]), ("type", "ui", True))

    def test_relevant_files_for_an_element_edit(self):
        sent = [f["name"] for f in nui_preview.relevant_files(resource(), CLOSE_BUTTON)]
        self.assertEqual(sent, ["html/index.html", "html/style.css", "html/script.js"])
        title = {"selector": "h1.title", "tag": "h1", "classes": ["title"], "file": "html/index.html"}
        self.assertEqual([f["name"] for f in nui_preview.relevant_files(resource(), title)],
                         ["html/index.html", "html/script.js", "html/style.css"])
        # a stylesheet that doesn't name the element stays home — unless it is the page's only one
        lonely = {"selector": "div.nothing", "tag": "div", "classes": ["nothing"], "file": "html/index.html"}
        self.assertEqual([f["name"] for f in nui_preview.relevant_files(resource(), lonely)],
                         ["html/index.html", "html/style.css"])
        # never the Lua
        self.assertFalse(any(f["name"].endswith(".lua") for f in nui_preview.relevant_files(resource(), CLOSE_BUTTON)))

    def test_relevant_files_for_several_pins(self):
        row = {"selector": "div.items > div.item:nth-of-type(1)", "tag": "div", "classes": ["item"], "file": None}
        names = [f["name"] for f in nui_preview.relevant_files(resource(), [CLOSE_BUTTON, row])]
        self.assertEqual(names[0], "html/index.html")
        self.assertEqual(sorted(names), ["html/index.html", "html/script.js", "html/style.css"])
        self.assertEqual(len(names), len(set(names)))                       # every file once

    def test_an_element_a_script_built_brings_the_script(self):
        row = {"selector": "div.items > div.item:nth-of-type(1)", "tag": "div", "classes": ["item"], "file": None}
        names = [f["name"] for f in nui_preview.relevant_files(resource(), row)]
        self.assertIn("html/script.js", names)

    def test_too_large_is_refused(self):
        files = resource()
        files[3] = {**files[3], "content": HTML + "<!--" + "x" * 70_000 + "-->"}
        with self.assertRaises(nui_preview.TooLarge):
            nui_preview.relevant_files(files, CLOSE_BUTTON)

    def test_lua_excerpts_and_contract(self):
        text = nui_preview.lua_excerpts(resource())
        self.assertIn("--- client.lua ---", text)
        self.assertIn("SendNUIMessage({ action = 'open'", text)
        self.assertIn("RegisterNUICallback('buy'", text)
        self.assertNotIn("config.lua", text)
        self.assertEqual(nui_preview.contract(resource()), {
            "sent": {"action": ["close", "open"]}, "callbacks": ["buy", "close"], "posted": ["buy", "close"],
            "handled": {"action": ["close", "open"]}})


# ─── What Design mode plays the page (2026-11-23) ─────────────────────────────
# nui_lua follows what the client Lua really sends — payloads helpers build,
# messages made from a helper's parameters, the server's answer to a callback
# — and nui_preview.ui_messages gives each message its role (state / screen /
# close), groups the screens and orders them. Checked on the repo's own
# resources first, then one rule at a time.

REPO = Path(__file__).resolve().parents[2]
_CODE = (".lua", ".js", ".html", ".htm", ".css", ".json")


def corpus(name):
    """A resource of the repo as its code files: a folder, or a zip read in
    place (hud2 and luckybet under frontend-react/public/showcase)."""
    path = REPO / name
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/") and n.lower().endswith(_CODE)]
            root = os.path.commonprefix(names)
            root = root[:root.rfind("/") + 1]
            return [{"name": n[len(root):], "content": z.read(n).decode("utf-8")} for n in names]
    return [{"name": p.relative_to(path).as_posix(), "content": p.read_text(encoding="utf-8")}
            for p in sorted(path.rglob("*")) if p.is_file() and p.suffix.lower() in _CODE]


def event(result, value, **fields):
    found = [e for e in result["events"] if e["value"] == value
             and all(e["payload"].get(k) == v for k, v in fields.items())]
    if not found:
        raise AssertionError(f"no {value} {fields} in {[e['value'] for e in result['events']]}")
    return found[0]


def screen(result, label):
    found = [s for s in result["screens"] if s["label"] == label]
    if not found:
        raise AssertionError(f"no screen {label!r} in {[s['label'] for s in result['screens']]}")
    return [result["events"][i] for i in found[0]["events"]]


def callback(result, name):
    return next((c["response"] for c in result["callbacks"] if c["name"] == name), None)


class UiMessagesCorpusTest(unittest.TestCase):
    """The eight resources the 2026-11-23 report was checked on."""

    def test_hud2_opens_on_the_whole_hud_and_its_menus_are_screens(self):
        r = nui_preview.ui_messages(corpus("frontend-react/public/showcase/hud2.zip"))
        update = event(r, "update")
        self.assertEqual(update["role"], "state")
        for field in ("health", "armor"):
            self.assertIsInstance(update["payload"][field], (int, float))
            self.assertGreater(update["payload"][field], 0)
        for flag in ("loaded", "visible", "inVehicle"):
            self.assertIs(update["payload"][flag], True, flag)       # the constructor's inVehicle = false loses
        self.assertIsInstance(update["payload"]["vehicle"]["speed"], (int, float))
        # openUI('settings', 'main') and openUI('pause', 'main'): one screen per call site.
        self.assertEqual(screen(r, "Settings")[0]["payload"], {"type": "open", "panel": "settings", "mode": "main"})
        self.assertEqual(screen(r, "Pause")[0]["payload"], {"type": "open", "panel": "pause", "mode": "main"})
        self.assertNotIn("Sample", [e["payload"].get("panel") for e in r["events"]])
        # Config before the layout, both before the HUD's own state; the closer last.
        values = [e["value"] for e in r["events"]]
        self.assertLess(values.index("config"), values.index("layout"))
        self.assertLess(values.index("layout"), values.index("update"))
        self.assertEqual((r["events"][-1]["value"], r["events"][-1]["role"]), ("close", "close"))
        self.assertLessEqual(len(screen(r, "Notification")), nui_preview.MAX_NOTIFICATIONS_SHOWN)

    def test_rpf_hud_opens_on_its_rings_and_speedometer_and_its_menu_is_a_screen(self):
        r = nui_preview.ui_messages(corpus("generated/rpf_hud"))
        stats = event(r, "stats")
        self.assertEqual(stats["role"], "state")
        self.assertIs(stats["payload"]["vehicle"]["driving"], True)
        self.assertIsInstance(stats["payload"]["vehicle"]["speed"], (int, float))
        self.assertEqual(event(r, "openMenu")["role"], "screen")
        self.assertEqual([e["value"] for e in screen(r, "/hud")], ["openMenu"])
        # The settings the server answers with: Config.Defaults where the database row is unknown.
        settings = r["events"][0]
        self.assertEqual(settings["value"], "settings")
        self.assertEqual(settings["payload"]["settings"]["scale"], 1.0)
        self.assertIs(settings["payload"]["settings"]["useMph"], False)

    def test_the_money_hud_shows_its_money(self):
        r = nui_preview.ui_messages(corpus("docs/hud-audit/original"))
        self.assertEqual([(e["value"], e["role"]) for e in r["events"]],
                         [("config", "state"), ("show", "state"), ("money", "state"), ("hide", "close")])
        self.assertEqual(event(r, "money")["payload"], {"action": "money", "cash": 1000, "bank": 1000})
        self.assertEqual(r["screens"], [])

    def test_the_shop_opens_as_before(self):
        r = nui_preview.ui_messages(resource())
        self.assertEqual(r["screens"], [{"label": "/shop", "events": [0]}])
        self.assertEqual(r["events"][0]["payload"]["items"][0], {"name": "water", "label": "Water", "price": 5})

    def test_the_mdt_search_gets_citizens_from_the_servers_select(self):
        r = nui_preview.ui_messages(corpus("generated/rpf_mdt"))
        self.assertEqual([s["label"] for s in r["screens"]], ["/mdt"])
        rows = callback(r, "searchCitizens")
        self.assertIsInstance(rows, list)
        self.assertGreaterEqual(len(rows), 2)
        for row in rows:
            for key in ("citizenid", "firstname", "lastname", "dob"):
                self.assertIsInstance(row[key], str)
            self.assertTrue(row["vehicles"] and "plate" in row["vehicles"][0])   # added in the server's loop
        self.assertEqual(len({row["citizenid"] for row in rows}), len(rows))    # distinct rows
        self.assertFalse(row["photo"].startswith("http"))                       # never a URL
        self.assertEqual(callback(r, "searchVehicle")["owner_name"], "John Smith")
        self.assertEqual(callback(r, "serveWarrant"), {"ok": True})              # the success path

    def test_the_heist_minigames_open_as_before(self):
        for name in ("generated/rpf_bankheist", "generated/rpf_bankheist_esx"):
            r = nui_preview.ui_messages(corpus(name))
            self.assertEqual([s["label"] for s in r["screens"]], ["Start minigame"], name)
            self.assertEqual(screen(r, "Start minigame")[0]["value"], "open")

    def test_the_phone_app_opens_from_its_event(self):
        r = nui_preview.ui_messages(corpus("frontend-react/public/showcase/luckybet.zip"))
        self.assertEqual(event(r, "open")["role"], "screen")
        self.assertEqual(event(r, "crash")["role"], "state")
        self.assertEqual(len(r["screens"]), 1)


BENCHMARK_RUNS = "benchmarks/results/2026-10-03-after-fixes/raw"


def recorded(task, system):
    """A resource the benchmark recorded (real model output), parsed as a
    build's answer is."""
    text = (REPO / BENCHMARK_RUNS / task / f"{system}.final.txt").read_text(encoding="utf-8")
    return ai_generator.parse_script_output(text)[0]


class UiMessagesBenchmarkTest(unittest.TestCase):
    """Four builds the 2026-10-03 benchmark recorded: each screen named by the
    player's words, every list the page loops over an array."""

    def test_the_coffee_shops_open_on_their_order_screen(self):
        r = nui_preview.ui_messages(recorded("esx-coffee-shop", "rpforge-2.0"))
        self.assertEqual([s["label"] for s in r["screens"]], ["Order"])
        self.assertEqual(screen(r, "Order")[0]["payload"]["title"], "Bean Machine")      # the Lua's own words
        r = nui_preview.ui_messages(recorded("esx-coffee-shop", "rpforge-standard"))
        self.assertEqual([s["label"] for s in r["screens"]], ["Buy coffee ($5)"])         # the target option's label

    def test_the_fishing_job_has_a_screen_per_panel_and_its_market_is_a_list(self):
        r = nui_preview.ui_messages(recorded("qb-fishing-job", "rpforge-2.0"))
        self.assertEqual([s["label"] for s in r["screens"]], ["Rental", "Market"])
        market = screen(r, "Market")[0]["payload"]["data"]["market"]
        self.assertIsInstance(market, list)                     # the page tests Array.isArray(data.market)
        self.assertEqual([row["label"] for row in market][:3], ["Mackerel", "Sea Bass", "Tuna"])
        self.assertIn("rental", callback(r, "returnBoat"))

    def test_the_hunting_job_is_configured_first_and_opens_its_two_counters(self):
        r = nui_preview.ui_messages(recorded("qbx-hunting", "rpforge-2.0"))
        self.assertEqual(r["events"][0]["value"], "config")
        self.assertIsInstance(r["events"][0]["payload"]["config"]["items"], list)
        self.assertEqual([s["label"] for s in r["screens"]], ["Butcher", "License"])
        opened = screen(r, "Butcher")[0]["payload"]
        self.assertGreaterEqual(opened["licenseRemainingMs"], 3600000)       # hours in ms: never a license id, and
                                                                             # it does not run out on screen
        self.assertTrue(all(n == 3 for n in opened["counts"].values()))      # counts, keyed by item


def mini(client, server=None, page_js="", css="", config="Config = { Title = 'Shop', Mode = 'a', Off = false }\n"):
    """A resource with a page, for one rule at a time."""
    manifest = ("fx_version 'cerulean'\ngame 'gta5'\nui_page 'html/index.html'\nshared_script 'config.lua'\n"
                "client_script 'client.lua'\n" + ("server_script 'server.lua'\n" if server is not None else ""))
    files = [{"name": "fxmanifest.lua", "content": manifest}, {"name": "config.lua", "content": config},
             {"name": "client.lua", "content": client},
             {"name": "html/index.html", "content": '<html><head><link rel="stylesheet" href="style.css"></head>'
                                                    '<body><div id="app"></div><script src="script.js"></script>'
                                                    '</body></html>'},
             {"name": "html/script.js", "content": page_js}, {"name": "html/style.css", "content": css}]
    if server is not None:
        files.append({"name": "server.lua", "content": server})
    return nui_preview.ui_messages(files)


OPEN_UI = """local function openUI(panel)
    SetNuiFocus(true, true)
    SendNUIMessage({ type = 'open', panel = panel })
end
RegisterCommand('settings', function() openUI('settings') end)
RegisterCommand('pause', function() openUI('pause') end)
"""


class UiMessageRulesTest(unittest.TestCase):
    """Each rule with a case it fires on and one it must leave alone."""

    def test_a_local_table_gets_its_later_fields(self):
        r = mini("CreateThread(function()\n local veh = GetVehiclePedIsIn(PlayerPedId(), false)\n"
                 " local d = { action = 'update', inVehicle = false }\n"
                 " if veh ~= 0 then d.inVehicle = true d.vehicle = { speed = GetEntitySpeed(veh) * 3.6 } end\n"
                 " local other = {} other.leak = 1\n SendNUIMessage(d)\nend)")
        payload = event(r, "update")["payload"]
        self.assertIs(payload["inVehicle"], True)
        self.assertIsInstance(payload["vehicle"]["speed"], (int, float))
        self.assertNotIn("leak", payload)

    def test_a_helper_that_returns_a_table_is_followed_and_a_stub_stays_a_sample(self):
        r = mini("local function build() return { action = 'stats', title = Config.Title } end\n"
                 "function GetCash() return 0 end\n"
                 "CreateThread(function() SendNUIMessage(build()) "
                 "SendNUIMessage({ action = 'money', cash = GetCash() }) end)")
        self.assertEqual(event(r, "stats")["payload"]["title"], "Shop")
        money = event(r, "money")
        self.assertEqual(money["payload"]["cash"], 1000)                # `return 0` is a stub: a sample
        self.assertIn("cash", money["sample"])

    def test_one_message_per_call_site_and_an_unknown_argument_adds_none(self):
        r = mini(OPEN_UI + "RegisterNetEvent('x:open', function(which) openUI(which) end)")
        opens = [e for e in r["events"] if e["value"] == "open"]
        self.assertEqual(sorted(e["payload"]["panel"] for e in opens), ["pause", "settings"])
        self.assertEqual(sorted(s["label"] for s in r["screens"]), ["Pause", "Settings"])

    def test_both_literal_branches_of_and_or(self):
        r = mini("local function setVisible(state) SendNUIMessage({ action = state and 'show' or 'hide' }) end\n"
                 "CreateThread(function() setVisible(IsPauseMenuActive()) end)")
        self.assertEqual({(e["value"], e["role"]) for e in r["events"]}, {("show", "state"), ("hide", "close")})
        r = mini("local on = true\nCreateThread(function() SendNUIMessage({ action = on and 'show' or 'hide' }) end)")
        self.assertEqual([e["value"] for e in r["events"]], ["show"])

    def test_code_that_takes_focus_sends_screens_and_other_code_state(self):
        r = mini("RegisterCommand('m', function() SetNuiFocus(true, true) SendNUIMessage({ action = 'open' }) "
                 "SendNUIMessage({ action = 'setItems', items = Config.Items }) end)\n"
                 "RegisterCommand('h', function() SetNuiFocus(false, false) SendNUIMessage({ action = 'tick' }) end)\n"
                 "CreateThread(function() SendNUIMessage({ action = 'stats', health = 50 }) end)")
        self.assertEqual(event(r, "open")["role"], "screen")
        self.assertEqual(event(r, "setItems")["role"], "screen")
        self.assertEqual([e["value"] for e in screen(r, "/m")], ["open", "setItems"])   # in order
        self.assertEqual(event(r, "tick")["role"], "state")                            # SetNuiFocus(false…)
        self.assertEqual(event(r, "stats")["role"], "state")

    def test_a_message_with_a_screens_dispatch_value_is_a_screen(self):
        r = mini(OPEN_UI + "local current = nil\nRegisterNetEvent('remember', function(p) current = p end)\n"
                 "RegisterNUICallback('ready', function(_, cb) "
                 "if current then SendNUIMessage({ type = 'open', panel = current }) end "
                 "SendNUIMessage({ type = 'ready' }) cb('ok') end)")
        self.assertEqual({e["payload"].get("panel") for e in r["events"] if e["value"] == "open"},
                         {"settings", "pause"})                       # the unknown panel is covered
        self.assertEqual(event(r, "ready")["role"], "state")

    def test_a_notification_is_a_screen_of_its_own(self):
        r = mini("RegisterNetEvent('n', function(msg, title) SendNUIMessage({ action = 'notify', text = msg, "
                 "title = title }) end)\n"
                 "RegisterNetEvent('p', function(p) SendNUIMessage({ action = 'progress', value = p }) end)\n"
                 "RegisterNetEvent('r', function(t) SendNUIMessage({ action = 'report', title = t }) end)")
        self.assertEqual([e["value"] for e in screen(r, "Notification")], ["notify"])
        self.assertEqual(event(r, "progress")["role"], "state")
        # A notification's title reads like one; a report's like a report.
        self.assertEqual(event(r, "notify")["payload"]["title"], "Info")
        self.assertEqual(event(r, "report")["payload"]["title"], "Store robbery")

    def test_screens_are_labelled_in_plain_words(self):
        self.assertEqual(sorted(s["label"] for s in mini(OPEN_UI)["screens"]), ["Pause", "Settings"])
        r = mini("RegisterCommand(Config.Command, function() SetNuiFocus(true, true) "
                 "SendNUIMessage({ action = 'open' }) end)", config="Config = { Command = 'mdt' }")
        self.assertEqual([s["label"] for s in r["screens"]], ["/mdt"])
        r = mini("RegisterNetEvent('heist:startMinigame', function() SetNuiFocus(true, true) "
                 "SendNUIMessage({ action = 'open' }) end)")
        self.assertEqual([s["label"] for s in r["screens"]], ["Start minigame"])
        r = mini("RegisterNetEvent('menu:client:open', function() SetNuiFocus(true, true) "
                 "SendNUIMessage({ action = 'openMenu' }) end)")
        self.assertEqual([s["label"] for s in r["screens"]], ["Menu"])           # a bare 'open' event says nothing

    def test_configuring_state_comes_first(self):
        r = mini("CreateThread(function() SendNUIMessage({ action = 'update', health = 1 }) "
                 "SendNUIMessage({ action = 'tick' }) SendNUIMessage({ action = 'config', theme = Config.Mode }) end)")
        self.assertEqual([e["value"] for e in r["events"]], ["config", "update", "tick"])

    def test_samples_follow_how_the_page_uses_the_field(self):
        page = ("if (d.loaded === true) {}\nif (d.mode === 'race') {}\nbar.style.width = d.level * 10;\n"
                "d.list.forEach(x => x);\nif (typeof d.gear === 'string') {}\n")
        r = mini("CreateThread(function() SendNUIMessage({ action = 'u', loaded = IsLoaded(), mode = GetMode(), "
                 "level = GetLevel(), list = GetList(), gear = GetGear(), visible = GetVisible() }) end)",
                 page_js=page, css=".visible .panel { opacity: 1 }")
        p = event(r, "u")["payload"]
        self.assertIs(p["loaded"], True)
        self.assertEqual(p["mode"], "race")
        self.assertIsInstance(p["level"], (int, float))
        self.assertEqual(p["list"], [])
        self.assertIsInstance(p["gear"], str)
        self.assertIs(p["visible"], True)                 # `.visible .panel` in the CSS is no field of a field

    def test_a_top_level_local_set_at_run_time_is_a_sample_and_one_never_set_is_nil(self):
        r = mini("local settings = nil\nlocal never = nil\n"
                 "RegisterNetEvent('loaded', function(s) settings = s end)\n"
                 "CreateThread(function() SendNUIMessage({ action = 'apply', settings = settings, other = never }) end)")
        p = event(r, "apply")
        self.assertEqual(p["payload"]["settings"], {})
        self.assertNotIn("other", p["payload"])
        self.assertIn("settings", p["sample"])

    def test_the_richer_branch_and_a_branch_that_never_runs(self):
        r = mini("CreateThread(function()\n local d = { action = 'v' }\n"
                 " if IsPedInAnyVehicle(PlayerPedId(), false) then d.vehicle = { speed = 1, fuel = 2 } "
                 "else d.vehicle = { onFoot = true } end\n if Config.Off then d.extra = 1 end\n"
                 " SendNUIMessage(d)\nend)")
        p = event(r, "v")["payload"]
        self.assertEqual(p["vehicle"], {"speed": 1, "fuel": 2})
        self.assertNotIn("extra", p)

    def test_comparisons_on_known_values_are_worked_out(self):
        r = mini("CreateThread(function() SendNUIMessage({ action = 'c', a = Config.ShowHealth ~= false, "
                 "b = not Config.Off, c = Config.Mode == 'b', d = GetThing() == 3 }) end)")
        p = event(r, "c")
        self.assertEqual((p["payload"]["a"], p["payload"]["b"], p["payload"]["c"]), (True, True, False))
        self.assertIn("d", p["sample"])                    # unknown: a boolean sample

    def test_each_word_a_mode_is_set_to_is_a_screen_of_its_own(self):
        # The benchmark's hunting and fishing builds: one panel, two modes.
        r = mini("local panelMode = 'rental'\n"
                 "local function show() SetNuiFocus(true, true) SendNUIMessage({ action = 'open', mode = panelMode }) end\n"
                 "local function openPanel(mode) panelMode = mode show() end\n"
                 "CreateThread(function() if IsControlJustReleased(0, 38) then openPanel('rental') end\n"
                 "  if IsControlJustReleased(0, 47) then openPanel('market') end end)\n"
                 "RegisterCommand('lodge', function() SetNuiFocus(true, true)\n"
                 "  SendNUIMessage({ action = 'lodge', mode = HasLicense() and 'butcher' or 'license' }) end)")
        self.assertEqual(sorted(s["label"] for s in r["screens"]), ["Butcher", "License", "Market", "Rental"])
        # One mode only: one screen, named the usual way.
        r = mini("RegisterCommand('lodge', function() SetNuiFocus(true, true)\n"
                 "  SendNUIMessage({ action = 'lodge', mode = 'butcher' }) end)")
        self.assertEqual([s["label"] for s in r["screens"]], ["Butcher"])

    def test_an_interaction_names_the_screen_it_opens(self):
        r = mini("CreateThread(function() exports.ox_target:addBoxZone({ coords = vec3(1, 2, 3), options = {\n"
                 "  { label = 'Buy coffee', onSelect = function() SetNuiFocus(true, true) "
                 "SendNUIMessage({ action = 'open' }) end } } }) end)\n"
                 "RegisterNUICallback('uiReady', function(_, cb) SetNuiFocus(true, true) "
                 "SendNUIMessage({ action = 'open' }) cb('ok') end)")
        self.assertEqual([s["label"] for s in r["screens"]], ["Buy coffee"])     # never "Ui ready"
        r = mini("RegisterNUICallback('closeAll', function(_, cb) SetNuiFocus(true, true) "
                 "SendNUIMessage({ action = 'openATM' }) cb('ok') end)\n"
                 "RegisterNetEvent('m:open', function() SetNuiFocus(true, true) SendNUIMessage({ action = 'OPEN_MENU' }) end)")
        self.assertEqual(sorted(s["label"] for s in r["screens"]), ["ATM", "Menu"])   # acronyms kept, shouting not

    def test_a_shown_flag_set_false_closes_and_a_config_flag_does_not(self):
        r = mini("RegisterNetEvent('a', function() SendNUIMessage({ showPhone = false }) end)\n"
                 "RegisterNetEvent('b', function() SendNUIMessage({ action = 'config', showHealth = false, scale = 1 }) end)")
        self.assertEqual({e["value"] or next(iter(e["payload"])): e["role"] for e in r["events"]},
                         {"showPhone": "close", "config": "state"})

    def test_only_a_notification_is_a_notification(self):
        r = mini("RegisterNetEvent('a', function() SendNUIMessage({ event = 'isMapNotifChecked', toggle = true }) end)\n"
                 "RegisterNetEvent('b', function(m) SendNUIMessage({ action = 'PhoneNotification', text = m }) end)")
        self.assertEqual(event(r, "isMapNotifChecked")["role"], "state")
        self.assertEqual(event(r, "PhoneNotification")["screen"], "Notification")

    def test_an_item_list_the_game_fills_gets_sample_items(self):
        r = mini("RegisterCommand('inv', function() SetNuiFocus(true, true)\n"
                 "  local pd = QBCore.Functions.GetPlayerData()\n"
                 "  SendNUIMessage({ action = 'open', inventory = pd.items, players = GetActivePlayers(), "
                 "Tweets = GetTweets(), status = GetStatus() }) end)",
                 page_js="data.players.forEach(p => p);\nconst n = other.name.length;")
        p = event(r, "open")["payload"]
        self.assertEqual([i["label"] for i in p["inventory"]], ["Water", "Bread", "Phone"])
        self.assertTrue(all({"name", "amount", "slot", "weight", "image"} <= set(i) for i in p["inventory"]))
        self.assertEqual(p["players"], [])                    # a list, but not of items
        self.assertEqual(p["Tweets"], [])                     # a plural: a list, never "Sample"
        self.assertIsInstance(p["status"], str)

    def test_a_name_the_page_reads_on_another_object_keeps_its_own_kind(self):
        # The page loops over some other object's `.name`: this payload's name is still a person's.
        r = mini("RegisterNetEvent('a', function() SendNUIMessage({ action = 'caller', name = GetName() }) end)",
                 page_js="group.name.forEach(x => x);")
        self.assertEqual(event(r, "caller")["payload"]["name"], "John Smith")

    def test_a_callbacks_message_reads_like_a_reply(self):
        r = mini("RegisterNUICallback('withdraw', function(d, cb) cb({ success = true, message = Msg() }) end)\n"
                 "RegisterNetEvent('n', function(m) SendNUIMessage({ action = 'notify', message = m }) end)")
        self.assertEqual(callback(r, "withdraw"), {"success": True, "message": "Done."})
        self.assertEqual(event(r, "notify")["payload"]["message"], "Your vehicle has been stored.")

    def test_an_image_field_gets_an_inline_placeholder_never_a_url(self):
        r = mini("CreateThread(function() SendNUIMessage({ action = 'p', photo = GetPhoto(), "
                 "name = GetName() }) end)")
        p = event(r, "p")["payload"]
        self.assertTrue(p["photo"].startswith("data:image/svg+xml;base64,"))
        self.assertEqual(p["name"], "John Smith")

    def test_a_table_filled_in_order_is_an_array_as_fivem_sends_it(self):
        # SendNUIMessage is SendNuiMessage(json.encode(msg)): a Lua sequence is
        # a JSON array and an empty table []. The fishing benchmark's page
        # tests Array.isArray(data.market) and showed no rows.
        r = mini("RegisterNetEvent('x', function()\n"
                 "  local rows, names, slots, none = {}, {}, {}, {}\n"
                 "  for _, f in ipairs({ { key = 'a' }, { key = 'b' } }) do rows[#rows + 1] = { key = f.key } end\n"
                 "  for _, f in ipairs({ 'A', 'B' }) do table.insert(names, f) end\n"
                 "  for i = 1, 5 do slots[i] = { slot = i } end\n"
                 "  SendNUIMessage({ action = 'a', rows = rows, names = names, slots = slots, none = none, "
                 "mixed = { 'x', y = 1 } }) end)")
        p = event(r, "a")["payload"]
        self.assertEqual(p["rows"], [{"key": "a"}, {"key": "b"}])
        self.assertEqual(p["names"], ["A", "B"])
        self.assertEqual([s["slot"] for s in p["slots"]], [1, 2, 3, 4, 5])   # a known loop runs every step
        self.assertEqual(p["none"], [])
        self.assertEqual(p["mixed"], {"1": "x", "y": 1})                     # keys of both kinds: an object

    def test_known_loops_inside_each_other_stop_at_the_iteration_cap(self):
        r = mini("RegisterNetEvent('x', function() local n = 0\n"
                 "  for i = 1, 1000000 do n = n + 1 end\n"
                 "  local cells = {}\n"
                 "  for a = 1, 10 do for b = 1, 10 do cells[#cells + 1] = a * b end end\n"
                 "  SendNUIMessage({ action = 'grid', count = n, cells = cells }) end)")
        p = event(r, "grid")["payload"]
        self.assertLessEqual(len(p["cells"]), nui_lua.MAX_ITERATIONS)        # 100 bodies: the inner loop once each
        self.assertGreater(p["count"], 0)

    def test_a_clock_a_garage_and_an_id_built_as_text_read_like_the_game(self):
        r = mini("RegisterNetEvent('t', function() local h = GetClockHours() if h < 10 then h = '0' .. h end\n"
                 "  SendNUIMessage({ action = 'time', time = { hour = h, minute = GetClockMinutes() } })\n"
                 "  SendNUIMessage({ action = 'list', garageLabel = Garage(), vehicleLabel = Label(), "
                 "tweetId = 'T' .. math.random(9) }) end)")
        clock = event(r, "time")["payload"]["time"]
        self.assertIn(str(clock["hour"]), ("14", "9", "21"))
        self.assertEqual(clock["minute"], 32)
        p = event(r, "list")["payload"]
        self.assertEqual((p["garageLabel"], p["vehicleLabel"]), ("Legion Square", "Sultan"))
        self.assertEqual(p["tweetId"], "1")                     # text, as the Lua builds it, never "Sample"


SERVER_LIB = """lib.callback.register('shop:items', function(source)
    if not IsAllowed(source) then return {} end
    local rows = MySQL.query.await('SELECT name, label, price FROM shop_items') or {}
    for _, row in ipairs(rows) do row.stock = MySQL.scalar.await('SELECT COUNT(*) FROM stock') end
    return rows
end)
lib.callback.register('shop:star', function(source) return MySQL.query.await('SELECT * FROM t') end)
lib.callback.register('shop:fail', function(source) return { ok = false, error = 'no' } end)
"""


class UiCallbackAnswerTest(unittest.TestCase):
    def test_lib_callback_await_gets_the_servers_rows(self):
        r = mini("RegisterNUICallback('items', function(_, cb) cb(lib.callback.await('shop:items', false)) end)",
                 server=SERVER_LIB)
        rows = callback(r, "items")
        self.assertEqual(len(rows), nui_lua.ROWS)
        self.assertEqual(set(rows[0]), {"name", "label", "price", "stock"})     # not the early `return {}`
        self.assertEqual(len({row["label"] for row in rows}), len(rows))
        self.assertIsInstance(rows[0]["stock"], (int, float))

    def test_a_select_star_a_failure_or_no_server_leaves_the_default(self):
        r = mini("RegisterNUICallback('star', function(_, cb) cb(lib.callback.await('shop:star', false)) end)\n"
                 "RegisterNUICallback('fail', function(_, cb) cb(lib.callback.await('shop:fail', false)) end)\n"
                 "RegisterNUICallback('none', function(_, cb) cb(lib.callback.await('nobody', false)) end)",
                 server=SERVER_LIB)
        self.assertEqual([c["name"] for c in r["callbacks"]], [])              # each gets {"ok":true}

    def test_qbcore_and_esx_callbacks_answer_through_their_cb(self):
        server = ("QBCore.Functions.CreateCallback('bank:get', function(source, cb)\n"
                  "  local row = MySQL.single.await('SELECT balance, iban FROM accounts WHERE id = ?', {1})\n"
                  "  cb(row)\nend)\n"
                  "ESX.RegisterServerCallback('garage:list', function(source, cb)\n"
                  "  MySQL.query('SELECT plate, model FROM owned_vehicles', {}, function(result) cb(result) end)\n"
                  "end)\n")
        client = ("RegisterNUICallback('bank', function(_, cb) QBCore.Functions.TriggerCallback('bank:get', "
                  "function(res) cb(res) end) end)\n"
                  "RegisterNUICallback('garage', function(_, cb) ESX.TriggerServerCallback('garage:list', "
                  "function(list) cb({ vehicles = list }) end) end)\n"
                  "RegisterNUICallback('close', function(_, cb) cb('ok') end)")
        r = mini(client, server=server)
        self.assertEqual(set(callback(r, "bank")), {"balance", "iban"})
        self.assertEqual(callback(r, "bank")["balance"], 1000)
        self.assertEqual(set(callback(r, "garage")["vehicles"][0]), {"plate", "model"})
        self.assertEqual(callback(r, "close"), "ok")                          # what the Lua answers

    def test_the_select_reader(self):
        cols = nui_lua.select_columns
        self.assertEqual(cols("SELECT a, t.b, `c` FROM x"), ["a", "b", "c"])
        self.assertEqual(cols("select v.plate, CONCAT(c.firstname, ' ', c.lastname) AS owner_name, "
                              "IFNULL(x, 0) total FROM v"), ["plate", "owner_name", "total"])
        self.assertEqual(cols("\n  SELECT DISTINCT id, (SELECT COUNT(*) FROM y) AS n\n  FROM z\n"), ["id", "n"])
        self.assertEqual(cols("SELECT CASE WHEN a THEN 1 ELSE 0 END AS status FROM t"), ["status"])
        for sql in ("SELECT * FROM t", "SELECT t.* FROM t", "UPDATE t SET a = 1", "garbage", "", None,
                    "SELECT COUNT(*) FROM t", "SELECT " + "a, " * 30000 + "b FROM t"):
            self.assertIsNone(cols(sql), sql if isinstance(sql, str) and len(sql) < 80 else "long")


class UiMessagesCostTest(unittest.TestCase):
    """ui_messages runs on the server's one worker (in a thread): its work is
    bounded whatever a generated resource holds. Measured 2026-11-23 on the
    owner's Mac at about a fifth of each bound; CI is ~2.4× slower."""

    def test_helper_chains_that_branch_stay_bounded(self):
        chain = [f"local function h{i}(x)\n  h{i + 1}(x) h{i + 1}(x)\n  SendNUIMessage({{ action = 'step{i}', v = x }})\n"
                 f"end" for i in range(80)]
        chain.append("function h80(x) SendNUIMessage({ action = 'leaf', v = x }) end")
        chain.append("RegisterCommand('go', function() SetNuiFocus(true, true) h0('a') end)")
        started = time.perf_counter()
        r = mini("\n".join(chain))
        self.assertLess(time.perf_counter() - started, 2.5)
        self.assertLessEqual(len(r["events"]), nui_preview.MAX_EVENTS)

    def test_thousands_of_call_sites_and_callbacks(self):
        client = ["local function note(t) SendNUIMessage({ type = 'notify', text = t }) end"]
        client += [f"RegisterCommand('c{i}', function() note('m{i}') end)" for i in range(1500)]
        client += [f"RegisterNUICallback('cb{i}', function(data, cb) cb(lib.callback.await('s{i}', false, data)) end)"
                   for i in range(1500)]
        server = [f"lib.callback.register('s{i}', function(source, d)\n"
                  f"  local rows = MySQL.query.await('SELECT a, b, c FROM t{i}') or {{}}\n"
                  f"  for _, r in ipairs(rows) do r.extra = MySQL.query.await('SELECT x, y FROM u') end\n"
                  f"  return rows\nend)" for i in range(1500)]
        nest = "RegisterCommand('n', function()\n" + "".join(f"if x{i} then\n" for i in range(250)) + \
            "SendNUIMessage({ action = 'deep' })\n" + "end\n" * 250 + "end)"
        started = time.perf_counter()
        r = mini("\n".join(client) + "\n" + nest, server="\n".join(server))
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 8)
        self.assertLessEqual(len(r["callbacks"]), nui_preview.MAX_CALLBACKS)
        self.assertLess(len(json.dumps(r)), 2_000_000)
        self.assertIn("deep", [e["value"] for e in r["events"]])            # nested past MAX_NEST, still read


# ─── Prices and the cost floor ────────────────────────────────────────────────

class UiCostTest(unittest.TestCase):
    def test_the_prices(self):
        # The owner's prices (2026-10-27): no free edits, an edit 1 credit, a new design 2.
        self.assertEqual(model_tiers.UI_EDIT_FREE_PER_GENERATION, 0)
        self.assertEqual(model_tiers.UI_EDIT_CREDITS, 1)
        self.assertEqual(model_tiers.UI_REDESIGN_CREDITS, 2)
        self.assertEqual([model_tiers.ui_job_credits(j) for j in ("edit", "redesign", "restyle")], [1, 2, 2])
        self.assertEqual(model_tiers.ui_model(), model_tiers.TIERS["standard"]["model"])

    def test_the_worst_first_call_stays_under_the_floor(self):
        limit = COST_FLOOR_PER_CREDIT / admin_metrics.USD_TO_EUR
        for job in ("edit", "redesign", "restyle"):
            self.assertLessEqual(model_tiers.ui_first_call_worst_usd(job), limit, job)

    def test_the_system_prompts_fit_their_budget(self):
        self.assertLessEqual(len(ai_generator.ui_edit_system_text().encode()), model_tiers.UI_EDIT_SYSTEM_MAX_BYTES)
        self.assertLessEqual(len(ai_generator.ui_redesign_system_text().encode()),
                             model_tiers.UI_REDESIGN_SYSTEM_MAX_BYTES)
        self.assertLessEqual(len(ai_generator.ui_restyle_system_text().encode()),
                             model_tiers.UI_RESTYLE_SYSTEM_MAX_BYTES)

    def test_the_retry_guard_skips_what_the_credit_cannot_pay_for(self):
        limit = COST_FLOOR_PER_CREDIT / admin_metrics.USD_TO_EUR
        small = {"input_tokens": 9000, "output_tokens": 900}
        self.assertIsNotNone(model_tiers.ui_retry_max_tokens("edit", limit, 0.03, small))
        huge = {"input_tokens": 120_000, "output_tokens": 900}
        self.assertIsNone(model_tiers.ui_retry_max_tokens("edit", limit, 0.25, huge))
        used_most = {"input_tokens": 9000, "output_tokens": 9000}
        self.assertIsNone(model_tiers.ui_retry_max_tokens("edit", limit, 0.1, used_most))


# ─── The element edit pipeline ────────────────────────────────────────────────

class UiEditGeneratorTest(unittest.TestCase):
    def test_an_edit_is_applied_to_the_files_it_was_sent(self):
        client = FakeClient(response(GOOD_EDIT))
        events = edit(client)
        self.assertEqual([k for k, _ in events], ["committed", "done"])
        result = events[-1][1]
        self.assertEqual(result["kind"], "ui_edit")
        self.assertEqual(result["changed"], ["html/style.css"])
        files = {f["name"]: f["content"] for f in result["files"]}
        self.assertIn(".close-btn { background: #c0392b; color: #fff; }", files["html/style.css"])
        original = {f["name"]: f["content"] for f in resource()}
        for name in ("client.lua", "config.lua", "fxmanifest.lua", "html/index.html", "html/script.js"):
            self.assertEqual(files[name], original[name], name)
        (diff,) = result["changes"]
        self.assertIn("-.close-btn { background: #000; color: #fff; }", diff["diff"])
        self.assertIn("+.close-btn { background: #c0392b; color: #fff; }", diff["diff"])
        self.assertEqual(result["summary"], ["html/style.css: the close button is red."])

        call = client.calls[0]
        self.assertEqual(call["model"], "claude-sonnet-5-5")
        self.assertEqual(call["max_tokens"], model_tiers.UI_EDIT_MAX_TOKENS)
        self.assertEqual(call["output_config"], {"effort": "low"})
        self.assertEqual(call["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertIn("SEARCH", call["system"][0]["text"])
        message = call["messages"][0]["content"]
        # Only the files that make the element — never the Lua, the config or the manifest.
        self.assertIn("=== html/index.html ===", message)
        self.assertIn("=== html/style.css ===", message)
        self.assertNotIn("=== client.lua ===", message)
        self.assertNotIn("=== config.lua ===", message)
        self.assertNotIn("fx_version", message)
        self.assertIn("- selector: #app > button.btn.close-btn", message)
        self.assertIn("make it red", message)

    def test_several_pins_are_one_call(self):
        """Design mode sends every pin as one edit: one request naming each
        element with its own words, one answer, one result."""
        client = FakeClient(response(TWO_PIN_EDIT))
        pins = [{"element": TITLE, "instruction": "make it bigger"},
                {"element": CLOSE_BUTTON, "instruction": "make it red"}]
        events = run_job(client, ai_generator.stream_ui_edit(resource(), pins, "keep the font", "QBCore",
                                                             title="Corner Shop"))
        self.assertEqual([k for k, _ in events], ["committed", "done"])
        self.assertEqual(len(client.calls), 1)
        message = client.calls[0]["messages"][0]["content"]
        self.assertIn("The owner pinned 2 elements", message)
        self.assertIn("Element 1:\n- selector: #app > h1.title", message)
        self.assertIn("What to change about element 1:\n<<<\nmake it bigger\n>>>", message)
        self.assertIn("Element 2:\n- selector: #app > button.btn.close-btn", message)
        self.assertIn("What to change about element 2:\n<<<\nmake it red\n>>>", message)
        self.assertIn("The owner's instruction for all of them:\n<<<\nkeep the font\n>>>", message)
        self.assertEqual(message.count("=== html/style.css ==="), 1)        # each file sent once
        css = {f["name"]: f["content"] for f in events[-1][1]["files"]}["html/style.css"]
        self.assertIn(".title { font-size: 3vh; }", css)
        self.assertIn(".close-btn { background: #c0392b; color: #fff; }", css)

    def test_a_pin_without_words_takes_the_instruction_for_all(self):
        message = ai_generator.build_ui_edit_message(
            resource()[3:4], [{"element": TITLE, "instruction": ""}, {"element": CLOSE_BUTTON, "instruction": "red"}],
            "bigger")
        self.assertIn("What to change about element 1:\n<<<\n(the instruction for all of them below)\n>>>", message)
        # One element: the same request as the UI Preview's single pick.
        one = ai_generator.build_ui_edit_message(resource()[3:4], [{"element": CLOSE_BUTTON, "instruction": ""}],
                                                 "make it red")
        self.assertEqual(one, ai_generator.build_ui_edit_message(resource()[3:4], CLOSE_BUTTON, "make it red"))

    def test_no_match_is_retried_once(self):
        client = FakeClient(response(NO_MATCH_EDIT), response(GOOD_EDIT, output_tokens=700))
        result = edit(client)[-1][1]
        self.assertEqual(len(client.calls), 2)
        retry = client.calls[1]
        self.assertEqual(retry["messages"][1]["content"], NO_MATCH_EDIT)
        self.assertIn("SEARCH block 1 for html/style.css doesn't match the file", retry["messages"][2]["content"])
        self.assertTrue(result["verification"]["retried"])
        self.assertEqual(result["usage"]["output_tokens"], 1600)

    def test_no_match_after_the_retry_is_never_delivered(self):
        client = FakeClient(response(NO_MATCH_EDIT), response(NO_MATCH_EDIT))
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            edit(client)
        self.assertIn("doesn't match the file", str(ctx.exception))
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(ctx.exception.usage["output_tokens"], 1800)

    def test_a_new_file_is_refused(self):
        client = FakeClient(response(NEW_FILE_EDIT), response(NEW_FILE_EDIT))
        with self.assertRaises(ai_generator.UnusableOutputError):
            edit(client)
        self.assertIn("Don't create files", client.calls[1]["messages"][2]["content"])

    def test_an_edit_that_unwires_a_message_rides_the_retry(self):
        client = FakeClient(response(UNWIRED_EDIT), response(GOOD_EDIT))
        result = edit(client)[-1][1]
        correction = client.calls[1]["messages"][2]["content"]
        self.assertIn("nui-message-unhandled", correction)
        self.assertEqual(result["changed"], ["html/style.css"])

    def test_nothing_changed_is_never_delivered(self):
        same = GOOD_EDIT.replace("#c0392b", "#000")
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            edit(FakeClient(response(same), response(same)))
        self.assertIn("changed nothing", str(ctx.exception))

    def test_truncated_is_never_delivered_or_retried(self):
        client = FakeClient(response(GOOD_EDIT[:60], stop_reason="max_tokens", output_tokens=12288))
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            edit(client)
        self.assertIn("output limit", str(ctx.exception))
        self.assertEqual(len(client.calls), 1)


# ─── The new design pipeline ──────────────────────────────────────────────────

class UiRedesignGeneratorTest(unittest.TestCase):
    def test_a_section_banner_in_a_file_stays_in_the_file(self):
        raw = ("=== html/style.css ===\n/* === Buttons === */\n.a { color: red; }\n/* ===== Panels ===== */\n"
               ".b { color: blue; }\n\n=== html/script.js ===\n// === State ===\nlet open = false;\n"
               "-- === v1.2 ===\nopen = true;\n")
        blocks = {b["name"]: b["content"] for b in ai_generator._full_file_blocks(raw)}
        self.assertEqual(sorted(blocks), ["html/script.js", "html/style.css"])
        self.assertIn(".a { color: red; }", blocks["html/style.css"])
        self.assertIn("/* === Buttons === */", blocks["html/style.css"])
        self.assertIn(".b { color: blue; }", blocks["html/style.css"])
        self.assertIn("// === State ===", blocks["html/script.js"])
        self.assertIn("open = true;", blocks["html/script.js"])

    def test_a_file_the_model_added_still_opens_a_block(self):
        blocks = ai_generator._full_file_blocks("=== html/style.css ===\n.a {}\n=== html/extra.js ===\nlet a;\n")
        self.assertEqual([b["name"] for b in blocks], ["html/style.css", "html/extra.js"])

    def test_a_callback_the_old_page_already_posted_is_no_new_problem(self):
        # Findings never block delivery, so such a page can exist. Keeping the
        # post broke "nothing new", dropping it broke "keep that control":
        # every new design of it failed after two paid calls.
        old = {"sent": {}, "handled": {}, "posted": ["close", "save"], "callbacks": ["close"]}
        self.assertEqual(ai_generator._contract_problems(old, dict(old)), [])

    def test_a_new_post_the_lua_does_not_register_is_still_refused(self):
        old = {"sent": {}, "handled": {}, "posted": ["close", "save"], "callbacks": ["close"]}
        new = {**old, "posted": ["close", "save", "buy"]}
        problems = ai_generator._contract_problems(old, new)
        self.assertEqual(len(problems), 1)
        self.assertIn("'buy'", problems[0])

    def test_a_redesign_rewrites_the_page_and_keeps_the_lua(self):
        client = FakeClient(response(GOOD_REDESIGN, output_tokens=6000))
        result = redesign(client, note="neon")[-1][1]
        self.assertEqual(result["kind"], "ui_redesign")
        self.assertEqual(result["changed"], ["html/style.css"])
        files = {f["name"]: f["content"] for f in result["files"]}
        original = {f["name"]: f["content"] for f in resource()}
        for name in ("client.lua", "config.lua", "fxmanifest.lua"):
            self.assertEqual(files[name], original[name])
        self.assertIn("#00e5ff", files["html/style.css"])
        call = client.calls[0]
        self.assertEqual(call["max_tokens"], model_tiers.UI_REDESIGN_MAX_TOKENS)
        self.assertIn("NEON ESPORTS", call["system"][0]["text"])                     # the NUI design module
        message = call["messages"][0]["content"]
        self.assertIn("The Lua sends action: 'close', 'open'", message)
        self.assertIn("Callbacks the Lua registers: 'buy', 'close'", message)
        self.assertIn("Callbacks the page posts to today: 'buy', 'close'", message)
        self.assertIn("RegisterNUICallback('buy'", message)                         # the Lua's NUI lines
        self.assertIn("neon", message)
        self.assertNotIn("=== client.lua ===", message)

    def test_a_redesign_that_drops_a_callback_is_retried(self):
        client = FakeClient(response(NO_BUY_REDESIGN), response(GOOD_REDESIGN))
        result = redesign(client)[-1][1]
        correction = client.calls[1]["messages"][2]["content"]
        self.assertIn("never posts to the NUI callback 'buy'", correction)
        self.assertIn("function buy", {f["name"]: f["content"] for f in result["files"]}["html/script.js"])

    def test_a_redesign_that_keeps_dropping_it_is_never_delivered(self):
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            redesign(FakeClient(response(NO_BUY_REDESIGN), response(NO_BUY_REDESIGN)))
        self.assertIn("'buy'", str(ctx.exception))

    def test_a_callback_the_lua_does_not_register_is_refused(self):
        client = FakeClient(response(WRONG_CALLBACK_REDESIGN), response(GOOD_REDESIGN))
        redesign(client)
        correction = client.calls[1]["messages"][2]["content"]
        self.assertIn("posts to 'exit', which the Lua doesn't register", correction)
        self.assertIn("never posts to the NUI callback 'close'", correction)

    def test_an_unhandled_action_is_refused(self):
        js = JS.replace("data.action === 'open'", "data.action === 'show'")
        client = FakeClient(response(redesign_answer(js=js)), response(GOOD_REDESIGN))
        redesign(client)
        self.assertIn("no longer handles action 'open'", client.calls[1]["messages"][2]["content"])

    def test_every_file_and_only_those(self):
        client = FakeClient(response(MISSING_FILE_REDESIGN), response(LUA_REDESIGN), response(GOOD_REDESIGN))
        with self.assertRaises(ai_generator.UnusableOutputError) as ctx:
            redesign(client)
        self.assertIn("left out html/script.js", client.calls[1]["messages"][2]["content"])
        self.assertIn("client.lua is not one of the NUI files", str(ctx.exception))
        self.assertEqual(len(client.calls), 2)


# ─── Endpoints, credits and versions ──────────────────────────────────────────

class UiEndpointBase(unittest.TestCase):
    # The free-edit mechanism's tests run with the prices they were written
    # for — 2 free edits, a 1-credit new design; production has had none free
    # and 2 credits since 2026-10-27 (UiPricesTest), the mechanism kept for a
    # later offer.
    LEGACY_PRICES = False

    def setUp(self):
        if self.LEGACY_PRICES:
            patchers = [mock.patch.object(ui_versions, "UI_EDIT_FREE_PER_GENERATION", 2),
                        mock.patch.object(ui_versions, "UI_REDESIGN_CREDITS", 1)]
            patchers += [mock.patch.dict(model_tiers._UI_JOBS[job], {"credits": 1}) for job in ("redesign", "restyle")]
            for patcher in patchers:
                patcher.start()
                self.addCleanup(patcher.stop)
        self.db = make_session()
        user = User(email="ui@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        other = User(email="other@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        self.db.add_all([user, other])
        self.db.commit()
        self.user_id, self.other_id = user.id, other.id
        self.as_user = self.user_id

        def override_db():
            try:
                yield self.db
            finally:
                pass

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.as_user)
        trust_admin_session(main)
        self.client = TestClient(main.app)
        rate_limit.generate_user_limiter.reset()
        rate_limit.generate_ip_limiter.reset()
        rate_limit.api_limiter.reset()
        main._UI_JOBS.clear()
        self.gen_id = self.build(self.user_id)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)
        main.app.dependency_overrides.pop(main.admin_session, None)

    def build(self, user_id, files=None, gen_type="script"):
        gen = Generation(user_id=user_id, type=gen_type, input_params=json.dumps({"framework": "QBCore"}),
                         output=json.dumps({"title": "Corner Shop", "framework": "QBCore",
                                            "files": files or resource()}),
                         model="claude-sonnet-5-5", credits_charged=1)
        self.db.add(gen)
        self.db.commit()
        conv = Conversation(user_id=user_id, title="Corner Shop")
        self.db.add(conv)
        self.db.commit()
        self.db.add(ChatMessage(conversation_id=conv.id, role="assistant", kind="build", generation_id=gen.id))
        self.db.commit()
        self.conv_id = conv.id
        return gen.id

    def user(self):
        self.db.expire_all()
        return self.db.get(User, self.user_id)

    def gen(self):
        self.db.expire_all()
        return self.db.get(Generation, self.gen_id)

    def post(self, path, body, client=None):
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client or FakeClient()):
            return self.client.post(f"/generations/{self.gen_id}/ui/{path}", json=body)

    def edit(self, client, base_version=1, expected=0, instruction="make it red"):
        return self.post("edit", {"instruction": instruction, "element": CLOSE_BUTTON, "base_version": base_version,
                                  "expected_credits": expected}, client)

    def info(self):
        r = self.client.get(f"/generations/{self.gen_id}/ui")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def billing_rows(self):
        self.db.expire_all()
        return (self.db.query(Generation).filter(Generation.type.in_(ui_versions.UI_GENERATION_TYPES))
                .order_by(Generation.id).all())


class UiEndpointTest(UiEndpointBase):
    LEGACY_PRICES = True

    def test_info(self):
        info = self.info()
        self.assertEqual(info["version"], 1)
        self.assertEqual(info["free_edits_left"], 2)
        self.assertEqual(info["edit_credits"], 0)
        self.assertEqual(info["redesign_credits"], 1)
        self.assertFalse(info["can_undo"])
        self.assertEqual(info["page"], "html/index.html")
        self.assertEqual(info["resource_name"], "corner-shop")
        # The order Design mode plays them (2026-11-23): screens, then the closers.
        self.assertEqual([(e["value"], e["role"]) for e in info["events"]], [("open", "screen"), ("close", "close")])
        self.assertEqual(info["screens"], [{"label": "/shop", "events": [0]}])
        self.assertEqual({c["name"]: c["response"] for c in info["callbacks"]}, {"close": "ok", "buy": "ok"})
        self.assertEqual([v["kind"] for v in info["versions"]], ["original"])

    def test_a_free_edit_makes_a_version_and_charges_nothing(self):
        r = self.edit(FakeClient(response(GOOD_EDIT)))
        self.assertEqual(r.status_code, 200, r.text)
        events = parse_sse(r.text)
        self.assertEqual([e["type"] for e in events], ["committed", "done"])
        done = events[-1]
        self.assertEqual((done["credits_charged"], done["version"]), (0, 2))
        self.assertEqual(done["ui"]["free_edits_left"], 1)
        self.assertNotIn("files", done["result"])                     # the billing record keeps no second copy
        self.assertIn("#c0392b", {f["name"]: f["content"] for f in done["files"]}["html/style.css"])
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.gen().ui_version, 2)
        (billing,) = self.billing_rows()
        self.assertEqual((billing.type, billing.credits_charged, billing.model), ("ui_edit", 0, "claude-sonnet-5-5"))
        self.assertEqual(json.loads(billing.token_usage)["output_tokens"], 900)
        params = json.loads(billing.input_params)
        self.assertEqual((params["generation_id"], params["free"], params["selector"]),
                         (self.gen_id, True, CLOSE_BUTTON["selector"]))
        row = self.db.query(GenerationVersion).one()
        self.assertEqual((row.version, row.base_version, row.kind, row.billing_generation_id, row.free),
                         (2, 1, "ui_edit", billing.id, True))
        # The build's own record is never rewritten.
        self.assertEqual(json.loads(self.gen().output)["files"], resource())

    def test_the_thread_and_history_show_the_new_version(self):
        self.edit(FakeClient(response(GOOD_EDIT)))
        thread = self.client.get(f"/chat/conversations/{self.conv_id}").json()
        (message,) = thread["messages"]
        self.assertEqual(message["ui_version"], 2)
        self.assertIn("#c0392b", {f["name"]: f["content"] for f in message["files"]}["html/style.css"])
        history = self.client.get("/user/generations").json()
        self.assertEqual([h["id"] for h in history], [self.gen_id])           # the edit record isn't listed
        self.assertIn("#c0392b", {f["name"]: f["content"] for f in history[0]["output"]["files"]}["html/style.css"])
        title, files = main._deployable_files(self.gen(), self.db)
        self.assertIn("#c0392b", {f["name"]: f["content"] for f in files}["html/style.css"])
        import chat_store
        msgs = chat_store.messages_for(self.db, self.conv_id)
        latest = {f["name"]: f["content"] for f in chat_store.latest_files(self.db, msgs)}
        self.assertIn("#c0392b", latest["html/style.css"])           # what "Update script" edits

    def test_two_free_edits_then_one_credit_each(self):
        self.assertEqual(self.edit(FakeClient(response(GOOD_EDIT)), 1, 0).status_code, 200)
        second = GOOD_EDIT.replace("#000", "#c0392b").replace("#c0392b; color: #fff; }\n>>>", "#8e44ad; color: #fff; }\n>>>")
        self.assertEqual(parse_sse(self.edit(FakeClient(response(second)), 2, 0).text)[-1]["credits_charged"], 0)
        self.assertEqual(self.info()["edit_credits"], 1)
        # The page still thinks it's free: refused before anything is taken.
        third = second.replace("#c0392b", "#8e44ad").replace("#8e44ad; color: #fff; }\n>>>", "#27ae60; color: #fff; }\n>>>")
        r = self.edit(FakeClient(response(third)), 3, 0)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "price_changed")
        self.assertEqual(self.user().credits, 5)
        done = parse_sse(self.edit(FakeClient(response(third)), 3, 1).text)[-1]
        self.assertEqual((done["type"], done["credits_charged"], done["version"]), ("done", 1, 4))
        self.assertEqual(self.user().credits, 4)
        self.assertEqual([r.credits_charged for r in self.billing_rows()], [0, 0, 1])

    def test_a_failed_edit_charges_nothing_and_keeps_the_free_edit(self):
        r = self.edit(FakeClient(response(NO_MATCH_EDIT), response(NO_MATCH_EDIT)))
        self.assertEqual(r.status_code, 200)
        error = parse_sse(r.text)[-1]
        self.assertEqual(error["type"], "error")
        self.assertIn("No credit was charged", error["message"])
        self.assertEqual(self.gen().ui_version, None)
        self.assertEqual(self.gen().ui_free_edits_used, 0)
        self.assertEqual(self.info()["free_edits_left"], 2)
        (billing,) = self.billing_rows()
        self.assertIsNone(billing.output)
        self.assertEqual(billing.credits_charged, 0)
        self.assertEqual(json.loads(billing.token_usage)["output_tokens"], 1800)   # both calls' spend recorded
        self.assertEqual(self.db.query(GenerationVersion).count(), 0)
        self.assertNotIn(self.gen_id, main._UI_JOBS)

    def test_a_failed_paid_edit_is_refunded(self):
        g = self.gen()
        g.ui_free_edits_used = 2
        self.db.commit()
        r = self.edit(FakeClient(response(NO_MATCH_EDIT), response(NO_MATCH_EDIT)), expected=1)
        self.assertEqual(parse_sse(r.text)[-1]["type"], "error")
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.gen().ui_free_edits_used, 2)

    def test_a_paid_edit_with_no_credits_is_refused(self):
        g, u = self.gen(), self.user()
        g.ui_free_edits_used, u.credits = 2, 0
        self.db.commit()
        r = self.edit(FakeClient(response(GOOD_EDIT)), expected=1)
        self.assertEqual(r.status_code, 402)
        self.assertNotIn(self.gen_id, main._UI_JOBS)

    def test_undo_restores_the_previous_version_for_free(self):
        self.edit(FakeClient(response(GOOD_EDIT)))
        r = self.client.post(f"/generations/{self.gen_id}/ui/undo", json={"version": 2})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["version"], 1)
        self.assertEqual(body["files"], resource())
        self.assertFalse(body["ui"]["can_undo"])
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.gen().ui_version, 1)
        thread = self.client.get(f"/chat/conversations/{self.conv_id}").json()
        self.assertEqual(thread["messages"][0]["files"], resource())
        # The undone version stays in the history; the next edit starts from version 1 again.
        self.assertEqual([v["version"] for v in body["ui"]["versions"]], [1, 2])
        done = parse_sse(self.edit(FakeClient(response(GOOD_EDIT)), base_version=1).text)[-1]
        self.assertEqual(done["version"], 3)
        self.assertEqual(self.db.query(GenerationVersion).filter_by(version=3).one().base_version, 1)
        # A stale undo is refused.
        r = self.client.post(f"/generations/{self.gen_id}/ui/undo", json={"version": 2})
        self.assertEqual(r.status_code, 409)

    def pins(self, pins, base_version=1, expected=0, instruction="", client=None):
        return self.post("edit", {"pins": pins, "instruction": instruction, "base_version": base_version,
                                  "expected_credits": expected}, client)

    def test_several_pins_are_one_edit_and_one_charge(self):
        """Design mode: every pin goes in one request — one model call, one
        version, one billing row and one credit (or one free edit)."""
        pins = [{"element": TITLE, "instruction": "make it bigger"},
                {"element": CLOSE_BUTTON, "instruction": "make it red"}]
        client = FakeClient(response(TWO_PIN_EDIT))
        done = parse_sse(self.pins(pins, client=client).text)[-1]
        self.assertEqual((done["type"], done["credits_charged"], done["version"]), ("done", 0, 2), done)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(done["ui"]["free_edits_left"], 1)                  # one free edit, not two
        # The free edits used up, the next pins cost one credit in all.
        self.gen().ui_free_edits_used = 2
        self.db.commit()
        third = TWO_PIN_EDIT.replace("2vh", "3vh", 1).replace("3vh; }\n>>>", "4vh; }\n>>>", 1).replace(
            "#000; color: #fff; }\n=======\n.close-btn { background: #c0392b",
            "#c0392b; color: #fff; }\n=======\n.close-btn { background: #27ae60")
        client = FakeClient(response(third))
        done = parse_sse(self.pins(pins, base_version=2, expected=1, client=client).text)[-1]
        self.assertEqual((done["type"], done["credits_charged"], done["version"]), ("done", 1, 3), done)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(self.user().credits, 4)
        self.assertEqual([r.credits_charged for r in self.billing_rows()], [0, 1])
        self.assertEqual(self.db.query(GenerationVersion).count(), 2)
        row = self.db.query(GenerationVersion).filter_by(version=3).one()
        self.assertEqual(row.selector, "#app > h1.title, #app > button.btn.close-btn")
        self.assertEqual(row.instruction, "1. make it bigger\n2. make it red")
        css = {f["name"]: f["content"] for f in done["files"]}["html/style.css"]
        self.assertIn(".title { font-size: 4vh; }", css)
        self.assertIn(".close-btn { background: #27ae60; color: #fff; }", css)

    def test_pins_are_validated_before_anything_is_taken(self):
        pin = {"element": CLOSE_BUTTON, "instruction": "make it red"}
        bad = [
            {"pins": [pin], "element": CLOSE_BUTTON, "instruction": "x" * 5},       # both shapes
            {"pins": [], "instruction": "make it red"},                             # nothing picked
            {"pins": [pin, {"element": TITLE, "instruction": ""}]},                 # pin 2 says nothing
            {"pins": [pin] * 6},                                                     # past UI_EDIT_MAX_PINS
        ]
        for body in bad:
            r = self.post("edit", {**body, "base_version": 1, "expected_credits": 0})
            self.assertEqual(r.status_code, 422, body.keys())
        # Too many words in all: the abuse guard's 413 (CAP_UI_INSTRUCTIONS_CHARS).
        r = self.post("edit", {"pins": [{"element": CLOSE_BUTTON, "instruction": "x" * 2000}] * 2,
                               "instruction": "y" * 10, "base_version": 1, "expected_credits": 0})
        self.assertEqual((r.status_code, r.json()["detail"]["field"]), (413, "ui_instructions"))
        self.assertEqual(self.info()["free_edits_left"], 2)
        self.assertEqual(self.billing_rows(), [])
        # A pin without words is fine when the instruction is for all of them.
        ok = self.pins([pin, {"element": TITLE, "instruction": ""}], instruction="bigger",
                       client=FakeClient(response(TWO_PIN_EDIT)))
        self.assertEqual(parse_sse(ok.text)[-1]["type"], "done")

    def test_restore_shows_any_version_for_free(self):
        self.edit(FakeClient(response(GOOD_EDIT)))
        second = GOOD_EDIT.replace("#000", "#c0392b").replace("#c0392b; color: #fff; }\n>>>", "#8e44ad; color: #fff; }\n>>>")
        self.edit(FakeClient(response(second)), base_version=2)
        restore = lambda version, to: self.client.post(f"/generations/{self.gen_id}/ui/restore",
                                                       json={"version": version, "to": to})
        r = restore(3, 1)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["version"], r.json()["files"]), (1, resource()))
        r = restore(1, 3)
        self.assertEqual(r.json()["version"], 3)
        self.assertIn("#8e44ad", {f["name"]: f["content"] for f in r.json()["files"]}["html/style.css"])
        self.assertEqual([v["version"] for v in r.json()["ui"]["versions"]], [1, 2, 3])
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(restore(1, 2).status_code, 409)                    # not the version shown
        self.assertEqual(restore(3, 9).status_code, 409)                    # no such version
        self.assertEqual(restore(3, 3).status_code, 409)
        self.assertEqual(self.gen().ui_version, 3)
        main._UI_JOBS.add(self.gen_id)
        self.assertEqual(restore(3, 1).json()["detail"]["error"], "busy")
        main._UI_JOBS.clear()
        self.as_user = self.other_id
        self.assertEqual(restore(3, 1).status_code, 404)

    def test_a_stale_base_version_is_refused_before_anything_is_taken(self):
        self.edit(FakeClient(response(GOOD_EDIT)))
        r = self.edit(FakeClient(response(GOOD_EDIT)), base_version=1)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "version_changed")
        self.assertEqual(r.json()["detail"]["version"], 2)
        self.assertEqual(self.info()["free_edits_left"], 1)

    def test_a_version_that_moved_during_the_edit_fails_uncharged(self):
        """Another tab's edit landed while this one ran: the compare-and-swap
        refuses it, and nothing is charged or kept."""
        real = ui_versions.save_version

        def moved(db, gen, base_version, *args, **kwargs):
            db.query(Generation).filter(Generation.id == gen.id).update({Generation.ui_version: 7})
            db.commit()
            return real(db, gen, base_version, *args, **kwargs)

        with mock.patch.object(ui_versions, "save_version", moved):
            r = self.edit(FakeClient(response(GOOD_EDIT)))
        error = parse_sse(r.text)[-1]
        self.assertEqual(error["type"], "error")
        self.assertIn("changed while the edit ran", error["message"])
        self.assertEqual(self.gen().ui_free_edits_used, 0)
        self.assertEqual(self.db.query(GenerationVersion).count(), 0)

    def test_one_job_at_a_time(self):
        main._UI_JOBS.add(self.gen_id)
        r = self.edit(FakeClient(response(GOOD_EDIT)))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "busy")
        self.assertEqual(self.info()["free_edits_left"], 2)

    def test_a_redesign_costs_one_credit_and_keeps_the_lua(self):
        r = self.post("redesign", {"note": "neon", "base_version": 1, "expected_credits": 1},
                      FakeClient(response(GOOD_REDESIGN)))
        done = parse_sse(r.text)[-1]
        self.assertEqual((done["type"], done["credits_charged"], done["version"]), ("done", 1, 2), done)
        self.assertEqual(self.user().credits, 4)
        files = {f["name"]: f["content"] for f in done["files"]}
        self.assertEqual(files["client.lua"], CLIENT)
        self.assertEqual(self.info()["free_edits_left"], 2)             # a redesign never uses a free edit
        (billing,) = self.billing_rows()
        self.assertEqual((billing.type, billing.credits_charged), ("ui_redesign", 1))

    def test_a_failed_redesign_is_refunded(self):
        r = self.post("redesign", {"base_version": 1, "expected_credits": 1},
                      FakeClient(response(NO_BUY_REDESIGN), response(NO_BUY_REDESIGN)))
        self.assertEqual(parse_sse(r.text)[-1]["type"], "error")
        self.assertEqual(self.user().credits, 5)
        self.assertIsNone(self.gen().ui_version)

    def test_only_the_owner_and_only_a_ui(self):
        self.as_user = self.other_id
        self.assertEqual(self.client.get(f"/generations/{self.gen_id}/ui").status_code, 404)
        self.assertEqual(self.edit(FakeClient(response(GOOD_EDIT))).status_code, 404)
        self.assertEqual(self.client.post(f"/generations/{self.gen_id}/ui/undo", json={"version": 2}).status_code,
                         404)
        self.as_user = self.user_id
        no_ui = self.build(self.user_id, files=[f for f in resource() if not f["name"].startswith("html/")])
        self.assertEqual(self.client.get(f"/generations/{no_ui}/ui").status_code, 404)
        fix = self.build(self.user_id, gen_type="fix")
        self.assertEqual(self.client.get(f"/generations/{fix}/ui").status_code, 404)

    def test_the_element_is_validated(self):
        bad = {**CLOSE_BUTTON, "tag": "<script>"}
        r = self.post("edit", {"instruction": "make it red", "element": bad, "base_version": 1, "expected_credits": 0})
        self.assertEqual(r.status_code, 422)
        long_html = {**CLOSE_BUTTON, "html": "x" * 5000}
        r = self.post("edit", {"instruction": "make it red", "element": long_html, "base_version": 1})
        self.assertEqual(r.status_code, 422)

    def test_admin_costs_show_ui_rows(self):
        self.edit(FakeClient(response(GOOD_EDIT)))
        self.post("redesign", {"base_version": 2, "expected_credits": 1}, FakeClient(response(GOOD_REDESIGN)))
        u = self.user()
        u.is_admin = True
        self.db.commit()
        rows = {r["tier"]: r for r in self.client.get("/admin/costs").json()["tiers"]}
        self.assertEqual(rows["ui_edit:standard"]["label"], "UI edits · Standard")
        self.assertEqual(rows["ui_edit:standard"]["output_tokens"], 900)
        self.assertEqual(rows["ui_redesign:standard"]["credits_charged"], 1)
        self.assertGreater(rows["ui_redesign:standard"]["usd_cost"], 0)

    def test_deleting_the_user_deletes_the_versions(self):
        self.edit(FakeClient(response(GOOD_EDIT)))
        ui_versions.delete_for_user(self.db, self.user_id)
        self.db.commit()
        self.assertEqual(self.db.query(GenerationVersion).count(), 0)


class UiStartFailureTest(UiEndpointBase):
    """A job that fails between its hold and its stream gives the credit back
    and frees the generation (2026-11-09: the hold stayed taken and the
    generation busy until the process restarted)."""

    def test_a_job_that_cannot_start_is_refunded_and_not_left_busy(self):
        before = self.user().credits
        with mock.patch.object(main, "_stream_session", side_effect=RuntimeError("no session")):
            r = self.post("redesign", {"instruction": "make it calmer", "base_version": 1,
                                       "expected_credits": main.ui_job_credits("redesign")})
        self.assertEqual(r.status_code, 500, r.text)
        self.assertEqual(r.json()["detail"]["error"], "not_started")
        self.assertEqual(self.user().credits, before)
        self.assertNotIn(self.gen_id, main._UI_JOBS)
        self.assertFalse(self.info()["busy"])


class UiAdminStatsTest(UiEndpointBase):
    def test_a_ui_edit_is_no_generation_in_the_stats(self):
        self.db.get(User, self.user_id).is_admin = True
        self.db.commit()
        before = self.client.get("/admin/stats").json()["total_generations"]
        self.db.add_all([Generation(user_id=self.user_id, type="script", input_params="{}", output="{}"),
                         Generation(user_id=self.user_id, type="ui_edit", input_params="{}", output="{}"),
                         Generation(user_id=self.user_id, type="ui_redesign", input_params="{}", output=None)])
        self.db.commit()
        body = self.client.get("/admin/stats").json()
        self.assertEqual((body["total_generations"] - before, body["failed_generations"]), (1, 0))
        self.assertEqual(body["type_breakdown"]["ui_edit"], 1)


class UiPricesTest(UiEndpointBase):
    """The prices as they are: no free element edits, 1 credit each, a new
    design 2 — every one charged only when it is delivered."""

    def test_info_says_what_each_costs(self):
        info = self.info()
        self.assertEqual((info["free_edits_left"], info["edit_credits"], info["redesign_credits"]), (0, 1, 2))

    def test_an_edit_costs_one_credit(self):
        r = self.edit(FakeClient(response(GOOD_EDIT)), expected=0)          # a page that still shows "free"
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "price_changed"))
        self.assertEqual(self.user().credits, 5)
        done = parse_sse(self.edit(FakeClient(response(GOOD_EDIT)), expected=1).text)[-1]
        self.assertEqual((done["type"], done["credits_charged"]), ("done", 1), done)
        self.assertEqual(self.user().credits, 4)
        self.assertEqual(self.gen().ui_free_edits_used, 0)

    def test_a_failed_edit_is_refunded(self):
        done = parse_sse(self.edit(FakeClient(response(NO_MATCH_EDIT), response(NO_MATCH_EDIT)), expected=1).text)[-1]
        self.assertEqual(done["type"], "error")
        self.assertEqual(self.user().credits, 5)

    def test_a_new_design_costs_two_credits(self):
        r = self.post("redesign", {"note": "", "base_version": 1, "expected_credits": 1},
                      FakeClient(response(GOOD_REDESIGN)))
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "price_changed"))
        done = parse_sse(self.post("redesign", {"note": "", "base_version": 1, "expected_credits": 2},
                                   FakeClient(response(GOOD_REDESIGN))).text)[-1]
        self.assertEqual((done["type"], done["credits_charged"]), ("done", 2), done)
        self.assertEqual(self.user().credits, 3)

    def test_a_new_design_with_one_credit_left_is_refused(self):
        u = self.user()
        u.credits = 1
        self.db.commit()
        r = self.post("redesign", {"note": "", "base_version": 1, "expected_credits": 2},
                      FakeClient(response(GOOD_REDESIGN)))
        self.assertEqual(r.status_code, 402)
        self.assertEqual(self.user().credits, 1)


class UiHoldsTest(UiEndpointBase):
    """A UI job's hold is on record like any other (credit_holds) and is
    settled however the job ends — a row left open would be given back by the
    sweeper two hours later, on top of the job's own outcome."""

    def holds(self):
        self.db.expire_all()
        return [(h.cost, h.status, h.reason) for h in self.db.query(CreditHold).order_by(CreditHold.id)]

    def test_a_delivered_edit_keeps_its_hold(self):
        done = parse_sse(self.edit(FakeClient(response(GOOD_EDIT)), expected=1).text)[-1]
        self.assertEqual(done["type"], "done", done)
        self.assertEqual(self.holds(), [(1, "kept", None)])
        hold = self.db.query(CreditHold).one()
        self.assertEqual(self.db.get(Generation, hold.generation_id).type, "ui_edit")

    def test_a_failed_edit_releases_its_hold(self):
        done = parse_sse(self.edit(FakeClient(response(NO_MATCH_EDIT), response(NO_MATCH_EDIT)), expected=1).text)[-1]
        self.assertEqual(done["type"], "error")
        self.assertEqual(self.holds(), [(1, "released", "refund")])

    def test_a_refused_job_takes_no_hold(self):
        r = self.edit(FakeClient(response(GOOD_EDIT)), expected=0)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.holds(), [])

    def test_a_job_that_cannot_start_releases_its_hold(self):
        with mock.patch.object(main, "_stream_session", side_effect=RuntimeError("no session")):
            r = self.post("redesign", {"instruction": "make it calmer", "base_version": 1,
                                       "expected_credits": main.ui_job_credits("redesign")})
        self.assertEqual(r.status_code, 500, r.text)
        self.assertEqual(self.holds(), [(main.ui_job_credits("redesign"), "released", "refund")])
        self.assertEqual(self.user().credits, 5)

    def test_a_job_over_the_run_ceiling_is_stopped_refunded_and_frees_the_generation(self):
        # main.RUN_MAX_SECONDS: a job that outlived its hold's two hours was
        # delivered uncharged; a stopped one must not leave the generation busy.
        class SlowStream(FakeStream):
            async def get_final_message(self):
                await asyncio.sleep(1.0)
                return self.resp

        class SlowClient:
            def __init__(self, resp):
                self.messages = mock.Mock(stream=lambda **kwargs: SlowStream(resp))

        with mock.patch.object(main, "RUN_MAX_SECONDS", 0.05):
            last = parse_sse(self.edit(SlowClient(response(GOOD_EDIT)), expected=1).text)[-1]
        self.assertEqual(last["type"], "error", last)
        self.assertIn("was stopped after", last["message"])
        self.assertEqual(self.holds(), [(1, "released", "refund")])
        self.assertEqual(self.user().credits, 5)
        info = self.info()
        self.assertFalse(info["busy"], "the generation is free for the next job")
        self.assertEqual(info["version"], 1, "nothing was saved")
        self.assertEqual(parse_sse(self.edit(FakeClient(response(GOOD_EDIT)), expected=1).text)[-1]["type"], "done")


RESTYLE = """WHAT I CHANGED
- html/style.css: a dark cyan look.

=== html/style.css ===
<<<<<<< SEARCH
.shop { position: absolute; right: 4vw; top: 20vh; width: 24vw; background: #111; color: #eee; }
=======
.shop { position: absolute; right: 4vw; top: 20vh; width: 24vw; background: #0b0f1a; color: #e6f7ff; border: 1px solid #00e5ff; }
>>>>>>> REPLACE
"""
# Posts to 'exit' instead of 'close': the Lua waits for 'close' and registers no 'exit'.
RESTYLE_EXIT = RESTYLE + """
=== html/script.js ===
<<<<<<< SEARCH
    fetch(`https://${GetParentResourceName()}/close`, { method: 'POST', body: '{}' });
=======
    fetch(`https://${GetParentResourceName()}/exit`, { method: 'POST', body: '{}' });
>>>>>>> REPLACE
"""


def big_ui(pad_bytes):
    """The shop with its script padded past the redesign's cap by comment
    lines (short ones: a line over 3000 characters reads as a minified bundle,
    which the contract reader skips)."""
    pad = "".join(f"// {'x' * 76}\n" for _ in range(pad_bytes // 80 + 1))
    return [{**f, "content": f["content"] + "\n" + pad} if f["name"] == "html/script.js" else f
            for f in resource()]


class UiRestyleTest(UiEndpointBase):
    """A UI past UI_REDESIGN_MAX_CODE_BYTES (a phone's 90 KB) gets its new
    design as a restyle — SEARCH/REPLACE edits — at the same one credit; it
    used to be refused outright."""

    def setUp(self):
        super().setUp()
        self.gen_id = self.build(self.user_id, files=big_ui(45_000))

    def test_the_page_is_told_how_new_design_works(self):
        self.assertEqual(self.info()["redesign"], "restyle")
        self.gen_id = self.build(self.user_id)
        self.assertEqual(self.info()["redesign"], "redesign")
        self.gen_id = self.build(self.user_id, files=big_ui(model_tiers.UI_RESTYLE_MAX_CODE_BYTES))
        self.assertIsNone(self.info()["redesign"])

    def test_a_big_ui_is_restyled_with_edits_for_one_credit(self):
        client = FakeClient(response(RESTYLE))
        r = self.post("redesign", {"note": "dark and cyan", "base_version": 1, "expected_credits": 2}, client)
        done = parse_sse(r.text)[-1]
        self.assertEqual((done["type"], done["credits_charged"], done["version"]), ("done", 2, 2), done)
        self.assertEqual(self.user().credits, 3)
        call = client.calls[0]
        self.assertTrue(call["system"][0]["text"].startswith("You restyle the NUI page"))
        self.assertEqual(call["max_tokens"], model_tiers.UI_RESTYLE_MAX_TOKENS)
        message = call["messages"][0]["content"]
        for name in ("html/index.html", "html/style.css", "html/script.js"):
            self.assertIn(f"=== {name} ===", message)
        self.assertNotIn("=== client.lua ===", message)
        self.assertIn("dark and cyan", message)
        files = {f["name"]: f["content"] for f in done["files"]}
        self.assertIn("border: 1px solid #00e5ff", files["html/style.css"])
        self.assertEqual(files["html/script.js"], big_ui(45_000)[5]["content"])        # untouched
        self.assertEqual(files["client.lua"], CLIENT)
        (billing,) = self.billing_rows()
        self.assertEqual((billing.type, billing.credits_charged), ("ui_redesign", 2))
        self.assertEqual(json.loads(billing.input_params)["mode"], "restyle")
        self.assertEqual(self.db.query(GenerationVersion).one().kind, "ui_redesign")

    def test_a_restyle_that_breaks_the_contract_is_retried(self):
        client = FakeClient(response(RESTYLE_EXIT), response(RESTYLE))
        done = parse_sse(self.post("redesign", {"note": "", "base_version": 1, "expected_credits": 2}, client).text)[-1]
        self.assertEqual(done["type"], "done", done)
        correction = client.calls[1]["messages"][2]["content"]
        self.assertIn("never posts to the NUI callback 'close'", correction)
        self.assertIn("posts to 'exit', which the Lua doesn't register", correction)

    def test_a_restyle_that_keeps_breaking_it_is_never_charged(self):
        client = FakeClient(response(RESTYLE_EXIT), response(RESTYLE_EXIT))
        error = parse_sse(self.post("redesign", {"note": "", "base_version": 1, "expected_credits": 2}, client).text)[-1]
        self.assertEqual(error["type"], "error")
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.db.query(GenerationVersion).count(), 0)

    def test_past_the_restyle_cap_is_refused_before_anything_is_taken(self):
        self.gen_id = self.build(self.user_id, files=big_ui(model_tiers.UI_RESTYLE_MAX_CODE_BYTES))
        r = self.post("redesign", {"note": "", "base_version": 1, "expected_credits": 2})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["detail"]["error"], "too_large")
        self.assertIn("element by element", r.json()["detail"]["message"])
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.billing_rows(), [])


# ─── Try another look (design variety, 2026-12-11) ───────────────────────────

import ui_kit  # noqa: E402

KIT1_CSS = (Path(__file__).resolve().parent / "fixtures" / "ui_kit" / "kit1.css").read_text()
KIT_HTML = (HTML.replace('<html lang="en">', '<html lang="en" data-theme="minimal">')
            .replace('<link rel="stylesheet" href="style.css">',
                     '<link rel="stylesheet" href="kit.css">\n    <link rel="stylesheet" href="style.css">')
            .replace('<div id="app" class="shop hidden">', '<div id="app" class="screen shop hidden" data-layout="grid">'))


def kit_resource(kit_css=None, script_pad=0):
    """The corner shop on the UI kit: CLEAN MINIMAL, CARD GRID."""
    out = []
    for f in resource():
        if f["name"] == "html/index.html":
            f = {**f, "content": KIT_HTML}
        elif f["name"] == "fxmanifest.lua":
            f = {**f, "content": f["content"].replace("'html/index.html',", "'html/index.html',\n    'html/kit.css',")}
        elif f["name"] == "html/script.js" and script_pad:
            f = {**f, "content": f["content"] + "\n" + "".join(f"// {'x' * 76}\n" for _ in range(script_pad // 80 + 1))}
        out.append(f)
    return out + [{"name": "html/kit.css", "language": "css", "content": kit_css or ui_kit.kit_css()}]


def look_answer(look, base=KIT_HTML):
    accent = f' data-accent="{look.accent}"' if look.accent else ""
    html = (base.replace('data-theme="minimal"', f'data-theme="{look.theme}"{accent}')
            .replace('data-layout="grid"', f'data-layout="{look.variant("panel")}"'))
    return redesign_answer(html=html)


class UiAnotherLookTest(UiEndpointBase):
    """Design mode's "Try another look": the redesign job at its own price,
    told a theme and layout of the kit this UI has not had."""

    def setUp(self):
        super().setUp()
        self.gen_id = self.build(self.user_id, files=kit_resource())
        self.current = ui_kit.page_look(kit_resource())

    def target(self, used=None, recent=(), layout=True, current=None):
        return ui_kit.another_look(current or self.current, "Corner Shop", used or [self.current], list(recent),
                                   layout=layout)

    def another(self, client, base_version=1, expected=None, note=""):
        return self.post("redesign", {"note": note, "base_version": base_version, "another_look": True,
                                      "expected_credits": model_tiers.UI_REDESIGN_CREDITS if expected is None
                                      else expected}, client)

    def test_info_names_the_look(self):
        info = self.info()
        self.assertEqual(info["look"]["label"], "CLEAN MINIMAL · CARD GRID")
        self.assertEqual((info["look"]["theme"], info["redesign"]), ("minimal", "redesign"))
        self.gen_id = self.build(self.user_id)
        self.assertIsNone(self.info()["look"])                           # not built on the kit

    def test_a_new_look_at_the_new_design_price(self):
        look = self.target()
        self.assertNotEqual((look.theme, look.variant("panel")), ("minimal", "grid"))
        client = FakeClient(response(look_answer(look)))
        done = parse_sse(self.another(client).text)[-1]
        self.assertEqual((done["type"], done["credits_charged"], done["version"]),
                         ("done", model_tiers.UI_REDESIGN_CREDITS, 2), done)
        self.assertEqual(self.user().credits, 5 - model_tiers.UI_REDESIGN_CREDITS)
        files = {f["name"]: f["content"] for f in done["files"]}
        self.assertEqual(files["client.lua"], CLIENT)                    # the Lua as it was
        self.assertEqual(files["html/kit.css"], ui_kit.kit_css())
        self.assertEqual(ui_kit.page_look(done["files"]), look)
        system = "".join(block["text"] for block in client.calls[0]["system"])
        self.assertIn(f"Layout {ui_kit.VARIANTS['panel'][look.variant('panel')].name} (", system)
        for key, variant in ui_kit.VARIANTS["panel"].items():           # that layout's skeleton alone
            if key != look.variant("panel"):
                self.assertNotIn(f"Layout {variant.name} (", system)
        self.assertIn(f'data-layout="{look.variant("panel")}"', system)
        self.assertIn(f'data-theme="{look.theme}"', client.calls[0]["messages"][0]["content"])
        (billing,) = self.billing_rows()
        params = json.loads(billing.input_params)
        self.assertEqual((params["mode"], params["another_look"], params["look"]), ("redesign", True, look.record()))
        (version,) = self.db.query(GenerationVersion).all()
        self.assertEqual(version.instruction, f"Another look: {look.label()}")
        self.assertEqual(self.info()["look"]["label"], look.label())

    def test_the_next_one_is_a_look_this_ui_has_not_had(self):
        first = self.target()
        parse_sse(self.another(FakeClient(response(look_answer(first)))).text)
        second = self.target(used=[self.current, first], current=first)
        self.assertNotIn((second.theme, second.variant("panel")),
                         {(l.theme, l.variant("panel")) for l in (self.current, first)})
        done = parse_sse(self.another(FakeClient(response(look_answer(second))), base_version=2).text)[-1]
        self.assertEqual(done["type"], "done", done)
        self.assertEqual(done["version"], 3)
        # Undo is free and goes back one look.
        r = self.client.post(f"/generations/{self.gen_id}/ui/undo", json={"version": 3})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(ui_kit.page_look(r.json()["files"]), first)
        self.assertEqual(self.user().credits, 5 - 2 * model_tiers.UI_REDESIGN_CREDITS)

    def test_a_stale_price_or_a_running_job_is_refused(self):
        r = self.another(FakeClient(), expected=model_tiers.UI_REDESIGN_CREDITS - 1)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "price_changed"))
        main._UI_JOBS.add(self.gen_id)
        try:
            r = self.another(FakeClient())
        finally:
            main._UI_JOBS.clear()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "busy"))
        r = self.another(FakeClient(), base_version=2)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "version_changed"))
        self.assertEqual(self.user().credits, 5)

    def test_an_answer_that_keeps_the_old_look_is_retried(self):
        look = self.target()
        client = FakeClient(response(GOOD_REDESIGN.replace(HTML, KIT_HTML)), response(look_answer(look)))
        done = parse_sse(self.another(client).text)[-1]
        self.assertEqual(done["type"], "done", done)
        correction = client.calls[1]["messages"][2]["content"]
        self.assertIn(f'data-theme="{look.theme}"', correction)
        self.assertIn(f'data-layout="{look.variant("panel")}"', correction)

    def test_one_that_keeps_it_twice_is_never_charged(self):
        same = response(GOOD_REDESIGN.replace(HTML, KIT_HTML))
        error = parse_sse(self.another(FakeClient(same, same)).text)[-1]
        self.assertEqual(error["type"], "error")
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.db.query(GenerationVersion).count(), 0)
        self.assertEqual(self.db.query(CreditHold).one().status, "released")

    def test_a_page_not_built_on_the_kit_is_refused_before_anything_is_taken(self):
        self.gen_id = self.build(self.user_id)
        r = self.another(FakeClient(response(GOOD_REDESIGN)))
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (400, "no_kit"))
        self.assertIn("Nothing was charged", r.json()["detail"]["message"])
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(self.db.query(CreditHold).count(), 0)

    def test_a_ui_too_big_to_rearrange_changes_its_colours_only(self):
        self.gen_id = self.build(self.user_id, files=kit_resource(script_pad=45_000))
        self.assertEqual(self.info()["redesign"], "restyle")
        look = self.target(layout=False)
        self.assertEqual(look.variants, self.current.variants)
        accent = f' data-accent="{look.accent}"' if look.accent else ""
        restyle = ("WHAT I CHANGED\n- html/index.html: the new theme.\n\n=== html/index.html ===\n<<<<<<< SEARCH\n"
                   '<html lang="en" data-theme="minimal">\n=======\n'
                   f'<html lang="en" data-theme="{look.theme}"{accent}>\n>>>>>>> REPLACE\n')
        client = FakeClient(response(restyle))
        done = parse_sse(self.another(client).text)[-1]
        self.assertEqual((done["type"], done["credits_charged"]), ("done", model_tiers.UI_REDESIGN_CREDITS), done)
        self.assertTrue(client.calls[0]["system"][0]["text"].startswith("You restyle the NUI page"))
        self.assertIn("The layout stays as it is.", client.calls[0]["messages"][0]["content"])
        self.assertEqual(ui_kit.page_look(done["files"]), look)
        (version,) = self.db.query(GenerationVersion).all()
        self.assertEqual(version.instruction,
                         f"Another look: {look.label()} (colours only: this UI is too big to rearrange)")
        (billing,) = self.billing_rows()
        self.assertEqual(json.loads(billing.input_params)["mode"], "restyle")

    def test_a_page_on_the_first_kit_gets_the_current_one(self):
        self.gen_id = self.build(self.user_id, files=kit_resource(kit_css=KIT1_CSS))
        look = self.target()
        done = parse_sse(self.another(FakeClient(response(look_answer(look)))).text)[-1]
        self.assertEqual(done["type"], "done", done)
        files = {f["name"]: f["content"] for f in done["files"]}
        self.assertEqual(files["html/kit.css"], ui_kit.kit_css())
        # A plain New design leaves that page's kit as it is.
        self.gen_id = self.build(self.user_id, files=kit_resource(kit_css=KIT1_CSS))
        done = parse_sse(self.post("redesign", {"note": "", "base_version": 1,
                                                "expected_credits": model_tiers.UI_REDESIGN_CREDITS},
                                   FakeClient(response(GOOD_REDESIGN.replace(HTML, KIT_HTML)))).text)[-1]
        self.assertEqual(done["type"], "done", done)
        self.assertEqual({f["name"]: f["content"] for f in done["files"]}["html/kit.css"], KIT1_CSS)

    def test_the_accounts_last_looks_are_avoided_where_possible(self):
        recent = [self.target()]
        other = self.build(self.user_id, files=kit_resource())
        gen = self.db.get(Generation, other)
        out = json.loads(gen.output)
        out["files"] = [{**f, "content": look_answer(recent[0]).split("=== html/style.css ===")[0]
                         .replace("=== html/index.html ===\n", "")} if f["name"] == "html/index.html" else f
                        for f in out["files"]]
        gen.output = json.dumps(out)
        gen.input_params = json.dumps({"framework": "QBCore", "conversation_id": self.conv_id,
                                       "look": recent[0].record()})
        self.db.commit()
        look = self.target(recent=recent)
        self.assertFalse(ui_kit.repeats(look, recent[0]))
        client = FakeClient(response(look_answer(look)))
        done = parse_sse(self.another(client).text)[-1]
        self.assertEqual(done["type"], "done", done)
        self.assertEqual(ui_kit.page_look(done["files"]), look)


class UiVersionsLoadTest(unittest.TestCase):
    """A chat or history page reads one version of each script; the history
    lists every version's numbers. Neither parses every version's whole files."""

    def setUp(self):
        self.db = make_session()
        user = User(email="v@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.gen = Generation(user_id=user.id, type="script", input_params="{}", output=json.dumps({"files": resource()}))
        self.db.add(self.gen)
        self.db.commit()
        for version in range(2, 6):
            ui_versions.save_version(self.db, self.gen, version - 1, ui_versions.EDIT_TYPE, resource(), [
                {"name": "html/style.css", "diff": "x"}])
        gen_id = self.gen.id
        self.db.expunge_all()
        self.gen = self.db.get(Generation, gen_id)

    def loaded(self):
        return [o for o in self.db.identity_map.values() if isinstance(o, GenerationVersion)]

    def test_a_page_of_scripts_loads_only_the_version_each_shows(self):
        rows = ui_versions.current_rows(self.db, [self.gen])
        self.assertEqual(rows[self.gen.id].version, 5)
        self.assertEqual([r.version for r in self.loaded()], [5])

    def test_the_history_never_loads_every_versions_files(self):
        info = ui_versions.info(self.db, self.gen)
        self.assertEqual([v["version"] for v in info["versions"]], [1, 2, 3, 4, 5])
        self.assertEqual(info["changes"], [{"name": "html/style.css", "diff": "x"}])
        for row in self.loaded():
            self.assertIn("files", sa_inspect(row).unloaded)


class UiOverviewTest(unittest.TestCase):
    def test_ui_jobs_are_never_builds(self):
        from datetime import datetime
        now = datetime(2026, 10, 26, 12)
        usage = {"input_tokens": 9000, "output_tokens": 900}
        facts = [admin_metrics.GenFact(1, now, 1, "script", "claude-sonnet-5-5", usage, 1, False, False, "QBCore", 1),
                 admin_metrics.GenFact(2, now, 1, "ui_edit", "claude-sonnet-5-5", usage, 0, False, False, "QBCore", None),
                 admin_metrics.GenFact(3, now, 1, "ui_redesign", "claude-sonnet-5-5", usage, 1, True, False, None, None)]
        out = admin_metrics.overview([], facts, [], now)
        self.assertEqual(out["reliability"]["attempts"], 1)
        self.assertEqual(out["periods"][0]["generations"], 1)
        rows = {r["tier"]: r for r in out["tiers"]}
        self.assertEqual(rows["ui_edit:standard"]["generations"], 1)
        self.assertEqual(rows["ui_redesign:standard"]["failed"], 1)
        self.assertIn("ui", {c["key"] for c in out["cost_split"]})


if __name__ == "__main__":
    unittest.main()
