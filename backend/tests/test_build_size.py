"""Tests for build_size: will a Plan-off request fit one generation? (2026-10-28)

  * requirement_units counts list items, sentences and the items of an
    enumeration, and skips headings, code and parenthesised details;
  * the estimate tells what fits from what does not: the builds that were
    delivered pass (2026-10-28), the ones that were cut off are stopped
    (2026-11-30), every benchmark task fits Standard and a 200-feature HUD
    spec fits no tier;
  * an interface, a database and a "complete" or "advanced" version count
    whatever the number of things listed, "no UI" and "no database" do not,
    and Bulgarian is read like English;
  * the room is the code one generation really writes on each tier, an update
    counts the resource it writes again, and the larger tier named is the
    cheapest one the estimate fits.

Run directly:  python3 tests/test_build_size.py
"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import build_size  # noqa: E402
import model_tiers  # noqa: E402

TASKS = Path(__file__).resolve().parents[2] / "benchmarks" / "tasks.jsonl"

# A spec in the shape of the one RPForge 2.0 could not finish: sections of
# features, each element in every shape, a full editor and many themes.
MEGA_SPEC = "\n".join([
    "# NOVA Hud",
    "Create a complete, premium FiveM HUD with an in-game editor and themes.",
    "## Elements",
    "Show health, armor, hunger, thirst, stamina, stress, oxygen, voice, talking, player ID, cash, bank, dirty "
    "money, job, job grade, gang, gang rank, society balance, weapon, ammo, compass, street, zone, time, date, "
    "radio channel, seatbelt and contextual indicators.",
    "Every element must be movable, resizable, rotatable, recolourable and hideable.",
    "## Shapes",
    *[f"- {a}, {b}, {c} and {d}." for a, b, c, d in (
        ("Circle", "square", "rectangle", "pill"), ("Triangle", "star", "diamond", "hexagon"),
        ("Pentagon", "octagon", "heart", "shield"), ("Ring", "semicircle", "arc", "custom SVG"))],
    "Each shape supports its own progress style, icon, border, gradient, opacity, shadow, glow and animation.",
    "Allow pairings such as heart-shaped health, shield-shaped armor, star-shaped hunger, diamond-shaped thirst, "
    "pill-shaped stamina and ring-shaped voice.",
    "## Editor",
    *[f"- {item}." for item in (
        "Live preview", "Drag-and-drop positioning", "X/Y coordinates and anchors", "Size, scale and rotation",
        "Shape and icon pickers", "HEX/RGB colour picker and gradients", "Borders, outlines, shadows and glow",
        "Fonts, sizes and colours", "Animation and progress styles", "Visibility toggles",
        "Grid snapping and guides", "Undo, redo, reset, save and cancel", "Separate on-foot and vehicle layouts",
        "Resolution-aware positions")],
    "## Vehicle HUD",
    *[f"- {item}." for item in (
        "Digital and analog speedometers", "KMH/MPH", "RPM, gear and engine state", "Fuel and engine health",
        "Body damage", "Seatbelt and cruise control", "Lights, indicators and handbrake", "Nitro",
        "Low fuel and damage warnings", "Aircraft, boat and motorcycle layouts")],
    "Show the vehicle name, plate, class, fuel type, mileage, door state, window state and tyre state.",
    "## Themes",
    *[f"- {name}" for name in ("Original", "Minimal", "Cyber", "Neon", "Glass", "Dark", "Luxury", "Tactical",
                               "Classic", "Modern", "Round", "Geometric", "Custom")],
    "Each theme changes the colours, shapes, fonts, borders, shadows, glow, spacing, animations and layout.",
    "Players can create, rename, duplicate, delete, import, export and save profiles.",
    "## Settings",
    *[f"- {item}." for item in (
        "Default layout, colours, shapes and visibility per element", "Update intervals for status, vehicle and "
        "voice", "Units, language, date format and 12/24-hour time", "Permissions for admins, staff and players",
        "Which editor controls, themes and shapes players may use")],
    "## Voice",
    "Show the microphone, talking animation, voice range, whisper, normal and shout modes, radio channel and "
    "radio talking, with events for pma-voice, mumble-voip, saltychat and tokovoip.",
    "## Data",
    "Keep standalone values for money, dirty money, hunger, thirst, stress, job, grade, gang, rank and society "
    "balance, with server events, exports and commands to set each of them.",
    "## Extras",
    *[f"- {item}." for item in (
        "Compass with heading and cardinal points", "Street and zone names", "Weapon and ammo panel",
        "Minimap indicators", "Notifications with icons, animations and timers",
        "Swimming, diving and sprinting indicators", "Cinematic and minimal modes", "Fade and slide transitions")],
    "Notifications have info, success, warning and error styles, icons, sounds, progress timers, stacking, "
    "positions and animations.",
    "Save every player's settings and profiles, validate every server event and keep admins' settings "
    "admin-only.",
])


class RequirementUnitsTest(unittest.TestCase):
    def test_enumerations_count_their_items(self):
        cases = {
            "A HUD showing health, armor, hunger, thirst, a speedometer and fuel.": 6,
            "Sell bread, water, and juice.": 3,          # a serial comma
            "Sell bread, water and juice.": 3,
            "Players buy bread, then leave.": 1,         # two clauses, not a list
            "A /carry command to pick up and carry a nearby player.": 1,
            "Магазин, в който играчите купуват хляб, вода и сок.": 4,
        }
        for text, units in cases.items():
            with self.subTest(text=text):
                self.assertEqual(build_size.requirement_units(text), units)

    def test_list_items_and_sentences_count_once_each(self):
        text = "Build a garage.\n- Store cars.\n- Take cars out. Pay a fee.\n1. Show a blip"
        self.assertEqual(build_size.requirement_units(text), 5)

    def test_headings_code_and_details_are_not_requests(self):
        text = ("# Garage\n## Features\n---\nStore cars at `vector3(1.0, 2.0, 3.0)`, park them "
                "(near the pier, the docks, the airport) and take them out.\n"
                "```lua\nlocal a, b, c, d = 1, 2, 3, 4\n```\nCosts $2.50 per hour.")
        # "Store cars …, park them … and take them out" and the price: the
        # coordinates, the parenthesised places and the code add nothing.
        self.assertEqual(build_size.requirement_units(text), 4)

    def test_empty_text_asks_for_nothing(self):
        self.assertEqual(build_size.requirement_units(""), 0)
        self.assertEqual(build_size.requirement_units("   \n# Title\n"), 0)


# A 15-request tournament system: on Standard it was written in parts on
# 2026-11-30 as 73 KB of code, more than one Standard generation holds.
TOURNAMENT = (
    "Create a complete advanced tournament system for my QBCore server. Admins create tournaments with a name, "
    "entry fee, prize pool and max teams. Players register teams of up to 5, pay the entry fee, and the system "
    "generates a single-elimination bracket. Matches are started by admins, the winner is recorded, and the "
    "bracket advances automatically. Include an NUI panel showing the bracket and team list, a leaderboard of "
    "past winners saved to the database, prize payout to the winning team split between members, and Discord "
    "webhook logs.")

# The shape of a casino app asked for on three tiers (35 things with an
# interface): Standard was cut off at 32,768 output tokens, Advanced delivered
# it in 51 KB of files and RPForge 2.0 in 114 KB, 112,233 of its 128,000 tokens.
CASINO = ("A casino app that opens as a phone-sized NUI.\n"
          + "\n".join(f"- Game or rule number {i}" for i in range(34)))


class EstimateTest(unittest.TestCase):
    def test_what_was_delivered_is_not_stopped(self):
        # Builds of 2026-10-28 with the output tokens they took, reasoning
        # included: each fit one generation, the dealership with a quarter of
        # Standard's budget to spare.
        written = {
            "A /carry command that lets a player pick up and carry a nearby player, who must accept a request "
            "first. Press X to drop them.": 4938,
            "A HUD showing health, armor, hunger, thirst, a speedometer and fuel.": 6653,
            "Drug selling script: players sell weed baggies to NPCs on street corners for dirty money, with a "
            "chance of a police alert.": 5704,
            "Garbage collector job: players take a garbage truck, drive to bins around the city, collect bags "
            "and get paid per bag.": 8323,
            "Car dealership with an NUI catalog, test drives and purchase with bank money; bought vehicles are "
            "saved to the database.": 23940,
            "A 24/7 shop where players buy bread and water with cash. Use ox_target on the shopkeeper ped and "
            "a small NUI menu.": 10382,
        }
        for text, tokens in written.items():
            with self.subTest(text=text[:40]):
                self.assertLess(tokens, model_tiers.TIERS["standard"]["max_tokens"])
                self.assertTrue(build_size.check_turn(text, "standard").fits)

    def test_what_was_cut_off_is_stopped(self):
        tournament = build_size.check_turn(TOURNAMENT, "standard")
        self.assertEqual((tournament.units, tuple(tournament.features)), (15, (True, True, True)))
        self.assertFalse(tournament.fits)
        # What it came to in parts — 73,494 bytes, about 23,000 tokens — is within a quarter of the estimate.
        self.assertAlmostEqual(tournament.needed, 73494 / 3.2, delta=tournament.needed * 0.25)
        self.assertTrue(build_size.check_turn(TOURNAMENT, "pro").fits)

        casino = {tier: build_size.check_turn(CASINO, tier) for tier in ("standard", "advanced", "pro")}
        self.assertEqual((casino["standard"].units, casino["standard"].features.nui), (35, True))
        self.assertEqual({tier: check.fits for tier, check in casino.items()},
                         {"standard": False, "advanced": True, "pro": True})
        # RPForge 2.0 wrote it with an eighth of its budget left: the estimate has it near the limit too.
        self.assertGreater(casino["pro"].needed, casino["pro"].budget * 0.85)

    def test_the_old_estimate_passed_them_all(self):
        """Why the check was silent on every cut-off build until 2026-11-30:
        3000 + 550 a thing against 85% of max_tokens."""
        for text, tier in ((TOURNAMENT, "standard"), (CASINO, "standard")):
            with self.subTest(text=text[:30]):
                old = 3000 + 550 * build_size.requirement_units(text)
                self.assertLessEqual(old, int(model_tiers.TIERS[tier]["max_tokens"] * 0.85))
                self.assertFalse(build_size.check_turn(text, tier).fits)

    def test_every_benchmark_task_fits_standard(self):
        tasks = [json.loads(line) for line in TASKS.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(tasks), 35)
        for task in tasks:
            with self.subTest(task=task["id"]):
                self.assertTrue(build_size.check_turn(task["description"], "standard").fits)

    def test_a_two_hundred_feature_hud_fits_no_tier(self):
        units = build_size.requirement_units(MEGA_SPEC)
        self.assertGreater(units, max(build_size.capacity_units(t) for t in model_tiers.TIERS))
        for tier in ("standard", "advanced", "pro"):
            with self.subTest(tier=tier):
                check = build_size.check_turn(MEGA_SPEC, tier)
                self.assertFalse(check.fits)
                self.assertIsNone(check.bigger_tier)


class FeaturesTest(unittest.TestCase):
    def test_an_interface_a_database_and_the_complete_version_count_however_they_are_asked(self):
        plain = build_size.check_turn("A /dv command for admins.", "standard")
        self.assertEqual((tuple(plain.features), plain.needed),
                         ((False, False, False), build_size.BASE_TOKENS + build_size.TOKENS_PER_UNIT))
        for text, asked in (
                ("A shop with an NUI menu.", (True, False, False)),
                ("A stash that is saved to the database.", (False, True, False)),
                ("The ultimate drug selling script.", (False, False, True)),
                ("A complete MDT tablet, saved to the database.", (True, True, True))):
            with self.subTest(text=text):
                check = build_size.check_turn(text, "standard")
                self.assertEqual(tuple(check.features), asked)
                self.assertEqual(check.needed, build_size.BASE_TOKENS + check.units * build_size.TOKENS_PER_UNIT
                                 + check.features.tokens)
        self.assertEqual(build_size.Features(True, True, True).tokens,
                         build_size.NUI_TOKENS + build_size.DATABASE_TOKENS + build_size.SCOPE_TOKENS)

    def test_what_the_request_rules_out_does_not_count(self):
        self.assertFalse(build_size.features("A speedometer, no UI framework, draw it with natives. No NUI.").nui)
        self.assertFalse(build_size.features("A garage. No database, keep it in memory.").database)
        # Words that are not the size of the thing.
        for text in ("Fill the tank to full.", "A full screen fade.", "An advance payment for the job.",
                     "Everything in config.lua."):
            with self.subTest(text=text):
                self.assertFalse(build_size.features(text).scope)

    def test_bulgarian_is_read_like_english(self):
        check = build_size.check_turn("Пълна турнирна система с меню за отборите, записана в базата данни.",
                                      "standard")
        self.assertTrue(check.features.scope)
        self.assertEqual(build_size.features("Напреднал HUD").scope, True)
        self.assertEqual(build_size.features("").tokens, 0)

    def test_the_things_a_build_like_this_one_fits(self):
        """`capacity` is what the message tells the user: with an interface
        and a database asked for, fewer listed things fit."""
        plain = build_size.check_turn("A /dv command for admins.", "standard")
        self.assertEqual(plain.capacity, build_size.capacity_units("standard"))
        tournament = build_size.check_turn(TOURNAMENT, "standard")
        self.assertEqual(tournament.capacity,
                         (tournament.budget - build_size.BASE_TOKENS - tournament.features.tokens)
                         // build_size.TOKENS_PER_UNIT)
        self.assertLess(tournament.capacity, tournament.units)

    def test_an_update_counts_only_what_its_change_lists(self):
        change = "Add a complete admin menu saved to the database."
        check = build_size.check_turn(change, "standard", existing_tokens=10000)
        self.assertEqual((tuple(check.features), check.needed),
                         ((False, False, False), 10000 + check.units * build_size.TOKENS_PER_UNIT))


class CalibrationToolTest(unittest.TestCase):
    """tools/size_calibration.py: the estimate beside what an export's builds
    really wrote — what a change to a constant is judged by."""

    def test_it_counts_what_the_estimate_stops_and_passes(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, "tools"))
        import size_calibration

        def build(id, words, tier="standard", delivered=True, output=5000, files=(), **extra):
            return {"id": id, "tier": tier, "delivered": delivered, "words": words, "gate": "plan_off",
                    "usage": {"output_tokens": output}, "files": [{"name": n, "bytes": b} for n, b in files], **extra}

        rows = [
            build(1, "A /dv command for admins.", files=(("server.lua", 6400), ("README.md", 9000))),
            build(2, TOURNAMENT, delivered=False, output=32768, failure="truncated: the script is too big"),
            build(3, CASINO, delivered=False, output=32768),                       # no reason stored: at the budget
            build(4, "A shop.", delivered=False, output=900, failure="validation: client.lua"),
            build(5, None, gate="edited_plan", delivered=False, output=32768, failure="truncated: too big"),
            build(6, CASINO, tier="pro", output=112233, files=(("server/main.lua", 113595),)),
            build(7, "Make it wider.", edit=True),
        ]
        judged = {r["id"]: size_calibration.judge(r) for r in rows}
        self.assertEqual([(judged[i]["outcome"], judged[i]["stopped"]) for i in (1, 2, 3, 4, 5, 6)],
                         [("delivered", False), ("cut off", True), ("cut off", True), ("failed", False),
                          ("cut off", None), ("delivered", False)])
        self.assertEqual((judged[2]["asked"], judged[1]["code"]), ("UDS", 6400))      # the README is not code
        text = "\n".join(size_calibration.report(rows))
        self.assertIn("6 first builds", text)
        standard = text.split("== Standard")[1].split("== ")[0]
        self.assertIn("cut off, and stopped: 2 of 2", standard)
        self.assertIn("delivered, and stopped: 0 of 1", standard)
        self.assertIn("not measured (a revised or edited plan): 1, 1 of them cut off", standard)
        self.assertIn("delivered, and stopped: 0 of 1", text.split("== RPForge 2.0")[1])
        for word in ("tournament", "casino", "/dv"):                                # ids and sizes, never the words
            self.assertNotIn(word, text.lower())


class ReplayPlanTest(unittest.TestCase):
    """tests/manual_replay_cut_offs.py spends real money: how a build is
    replayed and when it may start are decided without a model."""

    def setUp(self):
        import manual_replay_cut_offs
        self.replay = manual_replay_cut_offs

    def test_a_build_the_gate_stops_is_replayed_at_the_offers_price(self):
        plan = self.replay.plan({"id": 1, "spec": TOURNAMENT, "words": TOURNAMENT}, "standard")
        offer = build_size.split_offer(build_size.check_turn(TOURNAMENT, "standard"), "standard",
                                       self.replay.USD_TO_EUR)
        self.assertEqual((plan["stopped"], plan["measured"], plan["credits"]), (True, True, offer.parts_credits))
        # Its worst case is its cost cap: the floor for every credit charged.
        self.assertAlmostEqual(plan["worst_eur"], offer.parts_credits * model_tiers.COST_FLOOR_PER_CREDIT, places=3)

    def test_one_the_gate_passes_or_never_measured_gets_the_offer_after_a_cut_off(self):
        small = "A report tool with a list and a form."
        for row in ({"id": 2, "spec": small, "words": small}, {"id": 3, "spec": "Framework: QBCore.\n" + small}):
            with self.subTest(row=row["id"]):
                plan = self.replay.plan(row, "standard")
                self.assertEqual((plan["stopped"], plan["measured"]), (False, "words" in row))
                grown = int(build_size.one_pass_code_tokens("standard") * build_size.CUT_OFF_GROWTH)
                self.assertEqual(plan["credits"], model_tiers.staged_credits("standard", grown, self.replay.USD_TO_EUR))

    def test_what_cannot_be_replayed_is_skipped(self):
        self.assertIn("skip", self.replay.plan({"id": 4, "spec": "x", "words": "x", "edit": True}, "standard"))
        self.assertIn("skip", self.replay.plan({"id": 5, "spec": ""}, "standard"))
        shot = self.replay.plan({"id": 6, "spec": TOURNAMENT, "words": TOURNAMENT, "images": 2}, "standard")
        self.assertIn("2 screenshot(s)", shot["notes"][0])

    def test_a_build_starts_only_when_its_worst_case_fits(self):
        self.assertTrue(self.replay.affordable(4.10, 0.90, 5.0))
        self.assertFalse(self.replay.affordable(4.11, 0.90, 5.0))
        self.assertEqual(self.replay.spent([{"eur": 0.5}, {"eur": 0.25}, {}]), 0.75)
        self.assertTrue(self.replay.passed({"delivered": True, "stages": {"lint": "passed", "boot": "skipped"}}))
        self.assertFalse(self.replay.passed({"delivered": True, "stages": {"lint": "failed"}}))
        self.assertFalse(self.replay.passed({"delivered": False}))

    def test_it_never_reads_or_writes_inside_a_repository(self):
        self.assertTrue(self.replay.inside_a_repository(os.path.dirname(__file__)))
        self.assertFalse(self.replay.inside_a_repository(os.path.expanduser("~")))


class BudgetTest(unittest.TestCase):
    def test_the_room_is_the_code_one_generation_writes(self):
        self.assertEqual(build_size.code_budget("standard"), int(32768 * build_size.CODE_OF_OUTPUT["standard"]))
        self.assertEqual({t: build_size.code_budget(t) for t in ("standard", "advanced", "pro")},
                         {t: build_size.one_pass_code_tokens(t) for t in ("standard", "advanced", "pro")})
        # RPForge 2.0 reasons inside its 128,000 tokens: Advanced's 64,000 hold more code.
        self.assertLess(build_size.code_budget("standard"), build_size.code_budget("pro"))
        self.assertLess(build_size.code_budget("pro"), build_size.code_budget("advanced"))
        self.assertEqual({t: build_size.capacity_units(t) for t in ("standard", "advanced", "pro")},
                         {"standard": 22, "advanced": 52, "pro": 45})
        tiers = {k: dict(v) for k, v in model_tiers.TIERS.items()}
        tiers["standard"]["max_tokens"] = 65536
        with mock.patch.dict(build_size.TIERS, tiers):
            self.assertEqual(build_size.capacity_units("standard"), 49)

    def test_the_larger_tier_named_is_the_cheapest_one_that_fits(self):
        many = "A HUD with " + ", ".join(f"gauge {i}" for i in range(30)) + "."
        self.assertEqual(build_size.check_turn(many, "standard").bigger_tier, "advanced")
        self.assertEqual(build_size.check_turn(CASINO, "standard").bigger_tier, "advanced")
        more = "A HUD with " + ", ".join(f"gauge {i}" for i in range(60)) + "."
        self.assertIsNone(build_size.check_turn(more, "standard").bigger_tier)
        self.assertEqual((build_size.larger_tier("standard"), build_size.larger_tier("advanced"),
                          build_size.larger_tier("pro")), ("advanced", None, "advanced"))

    def test_an_update_counts_the_resource_it_writes_again(self):
        change = "Make the panel a bit wider."
        self.assertTrue(build_size.check_turn(change, "standard", existing_tokens=20000).fits)
        check = build_size.check_turn(change, "standard", existing_tokens=30000)
        self.assertEqual((check.fits, check.needed, check.bigger_tier), (False, 30800, "advanced"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
