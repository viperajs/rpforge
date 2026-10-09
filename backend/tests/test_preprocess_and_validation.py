"""Unit tests for ScriptForge prompt preprocessing and post-generation
static validation (TASK 2 quality work).

Run directly:  python3 tests/test_preprocess_and_validation.py
"""
import asyncio
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from script_preprocess import (
    REQUESTED_CHANGE,
    detect_framework,
    detect_needs,
    detect_resource_type,
    forbids_database,
    is_vague,
    preprocess_description,
)
from script_validator import (
    find_comment_only_if_blocks,
    find_incomplete_files,
    find_missing_manifest_files,
    find_reasoning_leak_comments,
    manifest_references,
    validate_script_files,
)
import ai_generator


# ─── Framework detection ──────────────────────────────────────────────────────

class DetectFrameworkTest(unittest.TestCase):
    def test_qbcore_from_api_call(self):
        self.assertEqual(detect_framework("uses QBCore.Functions.Notify"), "QBCore")

    def test_qbcore_from_resource_prefix(self):
        self.assertEqual(detect_framework("hook into qb-inventory and qb-target"), "QBCore")

    def test_esx_from_api_call(self):
        self.assertEqual(detect_framework("read ESX.GetPlayerData().job"), "ESX")

    def test_esx_from_resource_prefix(self):
        self.assertEqual(detect_framework("like esx_garage but better"), "ESX")

    def test_esx_from_xplayer(self):
        self.assertEqual(detect_framework("give money via xPlayer.addMoney"), "ESX")

    def test_standalone(self):
        self.assertEqual(detect_framework("standalone script, no framework"), "Standalone")

    def test_no_signal(self):
        self.assertIsNone(detect_framework("make me a garage script"))

    def test_empty(self):
        self.assertIsNone(detect_framework(""))

    def test_more_matches_win(self):
        # Two QBCore signals vs one generic esx mention.
        text = "port this from esx: it calls QBCore.Functions and exports['qb-core']"
        self.assertEqual(detect_framework(text), "QBCore")

    def test_qbox_from_export(self):
        self.assertEqual(detect_framework("call exports.qbx_core:GetPlayer(src)"), "Qbox")

    def test_qbox_from_playerdata(self):
        self.assertEqual(detect_framework("read QBX.PlayerData.job.name"), "Qbox")

    def test_qbox_from_resource_name(self):
        self.assertEqual(detect_framework("depends on qbx_core and ox_lib"), "Qbox")

    def test_qbox_from_lib_helper(self):
        self.assertEqual(detect_framework("get the plate with qbx.getVehiclePlate(veh)"), "Qbox")

    def test_qbox_word(self):
        self.assertEqual(detect_framework("build this for qbox"), "Qbox")

    def test_qbox_beats_qbcore_on_tie(self):
        # Genuine qbx_core signal must not be misread as QBCore even alongside
        # a generic 'qbcore-like' mention.
        text = "qbx_core successor of qbcore, uses exports.qbx_core:Notify"
        self.assertEqual(detect_framework(text), "Qbox")

    def test_plain_qbcore_not_qbox(self):
        # A real QBCore paste must still resolve to QBCore, not Qbox.
        text = "local QBCore = exports['qb-core']:GetCoreObject(); QBCore.Functions.GetPlayer(src)"
        self.assertEqual(detect_framework(text), "QBCore")

    # A plan states its framework on its first line, and the planner names the
    # interaction resource as a runtime fallback ("ox_target when it is
    # started, else qb-target"): that qb-target tied with "ESX" and the tie
    # went to QBCore, so an ESX or Standalone plan was refused as a QBCore one.
    PLAN_ESX = ("Framework: ESX. A pawn shop where players sell valuables for cash.\n"
                "- Interaction: ox_target when it is started, else qb-target, else ox_lib's "
                "lib.showTextUI with E, detected at runtime.\n"
                "- The server checks the player is within 3.0 m of the counter before paying.\n\n"
                "Files: fxmanifest.lua, config.lua, client.lua, server.lua\n"
                "Events: pawn:sell (client -> server)\n"
                "Config options: Config.Distance = 3.0\n"
                "Dependencies: ox_lib, oxmysql")

    def test_a_plans_framework_line_decides(self):
        self.assertEqual(detect_framework(self.PLAN_ESX), "ESX")
        standalone = ("Framework: Standalone. A /report command that pings online admins.\n"
                      "- Interaction: ox_target when it is started, else qb-target, else a chat command.\n"
                      "Dependencies: none")
        self.assertEqual(detect_framework(standalone), "Standalone")
        # After the planner's "Resource type:" line, in its bold spelling, with
        # a qualifier — and the first framework the line names, not a later one.
        self.assertEqual(detect_framework("Resource type: ECONOMIC\n**Framework:** ESX Legacy (not QBCore).\n"
                                          "Uses qb-inventory and qb-target."), "ESX")
        self.assertEqual(detect_framework("Framework: QBCore (not specified — defaulting to QBCore)\n"
                                          "A shop for es_extended servers too."), "QBCore")
        self.assertEqual(detect_framework("Framework: Qbox (qbx_core). Needs qb-target."), "Qbox")

    def test_the_newest_change_that_names_a_framework_decides(self):
        """A Plan-off change is appended to the plan as "Requested change: …"
        (main._build_spec), and the plan's header won over it: "make it for
        ESX instead" on a QBCore plan was refused for ESX and, with QBCore
        picked, built QBCore under a change asking for ESX (2026-10-10). The
        newest change is the user's latest word, as for the UI and the
        database; one that only mentions a framework it moves away from or
        rules out names none."""
        plan = ("Framework: QBCore (qb-core, ox_lib)\nBuild a weapon license shop at City Hall.\n"
                "Interaction: ox_target when it is started, else qb-target.\nDependencies: qb-core, ox_lib")

        def spec(*changes):
            return plan + "".join(f"\n\nRequested change: {c}" for c in changes)

        for changes, framework in (
                (["make it for ESX instead (es_extended, xPlayer.removeAccountMoney, esx_license)"], "ESX"),
                (["convert this to Qbox (qbx_core)"], "Qbox"), (["make it for ESX instead of QBCore"], "ESX"),
                (["convert it from QBCore to ESX"], "ESX"), (["make it standalone"], "Standalone"),
                (["switch to ESX", "add a 10 minute cooldown"], "ESX"),
                (["switch to ESX", "actually switch back to QBCore"], "QBCore"),
                (["add a 10 minute cooldown"], "QBCore"), (["none of the items stack"], "QBCore"),
                (["don't use ESX exports, keep it QBCore"], "QBCore")):
            self.assertEqual(detect_framework(spec(*changes)), framework, changes)
        esx = self.PLAN_ESX
        for change in ("remove the qb-core dependency", "replace qb-core with es_extended",
                       "don't use QBCore exports", "no qbx_core anywhere"):
            self.assertEqual(detect_framework(f"{esx}\n\nRequested change: {change}"), "ESX", change)

    def test_a_framework_line_deep_in_the_text_is_not_the_header(self):
        text = "A drug lab using QBCore.Functions and qb-target.\n\n\n- one\n- two\n- three\nFramework: ESX"
        self.assertEqual(detect_framework(text), "QBCore")

    def test_an_optional_fallback_resource_does_not_vote(self):
        self.assertEqual(detect_framework("An ESX pawn shop. Interaction: ox_target when it is started, "
                                          "else qb-target."), "ESX")
        self.assertEqual(detect_framework("A standalone /report command; uses qb-target if present"),
                         "Standalone")
        self.assertEqual(detect_framework("ESX job, falls back to qb-inventory when ox_inventory is missing"),
                         "ESX")
        self.assertIsNone(detect_framework("a pawn shop with ox_target, otherwise qb-target"))
        # Named outright, it still counts.
        self.assertEqual(detect_framework("hook into qb-inventory and qb-target"), "QBCore")
        self.assertEqual(detect_framework("A pawn shop using qb-target for the counter"), "QBCore")


