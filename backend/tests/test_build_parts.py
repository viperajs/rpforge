"""A call that stops at its output limit, and a build written in parts
(2026-11-30; model_tiers, build_parts, ai_generator._stream_continued and
stream_build_in_parts).

Between 10 September and 30 November 2026, 17 of the 29 real-user failures
were builds cut off at their tier's output budget: paid in full, delivered to
nobody. Every model call here is a fake that stops where the test says —
`stop_reason: "max_tokens"` included — so nothing reaches the API.

- model_tiers: a build's cost cap, what a continuation may write under it,
  and a build in parts priced so its cost per credit stays at the floor.
- A cut-off call is continued from the line it stopped at, at most twice a
  build and only while the cap pays for it; what comes back is stitched on.
- A build in parts: step 1's manifest, config, CONTRACT and PARTS, then one
  file a call with the files before it as cached context; a file with a
  problem is written again alone; a build that runs out of room is refused
  as cut off, never delivered.
"""
import asyncio
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import build_parts  # noqa: E402
import build_size  # noqa: E402
import model_tiers  # noqa: E402
from build_parts import Part  # noqa: E402
from model_tiers import TIERS, usage_cost_usd  # noqa: E402
from pricing import COST_FLOOR_PER_CREDIT  # noqa: E402
from stream_client import FakeMessageStream  # noqa: E402
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

STANDARD = TIERS["standard"]["model"]
PLUS = model_tiers.tier_model("plus")
PRO = TIERS["pro"]["model"]
RATE = admin_metrics.USD_TO_EUR

