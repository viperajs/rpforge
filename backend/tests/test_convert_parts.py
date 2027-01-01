"""A conversion priced by its lines, continued at its output limit, and a
whole resource converted file by file (2026-12-06).

On 6 December 2026 one user's [vehicleshops] resource failed to convert three
times in a row (#264 cancelled by a deploy, #265 cut off mid-string, #266 an
em dash where `--` belonged). Behind #265: a conversion had no cost cap, so a
call that stopped at its output limit was never continued, and a whole
resource went to the model as one blind call however big it was.

- model_tiers: a conversion costs its tier's price up to
  CONVERT_INCLUDED_LINES lines of Lua and JavaScript and CONVERT_STEP_CREDITS
  more for each further CONVERT_STEP_LINES; its cost cap grows with them.
- One call: stopped at its output limit, it is continued while the cap pays.
- In parts: the source is cached once, each call converts a group of files
  with the converted ones before it, files with no Lua or JavaScript come back
  as they were sent, a file with a problem is converted again alone, and a
  conversion that runs out of room is refused as cut off, never delivered.
- The chat: a conversion is priced by its size (size_quote.py, 2026-12-07) —
  a price above the tier's own is shown and confirmed before any hold, and a
  whole resource past the included lines runs in parts. On credits v2 the
  line price and its own confirmation stay.

Every model call is a fake (test_build_parts.Client): nothing reaches the API.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import credits_v2  # noqa: E402
import model_tiers  # noqa: E402
from model_tiers import TIERS  # noqa: E402
from pricing import COST_FLOOR_PER_CREDIT  # noqa: E402
from test_build_parts import Client, done, files_of, run, texts  # noqa: E402

PLUS = model_tiers.tier_model("plus")
RESOURCE = model_tiers.CONVERT_RESOURCE_CREDITS      # the least a whole-resource conversion costs
RATE = admin_metrics.USD_TO_EUR
USAGE = {"input_tokens": 2000, "output_tokens": 1500, "cache_read_input_tokens": 9000,
         "cache_creation_input_tokens": 0}

MANIFEST_ESX = ("fx_version 'cerulean'\ngame 'gta5'\n\nshared_scripts {\n    '@es_extended/imports.lua',\n"
                "    'config.lua'\n}\nserver_script 'server/main.lua'\nclient_script 'client/main.lua'\n"
                "ui_page 'html/index.html'\nfiles {\n    'html/index.html'\n}\ndependency 'es_extended'\n")
CONFIG = "Config = {}\nConfig.Price = 100\n"
HTML = "<!DOCTYPE html>\n<html><body><p>Shop</p></body></html>\n"


def esx_lines(n: int, side: str) -> str:
    """An ESX file of `n` lines: one framework line, then plain code."""
    body = [f"-- {side} line {i}" if i % 2 else f"local v{i} = {i}" for i in range(n - 1)]
    return "\n".join(["ESX = exports['es_extended']:getSharedObject()"] + body) + "\n"


def source(server_lines=700, client_lines=300) -> "list[dict]":
    return [{"name": "fxmanifest.lua", "content": MANIFEST_ESX},
            {"name": "config.lua", "content": CONFIG},
            {"name": "server/main.lua", "content": esx_lines(server_lines, "server")},
            {"name": "client/main.lua", "content": esx_lines(client_lines, "client")},
            {"name": "html/index.html", "content": HTML}]


def pasted(files) -> str:
    return "\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files)


MANIFEST_QB = ("fx_version 'cerulean'\ngame 'gta5'\n\nshared_script 'config.lua'\nserver_script 'server/main.lua'\n"
               "client_script 'client/main.lua'\nui_page 'html/index.html'\nfiles {\n    'html/index.html'\n}\n"
               "dependency 'qb-core'\n")
QB_SERVER = "local QBCore = exports['qb-core']:GetCoreObject()\nprint(Config.Price)\n"
QB_CLIENT = "local QBCore = exports['qb-core']:GetCoreObject()\nprint('client', Config.Price)\n"
PART_1 = f"=== fxmanifest.lua ===\n{MANIFEST_QB}\n=== config.lua ===\n{CONFIG}"
PART_2 = f"=== server/main.lua ===\n{QB_SERVER}"
PART_3 = f"=== client/main.lua ===\n{QB_CLIENT}\nINSTALLATION:\nensure vehicleshop\n"


def convert(client, code, credits=None, in_parts=False, to="QBCore"):
    return run(lambda: ai_generator.stream_convert_script(code, "ESX", to, model=PLUS, credits=credits,
                                                          in_parts=in_parts), client)


# ── model_tiers ───────────────────────────────────────────────────────────────

class LinePriceTest(unittest.TestCase):
    def test_the_owners_rule(self):
        self.assertEqual((model_tiers.CONVERT_INCLUDED_LINES, model_tiers.CONVERT_STEP_LINES,
                          model_tiers.CONVERT_STEP_CREDITS), (800, 800, 2))

    def test_up_to_the_included_lines_it_is_the_tiers_price(self):
        for lines in (0, 1, 799, 800):
            self.assertEqual(model_tiers.convert_credits("standard", lines), TIERS["standard"]["credits"])
            self.assertEqual(model_tiers.convert_credits("plus", lines), RESOURCE)
            self.assertFalse(model_tiers.convert_in_parts(lines))

    def test_every_further_step_or_part_of_one_costs_two_more(self):
        self.assertEqual(model_tiers.convert_credits("plus", 801), RESOURCE + 2)
        self.assertEqual(model_tiers.convert_credits("plus", 1600), RESOURCE + 2)
        self.assertEqual(model_tiers.convert_credits("plus", 1601), RESOURCE + 4)
        self.assertEqual(model_tiers.convert_credits("standard", 2500), TIERS["standard"]["credits"] + 6)
        self.assertTrue(model_tiers.convert_in_parts(801))

    def test_the_cap_grows_by_the_floor_for_each_credit_over_the_tiers_price(self):
        price = TIERS["plus"]["credits"]
        base = model_tiers.BUILD_COST_CAP_EUR["plus"] / RATE
        self.assertAlmostEqual(model_tiers.convert_cost_cap_usd("plus", price, RATE), base)
        for credits in (RESOURCE, RESOURCE + 4):
            cap = model_tiers.convert_cost_cap_usd("plus", credits, RATE)
            self.assertAlmostEqual(cap, base + (credits - price) * COST_FLOOR_PER_CREDIT / RATE)
            self.assertLessEqual(cap * RATE, credits * COST_FLOOR_PER_CREDIT)      # what the credits net

    def test_before_credits_v2_the_charge_is_the_line_price(self):
        with mock.patch.object(credits_v2, "live", return_value=False):
            self.assertEqual(credits_v2.convert_price("plus", 90_000, 2000),
                             model_tiers.convert_credits("plus", 2000))
            self.assertEqual(credits_v2.convert_price("plus", 90_000), RESOURCE)

    def test_the_catalog_says_a_conversion_is_quoted_by_its_size(self):
        # Until credits v2 the price comes from POST /chat/quote, never from a
        # rule the page applies itself (2026-12-07).
        with mock.patch.object(credits_v2, "live", return_value=False):
            prices = credits_v2.tier_prices()
        for tier in prices:
            self.assertIs(prices[tier]["size_quote"], True)
            self.assertNotIn("convert_lines", prices[tier])
        with mock.patch.object(credits_v2, "live", return_value=True):
            self.assertNotIn("size_quote", credits_v2.tier_prices()["standard"])


class LineCountTest(unittest.TestCase):
    def test_a_whole_resource_counts_its_lua_and_javascript(self):
        files = source(10, 5) + [{"name": "html/app.js", "content": "let a = 1;\n\nlet b = 2;\n"},
                                 {"name": "html/style.css", "content": "a{}\n" * 50}]
        expected = (MANIFEST_ESX.count("\n") - MANIFEST_ESX.count("\n\n")) + 2 + 10 + 5 + 2
        self.assertEqual(ai_generator.convert_lines(pasted(files)), expected)

    def test_blank_lines_never_count(self):
        self.assertEqual(ai_generator.convert_lines("local a = 1\n\n   \n\t\nprint(a)\n"), 2)

    def test_a_single_file_counts_every_line(self):
        self.assertEqual(ai_generator.convert_lines("ESX = nil\n-- a comment\nprint(1)"), 3)

    def test_nothing_is_nothing(self):
        self.assertEqual(ai_generator.convert_lines(""), 0)


class PartsPlanTest(unittest.TestCase):
    def test_manifest_config_shared_server_client_then_the_rest(self):
        files = [{"name": n, "content": "x\n"} for n in
                 ("client/main.lua", "html/app.js", "server/main.lua", "shared/items.lua", "config.lua",
                  "fxmanifest.lua")]
        order = [f["name"] for part in ai_generator.convert_parts(files) for f in part]
        self.assertEqual(order, ["fxmanifest.lua", "config.lua", "shared/items.lua", "server/main.lua",
                                 "client/main.lua", "html/app.js"])

    def test_small_files_share_a_call_and_a_big_one_has_its_own(self):
        lua = [f for f in source() if f["name"].endswith(".lua")]
        parts = ai_generator.convert_parts(lua)
        self.assertEqual([[f["name"] for f in p] for p in parts],
                         [["fxmanifest.lua", "config.lua"], ["server/main.lua"], ["client/main.lua"]])

    def test_a_call_holds_at_most_so_many_files(self):
        files = [{"name": f"client/f{i}.lua", "content": "x\n"} for i in range(20)]
        self.assertTrue(all(len(p) <= ai_generator.CONVERT_PART_MAX_FILES
                            for p in ai_generator.convert_parts(files)))


# ── one call ──────────────────────────────────────────────────────────────────

class OneCallTest(unittest.TestCase):
    CODE = "ESX = exports['es_extended']:getSharedObject()\nprint(1)\n"
    CUT = "=== output.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\nlocal a = 1\nprint(a +"
    REST = "=== output.lua ===\nprint(a + 1)\n"

    def test_a_call_stopped_at_its_output_limit_is_continued(self):
        """#265's shape: until 2026-12-06 a conversion had no cap and was cut off."""
        client = Client((self.CUT, "max_tokens", dict(USAGE, output_tokens=20_000)), (self.REST, "end_turn", USAGE))
        result = done(convert(client, self.CODE))
        self.assertEqual(len(client.requests), 2)
        self.assertEqual(result["continuations"], 1)
        content = result["files"][0]["content"]
        self.assertIn("print(a + 1)", content)
        self.assertNotIn("es_extended", content)
        self.assertFalse(result["truncated"])

    def test_the_continuation_stays_under_the_cap(self):
        client = Client((self.CUT, "max_tokens", dict(USAGE, output_tokens=44_000)), (self.REST, "end_turn", USAGE))
        convert(client, self.CODE)
        cap = model_tiers.convert_cost_cap_usd("plus", RESOURCE, RATE)
        spent = model_tiers.usage_cost_usd(PLUS, dict(USAGE, output_tokens=44_000))
        out = model_tiers.PRICING[PLUS]["output"] / 1e6
        self.assertLessEqual(spent + client.requests[1]["max_tokens"] * out, cap)