# ─── NUI / database detection ─────────────────────────────────────────────────

class DetectNeedsTest(unittest.TestCase):
    def test_nui_keyword(self):
        self.assertTrue(detect_needs("a menu to pick vehicles")["nui"])
        # An MDT is always a panel: "police mdt" once planned with no Look & feel.
        self.assertTrue(detect_needs("make a police mdt")["nui"])
        self.assertTrue(detect_needs("custom chat box with a server logo")["nui"])

    def test_no_nui_wins_over_keyword(self):
        needs = detect_needs("a vehicle menu but no NUI, chat command only")
        self.assertFalse(needs["nui"])

    def test_database_keyword(self):
        self.assertTrue(detect_needs("store owned vehicles in mysql")["database"])

    def test_persistence_phrase(self):
        self.assertTrue(detect_needs("keep the data between server restarts")["database"])

    def test_no_database(self):
        self.assertFalse(detect_needs("config only, no database")["database"])

    def test_unknown_is_none(self):
        needs = detect_needs("do the thing")
        self.assertIsNone(needs["nui"])
        self.assertIsNone(needs["database"])

    def test_newest_requested_change_about_a_ui_decides(self):
        # A Plan-off build of "/heal command only, no ui" plus a change asking
        # for a menu was told "No NUI needed — do not generate html/ files".
        spec = f"/heal command only, no ui\n\n{REQUESTED_CHANGE} add a menu to pick the target"
        self.assertTrue(detect_needs(spec)["nui"])
        self.assertTrue(ai_generator.wants_nui_design(spec))
        hints = preprocess_description(spec, "QBCore")["hints"]
        self.assertFalse(any(h.startswith("No NUI needed") for h in hints), hints)
        self.assertFalse(detect_needs(f"a heal menu\n\n{REQUESTED_CHANGE} drop the menu, no ui")["nui"])
        # A change that says nothing about a UI leaves the spec's word standing.
        self.assertFalse(detect_needs(f"/heal command only, no ui\n\n{REQUESTED_CHANGE} 30 second cooldown")["nui"])

    def test_screen_in_a_notification_or_an_effect_asks_for_no_ui(self):
        # "show a notification on screen" or "a screen fade" is a native, not
        # an NUI page. Read as one, the newest change overrode "Command only,
        # no UI": the paid build was told to generate html/index.html and got
        # the NUI design module.
        base = "Framework: ESX. /heal heals the nearest player. Command only, no UI."
        for change in ("show a notification on screen when healed", "add a screen fade effect",
                       "fade the screen to black while healing", "shake the screen and show on-screen text"):
            spec = f"{base}\n\n{REQUESTED_CHANGE} {change}"
            self.assertFalse(detect_needs(spec)["nui"], change)
            hints = preprocess_description(spec, "ESX")["hints"]
            self.assertFalse(any("needs an NUI" in h for h in hints), (change, hints))
            self.assertFalse(ai_generator.wants_nui_design(spec), change)
        self.assertIsNone(detect_needs("/heal command that shows a notification on screen")["nui"])
        # A screen that is a page still is one, and still overrides the ban.
        for change in ("add a death screen", "add a loading screen with music", "show a full screen menu"):
            self.assertTrue(detect_needs(f"{base}\n\n{REQUESTED_CHANGE} {change}")["nui"], change)