MANIFEST = "=== fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n\n"
# One whole budget, as the API reports it for a Standard call cut off at its limit.
FULL = {"input_tokens": 3000, "output_tokens": 32768, "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 5000}
SMALL = {"input_tokens": 3000, "output_tokens": 900, "cache_read_input_tokens": 5000,
         "cache_creation_input_tokens": 0}


class Client:
    """The Anthropic client: answers each call with the next of `answers` —
    (text, stop_reason, usage) — and keeps every request it was sent."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []
        outer = self

        class Messages:
            def stream(self, **kwargs):
                outer.requests.append(kwargs)
                text, stop, usage = outer.answers.pop(0)
                return FakeMessageStream([text], stop_reason=stop, usage=usage)

            async def create(self, **kwargs):
                outer.requests.append(kwargs)
                text, stop, usage = outer.answers.pop(0)
                return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=stop,
                                       usage=SimpleNamespace(**usage))

        self.messages = Messages()


def run(stream, client):
    """Every event of `stream()` against `client`; an UnusableOutputError is the last item."""
    async def collect():
        events = []
        try:
            async for event in stream():
                events.append(event)
        except ai_generator.UnusableOutputError as e:
            events.append(("refused", e))
        return events
    with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
        return asyncio.run(collect())


def done(events):
    assert events[-1][0] == "done", events[-1]
    return events[-1][1]


def files_of(result):
    return {f["name"]: f["content"] for f in result["files"]}


def texts(request):
    """The text blocks of a request's last user turn."""
    content = request["messages"][-1]["content"]
    return [content] if isinstance(content, str) else [b["text"] for b in content if b["type"] == "text"]


# ── model_tiers ───────────────────────────────────────────────────────────────

class CostCapTest(unittest.TestCase):
    def test_the_caps_are_the_owners(self):
        self.assertEqual(model_tiers.BUILD_COST_CAP_EUR["standard"], 0.40)
        self.assertEqual(model_tiers.BUILD_COST_CAP_EUR["pro"], 2.40)
        self.assertAlmostEqual(model_tiers.build_cost_cap_usd("standard", RATE), 0.40 / RATE)
        self.assertAlmostEqual(model_tiers.build_cost_cap_usd("pro", RATE), 2.40 / RATE)

    def test_a_build_in_parts_may_spend_the_floor_for_each_credit(self):
        for tier, credits in (("standard", 3), ("plus", 7), ("pro", 12)):
            self.assertAlmostEqual(model_tiers.build_cost_cap_usd(tier, RATE, credits),
                                   credits * COST_FLOOR_PER_CREDIT / RATE)

    def test_one_whole_budget_is_under_every_tiers_cap(self):
        """The first call may always use its tier's whole output budget."""
        for tier, cfg in TIERS.items():
            worst = usage_cost_usd(cfg["model"], {"input_tokens": 4000, "output_tokens": cfg["max_tokens"],
                                                  "cache_creation_input_tokens": 8000})
            self.assertLess(worst, model_tiers.build_cost_cap_usd(tier, RATE), tier)

    def test_max_tokens_per_tier_against_the_models_own_maximum(self):
        """Opus 5.6, Sonnet 5.6 and Sonnet 5.5 write at most 128,000 tokens a
        call. RPForge 2.0 is sent that; Standard and Pro are sent less on
        purpose — the cap of what their price pays for, not the model's."""
        model_maximum = 128_000
        self.assertEqual(TIERS["pro"]["max_tokens"], model_maximum)
        for tier in ("standard", "plus"):
            self.assertLess(TIERS[tier]["max_tokens"], model_maximum)
            # Sending the model's maximum would cost more than the tier's cap.
            whole = usage_cost_usd(TIERS[tier]["model"], {"output_tokens": model_maximum})
            self.assertGreater(whole, model_tiers.build_cost_cap_usd(tier, RATE), tier)

    def test_a_continuation_writes_what_the_cap_still_pays_for(self):
        cap = model_tiers.build_cost_cap_usd("standard", RATE)
        spent = usage_cost_usd(STANDARD, FULL)
        allowed = model_tiers.continuation_max_tokens(STANDARD, cap, spent, 30_000, 5000, 32768)
        # About €0.30 is spent; the €0.40 cap pays for the 30,000 tokens sent
        # back and some 4,000 more.
        self.assertIsNotNone(allowed)
        self.assertTrue(3000 < allowed < 6000, allowed)
        after = spent + model_tiers.call_input_usd(STANDARD, 30_000 + model_tiers.CONTINUE_PROMPT_TOKENS, 5000) \
            + allowed * 10 / 1e6
        self.assertLessEqual(after, cap)

    def test_no_continuation_after_a_whole_rpforge_2_budget(self):
        """128,000 tokens is the model's own maximum and nearly the whole cap:
        sending them back costs more than what is left."""
        cap = model_tiers.build_cost_cap_usd("pro", RATE)
        spent = usage_cost_usd(PRO, {"input_tokens": 3000, "output_tokens": 128_000,
                                     "cache_creation_input_tokens": 5000})
        self.assertIsNone(model_tiers.continuation_max_tokens(PRO, cap, spent, 50_000, 5000, 128_000))

    def test_a_continuation_too_small_to_matter_is_not_made(self):
        cap = model_tiers.build_cost_cap_usd("standard", RATE)
        room_for = model_tiers.CONTINUATION_MIN_TOKENS - 1
        spent = cap - room_for * 10 / 1e6 - model_tiers.call_input_usd(STANDARD, model_tiers.CONTINUE_PROMPT_TOKENS)
        self.assertIsNone(model_tiers.continuation_max_tokens(STANDARD, cap, spent, 0))
        self.assertIsNotNone(model_tiers.continuation_max_tokens(STANDARD, cap, spent - 0.001, 0))

    def test_a_ceiling_bounds_it(self):
        cap = model_tiers.build_cost_cap_usd("standard", RATE, 6)
        self.assertEqual(model_tiers.continuation_max_tokens(STANDARD, cap, 0.1, 2000, 0, ceiling=4000), 4000)

    def test_the_retry_stays_under_the_cap(self):
        cap = model_tiers.build_cost_cap_usd("pro", RATE)
        half = {"input_tokens": 3000, "output_tokens": 64_000, "cache_creation_input_tokens": 5000}
        # Half the budget used: the old rule alone allowed a 64,000-token retry,
        # which with its input would pass €2.40.
        self.assertEqual(model_tiers.retry_max_tokens(PRO, 64_000), 64_000)
        self.assertIsNone(model_tiers.build_retry_max_tokens(PRO, cap, usage_cost_usd(PRO, half), half))
        small = dict(half, output_tokens=20_000)
        allowed = model_tiers.build_retry_max_tokens(PRO, cap, usage_cost_usd(PRO, small), small)
        self.assertGreaterEqual(allowed, 20_000)
        # An ordinary Standard build keeps the retry it always had.
        first = {"input_tokens": 3000, "output_tokens": 9000, "cache_creation_input_tokens": 5000}
        self.assertEqual(model_tiers.build_retry_max_tokens(
            STANDARD, model_tiers.build_cost_cap_usd("standard", RATE), usage_cost_usd(STANDARD, first), first),
            model_tiers.retry_max_tokens(STANDARD, 9000))


class PartsPriceTest(unittest.TestCase):
    SIZES = range(5_000, 200_001, 5_000)

    def test_the_cost_per_credit_never_passes_the_floor(self):
        """Its expected cost with the margin on top, per credit charged."""
        for tier in TIERS:
            for code in self.SIZES:
                credits = model_tiers.staged_credits(tier, code, RATE)
                eur = model_tiers.staged_cost_usd(tier, code) * model_tiers.STAGED_MARGIN * RATE
                self.assertLessEqual(eur / credits, COST_FLOOR_PER_CREDIT + 1e-9, (tier, code))

    def test_credits_grow_with_the_size(self):
        for tier in TIERS:
            prices = [model_tiers.staged_credits(tier, code, RATE) for code in self.SIZES]
            self.assertEqual(prices, sorted(prices), tier)
            self.assertGreater(prices[-1], prices[0], tier)

    def test_never_less_than_one_generation_of_the_tier(self):
        for tier, cfg in TIERS.items():
            self.assertEqual(model_tiers.staged_credits(tier, 0, RATE), cfg["credits"])

    def test_the_room_a_price_pays_for_is_what_it_was_priced_for(self):
        for tier in TIERS:
            top = model_tiers.STAGED_MAX_CODE_TOKENS[tier]
            for code in range(10_000, top + 1, 10_000):
                credits = model_tiers.staged_credits(tier, code, RATE)
                room = model_tiers.staged_code_tokens(tier, credits, RATE)
                self.assertGreaterEqual(room, min(code, top) - 1, (tier, code))   # the price covers the estimate
                self.assertLessEqual(room, top)
                # …and its cost, at that room, still fits what the credits may spend.
                self.assertLessEqual(model_tiers.staged_cost_usd(tier, room) * model_tiers.STAGED_MARGIN,
                                     model_tiers.build_cost_cap_usd(tier, RATE, credits) + 1e-9, (tier, code))

    def test_some_prices(self):
        # What one Standard generation's code (about 21,000 tokens) costs in parts, and twice that.
        self.assertEqual(model_tiers.staged_credits("standard", 21_000, RATE), 2)
        self.assertEqual(model_tiers.staged_credits("standard", 40_000, RATE), 3)
        self.assertEqual(model_tiers.staged_max_credits("standard", RATE), 7)
        self.assertEqual(model_tiers.staged_credits("pro", 50_000, RATE), 8)   # RPForge 2.0's own price

    def test_the_cost_model_against_the_live_run_it_was_measured_on(self):
        """2026-11-30, Standard, 9 of a tournament system's 11 files: $0.33
        for about 15,300 tokens of files. The model's figure for that much
        code is within a fifth of it, and the margin covers the rest."""
        modelled = model_tiers.staged_cost_usd("standard", 15_300)
        self.assertAlmostEqual(modelled, 0.33, delta=0.33 * 0.2)
        self.assertGreater(modelled * model_tiers.STAGED_MARGIN, 0.33)

    def test_a_part_ends_inside_the_prompt_caches_five_minutes(self):
        """A step's request reads the files before it from the cache the step
        before wrote: at 80 tokens a second, the slowest rate measured, a
        whole part takes under five minutes."""
        for tier, ceiling in model_tiers.STAGED_PART_MAX_TOKENS.items():
            self.assertLess(ceiling / 80, 300, tier)


# ── build_parts ───────────────────────────────────────────────────────────────

class PartsBlockTest(unittest.TestCase):
    BLOCK = """server/main.lua | 420 | purchases, stock and the ledger
- `client/main.lua` | ~380 lines | the shop zones and the menu
html/index.html | 120
html/style.css | 300 | the look.
html/app.js | 260 | renders items, posts buy
../evil.lua | 10 | no
not a line
LEFT OUT: the delivery missions; the boss menu"""

    def test_reads_path_lines_and_purpose(self):
        self.assertEqual(build_parts.parse_parts(self.BLOCK), [
            Part("server/main.lua", 420, "purchases, stock and the ledger"),
            Part("client/main.lua", 380, "the shop zones and the menu"),
            Part("html/index.html", 120, ""),
            Part("html/style.css", 300, "the look"),
            Part("html/app.js", 260, "renders items, posts buy"),
        ])

    def test_a_file_listed_twice_is_one_part(self):
        self.assertEqual(len(build_parts.parse_parts("a.lua | 10 | x\nA.lua | 20 | y")), 1)

    def test_what_was_left_out(self):
        self.assertEqual(build_parts.left_out(self.BLOCK), "the delivery missions; the boss menu")
        for nothing in ("", "LEFT OUT: none", "left out: nothing.", "LEFT OUT:", "**LEFT OUT**: N/A"):
            self.assertEqual(build_parts.left_out(nothing), "", nothing)

    def test_the_notes_are_never_files(self):
        self.assertTrue(build_parts.is_note("CONTRACT"))
        self.assertTrue(build_parts.is_note(" parts "))
        self.assertFalse(build_parts.is_note("config.lua"))

    def test_the_order_is_shared_server_client_page_style_script(self):
        listed = build_parts.parse_parts(self.BLOCK)
        declared = ["config.lua", "shared/items.lua", "server/main.lua", "client/main.lua", "html/index.html",
                    "html/style.css", "html/app.js", "html/logo.png"]
        roles = {"config.lua": "shared", "shared/items.lua": "shared", "server/main.lua": "server",
                 "client/main.lua": "client"}
        parts = build_parts.plan_parts(declared, reversed(listed), ["fxmanifest.lua", "config.lua"], roles)
        self.assertEqual([p.name for p in parts], ["shared/items.lua", "server/main.lua", "client/main.lua",
                                                   "html/index.html", "html/style.css", "html/app.js"])

    def test_a_declared_file_parts_forgot_gets_a_default_budget(self):
        parts = build_parts.plan_parts(["server.lua", "client.lua"], [Part("server.lua", 500, "x")],
                                       ["fxmanifest.lua"], {"server.lua": "server", "client.lua": "client"})
        self.assertEqual(parts, [Part("server.lua", 500, "x"), Part("client.lua", build_parts.DEFAULT_PART_LINES, "")])

    def test_a_file_step_1_wrote_is_not_a_part(self):
        parts = build_parts.plan_parts(["config.lua", "locales/en.lua"], [Part("config.lua", 80, "x")],
                                       ["fxmanifest.lua", "Config.lua", "locales/en.lua"])
        self.assertEqual(parts, [])

    def test_an_image_or_an_unsafe_path_is_not_written(self):
        """A step writes text. An asset the manifest declares is nobody's to
        write, and a path out of the resource is not a file of it."""
        declared = ["html/logo.png", "/abs.lua", "../up.lua", "a/../../b.lua", "C:/x.lua", "@ox_lib/init.lua",
                    "sounds/alarm.ogg", "./server.lua"]
        self.assertEqual([p.name for p in build_parts.plan_parts(declared, [], [])], ["server.lua"])
        self.assertEqual(build_parts.parse_parts("../evil.lua | 10 | no\n/etc/x.lua | 5 | no\nlogo.png | 1 | no"), [])

    def test_a_part_may_write_its_budget_with_slack_never_past_the_ceiling(self):
        self.assertEqual(build_parts.part_max_tokens(Part("a.lua", 400, ""), 16000),
                         int(400 * model_tiers.TOKENS_PER_LINE * build_parts.PART_SLACK)
                         + build_parts.PART_THINKING_TOKENS)
        self.assertEqual(build_parts.part_max_tokens(Part("a.lua", 5000, ""), 16000), 16000)
        self.assertEqual(build_parts.part_max_tokens(Part("a.lua", 5, ""), 16000), build_parts.PART_MIN_TOKENS)

    def test_a_budget_is_told_in_lines(self):
        self.assertEqual(model_tiers.TOKENS_PER_LINE, 14)
        self.assertEqual(build_parts.lines_for(43_162), 3050)       # rounded down to 50
        self.assertEqual(build_parts.lines_for(10), 100)
        # The longest file a part's ceiling writes comfortably.
        self.assertEqual(build_parts.file_lines_for(16000), 500)


class ProblemsByFileTest(unittest.TestCase):
    NAMES = ["fxmanifest.lua", "config.lua", "server/main.lua", "client/main.lua", "html/script.js", "script.js"]

    def test_an_error_goes_to_the_file_it_names(self):
        got = build_parts.problems_by_file(self.NAMES, [
            "server/main.lua line 12: unexpected symbol near 'end'",
            "html/script.js: unterminated string",
            "the resource declares no game",
        ], [])
        self.assertEqual(got, [("server/main.lua", ["server/main.lua line 12: unexpected symbol near 'end'"]),
                               ("html/script.js", ["html/script.js: unterminated string"])])

    def test_findings_follow_the_errors(self):
        findings = [{"file": "client/main.lua", "line": 4, "rule": "nui-focus", "severity": "high",
                     "message": "focus is never released.", "fix": "Call SetNuiFocus(false, false)."},
                    {"file": "server/main.lua", "rule": "client-trusted-value", "severity": "critical",
                     "message": "the price comes from the client."},
                    {"file": "somewhere/else.lua", "rule": "x", "severity": "high", "message": "y"}]
        got = build_parts.problems_by_file(self.NAMES, ["config.lua line 3: '=' expected"], findings)
        self.assertEqual([name for name, _ in got], ["config.lua", "client/main.lua", "server/main.lua"])
        self.assertEqual(got[1][1], ["[high] nui-focus (line 4): focus is never released. "
                                     "Fix: Call SetNuiFocus(false, false)."])

    def test_at_most_three_files_the_ones_that_cannot_run_first(self):
        findings = [{"file": n, "rule": "r", "severity": "high", "message": "m"} for n in self.NAMES[:4]]
        got = build_parts.problems_by_file(self.NAMES, ["script.js: bad"], findings)
        self.assertEqual(len(got), build_parts.MAX_CORRECTED_FILES)
        self.assertEqual(got[0][0], "script.js")


class WordsTest(unittest.TestCase):
    def test_step_1_names_its_blocks_and_the_room(self):
        text = build_parts.frame_instructions(4150, 650)
        for part in ("fxmanifest.lua", "config.lua", "-- === CONTRACT ===", "-- === PARTS ===",
                     "path | lines | what it holds", "about 4150 lines of code", "under about 650 lines",
                     "LEFT OUT:", "no INSTALLATION section"):
            self.assertIn(part, text)

    def test_a_step_writes_one_file_and_the_last_one_ends_the_resource(self):
        text = build_parts.part_instructions(Part("server/main.lua", 420, "the purchases"), 3, 6,
                                             ["client/main.lua", "html/app.js"])
        self.assertIn("Step 3 of 6.", text)
        self.assertIn("Write ONLY `server/main.lua` now", text)
        self.assertIn("It holds: the purchases.", text)
        self.assertIn("about 420 lines", text)
        self.assertIn("Still to come after this file: client/main.lua, html/app.js.", text)
        self.assertIn("no INSTALLATION section yet", text)
        last = build_parts.part_instructions(Part("html/app.js", 200, ""), 6, 6, [])
        self.assertIn("This is the last file.", last)
        self.assertIn("finish with the INSTALLATION section", last)
        self.assertNotIn("It holds", last)

    def test_a_continuation_goes_on_never_from_the_top(self):
        text = build_parts.continue_instructions("client/main.lua")
        self.assertIn("in the middle of `client/main.lua`", text)
        self.assertIn("Do not repeat any line already written and do not start the file again", text)
        self.assertIn("more concisely", build_parts.continue_instructions(None))

    def test_the_resource_is_put_together_as_one_answer(self):
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\n\n"},
                 {"name": "client.lua", "content": "print('hi')"}]
        whole = build_parts.assemble(files, "ensure shop")
        self.assertEqual(whole, "=== fxmanifest.lua ===\nfx_version 'cerulean'\n\n=== client.lua ===\nprint('hi')"
                                "\n\nINSTALLATION:\nensure shop\n")
        parsed, notes = ai_generator.parse_script_output(whole)
        self.assertEqual([(f["name"], f["content"]) for f in parsed],
                         [("fxmanifest.lua", "fx_version 'cerulean'"), ("client.lua", "print('hi')")])
        self.assertEqual(notes, "INSTALLATION:\nensure shop")
        self.assertNotIn("INSTALLATION", build_parts.assemble(files))


