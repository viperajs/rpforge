"""Tests for resource_name.script_title — the title a ScriptForge generation
is known by (README H1, Dashboard/admin label, fallback folder slug) — and for
its wiring into the generation pipeline.

The bug it fixes: the chat builds from a Prompt Builder plan, which opens with
a "Framework: …" line, and description[:80] made that header the README's H1,
cut mid-word ("# Framework: ESX (es_extended, …).\\n\\nBuild a premi").

Run directly:  python3 tests/test_script_title.py
"""
import asyncio
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import ai_generator  # noqa: E402
import verify_pipeline  # noqa: E402
from resource_name import (  # noqa: E402
    DEFAULT_SCRIPT_TITLE, SCRIPT_TITLE_MAX_LEN, script_title,
)

# The shape of the user's real HUD plan: the framework header, a blank line,
# the request paragraph, bullets, then ensure_output_format's tail.
HUD_PLAN = (
    "Framework: ESX (es_extended, Legacy dual-compat import required).\n\n"
    "Build a premium ESX HUD with circle, square and hexagon status shapes, a settings menu "
    "(/hudsettings), a custom pause menu and notifications. Values are read client-side.\n\n"
    "- Health: GetEntityHealth\n- Armour: GetPedArmour\n\n"
    "Output every file with a === filename.ext === delimiter line above it."
)
HUD_TITLE = "Premium ESX HUD with circle, square and hexagon status shapes, a settings menu"


class SpecHeaderTest(unittest.TestCase):
    """_META_CLAUSE_RE, _MARKDOWN_RE and _REQUEST_LABEL_RE: what is skipped."""

    def test_plan_framework_header_is_not_the_title(self):
        self.assertEqual(script_title(HUD_PLAN), HUD_TITLE)

    def test_framework_clause_on_the_same_line_as_the_request(self):
        # A real stored plan: dropping the whole first line would lose the request.
        self.assertEqual(
            script_title("Framework: QBCore. Build a standalone drug lab resource with three crafting "
                         "stations inside an interior. Each station is a target zone."),
            "Standalone drug lab resource with three crafting stations inside an interior")
        self.assertEqual(
            script_title("Framework: ESX v1.10. Resource type: UTILITY. A /me command that shows 3D text."),
            "/me command that shows 3D text")

    def test_a_sentence_end_inside_the_framework_parentheses_does_not_end_the_header(self):
        self.assertEqual(
            script_title("Framework: ESX (es_extended; Legacy dual-compat import). Build a car wash with three bays."),
            "Car wash with three bays")

    def test_defaulted_framework_and_resource_type_lines_are_skipped(self):
        plan = ("Framework: QBCore (not specified — defaulting to QBCore)\n"
                "Resource type (already classified — use this template): DISPLAY-ONLY\n\n"
                "Create a speedometer HUD in km/h that hides when not in a vehicle.")
        self.assertEqual(script_title(plan), "Speedometer HUD in km/h that hides when not in a vehicle")

    def test_the_planners_type_line_is_not_the_title(self):
        # A plan made from a screenshot opens with the type the planner picked
        # (prompt_builder_spec.with_type_line); a build's spec may add changes.
        plan = ("Resource type: ECONOMIC\nFramework: QBCore (not specified — defaulting to QBCore). "
                "Build a corner shop NUI with a cart and a pay button.\n- Items: water, bread")
        self.assertEqual(script_title(plan), "Corner shop NUI with a cart and a pay button")
        self.assertEqual(script_title(f"{plan}\n\nRequested change: make it blue"),
                         "Corner shop NUI with a cart and a pay button")

    def test_markdown_markers_and_bold_labels_are_stripped(self):
        self.assertEqual(script_title("**Framework:** Qbox (qbx_core).\n\n**Resource type:** ECONOMIC\n\n"
                                      "A weed selling script where players sell weed_baggy to NPCs."),
                         "Weed selling script where players sell weed_baggy to NPCs")
        self.assertEqual(script_title("# Police MDT\n\nFramework: QBCore.\nA police MDT."), "Police MDT")
        self.assertEqual(script_title("Build a `/dv` command that deletes the nearest vehicle"),
                         "/dv command that deletes the nearest vehicle")

    def test_build_user_prompt_output_is_titled_by_its_script_description(self):
        # Integrations/flags bullets and the IMPORTANT line come before the request.
        prompt, _ = ai_generator._build_user_prompt("Garage system with impound", "QBCore",
                                                    "inventory:ox_inventory;Impound fee")
        self.assertIn("Integrations:", prompt)
        self.assertIn("IMPORTANT:", prompt)
        self.assertEqual(script_title(prompt), "Garage system with impound")

    def test_nothing_usable_falls_back(self):
        for text in ("", "   \n\n ", None, "Framework: ESX.", "Framework: QBCore (not specified)\n\n"):
            with self.subTest(text=text):
                self.assertEqual(script_title(text), DEFAULT_SCRIPT_TITLE)