# Lines of a real plan (2026-10-08, an inventory built from a screenshot): its
# "in memory" refused the paid build for using the oxmysql it planned.
INVENTORY_PLAN = (
    "Framework: QBCore. Build a complete inventory UI replacement that visually matches the attached screenshot.\n"
    "- State: in memory per session; item data persisted in the existing `player_inventory` column via "
    "`QBCore.Functions.GetPlayer` and `Player.Functions.Save()`; ground/stash slots stored in oxmysql "
    "`stashes` table (id, label, slots JSON, maxweight).\n"
    "Files: fxmanifest.lua, config.lua, server/main.lua, client/main.lua, html/index.html\n"
    "Dependencies: qb-core, oxmysql\n"
)


class DatabaseBanTest(unittest.TestCase):
    """forbids_database: the ban the validator enforces by refusing a build."""

    def test_explicit_bans(self):
        for text in ("config only, no database", "delivery job, no SQL", "garage without a database",
                     "store owned vehicles, no database", "persist it with KVP, no database",
                     "Standalone, no database: no oxmysql or MySQL"):
            with self.subTest(text=text):
                self.assertTrue(forbids_database(text))

    def test_state_kept_only_in_memory_is_a_ban(self):
        for text in ("keep everything in memory",
                     "State: in memory for the session; nothing persists across restarts.",
                     "kept in memory, the data isn't persisted"):
            with self.subTest(text=text):
                self.assertTrue(forbids_database(text))

    def test_plan_that_stores_other_state_is_no_ban(self):
        self.assertFalse(forbids_database(INVENTORY_PLAN))
        # Persistence outweighs "in memory" without naming the database too.
        self.assertFalse(forbids_database(
            "State: in memory per session; item data persisted via Player.Functions.Save()."))

    def test_negation_beside_a_named_database_is_no_ban(self):
        self.assertFalse(forbids_database(
            "Ground drops: no persistence, they vanish on restart. Player items are saved with oxmysql."))
        self.assertFalse(forbids_database(
            "No DB writes from the client; the server saves every slot to the database."))

    def test_newest_requested_change_decides(self):
        def change(spec, text):
            return f"{spec}\n\n{REQUESTED_CHANGE} {text}"
        self.assertTrue(forbids_database(change(INVENTORY_PLAN, "no database, keep everything in memory")))
        self.assertTrue(forbids_database(change("A delivery job, no database.", "make the buttons blue")))
        self.assertFalse(forbids_database(change("A delivery job, no database.", "save each payout to the database")))

    def test_nothing_said_is_no_ban(self):
        for text in ("", "a drift scoreboard", "a garage with owned vehicles"):
            with self.subTest(text=text):
                self.assertFalse(forbids_database(text))


# ─── Resource-type defaults + vagueness ───────────────────────────────────────

class ResourceTypeTest(unittest.TestCase):
    def test_garage(self):
        rtype, nui, db, spec = detect_resource_type("make me a garage script")
        self.assertEqual(rtype, "garage")
        self.assertTrue(nui)
        self.assertTrue(db)
        self.assertIn("oxmysql", spec)

    def test_hud_no_db(self):
        rtype, nui, db, _ = detect_resource_type("simple speedometer hud")
        self.assertEqual(rtype, "hud")
        self.assertTrue(nui)
        self.assertFalse(db)

    def test_dispatch_no_nui(self):
        rtype, nui, db, _ = detect_resource_type("police alert system")
        self.assertEqual(rtype, "dispatch")
        self.assertFalse(nui)
        self.assertFalse(db)

    def test_unknown(self):
        self.assertIsNone(detect_resource_type("frobnicate the widgets"))

    def test_vague_threshold(self):
        self.assertTrue(is_vague("make me a garage script"))
        self.assertFalse(is_vague(" ".join(["word"] * 20)))