# ── A call that stops at its output limit ─────────────────────────────────────

class StitchTest(unittest.TestCase):
    HEAD = MANIFEST + "=== client.lua ===\nlocal a = 1\nlocal b = 2"

    def test_the_unfinished_line_is_dropped(self):
        self.assertEqual(ai_generator._cut_at_line(self.HEAD + "\nprint(a +"), self.HEAD)
        self.assertEqual(ai_generator._cut_at_line("no newline yet"), "")

    def test_the_last_file_started(self):
        name, line_at, content_at = ai_generator._last_header(self.HEAD)
        self.assertEqual(name, "client.lua")
        self.assertEqual(self.HEAD[line_at:content_at], "=== client.lua ===\n")
        self.assertIsNone(ai_generator._last_header("thinking out loud\n"))
        self.assertEqual(ai_generator._last_header("<!-- === html/index.html === -->\n<html>")[0], "html/index.html")

    def test_a_continuation_joins_its_file(self):
        whole = ai_generator._stitch(self.HEAD, "=== client.lua ===\nprint(a + b)\n\n=== server.lua ===\nprint(1)\n",
                                     "client.lua")
        files, _ = ai_generator.parse_script_output(whole)
        self.assertEqual({f["name"]: f["content"] for f in files}["client.lua"],
                         "local a = 1\nlocal b = 2\nprint(a + b)")
        self.assertEqual([f["name"] for f in files], ["fxmanifest.lua", "client.lua", "server.lua"])

    def test_a_blank_line_before_its_delimiter_changes_nothing(self):
        whole = ai_generator._stitch(self.HEAD, "\n-- === client.lua ===\nprint(a + b)\n", "client.lua")
        self.assertTrue(whole.endswith("local b = 2\nprint(a + b)\n"))

    def test_a_file_written_again_from_the_top_replaces_the_cut_one(self):
        head = MANIFEST + "=== client.lua ===\nlocal a = 1\nlocal b = 2\nlocal c = 3\nprint(a"
        head = ai_generator._cut_at_line(head)
        again = "=== client.lua ===\nlocal a = 1\nlocal b = 2\nlocal c = 3\nprint(a + b + c)\n"
        files, _ = ai_generator.parse_script_output(ai_generator._stitch(head, again, "client.lua"))
        self.assertEqual({f["name"]: f["content"] for f in files}["client.lua"],
                         "local a = 1\nlocal b = 2\nlocal c = 3\nprint(a + b + c)")

    def test_without_its_delimiter_the_lines_still_follow(self):
        whole = ai_generator._stitch(self.HEAD, "print(a + b)\n", "client.lua")
        self.assertTrue(whole.endswith("local b = 2\nprint(a + b)\n"))

    def test_cut_in_the_installation_notes_the_files_are_complete(self):
        self.assertTrue(ai_generator._code_complete(self.HEAD + "\nprint(a + b)\n\nINSTALLATION:\nensure sh"))
        self.assertFalse(ai_generator._code_complete(self.HEAD))
        self.assertFalse(ai_generator._code_complete("INSTALLATION: nothing written"))

    def test_a_marker_inside_a_comment_never_makes_the_files_complete(self):
        """Audit 2026-12-09 (M2): an answer cut right after a header comment
        that mentions INSTALLATION had been called complete, so the file was
        never continued."""
        head = MANIFEST + "=== client.lua ===\n--[[\n    INSTALLATION:\n    1. ensure shop\n]]\nlocal a = 1\n"
        self.assertFalse(ai_generator._code_complete(head))
        self.assertTrue(ai_generator._code_complete(head + "print(a)\n\nINSTALLATION:\nensure sh"))
        # The last file is the last header that names a file, not a section banner in it.
        banner = MANIFEST + "=== client.lua ===\nlocal a = 1\n-- === Events ===\n--[[\nINSTALLATION:\n]]\nlocal b"
        self.assertFalse(ai_generator._code_complete(banner))