# ── in parts ──────────────────────────────────────────────────────────────────

class InPartsTest(unittest.TestCase):
    def convert(self, *answers, files=None, credits=8):
        client = Client(*answers)
        return client, convert(client, pasted(files or source()), credits=credits, in_parts=True)

    def test_each_call_converts_its_group_with_the_converted_files_before_it(self):
        client, events = self.convert((PART_1, "end_turn", USAGE), (PART_2, "end_turn", USAGE),
                                      (PART_3, "end_turn", USAGE))
        result = done(events)
        self.assertEqual(len(client.requests), 3)
        first, second, third = (texts(r) for r in client.requests)
        # The source resource is the same cached head of every call.
        self.assertTrue(first[0] == second[0] == third[0])
        self.assertIn("=== server/main.lua ===\nESX = exports['es_extended']", first[0])
        self.assertEqual(client.requests[0]["messages"][0]["content"][0]["cache_control"], {"type": "ephemeral"})
        self.assertIn("`fxmanifest.lua`, `config.lua`", first[-1])
        self.assertIn("`server/main.lua`", second[-1])
        # The files converted before a call are in it, as written.
        self.assertIn(f"=== config.lua ===\n{CONFIG.strip()}", second[1:-1][-1] if second[1:-1] else "")
        self.assertIn("=== server/main.lua ===", "\n".join(third[1:-1]))
        got = files_of(result)
        self.assertEqual(got["server/main.lua"].strip(), QB_SERVER.strip())
        self.assertEqual(got["client/main.lua"].strip(), QB_CLIENT.strip())
        self.assertEqual(result["parts"], 3)

    def test_sql_comes_back_as_sent_and_is_not_priced(self):
        """As a conversion in one call passes SQL schema files through
        unchanged, the parts never send one to the model (the 2026-12-06
        replay had spent a part and its continuation writing one out)."""
        sql = {"name": "vehicleshop.sql", "content": "CREATE TABLE IF NOT EXISTS `owned_vehicles` (\n  `plate` varchar(12)\n);\n"}
        files = source() + [sql]
        self.assertEqual(ai_generator.convert_lines(pasted(files)), ai_generator.convert_lines(pasted(source())))
        client, events = self.convert((PART_1, "end_turn", USAGE), (PART_2, "end_turn", USAGE),
                                      (PART_3, "end_turn", USAGE), files=files)
        result = done(events)
        self.assertEqual(len(client.requests), 3)
        self.assertFalse(any("vehicleshop.sql`" in texts(r)[-1] for r in client.requests))
        self.assertEqual(files_of(result)["vehicleshop.sql"].strip(), sql["content"].strip())

    def test_the_lua_is_told_to_keep_the_names_of_an_sql_file_that_is_not_converted(self):
        sql = {"name": "vehicleshop.sql", "content": "CREATE TABLE `shop_log` (\n  `identifier` varchar(60)\n);\n"}
        told = "`vehicleshop.sql` is not converted"
        for files, expected in ((source() + [sql], True), (source(), False)):
            client, _ = self.convert((PART_1, "end_turn", USAGE), (PART_2, "end_turn", USAGE),
                                     (PART_3, "end_turn", USAGE), files=files)
            for request in client.requests:
                self.assertEqual(told in texts(request)[0], expected)

    def test_files_without_framework_code_come_back_as_sent(self):
        _, events = self.convert((PART_1, "end_turn", USAGE), (PART_2, "end_turn", USAGE),
                                 (PART_3, "end_turn", USAGE))
        self.assertEqual(files_of(done(events))["html/index.html"].strip(), HTML.strip())

    def test_a_section_banner_in_a_step_is_that_files_code(self):
        """Audit 2026-12-09 (H2): only a header naming one of the step's files
        starts a block. A `-- === Events ===` banner had cut the converted
        file there — delivered and charged without its handlers."""
        part_2 = PART_2 + "\n-- === Events ===\nRegisterNetEvent('shop:buy', function(item)\n    print(item)\nend)\n"
        _, events = self.convert((PART_1, "end_turn", USAGE), (part_2, "end_turn", USAGE),
                                 (PART_3, "end_turn", USAGE))
        got = files_of(done(events))
        self.assertEqual(got["server/main.lua"], part_2.split("\n", 1)[1].strip())
        self.assertNotIn("Events", got)

    def test_a_banner_on_a_files_first_line_is_its_first_line(self):
        part_2 = PART_2.replace("===\n", "===\n-- === Server ===\n", 1)
        _, events = self.convert((PART_1, "end_turn", USAGE), (part_2, "end_turn", USAGE),
                                 (PART_3, "end_turn", USAGE))
        self.assertTrue(files_of(done(events))["server/main.lua"].startswith("-- === Server ===\nlocal QBCore"))

    def test_a_step_of_two_files_with_a_banner_is_still_two_files(self):
        part_1 = PART_1.replace("Config.Price = 100\n", "-- === Prices ===\nConfig.Price = 100\n")
        _, events = self.convert((part_1, "end_turn", USAGE), (PART_2, "end_turn", USAGE),
                                 (PART_3, "end_turn", USAGE))
        got = files_of(done(events))
        self.assertEqual(got["config.lua"], "Config = {}\n-- === Prices ===\nConfig.Price = 100")
        self.assertTrue(got["fxmanifest.lua"].startswith("fx_version 'cerulean'"))
        self.assertNotIn("Prices", got)

    def test_a_reconverted_file_with_a_banner_comes_back_whole(self):
        broken = "=== server/main.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\nlocal 5 = 1\n"
        fixed = PART_2 + "-- === Events ===\nRegisterNetEvent('shop:buy', function() end)\n"
        _, events = self.convert((PART_1, "end_turn", USAGE), (broken, "end_turn", USAGE),
                                 (PART_3, "end_turn", USAGE), (fixed, "end_turn", USAGE))
        self.assertIn("-- === Events ===\nRegisterNetEvent('shop:buy'", files_of(done(events))["server/main.lua"])

    def test_kept_files_reach_the_result_with_the_bytes_they_were_sent_with(self):
        """Audit 2026-12-09 (H3): the kept files were put together into one
        text and read again by the parser of model answers — a CSS section
        banner became a file of its own (and the stylesheet was lost), a CSS
        `> li` line was deleted, a README was cut at `## Installation`."""
        # (A transition: the validator holds any stylesheet of a page to the
        # NUI quality rule, the user's own too — not what this is about.)
        css = ("/* === Buttons === */\n.btn { color: red; transition: color .2s; }\n\n.menu\n> li {\n  margin: 0;\n}\n\n"
               "/* === Cards === */\n.card { padding: 4px; }\n")
        html = ("<!DOCTYPE html>\n<html>\n<head><link rel=\"stylesheet\" href=\"style.css\"></head>\n<body>\n"
                "<!-- === Header === -->\n<header>Shop</header>\n</body>\n</html>\n")
        readme = ("# Vehicle shop\n\n## Installation\n\n1. Put it in your resources folder.\n\n```cfg\nensure vehicleshop\n"
                  "```\n\n---\n\n> Needs es_extended.\n\nINSTALLATION NOTES\nNone.\n")
        listed = "    'html/index.html',\n    'html/style.css'\n}"
        files = [dict(f) for f in source()]
        files[0]["content"] = MANIFEST_ESX.replace("    'html/index.html'\n}", listed)
        files[4]["content"] = html
        files += [{"name": "html/style.css", "content": css}, {"name": "README.md", "content": readme}]
        part_1 = PART_1.replace("    'html/index.html'\n}", listed)
        self.assertIn("html/style.css", part_1)
        _, events = self.convert((part_1, "end_turn", USAGE), (PART_2, "end_turn", USAGE),
                                 (PART_3, "end_turn", USAGE), files=files)
        result = done(events)                        # the manifest's html/style.css is there: complete
        got = files_of(result)
        for name, sent in (("html/style.css", css), ("html/index.html", html), ("README.md", readme)):
            self.assertEqual(got[name], sent.strip("\r\n"), name)
        self.assertFalse({"Buttons", "Cards", "Header"} & set(got), sorted(got))

    def test_every_file_is_announced_and_the_commit_comes_after_the_last(self):
        _, events = self.convert((PART_1, "end_turn", USAGE), (PART_2, "end_turn", USAGE),
                                 (PART_3, "end_turn", USAGE))
        kinds = [k for k, _ in events]
        announced = [p["name"] for k, p in events if k == "file_start"]
        self.assertEqual(sorted(announced), sorted(f["name"] for f in source()))
        self.assertTrue(all(p["total"] == 5 for k, p in events if k == "file_start"))
        self.assertLess(max(i for i, k in enumerate(kinds) if k in ("chunk", "file_start")), kinds.index("committed"))

    def test_a_file_a_call_never_wrote_is_not_delivered(self):
        _, events = self.convert((PART_1, "end_turn", USAGE), ("=== other.lua ===\nprint(1)\n", "end_turn", USAGE))
        kind, error = events[-1]
        self.assertEqual(kind, "refused")
        self.assertIn("server/main.lua", str(error))

    def test_a_call_cut_off_after_its_continuations_is_refused_as_cut_off(self):
        cut = "=== server/main.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\nprint(1 +"
        small = dict(USAGE, output_tokens=300)
        _, events = self.convert((PART_1, "end_turn", USAGE), (cut, "max_tokens", small), (cut, "max_tokens", small),
                                 (cut, "max_tokens", small))
        kind, error = events[-1]
        self.assertEqual((kind, error.category), ("refused", "truncated"))
        self.assertIn("Convert it in two halves", str(error))
        self.assertGreater(error.usage["output_tokens"], 0)

    def test_a_conversion_out_of_room_is_refused_before_the_call(self):
        """A cap spent by the first call leaves no room for the next file."""
        huge = dict(USAGE, output_tokens=200_000)
        _, events = self.convert((PART_1, "end_turn", huge), credits=RESOURCE)
        kind, error = events[-1]
        self.assertEqual((kind, error.category), ("refused", "truncated"))

    def test_a_file_with_a_problem_is_converted_again_alone(self):
        broken = "=== server/main.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\nif x then\nprint(1)\n"
        client, events = self.convert((PART_1, "end_turn", USAGE), (broken, "end_turn", USAGE),
                                      (PART_3, "end_turn", USAGE), (PART_2, "end_turn", USAGE))
        result = done(events)
        self.assertEqual(len(client.requests), 4)
        last = texts(client.requests[3])
        # The cached source and the problems: no converted file is sent again.
        self.assertEqual(len(last), 2)
        self.assertEqual(last[0], texts(client.requests[0])[0])
        self.assertIn("Convert `server/main.lua` to QBCore again from the source", last[-1])
        self.assertNotIn("=== client/main.lua ===", last[-1])
        self.assertEqual(files_of(result)["server/main.lua"].strip(), QB_SERVER.strip())

    def test_the_correction_is_judged_on_its_own_request(self):
        """The 2026-12-06 replay: earlier calls had read the cached source many
        times, and the room was judged on that, so the one correction the
        resource needed was skipped although its own request fit the cap."""
        # About $1.55 of a $1.86 cap: what is left pays for the correction's own
        # request (the cached source and the problems), not for 60,000 tokens
        # of earlier input read as if it were sent again.
        heavy = {"input_tokens": 20_000, "output_tokens": 40_000, "cache_read_input_tokens": 400_000,
                 "cache_creation_input_tokens": 40_000}
        broken = "=== server/main.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\nif x then\nprint(1)\n"
        client, events = self.convert((PART_1, "end_turn", USAGE), (broken, "end_turn", USAGE),
                                      (PART_3, "end_turn", heavy), (PART_2, "end_turn", USAGE), credits=4)
        result = done(events)
        self.assertEqual(len(client.requests), 4)
        self.assertEqual(files_of(result)["server/main.lua"].strip(), QB_SERVER.strip())

    def test_an_em_dash_comment_never_needs_a_correction(self):
        """#266: the ASCII pass puts it right before the checks."""
        dashed = "=== server/main.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\n— Shop callbacks\nprint(1)\n"
        client, events = self.convert((PART_1, "end_turn", USAGE), (dashed, "end_turn", USAGE),
                                      (PART_3, "end_turn", USAGE))
        result = done(events)
        self.assertEqual(len(client.requests), 3)
        self.assertIn("\n-- Shop callbacks\n", files_of(result)["server/main.lua"])

    def test_the_whole_run_stays_under_its_cap(self):
        client, events = self.convert((PART_1, "end_turn", USAGE), (PART_2, "end_turn", USAGE),
                                      (PART_3, "end_turn", USAGE))
        result = done(events)
        cap = model_tiers.convert_cost_cap_usd("plus", 8, RATE)
        for request in client.requests:
            self.assertLessEqual(request["max_tokens"], TIERS["plus"]["max_tokens"])
        self.assertLess(model_tiers.usage_cost_usd(PLUS, result["usage"]), cap)