class PreprocessDescriptionTest(unittest.TestCase):
    def test_spec_example_garage(self):
        pre = preprocess_description("make me a garage script", "QBCore")
        self.assertEqual(pre["framework"], "QBCore")
        self.assertEqual(pre["resource_type"], "garage")
        self.assertTrue(pre["needs_nui"])
        self.assertTrue(pre["needs_database"])
        self.assertTrue(pre["vague"])
        joined = " ".join(pre["hints"])
        self.assertIn("NUI", joined)
        self.assertIn("oxmysql", joined)

    def test_detected_framework_overrides_dropdown(self):
        pre = preprocess_description(
            "garage like esx_garage using xPlayer accounts", "QBCore"
        )
        self.assertEqual(pre["framework"], "ESX")
        self.assertTrue(any("overriding" in h for h in pre["hints"]))

    def test_a_plan_is_built_for_the_framework_its_first_line_names(self):
        # The chat's framework_mismatch guard and the build prompt read a plan
        # the same way: an ESX plan with a qb-target fallback is built for ESX.
        pre = preprocess_description(DetectFrameworkTest.PLAN_ESX, "ESX")
        self.assertEqual(pre["framework"], "ESX")
        self.assertFalse(any("overriding" in h for h in pre["hints"]))

    def test_explicit_negation_beats_type_default(self):
        pre = preprocess_description("garage script but no database", "QBCore")
        self.assertFalse(pre["needs_database"])

    def test_brief_garage_request_does_not_reintroduce_forbidden_defaults(self):
        pre = preprocess_description("garage without a database and without NUI", "QBCore")
        self.assertFalse(pre["needs_database"])
        self.assertFalse(pre["needs_nui"])
        hints = "\n".join(pre["hints"])
        self.assertNotIn("oxmysql", hints)
        self.assertNotIn("NUI list", hints)
        self.assertIn("No NUI needed", hints)
        self.assertIn("No database needed", hints)
        self.assertIn("complete garage resource", hints)

    def test_plan_that_stores_data_gets_no_database_ban_hint(self):
        # The build prompt told the model "No database needed" next to a plan
        # listing oxmysql — the hint only states a ban the validator enforces.
        for spec in (INVENTORY_PLAN,
                     "Ground drops: no persistence. Player items are saved with oxmysql."):
            with self.subTest(spec=spec[:40]):
                hints = "\n".join(preprocess_description(spec, "QBCore")["hints"])
                self.assertNotIn("No database needed", hints)

    def test_each_override_avoids_conflicting_default_spec(self):
        for idea, forbidden in (
            ("garage with no database", "Store owned vehicles per player in the database"),
            ("garage with no NUI", "NUI list of stored vehicles"),
            ("phone without a database", "persisted per player in the database"),
            ("shop without NUI", "NUI shop menu"),
            ("HUD with database persistence", "no database, config.lua"),
        ):
            with self.subTest(idea=idea):
                hints = "\n".join(preprocess_description(idea, "QBCore")["hints"])
                self.assertNotIn(forbidden, hints)

    def test_detailed_prompt_gets_no_vague_hint(self):
        detailed = (
            "Build a garage system with three fixed locations, vehicle storage in "
            "an owned_vehicles table, impound support, and a search box in the "
            "vehicle list so players find cars fast"
        )
        pre = preprocess_description(detailed, "QBCore")
        self.assertFalse(pre["vague"])
        self.assertFalse(any("brief" in h for h in pre["hints"]))

    def test_empty_framework_defaults_qbcore(self):
        pre = preprocess_description("make me a garage script", "")
        self.assertEqual(pre["framework"], "QBCore")


# ─── Static validation ────────────────────────────────────────────────────────

GOOD_MANIFEST = (
    "fx_version 'cerulean'\n"
    "game 'gta5'\n\n"
    "client_scripts { 'config.lua', 'client.lua' }\n"
    "server_script 'server.lua'\n"
)

def _files(*pairs):
    return [{"name": n, "language": "lua", "content": c} for n, c in pairs]