class ContinuationTest(unittest.TestCase):
    """A build's first call reaches max_tokens in the middle of a file."""
    CUT = MANIFEST + "=== client.lua ===\nlocal a = 1\nlocal b = 2\nprint(a +"
    REST = "=== client.lua ===\nprint(a + b)\n\nINSTALLATION:\nensure lab\n"

    def build(self, client, model=STANDARD):
        return run(lambda: ai_generator.stream_generate_script("drug lab", "QBCore", model=model), client)

    def test_it_is_continued_and_delivered(self):
        client = Client((self.CUT, "max_tokens", FULL), (self.REST, "end_turn", SMALL))
        events = self.build(client)
        result = done(events)
        self.assertEqual(files_of(result)["client.lua"], "local a = 1\nlocal b = 2\nprint(a + b)")
        self.assertFalse(result["truncated"])
        self.assertEqual(result["continuations"], 1)
        self.assertEqual(result["usage"]["output_tokens"], FULL["output_tokens"] + SMALL["output_tokens"])
        # Before the commit point: until then everything read is a first draft.
        kinds = [k for k, _ in events]
        self.assertLess(max(i for i, k in enumerate(kinds) if k == "chunk"), kinds.index("committed"))
        # The file it went on with is announced once.
        self.assertEqual([p["name"] for k, p in events if k == "file_start"], ["fxmanifest.lua", "client.lua"])

    def test_the_continuation_is_asked_to_go_on_from_the_cut(self):
        client = Client((self.CUT, "max_tokens", FULL), (self.REST, "end_turn", SMALL))
        self.build(client)
        first, second = client.requests
        self.assertEqual(first["max_tokens"], TIERS["standard"]["max_tokens"])
        self.assertEqual(second["messages"][:1], first["messages"])
        self.assertEqual(second["messages"][1], {"role": "assistant",
                                                 "content": ai_generator._cut_at_line(self.CUT).rstrip()})
        self.assertEqual(second["messages"][2]["content"], build_parts.continue_instructions("client.lua"))
        self.assertEqual(second["system"], first["system"])
        self.assertEqual(second["output_config"], first["output_config"])

    def test_it_writes_only_what_the_cap_still_pays_for(self):
        client = Client((self.CUT, "max_tokens", FULL), (self.REST, "end_turn", SMALL))
        self.build(client)
        cap = model_tiers.build_cost_cap_usd("standard", RATE)
        allowed = client.requests[1]["max_tokens"]
        self.assertLess(allowed, TIERS["standard"]["max_tokens"])
        worst = (usage_cost_usd(STANDARD, FULL) + allowed * 10 / 1e6
                 + model_tiers.call_input_usd(STANDARD, FULL["input_tokens"], FULL["cache_creation_input_tokens"]))
        self.assertLessEqual(worst, cap)

    def test_at_most_two_continuations(self):
        more = "=== client.lua ===\nlocal c = 3\nprint(a +"
        small_cut = dict(SMALL, output_tokens=200)
        client = Client((self.CUT, "max_tokens", dict(FULL, output_tokens=9000)), (more, "max_tokens", small_cut),
                        (more, "max_tokens", small_cut), (self.REST, "end_turn", SMALL))
        events = self.build(client)
        self.assertEqual(len(client.requests), 1 + model_tiers.MAX_CONTINUATIONS)
        kind, error = events[-1]
        self.assertEqual(kind, "refused")
        self.assertEqual(error.category, "truncated")
        self.assertIn("too big to write in one go", str(error))
        self.assertIn("Build it in parts, or build a core first version", str(error))
        # Every call is in the usage the failure carries.
        self.assertEqual(error.usage["output_tokens"], 9000 + 200 + 200)

    def test_two_continuations_can_finish_it(self):
        more = "=== client.lua ===\nlocal c = 3\nprint(a +"
        client = Client((self.CUT, "max_tokens", dict(FULL, output_tokens=9000)),
                        (more, "max_tokens", dict(SMALL, output_tokens=200)), (self.REST, "end_turn", SMALL))
        result = done(self.build(client))
        self.assertEqual(files_of(result)["client.lua"], "local a = 1\nlocal b = 2\nlocal c = 3\nprint(a + b)")
        self.assertEqual(result["continuations"], 2)

    def test_no_continuation_when_the_cap_pays_for_none(self):
        """RPForge 2.0 at its whole budget — the model's own maximum: sending
        what it wrote back costs more than the cap has left."""
        whole = {"input_tokens": 3000, "output_tokens": 128_000, "cache_read_input_tokens": 0,
                 "cache_creation_input_tokens": 5000}
        long_file = MANIFEST + "=== client.lua ===\n" + "local value = 1\n" * 12_000 + "print(a +"
        client = Client((long_file, "max_tokens", whole), (self.REST, "end_turn", SMALL))
        events = self.build(client, PRO)
        self.assertEqual(len(client.requests), 1)
        self.assertEqual(events[-1][1].category, "truncated")
        self.assertIn("RPForge 2.0 reached its output limit", str(events[-1][1]))

    def test_all_reasoning_and_no_file_is_not_continued(self):
        client = Client(("", "max_tokens", FULL), (self.REST, "end_turn", SMALL))
        events = self.build(client)
        self.assertEqual(len(client.requests), 1)
        self.assertEqual(events[-1][0], "refused")

    def test_cut_in_the_installation_notes_it_is_delivered_as_it_is(self):
        text = MANIFEST + "=== client.lua ===\nprint('hi')\n\nINSTALLATION:\nensure dr"
        client = Client((text, "max_tokens", FULL))
        result = done(self.build(client))
        self.assertEqual(len(client.requests), 1)
        self.assertFalse(result["truncated"])
        self.assertEqual(files_of(result)["client.lua"], "print('hi')")

    def test_a_continuation_refused_twice_fails_the_build(self):
        """A refused call is sent once more with what this service is
        (ai_generator.REFUSAL_NOTE; tests/test_failure_detail.py); refused
        again, the build ends."""
        client = Client((self.CUT, "max_tokens", FULL), ("", "refusal", SMALL), ("", "refusal", SMALL))
        events = self.build(client)
        self.assertEqual(events[-1][0], "refused")
        self.assertIn("declined", str(events[-1][1]))
        self.assertEqual(len(client.requests), 3)

    def test_an_update_is_continued_too(self):
        files = [{"name": "fxmanifest.lua", "language": "lua",
                  "content": "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'"},
                 {"name": "client.lua", "language": "lua", "content": "print('old')"}]
        client = Client((self.CUT, "max_tokens", FULL), (self.REST, "end_turn", SMALL))
        result = done(run(lambda: ai_generator.stream_edit_script(files, "drug lab", "QBCore", model=STANDARD),
                          client))
        self.assertEqual(files_of(result)["client.lua"], "local a = 1\nlocal b = 2\nprint(a + b)")

    def test_an_update_cut_off_for_good_names_its_ways_out(self):
        files = [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                 {"name": "client.lua", "language": "lua", "content": "print('old')"}]
        client = Client((self.CUT, "max_tokens", dict(FULL, output_tokens=46_000)))
        events = run(lambda: ai_generator.stream_edit_script(files, "drug lab", "QBCore", model=STANDARD), client)
        self.assertIn("Build the update in parts, or ask for a smaller change", str(events[-1][1]))