class LeadInTest(unittest.TestCase):
    """_LEAD_IN_RE: an instruction is not a name."""

    def test_instruction_lead_ins_are_dropped(self):
        cases = {
            "Make me a garage script!": "Garage script",
            "Write a whitelist command": "Whitelist command",
            "generate an ATM robbery": "ATM robbery",
            "I need a garage script with impound": "Garage script with impound",
            "I want the police radio to show channel names": "Police radio to show channel names",
            "Design a fishing minigame": "Fishing minigame",
            "A weed selling script": "Weed selling script",
            # The planner's own lead-in.
            "Build a QBCore FiveM resource: Drug lab with 3 stations and police alerts.\n\n- Stations: 3":
                "Drug lab with 3 stations and police alerts",
        }
        for text, title in cases.items():
            with self.subTest(text=text):
                self.assertEqual(script_title(text), title)

    def test_names_that_start_like_an_instruction_survive(self):
        cases = {
            "Code lock system for doors": "Code lock system for doors",       # weak verb, no article
            "Standalone drug lab resource with stations": "Standalone drug lab resource with stations",
            "Create a HUD": "Create a HUD",                                     # one word would be left
            "Garage script: impound and fees": "Garage script: impound and fees",
        }
        for text, title in cases.items():
            with self.subTest(text=text):
                self.assertEqual(script_title(text), title)


class ShortenTest(unittest.TestCase):
    """_SENTENCE_END_RE, _CLAUSE_BREAK_RE, the dangling-word and paren cleanup."""

    def test_first_sentence_only_but_dots_inside_words_do_not_end_it(self):
        self.assertEqual(script_title("Drug lab. Cooldown is 10 minutes."), "Drug lab")
        self.assertEqual(script_title("Garage that saves to client.lua v1.10 data"),
                         "Garage that saves to client.lua v1.10 data")

    def test_long_request_is_cut_at_the_last_clause_break(self):
        cases = {
            # ", "
            "Create a complete police job with cuffing, escorting, putting in vehicle, fines, jail, "
            "evidence collection and a full MDT with warrants and reports":
                "Complete police job with cuffing, escorting, putting in vehicle, fines, jail",
            # " (" — and the unbalanced parenthesis it would leave goes too
            HUD_PLAN: HUD_TITLE,
            "ESX Custom Chat System (with /ooc, /me, /do and /twt commands and colored tags for staff and police)":
                "ESX Custom Chat System",
            # " — "
            "Build a delivery job for truckers that pays per drop and per kilometre driven — routes and "
            "payouts in config": "Delivery job for truckers that pays per drop and per kilometre driven",
        }
        for text, title in cases.items():
            with self.subTest(text=text[:40]):
                self.assertEqual(script_title(text), title)

    def test_an_early_clause_break_is_not_used_when_it_would_leave_almost_nothing(self):
        self.assertEqual(
            script_title("Make me a HUD (circle style) with speed and fuel and health and armor and "
                         "stamina and hunger and thirst"),
            "HUD (circle style) with speed and fuel and health and armor and stamina")

    def test_a_word_cut_drops_the_words_it_left_hanging(self):
        # The 80-char word cut ends on "… pier for"; "for" goes.
        self.assertEqual(
            script_title("Design a fishing minigame (skill check with ox_lib) where catches sell at the "
                         "pier for cash"),
            "Fishing minigame (skill check with ox_lib) where catches sell at the pier")
        self.assertEqual(script_title("a" * 200), "A" + "a" * (SCRIPT_TITLE_MAX_LEN - 1))

    def test_a_short_complete_request_keeps_its_words(self):
        # No cut for length, so a trailing preposition or capital A is the user's.
        self.assertEqual(script_title("Simple /dv command that deletes the vehicle you're in"),
                         "Simple /dv command that deletes the vehicle you're in")
        self.assertEqual(script_title("Heist plan A"), "Heist plan A")
        self.assertEqual(script_title("delivery job"), "Delivery job")
        self.assertEqual(script_title("Fishing (skill check, pier sales"), "Fishing")

    def test_always_one_short_line_without_trailing_punctuation(self):
        for text in (HUD_PLAN, "Make me a garage script!", "Fishing (skill check, pier sales",
                     "Create a garage system where players store and retrieve owned vehicles from any "
                     "public lot with a fee of $50"):
            with self.subTest(text=text[:30]):
                title = script_title(text)
                self.assertNotIn("\n", title)
                self.assertLessEqual(len(title), SCRIPT_TITLE_MAX_LEN)
                self.assertFalse(title.endswith((",", ".", ":", ";", "-", "(", "!")), title)
                self.assertEqual(title.count("("), title.count(")"), title)