class ValidateScriptFilesTest(unittest.TestCase):
    def _good(self):
        return _files(
            ("fxmanifest.lua", GOOD_MANIFEST),
            ("config.lua", "Config = {}\n"),
            ("client.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n"),
            ("server.lua", "local QBCore = exports['qb-core']:GetCoreObject()\n"),
        )

    def test_clean_output_passes(self):
        self.assertEqual(validate_script_files(self._good()), [])

    def test_missing_fxmanifest(self):
        errors = validate_script_files(_files(("client.lua", "print(1)")))
        self.assertTrue(any("fxmanifest.lua is missing" in e for e in errors))

    def test_fxmanifest_optional_for_conversions(self):
        errors = validate_script_files(
            _files(("client.lua", "print(1)")), require_fxmanifest=False
        )
        self.assertEqual(errors, [])

    def test_gtav_rejected(self):
        files = self._good()
        files[0]["content"] = GOOD_MANIFEST.replace("game 'gta5'", "game 'gtav'")
        errors = validate_script_files(files)
        self.assertTrue(any("gtav" in e and "gta5" in e for e in errors))

    def test_manifest_call_form_accepted(self):
        # esx_core's own manifests: game("gta5"), client_scripts({ ... }).
        # A manifest is Lua, so the call form is the same declaration.
        files = self._good()
        files[0]["content"] = ('fx_version("cerulean")\ngame("gta5")\n'
                               'client_scripts({ "config.lua", "client.lua" })\nserver_script("server.lua")\n')
        self.assertEqual(validate_script_files(files), [])
        files[0]["content"] += 'files({ "html/index.html" })\n'
        errors = validate_script_files(files)
        self.assertTrue(any("html/index.html" in e for e in errors))
        files[0]["content"] = files[0]["content"].replace('game("gta5")', 'game("gtav")')
        self.assertTrue(any("gtav" in e for e in validate_script_files(files)))

    def test_missing_game_line(self):
        files = self._good()
        files[0]["content"] = "fx_version 'cerulean'\nclient_script 'client.lua'\n"
        errors = validate_script_files(files)
        self.assertTrue(any("game 'gta5'" in e for e in errors))

    def test_bare_settimeout_accepted(self):
        files = self._good()
        files[2]["content"] += "SetTimeout(1000, function() end)\n"
        errors = validate_script_files(files)
        self.assertFalse(any("SetTimeout" in e for e in errors))

    def test_citizen_settimeout_ok(self):
        files = self._good()
        files[2]["content"] += "Citizen.SetTimeout(1000, function() end)\n"
        self.assertEqual(validate_script_files(files), [])

    def test_js_settimeout_not_flagged(self):
        files = self._good()
        files[0]["content"] += "files { 'html/script.js' }\n"
        files.append({
            "name": "html/script.js", "language": "javascript",
            "content": "setTimeout(() => hide(), 3000);\nSetTimeout(1,2);\n",
        })
        self.assertEqual(validate_script_files(files), [])

    def test_duplicate_local_qbcore(self):
        files = self._good()
        files[3]["content"] += "\nlocal QBCore = exports['qb-core']:GetCoreObject()\n"
        errors = validate_script_files(files)
        self.assertTrue(any("local QBCore" in e and "server.lua" in e for e in errors))

    def test_manifest_reference_missing_file(self):
        files = self._good()
        files[0]["content"] += "ui_page 'html/index.html'\nfiles { 'html/index.html' }\n"
        errors = validate_script_files(files)
        self.assertTrue(any("html/index.html" in e for e in errors))

    def test_manifest_wildcards_and_imports_skipped(self):
        manifest = (
            "fx_version 'cerulean'\ngame 'gta5'\n"
            "shared_scripts { '@ox_lib/init.lua', 'locales/*.lua' }\n"
        )
        errors = validate_script_files(_files(("fxmanifest.lua", manifest)))
        self.assertEqual(errors, [])

    def test_empty_output(self):
        self.assertEqual(validate_script_files([]), ["Output contains no files."])


# ─── NUI FOCUS RULES — SetNuiFocus(true, false) vs a typeable HTML element ────

NUI_MANIFEST = (
    "fx_version 'cerulean'\n"
    "game 'gta5'\n\n"
    "client_scripts { 'client.lua' }\n"
    "ui_page 'html/index.html'\n"
    "files { 'html/index.html' }\n"
)


class NuiKeyboardFocusTest(unittest.TestCase):
    def test_keyboard_input_does_not_require_mouse_cursor(self):
        for html in ("<input>", "<textarea></textarea>", "<div contenteditable='true'></div>"):
            for cursor in ("false", "true"):
                with self.subTest(html=html, cursor=cursor):
                    files = _files(
                        ("fxmanifest.lua", NUI_MANIFEST),
                        ("client.lua", f"SetNuiFocus(true, {cursor})\n"),
                    ) + [{"name": "html/index.html", "language": "html", "content": html}]
                    errors = validate_script_files(files)
                    self.assertFalse(any("focus" in e.lower() for e in errors), errors)


# ─── Reasoning-artifact leakage (CODE HYGIENE) ────────────────────────────────

# The exact broken confirm-callback shape CODE HYGIENE forbids: the handler
# closes the panel (clearing pendingVehicle), then narrates the resulting bug
# in an empty if-block and a "we stored" comment instead of restructuring.
BROKEN_CONFIRM_CB = (
    "RegisterNUICallback('confirm', function(data, cb)\n"
    "    closeConfirmPanel()   -- clears pendingVehicle\n"
    "    if not pendingVehicle then\n"
    "        -- pendingVehicle is nil here because we cleared it above\n"
    "    end\n"
    "    spawnVehicle(pendingVehicle)   -- we stored the vehicle before closing\n"
    "    cb('ok')\n"
    "end)\n"
)

# The CODE HYGIENE fix: capture the state into a local BEFORE closing.
GOOD_CONFIRM_CB = (
    "RegisterNUICallback('confirm', function(data, cb)\n"
    "    local vehicle = pendingVehicle   -- capture first\n"
    "    closeConfirmPanel()              -- now safe to clear\n"
    "    if not vehicle then return end\n"
    "    spawnVehicle(vehicle)\n"
    "    cb('ok')\n"
    "end)\n"
)