# ── the chat ──────────────────────────────────────────────────────────────────

import main  # noqa: E402
import test_chat as tc  # noqa: E402  (its ChatEndpointBase; importing it runs none of its tests here)
from models import Generation, GenerationJob  # noqa: E402
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)


class ChatQuoteTest(tc.ChatEndpointBase):
    """A conversion in the chat is priced by its size (size_quote.py)."""
    BIG = pasted(source(5500, 2800))

    def setUp(self):
        super().setUp()
        user = self.reload_user()
        user.credits = 60
        self.db.commit()
        self.seen = []

    async def fake(self, code, from_framework, to_framework, model=None, note="", credits=None, in_parts=False,
                   cap_usd=None):
        self.seen.append({"credits": credits, "in_parts": in_parts, "model": model, "cap_usd": cap_usd,
                          "code": code, "note": note})
        async for event in tc.fake_convert_ok(code, from_framework, to_framework, model=model, note=note):
            yield event

    def send_convert(self, code, **over):
        with mock.patch.object(credits_v2, "live", return_value=False), \
                mock.patch.object(main, "stream_convert_script", self.fake):
            r = self.send(action="convert", code=code, from_framework="ESX", framework="QBCore", **over)
            if r.status_code == 200:
                self.events(r)
            return r

    def quote(self, code, **over):
        with mock.patch.object(credits_v2, "live", return_value=False):
            r = self.client.post("/chat/quote", json={"action": "convert", "code": code, "from_framework": "ESX",
                                                      "framework": "QBCore", "model": "standard", **over})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def lines(self):
        return ai_generator.convert_lines(self.BIG)

    def test_a_price_above_the_tiers_own_is_shown_first_and_nothing_runs(self):
        quoted = self.quote(self.BIG)["quote"]
        self.assertGreater(quoted["credits"], RESOURCE)
        r = self.send_convert(self.BIG, expected_credits=RESOURCE)
        self.assertEqual(r.status_code, 409)
        detail = r.json()["detail"]
        self.assertEqual((detail["error"], detail["credits"]), ("quote_confirm", quoted["credits"]))
        self.assertEqual(detail["quote"], quoted)
        self.assertEqual((quoted["tier"], quoted["files"], quoted["min_credits"], quoted["needs_confirm"]),
                         ("plus", 5, RESOURCE, True))
        self.assertIn(f"5 files · {quoted['lines']:,} lines · {quoted['credits']} credits", detail["message"])
        self.assertIn("Nothing has been charged", detail["message"])
        self.assertNotIn("€", detail["message"])
        self.assertFalse([k for k in detail["quote"] if "eur" in k or "cost" in k or "token" in k])
        self.assertEqual(self.reload_user().credits, 60)
        self.assertEqual(self.seen, [])
        self.assertEqual(self.db.query(Generation).count(), 0)

    def test_the_confirmed_price_runs_in_parts_under_the_quotes_cap_and_is_charged_once(self):
        price = self.quote(self.BIG)["quote"]["credits"]
        self.send_convert(self.BIG, expected_credits=price, confirm_quote=True)
        (seen,) = self.seen
        self.assertEqual((seen["credits"], seen["in_parts"], seen["model"]), (price, True, PLUS))
        self.assertEqual(self.reload_user().credits, 60 - price)
        gen = self.db.query(Generation).filter(Generation.type == "convert").one()
        self.assertEqual(gen.credits_charged, price)
        params = __import__("json").loads(gen.input_params)
        self.assertEqual((params["lines"], params["in_parts"]), (self.lines(), True))
        # The budget: est × 1.5, never more than the credits charged pay at the floor.
        self.assertAlmostEqual(seen["cap_usd"] * RATE, min(price * COST_FLOOR_PER_CREDIT,
                                                            max(gen.est_cost_eur * 1.5,
                                                                RESOURCE * COST_FLOOR_PER_CREDIT)),
                               places=4)
        self.assertLessEqual(seen["cap_usd"] * RATE, price * COST_FLOOR_PER_CREDIT + 1e-9)

    def test_a_price_the_page_did_not_show_is_refused(self):
        price = self.quote(self.BIG)["quote"]["credits"]
        r = self.send_convert(self.BIG, expected_credits=price - 1, confirm_quote=True)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "price_changed"))
        self.assertEqual(self.reload_user().credits, 60)
        self.assertEqual(self.seen, [])

    def test_a_small_resource_runs_in_one_call_at_its_tiers_price_with_no_extra_step(self):
        small = pasted(source(40, 20))
        quoted = self.quote(small)["quote"]
        self.assertEqual((quoted["credits"], quoted["needs_confirm"]), (RESOURCE, False))
        self.send_convert(small, expected_credits=RESOURCE)
        (seen,) = self.seen
        self.assertEqual((seen["credits"], seen["in_parts"], seen["model"]),
                         (RESOURCE, False, PLUS))
        self.assertAlmostEqual(seen["cap_usd"] * RATE, RESOURCE * COST_FLOOR_PER_CREDIT, places=4)
        self.assertEqual(self.reload_user().credits, 60 - RESOURCE)

    def test_a_small_single_file_is_the_old_price(self):
        one = esx_lines(60, "server")
        self.assertEqual(self.quote(one)["quote"]["credits"], TIERS["standard"]["credits"])
        self.send_convert(one, expected_credits=TIERS["standard"]["credits"])
        self.assertEqual(self.reload_user().credits, 60 - TIERS["standard"]["credits"])

    def test_a_big_single_file_is_quoted_and_runs_in_one_call(self):
        one = esx_lines(1700, "server")
        quoted = self.quote(one)["quote"]
        self.assertEqual((quoted["tier"], quoted["files"], quoted["lines"]), ("standard", 1, 1700))
        self.assertGreater(quoted["credits"], TIERS["standard"]["credits"])
        r = self.send_convert(one, expected_credits=TIERS["standard"]["credits"])
        self.assertEqual((r.status_code, r.json()["detail"]["credits"]), (409, quoted["credits"]))
        self.send_convert(one, expected_credits=quoted["credits"], confirm_quote=True)
        (seen,) = self.seen
        self.assertEqual((seen["credits"], seen["in_parts"], seen["model"]),
                         (quoted["credits"], False, TIERS["standard"]["model"]))

    def test_the_quote_does_not_need_the_price_the_page_showed_before(self):
        # confirm_large (credits v2's confirmation) confirms nothing here.
        r = self.send_convert(self.BIG, expected_credits=RESOURCE, confirm_large=True)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "quote_confirm"))

    def test_the_estimate_is_on_the_generation_with_its_margin(self):
        price = self.quote(self.BIG)["quote"]["credits"]
        self.send_convert(self.BIG, expected_credits=price, confirm_quote=True)
        gen = self.db.query(Generation).filter(Generation.type == "convert").one()
        self.assertEqual((gen.flow, gen.tier), ("convert", "plus"))
        self.assertGreater(gen.est_cost_eur, 0)
        self.assertGreater(gen.est_content_tokens, 0)
        self.assertGreater(gen.est_output_tokens, gen.est_content_tokens)
        self.assertEqual(price, __import__("pricing").quote_credits(gen.est_cost_eur, RESOURCE))
        # Credits nobody is known to have paid for count at the floor.
        self.assertEqual((gen.revenue_source, gen.net_per_credit_eur), ("floor", COST_FLOOR_PER_CREDIT))
        self.assertAlmostEqual(gen.revenue_eur, price * COST_FLOOR_PER_CREDIT, places=4)
        self.assertAlmostEqual(gen.margin_eur, gen.revenue_eur - gen.actual_cost_eur, places=4)

    def test_the_code_is_on_record_only_while_it_runs(self):
        small = pasted(source(40, 20))
        self.send_convert(small, expected_credits=RESOURCE)
        row = self.db.query(GenerationJob).one()
        self.assertEqual(row.kind, "convert")
        self.assertIsNone(row.spec)

    def test_on_credits_v2_the_line_price_and_its_confirmation_stay(self):
        with mock.patch.object(main, "_size_quotes_on", return_value=False), \
                mock.patch.object(main, "stream_convert_script", self.fake):
            r = self.send(action="convert", code=self.BIG, from_framework="ESX", framework="QBCore",
                          expected_credits=RESOURCE)
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "too_large_to_convert"))
            q = self.client.post("/chat/quote", json={"action": "convert", "code": self.BIG,
                                                      "from_framework": "ESX", "framework": "QBCore",
                                                      "model": "standard"})
            self.assertEqual(q.json(), {"quote": None, "parts": None})