class CoreVersionTest(unittest.TestCase):
    def test_a_core_first_version_is_told_how_much_fits(self):
        text = MANIFEST + "=== client.lua ===\nprint('hi')\n\nINSTALLATION:\nensure lab\nLEFT OUT: the boss menu; " \
                          "the delivery missions\n"
        client = Client((text, "end_turn", SMALL))
        result = done(run(lambda: ai_generator.stream_generate_script("a complete drug empire", "QBCore",
                                                                      model=STANDARD, core=True), client))
        asked = texts(client.requests[0])[-1]
        self.assertIn("build its CORE FIRST VERSION now", asked)
        self.assertIn(f"at most about {build_size.core_lines('standard')} lines of code", asked)
        self.assertTrue(result["core"])
        self.assertEqual(result["left_out"], "the boss menu; the delivery missions")

    def test_an_ordinary_build_is_asked_what_it_always_was(self):
        client = Client((MANIFEST + "=== client.lua ===\nprint('hi')\n", "end_turn", SMALL))
        result = done(run(lambda: ai_generator.stream_generate_script("drug lab", "QBCore", model=STANDARD), client))
        self.assertNotIn("CORE FIRST VERSION", texts(client.requests[0])[-1])
        self.assertNotIn("core", result)
        self.assertNotIn("continuations", result)

    def test_the_room_of_a_core_version_is_inside_one_generation(self):
        for tier, cfg in TIERS.items():
            lines = build_size.core_lines(tier)
            self.assertLess(lines * model_tiers.TOKENS_PER_LINE, build_size.one_pass_code_tokens(tier), tier)
            self.assertLess(build_size.one_pass_code_tokens(tier), cfg["max_tokens"], tier)