class ReasoningLeakTest(unittest.TestCase):
    def _good(self):
        return _files(
            ("fxmanifest.lua", GOOD_MANIFEST),
            ("config.lua", "Config = {}\n"),
            ("client.lua", "RegisterCommand('x', function() end, false)\n"),
            ("server.lua", "print('ok')\n"),
        )

    # ── find_comment_only_if_blocks ──
    def test_comment_only_if_block_detected(self):
        self.assertEqual(find_comment_only_if_blocks(BROKEN_CONFIRM_CB), [3])

    def test_if_with_code_body_not_flagged(self):
        src = "if not vehicle then\n    return\nend\n"
        self.assertEqual(find_comment_only_if_blocks(src), [])

    def test_single_line_if_not_flagged(self):
        self.assertEqual(find_comment_only_if_blocks(GOOD_CONFIRM_CB), [])

    def test_empty_if_without_comment_not_flagged(self):
        # A genuinely empty branch (no comment) is not the reasoning artifact
        # this check targets — it needs a comment standing in for the body.
        self.assertEqual(find_comment_only_if_blocks("if x then\nend\n"), [])

    # ── find_reasoning_leak_comments ──
    def test_reasoning_leak_phrases_detected(self):
        self.assertEqual(find_reasoning_leak_comments(BROKEN_CONFIRM_CB), [4, 6])

    def test_capture_first_comment_not_leak(self):
        self.assertEqual(find_reasoning_leak_comments(GOOD_CONFIRM_CB), [])

    # ── end-to-end through validate_script_files ──
    def test_broken_confirm_cb_flagged(self):
        files = self._good()
        files[2]["content"] += BROKEN_CONFIRM_CB
        errors = validate_script_files(files)
        self.assertTrue(
            any("only a comment" in e and "client.lua" in e for e in errors),
            errors,
        )
        self.assertTrue(
            any("reasoning-leak" in e for e in errors), errors
        )

    def test_good_confirm_cb_passes(self):
        files = self._good()
        files[2]["content"] += GOOD_CONFIRM_CB
        self.assertEqual(validate_script_files(files), [])


# ─── Qbox (qbx_core) framework validation ─────────────────────────────────────

QBOX_MANIFEST = (
    "fx_version 'cerulean'\n"
    "game 'gta5'\n\n"
    "shared_scripts { '@ox_lib/init.lua', '@qbx_core/modules/lib.lua', 'config.lua' }\n"
    "client_scripts { '@qbx_core/modules/playerdata.lua', 'client.lua' }\n"
    "server_scripts { 'server.lua' }\n"
    "dependencies { 'qbx_core', 'ox_lib' }\n"
)


class QboxValidationTest(unittest.TestCase):
    def _good(self):
        return _files(
            ("fxmanifest.lua", QBOX_MANIFEST),
            ("config.lua", "Config = {}\n"),
            ("client.lua", "RegisterCommand('x', function() end, false)\n"),
            (
                "server.lua",
                "local player = exports.qbx_core:GetPlayer(source)\n"
                "if not player then return end\n"
                "exports.qbx_core:AddMoney(source, 'cash', 100, 'reward')\n",
            ),
        )

    def test_clean_qbox_passes(self):
        self.assertEqual(validate_script_files(self._good(), framework="Qbox"), [])

    def test_qb_core_export_flagged(self):
        files = self._good()
        files[3]["content"] = "local QBCore = exports['qb-core']:GetCoreObject()\n"
        errors = validate_script_files(files, framework="Qbox")
        self.assertTrue(any("qb-core object" in e for e in errors))

    def test_qbcore_object_flagged(self):
        files = self._good()
        files[3]["content"] = "QBCore.Functions.GetPlayer(source)\n"
        errors = validate_script_files(files, framework="Qbox")
        self.assertTrue(any("QBCore.*" in e for e in errors))

    def test_qb_inventory_flagged(self):
        files = self._good()
        files[3]["content"] += "exports['qb-inventory']:AddItem(source, 'water', 1)\n"
        errors = validate_script_files(files, framework="Qbox")
        self.assertTrue(any("qb-inventory" in e for e in errors))

    def test_quoted_job_grade_flagged(self):
        files = self._good()
        files[3]["content"] += "if player.PlayerData.job.grade.name == 'boss' then end\n"
        errors = validate_script_files(files, framework="Qbox")
        self.assertTrue(any("grade" in e and "NUMBER" in e for e in errors))

    def test_numeric_job_grade_ok(self):
        files = self._good()
        files[3]["content"] += "if player.PlayerData.job.grade.level >= 3 then end\n"
        self.assertEqual(validate_script_files(files, framework="Qbox"), [])

    def test_playerdata_without_import_flagged(self):
        files = self._good()
        # client reads QBX.PlayerData but manifest lacks the playerdata module.
        files[0]["content"] = QBOX_MANIFEST.replace(
            "'@qbx_core/modules/playerdata.lua', ", ""
        )
        files[2]["content"] = "local job = QBX.PlayerData.job.name\n"
        errors = validate_script_files(files, framework="Qbox")
        self.assertTrue(any("playerdata.lua" in e for e in errors))

    def test_playerdata_with_import_ok(self):
        files = self._good()
        files[2]["content"] = "local job = QBX.PlayerData.job.name\n"
        self.assertEqual(validate_script_files(files, framework="Qbox"), [])

    def test_qbox_guards_off_for_qbcore(self):
        # The same qb-core usage is legitimate under Framework: QBCore.
        files = self._good()
        files[3]["content"] = "local QBCore = exports['qb-core']:GetCoreObject()\n"
        self.assertEqual(validate_script_files(files, framework="QBCore"), [])