class ConvertInPartsOfferTest(tc.ChatEndpointBase):
    """Over 40 credits the quote also offers the resource's parts, each with
    its own quote; a part is converted on its own."""

    def setUp(self):
        super().setUp()
        user = self.reload_user()
        user.credits = 200
        self.db.commit()
        self.seen = []
        files = source(700, 300) + [{"name": "server/jobs.lua", "content": esx_lines(2000, "server")},
                                    {"name": "client/menus.lua", "content": esx_lines(2000, "client")},
                                    {"name": "shared/items.lua", "content": esx_lines(40, "shared")}]
        self.huge = pasted(files)
        # Under today's cap on the code a conversion takes (250,000 characters)
        # no quote reaches the owner's 40 credits: the rule is tested lower.
        over = mock.patch.object(__import__("pricing"), "QUOTE_PARTS_OVER_CREDITS", 4)
        over.start()
        self.addCleanup(over.stop)

    async def fake(self, code, from_framework, to_framework, model=None, note="", credits=None, in_parts=False,
                   cap_usd=None):
        # As the real converter answers a part: its files, named as it was sent them.
        self.seen.append({"credits": credits, "code": code, "note": note})
        sent = ai_generator._convert_input(code)[0]
        yield "done", {"title": "conv", "from_framework": from_framework, "to_framework": to_framework,
                       "files": [{"name": f["name"], "language": "lua", "content": "print(2)"} for f in sent],
                       "truncated": False, "validated": True, "validation_errors": [], "model": model,
                       "usage": {"output_tokens": 100}}

    def post(self, path, **body):
        with mock.patch.object(credits_v2, "live", return_value=False), \
                mock.patch.object(main, "stream_convert_script", self.fake):
            return self.client.post(path, json={"action": "convert", "from_framework": "ESX", "framework": "QBCore",
                                                "model": "standard", **body})

    def test_the_parts_come_with_the_quote(self):
        answer = self.post("/chat/quote", code=self.huge).json()
        whole, parts = answer["quote"], answer["parts"]
        self.assertGreater(whole["credits"], 4)
        # html/ holds a page and no code: it goes with the root files.
        self.assertEqual([p["part"] for p in parts], ["root files", "server/", "client/", "shared/"])
        self.assertEqual(parts[0]["files"], 3)
        for part in parts:
            self.assertLess(part["credits"], whole["credits"])
            self.assertGreaterEqual(part["credits"], part["min_credits"])
        self.assertEqual(sum(p["files"] for p in parts), whole["files"])
        self.assertEqual(sum(p["lines"] for p in parts), whole["lines"])
        # A part of one file is a single-file conversion, on its own tier.
        self.assertEqual([p["tier"] for p in parts], ["plus", "plus", "plus", "standard"])
        # The turn's own 409 carries the same offer.
        r = self.post(f"/chat/conversations/{self.cid}/message", code=self.huge, expected_credits=4)
        detail = r.json()["detail"]
        self.assertEqual((r.status_code, detail["error"], detail["parts"]), (409, "quote_confirm", parts))
        self.assertIn("in parts", detail["message"])

    def test_no_parts_at_the_threshold_or_under(self):
        with mock.patch.object(__import__("pricing"), "QUOTE_PARTS_OVER_CREDITS", 40):
            answer = self.post("/chat/quote", code=self.huge).json()
            self.assertLessEqual(answer["quote"]["credits"], 40)
            self.assertIsNone(answer["parts"])
            r = self.post(f"/chat/conversations/{self.cid}/message", code=self.huge, expected_credits=4)
            self.assertIsNone(r.json()["detail"]["parts"])
            self.assertNotIn("in parts", r.json()["detail"]["message"])

    def test_a_part_is_converted_alone_at_its_own_quote(self):
        parts = {p["part"]: p for p in self.post("/chat/quote", code=self.huge).json()["parts"]}
        price = parts["client/"]["credits"]
        r = self.post(f"/chat/conversations/{self.cid}/message", code=self.huge, part="client/",
                      expected_credits=price, confirm_quote=True)
        self.assertEqual(r.status_code, 200, r.text)
        self.events(r)
        (seen,) = self.seen
        self.assertEqual(seen["credits"], price)
        self.assertIn("=== client/menus.lua ===", seen["code"])
        self.assertNotIn("=== server/", seen["code"])
        # The model got the folder's files without the folder; the result has it back.
        self.assertIn("=== main.lua ===", ai_generator._multi_convert_prompt(
            ai_generator._convert_input(seen["code"])[0], "ESX", "QBCore", ""))
        output = __import__("json").loads(self.db.query(Generation).filter(Generation.type == "convert").one().output)
        self.assertEqual([f["name"] for f in output["files"]], ["client/main.lua", "client/menus.lua"])
        self.assertIn("one part (client/) of a larger resource", seen["note"])
        self.assertEqual(self.reload_user().credits, 200 - price)
        gen = self.db.query(Generation).filter(Generation.type == "convert").one()
        self.assertEqual(__import__("json").loads(gen.input_params)["part"], "client/")
        # The thread says which part it was.
        thread = self.client.get(f"/chat/conversations/{self.cid}").json()["messages"]
        self.assertIn("(client/)", thread[0]["content"])

    def test_a_part_the_resource_does_not_have_is_refused_uncharged(self):
        r = self.post(f"/chat/conversations/{self.cid}/message", code=self.huge, part="stream/",
                      expected_credits=4, confirm_quote=True)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (400, "bad_part"))
        self.assertEqual(self.reload_user().credits, 200)
        self.assertEqual(self.seen, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