# ── A build in parts ──────────────────────────────────────────────────────────

FRAME = """=== fxmanifest.lua ===
fx_version 'cerulean'
game 'gta5'
shared_script 'config.lua'
server_script 'server/main.lua'
client_script 'client/main.lua'

=== config.lua ===
Config = {}
Config.Item = 'water'

-- === CONTRACT ===
net event shop:buy (client -> server): item name

-- === PARTS ===
client/main.lua | 40 | the buy command
server/main.lua | 60 | the purchase
LEFT OUT: the delivery missions
"""
SERVER = "=== server/main.lua ===\nRegisterNetEvent('shop:buy', function(item)\n    print(item)\nend)\n"
BROKEN_SERVER = "=== server/main.lua ===\nRegisterNetEvent('shop:buy', function(item)\n    local 5 = item\nend)\n"
CLIENT = ("=== client/main.lua ===\nRegisterCommand('buy', function()\n    TriggerServerEvent('shop:buy', Config.Item)"
          "\nend, false)\n\nINSTALLATION:\nensure shop\n")
STEP = {"input_tokens": 400, "output_tokens": 1500, "cache_read_input_tokens": 6000,
        "cache_creation_input_tokens": 1200}


class BuildInPartsTest(unittest.TestCase):
    def build(self, client, credits=3, model=STANDARD, files=None):
        return run(lambda: ai_generator.stream_build_in_parts("a complete shop", "QBCore", model=model,
                                                              credits=credits, files=files), client)

    def good(self):
        return Client((FRAME, "end_turn", STEP), (SERVER, "end_turn", STEP), (CLIENT, "end_turn", STEP))

    def test_the_files_are_written_one_a_call_and_put_together(self):
        client = self.good()
        events = self.build(client)
        result = done(events)
        self.assertEqual(len(client.requests), 3)
        self.assertEqual([f["name"] for f in result["files"]],
                         ["fxmanifest.lua", "config.lua", "server/main.lua", "client/main.lua", "README.md"])
        self.assertEqual(files_of(result)["server/main.lua"],
                         "RegisterNetEvent('shop:buy', function(item)\n    print(item)\nend)")
        self.assertEqual(result["parts"], 4)
        self.assertEqual(result["left_out"], "the delivery missions")
        self.assertIn("LEFT OUT: the delivery missions", result["installation"])
        self.assertEqual(result["usage"]["output_tokens"], 3 * STEP["output_tokens"])
        self.assertFalse(result["truncated"])

    def test_the_notes_are_never_delivered(self):
        result = done(self.build(self.good()))
        self.assertNotIn("CONTRACT", result["raw"])
        self.assertNotIn("PARTS", [f["name"] for f in result["files"]])
        self.assertFalse(any(build_parts.is_note(f["name"]) for f in result["files"]))

    def test_every_file_is_announced_once_and_the_commit_point_comes_last(self):
        events = self.build(self.good())
        started = [(p["name"], p["index"]) for k, p in events if k == "file_start"]
        self.assertEqual(started, [("fxmanifest.lua", 1), ("config.lua", 2), ("server/main.lua", 3),
                                   ("client/main.lua", 4)])
        self.assertEqual([p["total"] for k, p in events if k == "file_start"][2:], [4, 4])
        kinds = [k for k, _ in events]
        self.assertEqual(kinds[-2:], ["committed", "done"])
        self.assertEqual(kinds.count("committed"), 1)

    def test_step_1_is_told_the_room_its_price_pays_for(self):
        client = self.good()
        self.build(client, credits=3)
        lines = build_parts.lines_for(model_tiers.staged_code_tokens("standard", 3, RATE))
        # The spec carries the UI kit look the build picked, as a build in one go does (_with_look).
        spec = ai_generator._with_look(ai_generator._build_user_prompt("a complete shop", "QBCore", "")[0],
                                       ai_generator.kit_use("a complete shop"))
        self.assertIn("UI kit look (", spec)
        self.assertEqual(texts(client.requests[0]),
                         [spec, build_parts.frame_instructions(lines, build_parts.file_lines_for(16000))])
        self.assertEqual(client.requests[0]["max_tokens"], model_tiers.staged_part_max_tokens("standard"))

    def test_a_step_reads_the_files_before_it_from_the_cache(self):
        client = self.good()
        self.build(client)
        _, second, third = (r["messages"][-1]["content"] for r in client.requests)
        self.assertEqual([b["text"].split("\n")[0] for b in second],
                         ["Framework: QBCore.", "=== fxmanifest.lua ===", "=== config.lua ===", "=== CONTRACT ===",
                          "Step 3 of 4. The files above are final: do not write them again and do not change them."])
        # One breakpoint, on the newest file: the next step's request is this
        # one's with one more block in front of the instruction.
        self.assertEqual([i for i, b in enumerate(second) if "cache_control" in b], [3])
        self.assertEqual([i for i, b in enumerate(third) if "cache_control" in b], [4])
        self.assertEqual([b["text"] for b in third[:4]], [b["text"] for b in second[:4]])
        self.assertTrue(third[4]["text"].startswith("=== server/main.lua ===\nRegisterNetEvent"))
        self.assertIn("Write ONLY `client/main.lua` now", third[5]["text"])
        self.assertIn("This is the last file.", third[5]["text"])
        self.assertIn("Write ONLY `server/main.lua` now", second[4]["text"])   # the server before the client

    def test_every_step_runs_at_low_effort_under_its_files_ceiling(self):
        client = self.good()
        self.build(client, model=PRO, credits=9)
        self.assertEqual([r["output_config"] for r in client.requests], [{"effort": "low"}] * 3)
        self.assertEqual(client.requests[1]["max_tokens"], build_parts.part_max_tokens(Part("s", 60, ""), 24000))
        self.assertEqual(client.requests[2]["max_tokens"], build_parts.part_max_tokens(Part("c", 40, ""), 24000))
        client = self.good()
        self.build(client, model=PLUS, credits=6)
        self.assertEqual([r["output_config"] for r in client.requests], [{"effort": "low"}] * 3)
        # The retired Advanced set no effort and none is sent: a run still going on it.
        client = self.good()
        self.build(client, model=model_tiers.tier_model("advanced"), credits=6)
        self.assertTrue(all("output_config" not in r for r in client.requests))

    def test_a_step_cut_at_its_limit_is_continued(self):
        cut = "=== server/main.lua ===\nRegisterNetEvent('shop:buy', function(item)\n    print(it"
        rest = "=== server/main.lua ===\n    print(item)\nend)\n"
        client = Client((FRAME, "end_turn", STEP), (cut, "max_tokens", STEP), (rest, "end_turn", STEP),
                        (CLIENT, "end_turn", STEP))
        result = done(self.build(client))
        self.assertEqual(files_of(result)["server/main.lua"],
                         "RegisterNetEvent('shop:buy', function(item)\n    print(item)\nend)")
        self.assertEqual(result["continuations"], 1)
        self.assertEqual(client.requests[2]["messages"][2]["content"],
                         build_parts.continue_instructions("server/main.lua"))

    def test_a_file_with_a_problem_is_written_again_alone(self):
        client = Client((FRAME, "end_turn", STEP), (BROKEN_SERVER, "end_turn", STEP), (CLIENT, "end_turn", STEP),
                        (SERVER, "end_turn", STEP))
        result = done(self.build(client))
        self.assertEqual(len(client.requests), 4)
        asked = texts(client.requests[3])
        self.assertTrue(asked[-1].startswith("Automated checks of the finished resource found these problems in "
                                             "`server/main.lua`:\n- "), asked[-1])
        self.assertIn("server/main.lua line 2: Lua 5.4 compile error", asked[-1])
        self.assertEqual(asked[:-1], texts(client.requests[2])[:-1] + [CLIENT.split("\n\nINSTALLATION")[0]])
        self.assertIn("Write `server/main.lua` again in full", asked[-1])
        self.assertEqual(files_of(result)["server/main.lua"],
                         "RegisterNetEvent('shop:buy', function(item)\n    print(item)\nend)")
        self.assertTrue(result["verification"]["retried"])
        self.assertEqual(result["usage"]["output_tokens"], 4 * STEP["output_tokens"])

    def test_a_correction_that_is_no_better_keeps_the_failure_uncharged(self):
        client = Client((FRAME, "end_turn", STEP), (BROKEN_SERVER, "end_turn", STEP), (CLIENT, "end_turn", STEP),
                        (BROKEN_SERVER, "end_turn", STEP))
        events = self.build(client)
        self.assertEqual(events[-1][0], "refused")
        self.assertIn("failed validation after the correction attempt", str(events[-1][1]))

    def test_out_of_room_it_is_refused_as_cut_off(self):
        """Step 1 alone used more than three credits pay for."""
        dear = dict(STEP, output_tokens=110_000)
        client = Client((FRAME, "end_turn", dear), (SERVER, "end_turn", STEP), (CLIENT, "end_turn", STEP))
        events = self.build(client, credits=3)
        self.assertEqual(len(client.requests), 1)
        kind, error = events[-1]
        self.assertEqual((kind, error.category), ("refused", "truncated"))
        self.assertIn("bigger than its price pays for", str(error))
        self.assertIn("Build a core first version", str(error))
        self.assertEqual(error.usage["output_tokens"], 110_000)

    def test_a_step_gets_only_what_is_left(self):
        """Most of the room gone after step 1: the next file's call is cut to it."""
        cap = model_tiers.build_cost_cap_usd("standard", RATE, 1)
        used = dict(STEP, output_tokens=20_000)
        frame = FRAME.replace("server/main.lua | 60 |", "server/main.lua | 900 |")
        client = Client((frame, "end_turn", used), (SERVER, "end_turn", STEP), (CLIENT, "end_turn", STEP))
        self.build(client, credits=1)
        allowed = client.requests[1]["max_tokens"]
        self.assertEqual(build_parts.part_max_tokens(Part("s", 900, ""), 16000), 16000)
        self.assertTrue(model_tiers.CONTINUATION_MIN_TOKENS <= allowed < 16000, allowed)
        self.assertLessEqual(usage_cost_usd(STANDARD, used) + allowed * 10 / 1e6, cap)

    def test_a_heading_inside_the_notes_is_never_a_file(self):
        frame = FRAME.replace("net event shop:buy (client -> server): item name",
                              "=== Events ===\nnet event shop:buy (client -> server): item name")
        client = Client((frame, "end_turn", STEP), (SERVER, "end_turn", STEP), (CLIENT, "end_turn", STEP))
        result = done(self.build(client))
        self.assertEqual([f["name"] for f in result["files"]],
                         ["fxmanifest.lua", "config.lua", "server/main.lua", "client/main.lua", "README.md"])
        # It stays with the contract the later steps read.
        contract = next(t for t in texts(client.requests[1]) if t.startswith("=== CONTRACT ==="))
        self.assertIn("net event shop:buy", contract)
        self.assertTrue(build_parts.is_file_name("html/app.js"))
        for name in ("Events", "CONTRACT", "../x.lua", "logo.png", "Database Setup"):
            self.assertFalse(build_parts.is_file_name(name), name)

    def test_a_section_banner_in_a_step_is_that_files_code(self):
        """Audit 2026-12-09 (H2): a step's answer was read with the parser of
        whole answers, which takes any `-- === Name ===` line for a new file;
        the step kept only its own file's block, so everything after the
        banner was dropped — and the build delivered and charged without it."""
        server = (SERVER.rstrip("\n") + "\n\n-- === Events ===\nRegisterNetEvent('shop:sell', function(item)\n"
                  "    print('sold', item)\nend)\n")
        client = Client((FRAME, "end_turn", STEP), (server, "end_turn", STEP), (CLIENT, "end_turn", STEP))
        got = files_of(done(self.build(client)))
        self.assertEqual(got["server/main.lua"], server.split("\n", 1)[1].strip())
        self.assertNotIn("Events", got)

    def test_a_banner_on_a_files_first_line_is_its_first_line(self):
        server = SERVER.replace("===\n", "===\n-- === Server ===\n", 1)
        client = Client((FRAME, "end_turn", STEP), (server, "end_turn", STEP), (CLIENT, "end_turn", STEP))
        got = files_of(done(self.build(client)))
        self.assertTrue(got["server/main.lua"].startswith("-- === Server ===\nRegisterNetEvent('shop:buy'"))

    def test_a_banner_in_the_config_step_1_writes_stays_in_the_config(self):
        frame = FRAME.replace("Config.Item = 'water'\n", "-- === Items ===\nConfig.Item = 'water'\n")
        client = Client((frame, "end_turn", STEP), (SERVER, "end_turn", STEP), (CLIENT, "end_turn", STEP))
        got = files_of(done(self.build(client)))
        self.assertEqual(got["config.lua"], "Config = {}\n-- === Items ===\nConfig.Item = 'water'")
        contract = next(t for t in texts(client.requests[1]) if t.startswith("=== CONTRACT ==="))
        self.assertNotIn("Config.Item", contract)

    def test_css_and_html_banners_in_the_steps_that_write_them(self):
        frame = (FRAME.replace("client_script 'client/main.lua'\n",
                               "client_script 'client/main.lua'\nui_page 'html/index.html'\n"
                               "files { 'html/index.html', 'html/style.css' }\n")
                 .replace("server/main.lua | 60 | the purchase\n",
                          "server/main.lua | 60 | the purchase\nhtml/index.html | 30 | the page\n"
                          "html/style.css | 30 | its look\n"))
        client_step = CLIENT.split("\n\nINSTALLATION")[0] + "\n"
        html = ("=== html/index.html ===\n<!DOCTYPE html>\n<html><head><link rel=\"stylesheet\" href=\"style.css\">"
                "</head>\n<body>\n<!-- === Header === -->\n<header>Shop</header>\n<!-- === Items === -->\n"
                "<ul id=\"items\"></ul>\n</body></html>\n")
        css = ("/* === html/style.css === */\n/* === Buttons === */\nbutton { transition: color .2s; }\n\n"
               "/* === Cards === */\n.card { padding: 4px; }\n\nINSTALLATION:\nensure shop\n")
        client = Client((frame, "end_turn", STEP), (SERVER, "end_turn", STEP), (client_step, "end_turn", STEP),
                        (html, "end_turn", STEP), (css, "end_turn", STEP))
        got = files_of(done(self.build(client)))
        self.assertIn("<!-- === Header === -->\n<header>Shop</header>\n<!-- === Items === -->", got["html/index.html"])
        self.assertTrue(got["html/style.css"].startswith("/* === Buttons === */\nbutton"))
        self.assertIn("/* === Cards === */\n.card { padding: 4px; }", got["html/style.css"])
        self.assertFalse({"Header", "Items", "Buttons", "Cards"} & set(got), sorted(got))

    def test_a_step_that_writes_two_planned_files_still_gives_two(self):
        both = SERVER + "\n" + CLIENT
        client = Client((FRAME, "end_turn", STEP), (both, "end_turn", STEP))
        got = files_of(done(self.build(client)))
        self.assertEqual(len(client.requests), 2)                       # the client's own step was not needed
        self.assertEqual(got["server/main.lua"], "RegisterNetEvent('shop:buy', function(item)\n    print(item)\nend)")
        self.assertTrue(got["client/main.lua"].startswith("RegisterCommand('buy'"))
        self.assertNotIn("INSTALLATION", got["client/main.lua"])

    def test_a_corrected_file_with_a_banner_comes_back_whole(self):
        fixed = SERVER.rstrip("\n") + "\n-- === Events ===\nRegisterNetEvent('shop:sell', function() end)\n"
        client = Client((FRAME, "end_turn", STEP), (BROKEN_SERVER, "end_turn", STEP), (CLIENT, "end_turn", STEP),
                        (fixed, "end_turn", STEP))
        got = files_of(done(self.build(client)))
        self.assertIn("-- === Events ===\nRegisterNetEvent('shop:sell'", got["server/main.lua"])

    def test_a_file_that_never_comes_fails_the_build(self):
        other = "=== server/other.lua ===\nprint('x')\n"
        client = Client((FRAME, "end_turn", STEP), (other, "end_turn", STEP), (CLIENT, "end_turn", STEP))
        events = self.build(client)
        self.assertEqual(events[-1][0], "refused")
        self.assertIn("`server/main.lua` was never produced", str(events[-1][1]))

    def test_a_file_without_its_delimiter_line_is_that_file(self):
        bare = "RegisterNetEvent('shop:buy', function(item)\n    print(item)\nend)\n"
        client = Client((FRAME, "end_turn", STEP), (bare, "end_turn", STEP), (CLIENT, "end_turn", STEP))
        result = done(self.build(client))
        self.assertIn("server/main.lua", files_of(result))

    def test_no_manifest_in_step_1_is_no_resource(self):
        client = Client(("=== config.lua ===\nConfig = {}\n", "end_turn", STEP))
        events = self.build(client)
        self.assertIn("missing fxmanifest.lua", str(events[-1][1]))

    def test_step_1_cut_off_for_good_is_refused(self):
        client = Client((FRAME[:200], "max_tokens", dict(STEP, output_tokens=110_000)))
        events = self.build(client)
        self.assertEqual(events[-1][1].category, "truncated")

    def test_an_update_starts_from_the_current_files(self):
        current = [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"},
                   {"name": "client/main.lua", "language": "lua", "content": "print('old client')"}]
        client = self.good()
        result = done(self.build(client, files=current))
        opening = texts(client.requests[0])[0]
        self.assertTrue(opening.startswith("Here is the current version of this FiveM resource:"))
        self.assertIn("=== client/main.lua ===\nprint('old client')", opening)
        self.assertIn("one file at a time", opening)
        self.assertIn("Script description: a complete shop", opening)
        self.assertIn("TriggerServerEvent", files_of(result)["client/main.lua"])


if __name__ == "__main__":
    unittest.main()