class ManifestReferencesTest(unittest.TestCase):
    def test_extracts_all_directives(self):
        manifest = (
            "fx_version 'cerulean'\ngame 'gta5'\n"
            "ui_page 'html/index.html'\n"
            "client_scripts {\n  'config.lua',\n  'client.lua'\n}\n"
            "server_script 'server.lua'\n"
            "files { '@other/thing.lua', 'html/index.html', 'html/*.css' }\n"
        )
        refs = manifest_references(manifest)
        self.assertIn("html/index.html", refs)
        self.assertIn("config.lua", refs)
        self.assertIn("client.lua", refs)
        self.assertIn("server.lua", refs)
        self.assertNotIn("@other/thing.lua", refs)
        self.assertTrue(all("*" not in r for r in refs))


# ─── Retry flow (mocked model) ────────────────────────────────────────────────

BAD_RAW = (
    "=== fxmanifest.lua ===\n"
    "fx_version 'cerulean'\ngame 'gtav'\n"
    "client_script 'client.lua'\n"
    "=== client.lua ===\n"
    "SetTimeout(500, function() end)\n"
)
GOOD_RAW = (
    "=== fxmanifest.lua ===\n"
    "fx_version 'cerulean'\ngame 'gta5'\n"
    "client_script 'client.lua'\n"
    "=== client.lua ===\n"
    "Citizen.SetTimeout(500, function() end)\n"
)


class CompleteValidatedTest(unittest.TestCase):
    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

    def test_valid_first_try_no_retry(self):
        with mock.patch.object(ai_generator, "_claude_complete") as m:
            out = self._run(ai_generator._complete_validated(
                [{"role": "user", "content": "x"}], GOOD_RAW, False, {},
            ))
        m.assert_not_called()
        self.assertTrue(out["validated"])
        self.assertEqual(out["validation_errors"], [])

    def test_failed_output_retries_once_with_correction(self):
        async def fake_complete(messages, model=None, **_):
            # Correction message must carry the failure patterns.
            self.assertIn("gtav", messages[-1]["content"])
            self.assertNotIn("SetTimeout", messages[-1]["content"])
            self.assertEqual(messages[-2]["role"], "assistant")
            return GOOD_RAW, False, {"output_tokens": 10}

        with mock.patch.object(ai_generator, "_claude_complete", side_effect=fake_complete) as m:
            out = self._run(ai_generator._complete_validated(
                [{"role": "user", "content": "x"}], BAD_RAW, False, {"output_tokens": 5},
            ))
        self.assertEqual(m.call_count, 1)
        self.assertTrue(out["validated"])
        self.assertIn("gta5", out["raw"])
        # Usage accumulates across the initial call + the retry.
        self.assertEqual(out["usage"]["output_tokens"], 15)

    def test_retry_still_failing_raises_with_total_usage(self):
        with mock.patch.object(ai_generator, "_claude_complete",
                               mock.AsyncMock(return_value=(BAD_RAW, False, {"output_tokens": 10}))) as m:
            with self.assertRaises(ai_generator.UnusableOutputError) as caught:
                self._run(ai_generator._complete_validated(
                    [{"role": "user", "content": "x"}], BAD_RAW, False, {"output_tokens": 5},
                ))
        self.assertEqual(m.call_count, 1)
        self.assertEqual(caught.exception.usage["output_tokens"], 15)

    def test_truncated_output_never_retries(self):
        with mock.patch.object(ai_generator, "_claude_complete") as m:
            out = self._run(ai_generator._complete_validated(
                [{"role": "user", "content": "x"}], BAD_RAW, True, {},
            ))
        m.assert_not_called()
        self.assertFalse(out["validated"])
        self.assertTrue(out["truncated"])


# ─── Truncation / incompleteness detection ────────────────────────────────────