class BulgarianTest(unittest.TestCase):
    def test_bulgarian_request_gets_an_english_title(self):
        # Bulgarian in, English out: /generate/script passes the raw description.
        title = script_title("направи ми худ за ESX с настройки /hudsettings и кръгли икони")
        self.assertNotRegex(title, "[Ѐ-ӿ]")
        self.assertTrue(title.startswith("HUD for ESX"), title)


class PipelineTitleTest(unittest.TestCase):
    """The result, the README H1, the README's `ensure` slug and the verify
    slug all come from the same clean title."""

    PLAN = ("Framework: QBCore (not specified — defaulting to QBCore).\n\n"
            "Build a delivery job that pays cash per drop. Values live in config.lua.")
    # No `name` in the manifest, so the folder name falls back to the title.
    RAW = ("-- === fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\n"
           "shared_script 'config.lua'\nserver_script 'server.lua'\nclient_script 'client.lua'\n"
           "dependencies { 'qb-core' }\n"
           "-- === config.lua ===\nConfig = { Pay = 50 }\n"
           "-- === client.lua ===\nRegisterCommand('drop', function() TriggerServerEvent('delivery:drop') end, false)\n"
           "-- === server.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\nlocal last = {}\n"
           "RegisterNetEvent('delivery:drop', function()\n    local src = source\n"
           "    local Player = QBCore.Functions.GetPlayer(src)\n    if not Player then return end\n"
           "    local cid = Player.PlayerData.citizenid\n"
           "    if last[cid] and GetGameTimer() - last[cid] < 60000 then return end\n"
           "    last[cid] = GetGameTimer()\n    Player.Functions.AddMoney('cash', Config.Pay, 'delivery')\nend)\n")

    @staticmethod
    def _run(coro):
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()

    def _spy_verify(self, seen):
        real_verify = verify_pipeline.verify

        async def spy(*args, **kwargs):
            seen.append(kwargs.get("title"))
            return await real_verify(*args, **kwargs)
        return spy

    def test_finish_script_titles_a_plan_by_its_request(self):
        seen = []
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(self.RAW, False, {}))), \
             mock.patch.object(verify_pipeline, "verify", self._spy_verify(seen)):
            result = self._run(ai_generator._finish_script(
                [{"role": "user", "content": "x"}], self.RAW, False, {}, "QBCore", self.PLAN, "claude-sonnet-5-5"))
        self.assertEqual(result["title"], "Delivery job that pays cash per drop")
        readme = next(f for f in result["files"] if f["name"] == "README.md")["content"]
        self.assertTrue(readme.startswith("# Delivery job that pays cash per drop\n"), readme[:120])
        self.assertIn("ensure delivery-job-that-pays", readme)
        self.assertTrue(seen)
        self.assertEqual(set(seen), {result["title"]})      # verify/boot slug == README slug

    def test_legacy_chat_titles_from_the_first_user_message_not_its_header(self):
        msgs = [{"role": "user", "content": "Framework: QBCore.\n\nScript description: Delivery job with cash pay"}]
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(self.RAW, False, {}))):
            out = self._run(ai_generator.chat_script(msgs, "QBCore"))
        self.assertEqual(out["type"], "script")
        self.assertEqual(out["result"]["title"], "Delivery job with cash pay")


if __name__ == "__main__":
    unittest.main(verbosity=2)
