"""Tests for build_size: will a Plan-off request fit one generation? (2026-10-28)

  * requirement_units counts list items, sentences and the items of an
    enumeration, and skips headings, code and parenthesised details;
  * the estimate is a lower bound: it never exceeds what a real build of the
    same request wrote (the builds of 2026-10-28);
  * every benchmark task fits Standard, and a 200-feature HUD spec fits none;
  * the budgets come from model_tiers, an update counts the resource it
    writes again, and the larger tier named is one the estimate fits.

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


class EstimateTest(unittest.TestCase):
    def test_the_estimate_never_exceeds_what_a_real_build_wrote(self):
        # Standard and RPForge 2.0 builds of 2026-10-28 (output tokens, reasoning
        # included): the check stops a request only when even this low
        # estimate does not fit.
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
                self.assertLessEqual(build_size.check_turn(text, "standard").needed, tokens)

    def test_every_benchmark_task_fits_standard(self):
        tasks = [json.loads(line) for line in TASKS.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(tasks), 32)
        for task in tasks:
            with self.subTest(task=task["id"]):
                self.assertTrue(build_size.check_turn(task["description"], "standard").fits)

    def test_a_two_hundred_feature_hud_fits_no_tier(self):
        units = build_size.requirement_units(MEGA_SPEC)
        self.assertGreater(units, build_size.capacity_units("pro"))
        for tier in ("standard", "advanced", "pro"):
            with self.subTest(tier=tier):
                check = build_size.check_turn(MEGA_SPEC, tier)
                self.assertFalse(check.fits)
                self.assertIsNone(check.bigger_tier)


class BudgetTest(unittest.TestCase):
    def test_budgets_come_from_the_tiers(self):
        self.assertEqual(build_size.code_budget("standard"), int(32768 * build_size.CODE_SHARE))
        self.assertEqual({t: build_size.capacity_units(t) for t in ("standard", "advanced", "pro")},
                         {"standard": 45, "advanced": 93, "pro": 192})
        tiers = {k: dict(v) for k, v in model_tiers.TIERS.items()}
        tiers["standard"]["max_tokens"] = 65536
        with mock.patch.dict(build_size.TIERS, tiers):
            self.assertEqual(build_size.capacity_units("standard"), 95)

    def test_the_larger_tier_named_is_the_smallest_one_that_fits(self):
        many = "A HUD with " + ", ".join(f"gauge {i}" for i in range(60)) + "."
        self.assertEqual(build_size.check_turn(many, "standard").bigger_tier, "advanced")
        more = "A HUD with " + ", ".join(f"gauge {i}" for i in range(150)) + "."
        self.assertEqual(build_size.check_turn(more, "standard").bigger_tier, "pro")
        self.assertEqual((build_size.larger_tier("standard"), build_size.larger_tier("advanced"),
                          build_size.larger_tier("pro")), ("advanced", "pro", None))

    def test_an_update_counts_the_resource_it_writes_again(self):
        change = "Make the panel a bit wider."
        self.assertTrue(build_size.check_turn(change, "standard", existing_tokens=20000).fits)
        check = build_size.check_turn(change, "standard", existing_tokens=30000)
        self.assertEqual((check.fits, check.needed, check.bigger_tier), (False, 30550, "advanced"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