class FindIncompleteFilesTest(unittest.TestCase):
    """Detect files cut off mid-write. Built for the 2026-08-03 heist regression
    where Advanced/Opus truncated at 16k: style.css was cut mid-property and
    script.js was missing entirely."""

    def _defects(self, files):
        return {name: reason for name, reason in find_incomplete_files(files)}

    def test_real_css_mid_property_cut_is_flagged(self):
        # The exact output that truncated: a rule left open mid-declaration.
        files = [{"name": "html/style.css",
                  "content": ".loot-list { overflow-y: auto; display:flex; flex-"}]
        d = self._defects(files)
        self.assertIn("html/style.css", d)
        self.assertIn("open", d["html/style.css"].lower())  # unclosed '{'

    def test_unterminated_js_string_is_flagged(self):
        files = [{"name": "html/script.js", "content": "const msg = 'you started a hei"}]
        self.assertIn("html/script.js", self._defects(files))

    def test_unbalanced_js_braces_flagged(self):
        files = [{"name": "html/script.js", "content": "function f(){ const x = { a: 1,"}]
        self.assertIn("html/script.js", self._defects(files))

    def test_unterminated_lua_long_string_flagged(self):
        files = [{"name": "server.lua", "content": "local sql = [[ SELECT * FROM heists WHERE"}]
        self.assertIn("server.lua", self._defects(files))

    def test_unterminated_block_comment_flagged(self):
        files = [{"name": "html/script.js", "content": "const x = 1; /* explaining the heist"}]
        self.assertIn("html/script.js", self._defects(files))

    # ── False-positive guards: valid files must NOT be flagged ────────────────
    def test_js_template_literal_not_flagged(self):
        # ${...} braces live inside the backtick string and must not skew counts.
        files = [{"name": "app.js",
                  "content": "const s = `hi ${name}`;\nfunction f(){ return [1,2,{a:3}]; }\n"}]
        self.assertEqual(self._defects(files), {})

    def test_lua_long_string_with_braces_not_flagged(self):
        # [[ ... ]] long string containing stray }{ must be treated as one string.
        files = [{"name": "s.lua",
                  "content": "local t = { a = 1, c = [[ long }{ string ]] }\nreturn t"}]
        self.assertEqual(self._defects(files), {})

    def test_css_brace_inside_string_not_flagged(self):
        # content: '}' — the brace is inside a string, not a real block close.
        files = [{"name": "s.css", "content": "body { color: red; }\n.x { content: '}'; }"}]
        self.assertEqual(self._defects(files), {})

    def test_js_regex_with_brackets_not_flagged(self):
        files = [{"name": "r.js", "content": "const re = /[a-z]{2,}/g; const d = a / b;"}]
        self.assertEqual(self._defects(files), {})

    def test_non_code_extensions_ignored(self):
        # Only .js/.lua/.css are scanned; a half-written .md/.html is not our job.
        files = [{"name": "README.md", "content": "# Heist\nUnclosed { brace and 'quote"}]
        self.assertEqual(self._defects(files), {})

    def test_empty_file_not_flagged(self):
        # Emptiness is has_usable_files's concern, not truncation.
        self.assertEqual(self._defects([{"name": "x.js", "content": "   "}]), {})

    def test_incomplete_file_surfaces_as_validation_error(self):
        # End-to-end: an incomplete file becomes a validate_script_files ERROR
        # that feeds the retry loop.
        files = [
            {"name": "fxmanifest.lua",
             "content": "fx_version 'cerulean'\ngame 'gta5'\nui_page 'html/index.html'\n"
                        "files { 'html/index.html', 'html/style.css' }"},
            {"name": "html/index.html", "content": "<html></html>"},
            {"name": "html/style.css", "content": ".loot-list { display:flex; flex-"},
        ]
        errors = validate_script_files(files)
        self.assertTrue(any("html/style.css" in e and "truncated" in e for e in errors), errors)


class FindMissingManifestFilesTest(unittest.TestCase):
    """A file declared in fxmanifest but never produced. Built for the heist that
    declared html/script.js in files{} yet never generated it."""

    def test_declared_script_js_missing_is_flagged(self):
        files = [
            {"name": "fxmanifest.lua",
             "content": "fx_version 'cerulean'\ngame 'gta5'\nui_page 'html/index.html'\n"
                        "files { 'html/index.html', 'html/style.css', 'html/script.js' }"},
            {"name": "html/index.html", "content": "<html></html>"},
            {"name": "html/style.css", "content": "body{}"},
            # html/script.js declared above but NOT present in output
        ]
        self.assertEqual(find_missing_manifest_files(files), ["html/script.js"])

    def test_all_declared_present_is_clean(self):
        files = [
            {"name": "fxmanifest.lua",
             "content": "game 'gta5'\nclient_scripts { 'client.lua' }\nfiles { 'html/index.html' }"},
            {"name": "client.lua", "content": "print('x')"},
            {"name": "html/index.html", "content": "<html></html>"},
        ]
        self.assertEqual(find_missing_manifest_files(files), [])

    def test_no_manifest_returns_empty(self):
        # Nothing to check without an fxmanifest (e.g. a single-file conversion).
        self.assertEqual(find_missing_manifest_files([{"name": "a.lua", "content": "x"}]), [])

    def test_at_import_and_glob_refs_ignored(self):
        # '@other/..' cross-resource imports and '*' globs are not resource-local.
        files = [{"name": "fxmanifest.lua",
                  "content": "game 'gta5'\nshared_scripts { '@ox_lib/init.lua' }\n"
                             "files { 'locales/*.json' }"}]
        self.assertEqual(find_missing_manifest_files(files), [])

    def test_missing_declared_file_surfaces_as_validation_error(self):
        files = [
            {"name": "fxmanifest.lua",
             "content": "game 'gta5'\nui_page 'html/index.html'\n"
                        "files { 'html/index.html', 'html/script.js' }"},
            {"name": "html/index.html", "content": "<html></html>"},
        ]
        errors = validate_script_files(files)
        self.assertTrue(any("html/script.js" in e and "missing" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
