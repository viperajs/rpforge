"""Regression tests for the 2026-07-08 ScriptForge quality fixes:

1. Duplicate file delimiters — the model re-opening '-- === client.lua ==='
   for a late snippet must not produce two client.lua entries; prose notes
   ('> Note: …') between delimiters must not leak into file bodies.
2. Non-atomic SQL decrements — read-check-write balance updates are flagged
   by the validator so the generation retry kicks in.
3. The system prompt keeps carrying the rules that prevent both at the source.

Run directly:  python3 tests/test_scriptforge_quality.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from ai_generator import _parse_script_files, parse_script_output, _PROMPT_PATH
from script_validator import (
    find_non_atomic_decrements,
    find_unchecked_remove_then_add,
    validate_script_files,
)


# ─── Fix 1: duplicate delimiters + prose between files ────────────────────────

GANG_MENU_RAW = (
    "-- === fxmanifest.lua ===\n"
    "fx_version 'cerulean'\n"
    "game 'gta5'\n"
    "client_script 'client.lua'\n"
    "server_script 'server.lua'\n"
    "\n"
    "-- === client.lua ===\n"
    "local QBCore = exports['qb-core']:GetCoreObject()\n"
    "RegisterCommand('gangmenu', function() end)\n"
    "\n"
    "-- === server.lua ===\n"
    "local QBCore = exports['qb-core']:GetCoreObject()\n"
    "\n"
    "> Note: add this to client.lua\n"
    "\n"
    "-- === client.lua ===\n"
    "RegisterNetEvent('gangmenu:refresh', function()\n"
    "    print('refresh')\n"
    "end)\n"
)


class DuplicateDelimiterTest(unittest.TestCase):
    def test_duplicate_file_blocks_are_merged(self):
        files = _parse_script_files(GANG_MENU_RAW)
        names = [f["name"] for f in files]
        self.assertEqual(names.count("client.lua"), 1,
                         f"duplicate client.lua entries in {names}")
        client = next(f for f in files if f["name"] == "client.lua")
        # Both the original body and the late snippet must survive the merge.
        self.assertIn("RegisterCommand('gangmenu'", client["content"])
        self.assertIn("gangmenu:refresh", client["content"])

    def test_merge_preserves_first_block_order(self):
        files = _parse_script_files(GANG_MENU_RAW)
        self.assertEqual([f["name"] for f in files],
                         ["fxmanifest.lua", "client.lua", "server.lua"])

    def test_prose_note_lines_are_stripped(self):
        files = _parse_script_files(GANG_MENU_RAW)
        for f in files:
            self.assertNotIn("> Note:", f["content"],
                             f"blockquote prose leaked into {f['name']}")

    def test_merged_output_passes_validation(self):
        files = _parse_script_files(GANG_MENU_RAW)
        self.assertEqual(validate_script_files(files), [])


# ─── Fix 2: atomic SQL decrements ─────────────────────────────────────────────

WRONG_WITHDRAW = """
local balance = MySQL.scalar.await('SELECT balance FROM gang_funds WHERE gang = ?', { gang })
if balance >= amount then
    MySQL.update.await('UPDATE gang_funds SET balance = balance - ? WHERE gang = ?', { amount, gang })
end
"""

CORRECT_WITHDRAW = """
local affected = MySQL.update.await(
    'UPDATE gang_funds SET balance = balance - ? WHERE gang = ? AND balance >= ?',
    { amount, gang, amount }
)
if affected > 0 then TriggerClientEvent('ok', src) end
"""

DEPOSIT = """
MySQL.update.await('UPDATE gang_funds SET balance = balance + ? WHERE gang = ?', { amount, gang })
"""


class AtomicSqlTest(unittest.TestCase):
    def test_read_check_write_flagged(self):
        self.assertEqual(find_non_atomic_decrements(WRONG_WITHDRAW), ["balance"])

    def test_atomic_conditional_update_passes(self):
        self.assertEqual(find_non_atomic_decrements(CORRECT_WITHDRAW), [])

    def test_increment_not_flagged(self):
        self.assertEqual(find_non_atomic_decrements(DEPOSIT), [])

    def test_double_quoted_sql_also_scanned(self):
        lua = 'MySQL.update.await("UPDATE shops SET stock = stock - ? WHERE id = ?", { n, id })'
        self.assertEqual(find_non_atomic_decrements(lua), ["stock"])

    def test_cross_column_subtraction_not_flagged(self):
        lua = "MySQL.update.await('UPDATE t SET total = gross - ? WHERE id = ?', { fee, id })"
        self.assertEqual(find_non_atomic_decrements(lua), [])

    def test_validator_reports_race_with_retryable_message(self):
        files = [
            {"name": "fxmanifest.lua", "language": "lua",
             "content": "fx_version 'cerulean'\ngame 'gta5'\nserver_script 'server.lua'\n"},
            {"name": "server.lua", "language": "lua",
             "content": "local QBCore = exports['qb-core']:GetCoreObject()\n" + WRONG_WITHDRAW},
        ]
        errors = validate_script_files(files)
        self.assertTrue(any("non-atomically" in e and "balance" in e for e in errors), errors)

    def test_validator_accepts_atomic_version(self):
        files = [
            {"name": "fxmanifest.lua", "language": "lua",
             "content": "fx_version 'cerulean'\ngame 'gta5'\nserver_script 'server.lua'\n"},
            {"name": "server.lua", "language": "lua",
             "content": "local QBCore = exports['qb-core']:GetCoreObject()\n" + CORRECT_WITHDRAW},
        ]
        self.assertEqual(validate_script_files(files), [])


# ─── Unchecked Remove→Add (inventory/money race, non-SQL sibling) ────────────

SPAMMABLE_SELL = """
RegisterNetEvent('drugs:sell', function(item, qty)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    local have = Player.Functions.GetItemByName(item).amount
    if have < qty then return end
    Player.Functions.RemoveItem(item, qty)
    Player.Functions.AddMoney('black_money', qty * 100)
end)
"""

CHECKED_SELL_CAPTURED = """
RegisterNetEvent('drugs:sell', function(item, qty)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    local removed = Player.Functions.RemoveItem(item, qty)
    if not removed then return end
    Player.Functions.AddMoney('black_money', qty * 100)
end)
"""

CHECKED_SELL_INLINE = """
RegisterNetEvent('drugs:sell', function(item, qty)
    local Player = QBCore.Functions.GetPlayer(source)
    if Player.Functions.RemoveItem(item, qty) then
        Player.Functions.AddMoney('black_money', qty * 100)
    end
end)
"""

SEPARATE_HANDLERS = """
RegisterNetEvent('drugs:trash', function(item)
    local Player = QBCore.Functions.GetPlayer(source)
    Player.Functions.RemoveItem(item, 1)
end)

RegisterNetEvent('daily:reward', function()
    local Player = QBCore.Functions.GetPlayer(source)
    Player.Functions.AddMoney('cash', 500)
end)
"""


class UncheckedRemoveThenAddTest(unittest.TestCase):
    def test_spammable_sell_flagged(self):
        offenders = find_unchecked_remove_then_add(SPAMMABLE_SELL)
        self.assertEqual(len(offenders), 1, offenders)

    def test_captured_and_checked_passes(self):
        self.assertEqual(find_unchecked_remove_then_add(CHECKED_SELL_CAPTURED), [])

    def test_inline_if_check_passes(self):
        self.assertEqual(find_unchecked_remove_then_add(CHECKED_SELL_INLINE), [])

    def test_removal_tested_in_a_multi_line_if_passes(self):
        # Official qbx_drugs (server/cornerselling.lua) tests the removal on
        # the condition's last line; it had read as unchecked, a validation
        # error that fails a correct build after its one retry.
        for first, last in (("if player and offer", "        and exports.ox_inventory:RemoveItem(src, item, qty) then"),
                            ("if player", "        and (exports.ox_inventory:RemoveItem(src, item, qty)) then"),
                            ("if not player then return", "    elseif exports.ox_inventory:RemoveItem(src, item, qty) then")):
            with self.subTest(last=last):
                lua = (
                    "RegisterNetEvent('drugs:sell', function(item, qty)\n"
                    "    local src = source\n"
                    "    local player = exports.qbx_core:GetPlayer(src)\n"
                    f"    {first}\n"
                    f"{last}\n"
                    "        player.Functions.AddMoney('cash', qty * 100, 'sold')\n"
                    "    end\n"
                    "end)\n"
                )
                self.assertEqual(find_unchecked_remove_then_add(lua), [])

    def test_removal_after_a_multi_line_if_stays_flagged(self):
        lua = (
            "RegisterNetEvent('drugs:sell', function(item, qty)\n"
            "    local src = source\n"
            "    local player = exports.qbx_core:GetPlayer(src)\n"
            "    if not player\n"
            "        or qty < 1 then return end\n"
            "    exports.ox_inventory:RemoveItem(src, item, qty)\n"
            "    player.Functions.AddMoney('cash', qty * 100, 'sold')\n"
            "end)\n"
        )
        self.assertEqual(len(find_unchecked_remove_then_add(lua)), 1)

    def test_remove_and_add_in_separate_handlers_pass(self):
        self.assertEqual(find_unchecked_remove_then_add(SEPARATE_HANDLERS), [])

    def test_helpers_that_return_the_removal_pass(self):
        # A Standard screenshot build (2026-10-08) wrote a charge() and a
        # give() helper, one after the other; its handler checked charge()'s
        # result. Both attempts were refused as "Add after an unchecked Remove".
        lua = (
            "local function charge(Player, method, amount)\n"
            "    return Player.Functions.RemoveMoney(method, amount, 'shop-purchase')\n"
            "end\n"
            "\n"
            "local function give(Player, name, qty)\n"
            "    return Player.Functions.AddItem(name, qty)\n"
            "end\n"
            "\n"
            "RegisterNetEvent('shop:buy', function(cart, method)\n"
            "    local Player = QBCore.Functions.GetPlayer(source)\n"
            "    if not charge(Player, method, total) then return end\n"
            "    for _, e in ipairs(cart) do give(Player, e.name, e.qty) end\n"
            "end)\n"
        )
        self.assertEqual(find_unchecked_remove_then_add(lua), [])

    def test_a_helper_that_returns_the_captured_result_passes(self):
        lua = (
            "local function charge(Player, amount)\n"
            "    local paid = Player.Functions.RemoveMoney('bank', amount, 'shop')\n"
            "    return paid\n"
            "end\n"
            "local function give(Player, name)\n"
            "    Player.Functions.AddItem(name, 1)\n"
            "end\n"
        )
        self.assertEqual(find_unchecked_remove_then_add(lua), [])

    def test_a_new_function_does_not_inherit_an_unchecked_removal(self):
        lua = (
            "local function takeFee(Player)\n"
            "    Player.Functions.RemoveMoney('cash', 5)\n"
            "end\n"
            "function GiveStarterPack(Player)\n"
            "    Player.Functions.AddItem('water_bottle', 1)\n"
            "end\n"
        )
        self.assertEqual(find_unchecked_remove_then_add(lua), [])

    def test_a_closure_inside_the_handler_does_not_hide_an_unchecked_removal(self):
        # Only a top-level function starts fresh: this payout is the handler's.
        lua = (
            "RegisterNetEvent('shop:buy', function()\n"
            "    local Player = QBCore.Functions.GetPlayer(source)\n"
            "    Player.Functions.RemoveMoney('cash', 100)\n"
            "    local function grant()\n"
            "        Player.Functions.AddItem('bread', 1)\n"
            "    end\n"
            "    grant()\n"
            "end)\n"
        )
        self.assertEqual(find_unchecked_remove_then_add(lua), [(3, 5)])

    def test_a_helper_that_removes_and_pays_unchecked_is_still_flagged(self):
        lua = (
            "local function sell(Player, item, price)\n"
            "    Player.Functions.RemoveItem(item, 1)\n"
            "    Player.Functions.AddMoney('cash', price, 'sale')\n"
            "end\n"
        )
        self.assertEqual(find_unchecked_remove_then_add(lua), [(2, 3)])

    def test_esx_variants_flagged(self):
        lua = (
            "RegisterServerEvent('sell')\n"
            "AddEventHandler('sell', function()\n"
            "    xPlayer.removeInventoryItem(item, qty)\n"
            "    xPlayer.addAccountMoney('black_money', total)\n"
            "end)\n"
        )
        self.assertEqual(len(find_unchecked_remove_then_add(lua)), 1)

    def test_esx_balance_gated_removal_passes(self):
        # ESX removals never check the balance (true even into the negative,
        # nil under ox_inventory), so the documented guard is a balance read
        # gated *before* the removal. Flagging this would push the model to
        # test a return value that proves nothing.
        lua = (
            "RegisterNetEvent('shop:buy', function()\n"
            "    local xPlayer = ESX.GetPlayerFromId(source)\n"
            "    if not xPlayer then return end\n"
            "    local account = xPlayer.getAccount('bank')\n"
            "    if not account or account.money < price then return end\n"
            "    xPlayer.removeAccountMoney('bank', price, 'shop')\n"
            "    xPlayer.addInventoryItem('water_bottle', 1)\n"
            "end)\n"
        )
        self.assertEqual(find_unchecked_remove_then_add(lua), [])

    def test_esx_balance_gate_does_not_excuse_qbcore_removal(self):
        # A read-check-write on a QBCore RemoveItem is still racy: that API
        # does return a boolean, so the boolean is what must be checked.
        lua = (
            "RegisterNetEvent('shop:sell', function()\n"
            "    local have = Player.Functions.GetItemByName(item)\n"
            "    if have.amount < qty then return end\n"
            "    Player.Functions.RemoveItem(item, qty)\n"
            "    Player.Functions.AddMoney('cash', total, 'sale')\n"
            "end)\n"
        )
        self.assertEqual(len(find_unchecked_remove_then_add(lua)), 1)

    def test_esx_removal_without_any_gate_still_flagged(self):
        lua = (
            "RegisterNetEvent('shop:buy', function()\n"
            "    xPlayer.removeAccountMoney('bank', price, 'shop')\n"
            "    xPlayer.addInventoryItem('water_bottle', 1)\n"
            "end)\n"
        )
        self.assertEqual(len(find_unchecked_remove_then_add(lua)), 1)

    def test_remove_in_comment_ignored(self):
        lua = (
            "RegisterNetEvent('x', function()\n"
            "    -- Player.Functions.RemoveItem(item, qty) disabled for now\n"
            "    Player.Functions.AddMoney('cash', 10)\n"
            "end)\n"
        )
        self.assertEqual(find_unchecked_remove_then_add(lua), [])

    def test_pcall_wrapped_removal_checked_through_its_result(self):
        # The shape RPForge 2.0 wrote in the 2026-10-03 benchmark (refused then).
        lua = (
            "lib.callback.register('x:buy', function(src)\n"
            "    local okCall, removed = pcall(function()\n"
            "        return exports.qbx_core:RemoveMoney(src, 'bank', 500, 'license')\n"
            "    end)\n"
            "    if not okCall then return false end\n"
            "    if not removed then return false end\n"
            "    exports.qbx_core:AddMoney(src, 'bank', 500, 'refund')\n"
            "end)\n"
        )
        self.assertEqual(find_unchecked_remove_then_add(lua), [])
        one_line = lua.replace(
            "pcall(function()\n        return exports.qbx_core:RemoveMoney(src, 'bank', 500, 'license')\n    end)",
            "pcall(exports.qbx_core.RemoveMoney, exports.qbx_core, src, 'bank', 500)")
        self.assertEqual(find_unchecked_remove_then_add(one_line), [])

    def test_pcall_success_alone_is_not_a_removal_check(self):
        # `okCall` only says RemoveMoney did not error; it may still return false.
        lua = (
            "lib.callback.register('x:buy', function(src)\n"
            "    local okCall, removed = pcall(function()\n"
            "        return exports.qbx_core:RemoveMoney(src, 'bank', 500, 'license')\n"
            "    end)\n"
            "    if not okCall then return false end\n"
            "    exports.qbx_core:AddMoney(src, 'bank', 500, 'refund')\n"
            "end)\n"
        )
        self.assertEqual(len(find_unchecked_remove_then_add(lua)), 1)

    def test_validator_reports_with_line_numbers(self):
        files = [
            {"name": "fxmanifest.lua", "language": "lua",
             "content": "fx_version 'cerulean'\ngame 'gta5'\nserver_script 'server.lua'\n"},
            {"name": "server.lua", "language": "lua",
             "content": "local QBCore = exports['qb-core']:GetCoreObject()\n" + SPAMMABLE_SELL},
        ]
        errors = validate_script_files(files)
        self.assertTrue(
            any("without checking the removal's return value" in e for e in errors),
            errors,
        )

    def test_validator_accepts_checked_version(self):
        files = [
            {"name": "fxmanifest.lua", "language": "lua",
             "content": "fx_version 'cerulean'\ngame 'gta5'\nserver_script 'server.lua'\n"},
            {"name": "server.lua", "language": "lua",
             "content": "local QBCore = exports['qb-core']:GetCoreObject()\n" + CHECKED_SELL_CAPTURED},
        ]
        self.assertEqual(validate_script_files(files), [])


# ─── INSTALLATION leak: parser split + validator flag ─────────────────────────

NUI_WITH_INSTALL_LEAK = (
    "-- === fxmanifest.lua ===\n"
    "fx_version 'cerulean'\n"
    "game 'gta5'\n"
    "ui_page 'html/index.html'\n"
    "client_script 'client.lua'\n"
    "files { 'html/index.html', 'html/style.css', 'html/script.js' }\n"
    "\n"
    "-- === client.lua ===\n"
    "RegisterCommand('sell', function() SendNUIMessage({ action = 'open' }) end)\n"
    "\n"
    "<!-- === html/index.html === -->\n"
    "<!DOCTYPE html>\n"
    "<html><head><meta charset=\"UTF-8\"></head><body></body></html>\n"
    "\n"
    "/* === html/style.css === */\n"
    ":root { --accent: #f59e0b; }\n"
    ".panel { transition: transform 300ms ease; }\n"
    "@keyframes rowIn { to { opacity: 1; } }\n"
    "\n"
    "// === html/script.js ===\n"
    "'use strict';\n"
    "window.addEventListener('message', () => {});\n"
    "\n"
    "INSTALLATION: **Dependencies**\n"
    "1. Drop the folder into resources/\n"
    "2. Add 'ensure drugsell' to server.cfg\n"
)


class InstallationLeakTest(unittest.TestCase):
    def test_last_file_ends_at_last_code_line(self):
        files, installation = parse_script_output(NUI_WITH_INSTALL_LEAK)
        js = next(f for f in files if f["name"] == "html/script.js")
        self.assertTrue(js["content"].rstrip().endswith("window.addEventListener('message', () => {});"))
        self.assertNotIn("INSTALLATION", js["content"])

    def test_notes_land_in_installation_field(self):
        _, installation = parse_script_output(NUI_WITH_INSTALL_LEAK)
        self.assertIn("INSTALLATION", installation)
        self.assertIn("ensure drugsell", installation)

    def test_marker_variants_all_split(self):
        for marker in ("INSTALLATION:", "## INSTALLATION", "**INSTALLATION**",
                       "INSTALLATION NOTES", "### Installation"):
            raw = f"-- === output.lua ===\nprint(1)\n{marker}\nstep one\n"
            files, notes = parse_script_output(raw)
            self.assertEqual(files[0]["content"].strip(), "print(1)", marker)
            self.assertIn("step one", notes, marker)

    def test_lua_variable_named_installation_not_split(self):
        # 'installation' mid-line is code, not a section marker.
        raw = "-- === server.lua ===\nlocal cost = installationFee + 5\nprint(cost)\n"
        files, notes = parse_script_output(raw)
        self.assertIn("installationFee", files[0]["content"])

    def test_lowercase_installation_assignment_not_split(self):
        # A config key literally named 'installation' at line start is code.
        raw = "-- === config.lua ===\nConfig = {}\ninstallation = true\nprint(1)\n"
        files, notes = parse_script_output(raw)
        self.assertIn("installation = true", files[0]["content"])
        self.assertEqual(notes, "")

    # Audit 2026-12-09 (M2): the marker counts only after the last file's
    # code — never inside a comment or a string, never when code follows it.
    HEADER_COMMENT = "--[[\n    INSTALLATION:\n    1. ensure shop\n]]\n"
    CODE = "local QBCore = exports['qb-core']:GetCoreObject()\nprint(QBCore)"

    def test_a_marker_inside_a_block_comment_is_the_files_code(self):
        files, notes = parse_script_output(f"-- === server.lua ===\n{self.HEADER_COMMENT}{self.CODE}\n")
        self.assertEqual(files[0]["content"], self.HEADER_COMMENT + self.CODE)
        self.assertEqual(notes, "")
        # The notes after that file still come off it.
        files, notes = parse_script_output(f"-- === server.lua ===\n{self.HEADER_COMMENT}{self.CODE}\n\n"
                                           "INSTALLATION:\nensure shop\n")
        self.assertEqual(files[0]["content"], self.HEADER_COMMENT + self.CODE)
        self.assertEqual(notes, "INSTALLATION:\nensure shop")

    def test_a_marker_inside_a_comment_or_string_of_each_language(self):
        cases = {
            "server.lua": "local HELP = [==[\nINSTALLATION:\nensure shop\n]==]\nprint(HELP)",
            "client.lua": "--[=[\n## Installation\n]=]\nprint(1)",
            "html/app.js": "/*\n * x\nINSTALLATION NOTES\n */\nconst help = `\nINSTALLATION:\nensure shop\n`;\nconsole.log(help);",
            "html/style.css": "/*\nINSTALLATION:\n*/\n.btn { transition: color .2s; }",
            "html/index.html": ("<!DOCTYPE html>\n<html><body>\n<!--\nINSTALLATION:\n-->\n<pre>\nINSTALLATION:\n"
                                "ensure shop\n</pre>\n</body></html>"),
            "install.sql": "/*\nINSTALLATION:\n*/\nCREATE TABLE shop (id INT);",
        }
        for name, body in cases.items():
            with self.subTest(name=name):
                files, notes = parse_script_output(f"=== {name} ===\n{body}\n\nINSTALLATION:\nensure shop\n")
                self.assertEqual(files[0]["content"], body)
                self.assertEqual(notes, "INSTALLATION:\nensure shop")

    def test_never_when_code_follows_the_marker(self):
        for name, body in (
                ("server.lua", "print(1)\nINSTALLATION:\nlocal x = 2\nprint(x)"),         # top-level code after it
                ("server.lua", "CreateThread(function()\nINSTALLATION NOTES\nend)"),         # inside a function
                ("html/index.html", "<html><body>\n<h2>\nINSTALLATION\n</h2>\n</body></html>"),  # the page goes on
                ("config.lua", "Config = {}\nINSTALLATION = { steps = 2 }\nprint(INSTALLATION)"),  # a global so named
                ("html/style.css", "#installation-steps {\n  color: red;\n}\n.btn { transition: none; }")):
            with self.subTest(name=name, body=body):
                files, notes = parse_script_output(f"=== {name} ===\n{body}\n")
                self.assertEqual(files[0]["content"], body)
                self.assertEqual(notes, "")

    def test_only_the_last_files_block_carries_the_notes(self):
        raw = "=== client.lua ===\nprint(1)\nINSTALLATION:\nensure shop\n=== server.lua ===\nprint(2)\n"
        files, notes = parse_script_output(raw)
        self.assertEqual(files[0]["content"], "print(1)\nINSTALLATION:\nensure shop")
        self.assertEqual(notes, "")
        # … which the validator then calls a leak, as before.
        errors = validate_script_files([{"name": "fxmanifest.lua", "language": "lua",
                                         "content": "fx_version 'cerulean'\ngame 'gta5'\n"}] + files)
        self.assertTrue(any("client.lua contains an INSTALLATION section" in e for e in errors), errors)

    def test_a_readme_is_never_cut_at_its_installation_heading(self):
        readme = "# Shop\n\n## Installation\n\n1. ensure shop\n\n## Configuration\n\nEdit config.lua."
        files, notes = parse_script_output(f"=== server.lua ===\nprint(1)\n\n=== README.md ===\n{readme}\n")
        self.assertEqual(files[1]["content"], readme)
        self.assertEqual(notes, "")

    def test_a_comment_mentioning_installation_is_no_leak(self):
        files = [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'\ngame 'gta5'\n"},
                 {"name": "server.lua", "language": "lua", "content": self.HEADER_COMMENT + self.CODE},
                 {"name": "html/app.js", "language": "javascript",
                  "content": "/*\nINSTALLATION:\n*/\nconsole.log(1);"}]
        self.assertFalse([e for e in validate_script_files(files) if "INSTALLATION" in e])

    def test_finding_the_notes_is_linear(self):
        import time
        import install_notes
        for text, name in (("print(1)\n" + "INSTALLATION:\n" * 40000, "a.lua"),
                           ("--[[\n" + "INSTALLATION:\n" * 40000 + "]]\n", "a.lua"),
                           ("INSTALLATION" + " " * 200000 + "=\n", "a.lua"),
                           ("INSTALLATION:\n" + "local x = 1\n" * 20000, "a.lua"),
                           ("<script " * 60000 + "\nINSTALLATION:\n", "a.html"),
                           ("'\n" * 100000 + "INSTALLATION:\n", "a.js")):
            started = time.perf_counter()
            install_notes.installation_start(text, name)
            self.assertLess(time.perf_counter() - started, 2.0, (name, text[:20]))

    def test_every_recorded_answer_still_has_its_notes_split_off(self):
        """The benchmark's recorded answers (2026-10-03): the rule is
        calibrated on them — each one's notes still come off its last file."""
        root = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, "benchmarks", "results")
        checked = 0
        for folder, _, names in os.walk(root):
            for name in names:
                if not name.endswith(".txt"):
                    continue
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    raw = fh.read()
                if "\nINSTALLATION" not in raw:
                    continue
                files, notes = parse_script_output(raw)
                with self.subTest(answer=os.path.join(os.path.basename(folder), name)):
                    self.assertTrue(notes.startswith("INSTALLATION"), notes[:80])
                    self.assertNotIn("\nINSTALLATION", "\n" + files[-1]["content"])
                    checked += 1
        self.assertGreaterEqual(checked, 10)

    def test_validator_flags_leak_in_code_file(self):
        files = [
            {"name": "fxmanifest.lua", "language": "lua",
             "content": "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n"},
            {"name": "client.lua", "language": "lua",
             "content": "print(1)\n\nINSTALLATION:\n1. drop in resources\n"},
        ]
        errors = validate_script_files(files)
        self.assertTrue(any("INSTALLATION section inside the file body" in e for e in errors), errors)

    def test_clean_parse_passes_validator(self):
        files, _ = parse_script_output(NUI_WITH_INSTALL_LEAK)
        self.assertEqual(validate_script_files(files), [])


# ─── NUI quality checks: cursor:none + zero animations ───────────────────────

def _nui_files(css_content):
    return [
        {"name": "fxmanifest.lua", "language": "lua",
         "content": ("fx_version 'cerulean'\ngame 'gta5'\n"
                     "ui_page 'html/index.html'\n"
                     "files { 'html/index.html', 'html/style.css', 'html/script.js' }\n")},
        {"name": "html/index.html", "language": "html", "content": "<!DOCTYPE html><html></html>"},
        {"name": "html/style.css", "language": "css", "content": css_content},
        {"name": "html/script.js", "language": "javascript", "content": "'use strict';"},
    ]


class NuiQualityTest(unittest.TestCase):
    def test_cursor_none_flagged(self):
        errors = validate_script_files(_nui_files(
            "body { cursor: none; }\n.panel { transition: opacity 200ms; }"))
        self.assertTrue(any("cursor: none" in e for e in errors), errors)

    def test_zero_animations_flagged(self):
        errors = validate_script_files(_nui_files(
            ".panel { background: #111; border-radius: 12px; }"))
        self.assertTrue(any("no @keyframes and no transition" in e for e in errors), errors)

    def test_transitions_satisfy_animation_check(self):
        errors = validate_script_files(_nui_files(
            ".panel { transition: transform 300ms ease; }"))
        self.assertFalse(any("no @keyframes" in e for e in errors), errors)

    def test_keyframes_satisfy_animation_check(self):
        errors = validate_script_files(_nui_files(
            "@keyframes rowIn { to { opacity: 1; } }\n.row { animation: rowIn 260ms; }"))
        self.assertFalse(any("no @keyframes" in e for e in errors), errors)

    def test_non_nui_resource_skips_css_checks(self):
        files = [
            {"name": "fxmanifest.lua", "language": "lua",
             "content": "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\n"},
            {"name": "client.lua", "language": "lua", "content": "print(1)\n"},
        ]
        self.assertEqual(validate_script_files(files), [])


# ─── Fix 1-3: system prompt carries the rules ─────────────────────────────────

class SystemPromptRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prompt = _PROMPT_PATH.read_text(encoding="utf-8")

    def test_delimiter_uniqueness_rule_present(self):
        self.assertIn("EXACTLY ONCE with EXACTLY ONE delimiter", self.prompt)
        self.assertIn("Never write prose, notes, or `> Note:` lines", self.prompt)

    def test_atomic_balance_rule_present(self):
        self.assertIn("ATOMIC BALANCE OPERATIONS", self.prompt)
        self.assertIn("AND balance >= ?", self.prompt)
        self.assertIn("affected rows > 0", self.prompt)

    def test_user_spec_adherence_rule_present(self):
        self.assertIn("USER SPEC ADHERENCE", self.prompt)
        self.assertIn('"press G" use G, not E', self.prompt)
        self.assertIn("750", self.prompt)

    def test_nui_quality_standards_present(self):
        self.assertIn("NUI QUALITY STANDARDS", self.prompt)
        self.assertIn("cursor: none", self.prompt)
        self.assertIn("cubic-bezier(0.34, 1.56, 0.64, 1)", self.prompt)
        self.assertIn("staggered entrance", self.prompt)
        self.assertIn("REFERENCE EXAMPLE NUI-B", self.prompt)
        self.assertIn("backdrop-filter: blur(22px)", self.prompt)

    def test_inventory_money_rule_present(self):
        self.assertIn("INVENTORY / MONEY OPERATIONS", self.prompt)
        self.assertIn("check the removal succeeded", self.prompt)
        self.assertIn("per-player action cooldown (150-300ms)", self.prompt)
        # The example uses Citizen.SetTimeout; SetTimeout is also valid in
        # FiveM Lua and would trip our own validator.
        self.assertIn("Citizen.SetTimeout(300", self.prompt)
        self.assertNotIn("\nSetTimeout(300", self.prompt)

    def test_qbox_direct_lookup_rule_present(self):
        # Qbox section must steer the model to direct getters instead of an
        # O(n) GetPlayers() scan when locating a single player.
        self.assertIn("exports.qbx_core:GetPlayerByCitizenId(citizenid)", self.prompt)
        self.assertIn("exports.qbx_core:GetPlayerByUserId(userId)", self.prompt)
        self.assertIn("exports.qbx_core:GetPlayerByPhone(number)", self.prompt)
        self.assertIn("exports.qbx_core:GetSource(identifier)", self.prompt)
        self.assertIn("Qbox provides direct getters", self.prompt)

    def test_performance_no_polling_rule_present(self):
        # Cross-framework rule: no client->server polling for pushed state.
        self.assertIn("PERFORMANCE", self.prompt)
        self.assertIn(
            "Do not add periodic client→server polling for state the server already",
            self.prompt,
        )
        self.assertIn(
            "If the server fires an event on state change, the client",
            self.prompt,
        )
        self.assertIn("Poll only while a UI is open and only if no push event exists", self.prompt)

    # ── FRAMEWORK API REFERENCE (verified signatures) ─────────────────────
    # These assert the exact signatures taken from the official docs
    # (docs.qbox.re, qbcore.net/docs, docs.esx-framework.org) and, since
    # 2026-10-05, from the frameworks' source (qb-core 9b3cddc, qbx_core
    # 1825a3c, es_extended 1.15.2 fe59ca0, qb-banking, qb-inventory). A drift
    # here means ScriptForge starts emitting APIs that do not exist on a real
    # server, which is the top source of "attempt to call a nil value".

    def test_framework_api_reference_section_present(self):
        self.assertIn("## FRAMEWORK API REFERENCE", self.prompt)
        self.assertIn("this section wins", self.prompt)

    def test_qbcore_signatures_present(self):
        self.assertIn("local QBCore = exports['qb-core']:GetCoreObject()", self.prompt)
        for sig in (
            "QBCore.Functions.GetPlayer(src)",
            "QBCore.Functions.GetPlayerByCitizenId(citizenid)",
            "QBCore.Functions.GetPlayerByPhone(number)",
            "QBCore.Functions.GetQBPlayers()",
            "QBCore.Functions.GetPlayerData()",
            "Player.Functions.RemoveMoney(type, amount, reason)",
            "Player.Functions.GetMoney(type)",
            "Player.Functions.SetMoney(type, amount, reason)",
            "Player.Functions.SetJob(name, gradeNumber)",
            "exports['qb-banking']:AddMoney(jobName, amount, reason)",
            "GetAccountBalance(jobName)",
            "exports['qb-inventory']:AddItem(src, item, amount, slot, info, reason)",
            "TriggerClientEvent('qb-inventory:client:ItemBox', src, QBCore.Shared.Items[item]",
            "QBCore.Functions.CreateUseableItem(name, function(source, item) ... end)",
            "RegisterNetEvent('QBCore:Client:OnPlayerUpdated', function(key, val) end)",
        ):
            self.assertIn(sig, self.prompt, sig)
        # qb-management's only exports are client menu hooks; society money is
        # qb-banking's (qb-management client/cl_boss.lua:20,26, qb-banking
        # server.lua:114,136,152). The old export is a runtime error.
        self.assertNotIn("exports['qb-management']:AddMoney", self.prompt)
        self.assertIn("qb-management has no money exports", self.prompt)
        # Bank goes to MinusLimit (-5000) instead of failing (qb-core config.lua:11-12).
        self.assertIn("Bank is different: it may go negative down to", self.prompt)
        self.assertIn("if Player.PlayerData.money.bank < price", self.prompt)
        # qb-inventory RemoveItem: `if have < amount` then subtracts — -5 adds five.
        self.assertIn("RemoveItem with a negative amount ADDS items", self.prompt)
        self.assertIn("edit the shared item\n**definitions**", self.prompt)
        # RemoveMoney's boolean return has to be called out as checkable.
        self.assertIn("**returns a boolean**", self.prompt)
        # black_money is an ESX account — never QBCore's.
        self.assertIn("There is no\n`'black_money'` in QBCore", self.prompt)
        self.assertNotIn("Player.Functions.AddMoney('black_money'", self.prompt)

    def test_qbox_signatures_present(self):
        for sig in (
            "exports.qbx_core:AddMoney(src, 'cash' \\| 'bank' \\| 'crypto', amount, reason)",
            "exports.qbx_core:GetMetadata(src, key)",
            "Player(src).state:set('hunger', value, true)",
            "'@qbx_core/modules/playerdata.lua'",
        ):
            self.assertIn(sig, self.prompt, sig)
        self.assertIn("there is NO core object", self.prompt)
        self.assertIn("**Job grades are NUMBERS in Qbox**", self.prompt)
        self.assertIn("Never `qb-inventory`", self.prompt)
        # dontAllowMinus = { 'cash', 'crypto' } and no floor (qbx_core
        # config/server.lua:9): the guard reads the balance before RemoveMoney.
        self.assertIn("**Bank has no floor in Qbox.**", self.prompt)
        self.assertIn("if player.PlayerData.money.bank < price\n    or not exports.qbx_core:RemoveMoney(src, 'bank'",
                      self.prompt)
        for sig in ("lib.callback.await(name, false, ...)", "the 2nd argument is a rate-limit delay",
                    "exports.qbx_core:CreateUseableItem(name, function(source, item) ... end)",
                    "pcall(qbx.spawnVehicle", "exports.qbx_vehiclekeys:GiveKeys(src, veh)",
                    "exports['Renewed-Banking']:addAccountMoney(job, amount)",
                    "a string is read as a citizenid"):
            self.assertIn(sig, self.prompt, sig)
        # No stale claim that a Qbox player object's money Functions are an
        # equally valid path — the exports are the documented API.
        self.assertNotIn("also `player.Functions.AddMoney(", self.prompt)

    def test_esx_dual_compat_import_and_account_api(self):
        self.assertIn("exports['es_extended']:getSharedObject()", self.prompt)
        self.assertIn("TriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)", self.prompt)
        for sig in (
            "ESX.GetPlayerFromId(src)",
            "ESX.GetExtendedPlayers()",
            "xPlayer.addAccountMoney('bank' \\| 'money' \\| 'black_money', amount, reason)",
            "xPlayer.removeAccountMoney(account, amount, reason)",
            "xPlayer.getAccount('bank').money",
        ):
            self.assertIn(sig, self.prompt, sig)
        # ESX job grade is a number, and the cash shortcuts are not emitted.
        self.assertIn("`xPlayer.job.grade` (**NUMBER**)", self.prompt)
        self.assertIn("cash-only shortcuts — **do not emit them**", self.prompt)
        self.assertNotIn("legacy back-compat wrappers", self.prompt)
        # removeAccountMoney subtracts and returns true even into the negative
        # (es_extended server/classes/player.lua:469-482).
        self.assertIn("**ESX removals never check the balance.**", self.prompt)
        for sig in ("xPlayer.canCarryItem(name, count)` BEFORE `xPlayer.addInventoryItem(name, count)",
                    "if ESX.DoesJobExist(job, grade) then xPlayer.setJob(job, grade) end",
                    "ESX.Progressbar(label, ms, { FreezePlayer = true, onFinish = fn, onCancel = fn })",
                    "esx_addonaccount:getSharedAccount", "esx:removeInventoryItem"):
            self.assertIn(sig, self.prompt, sig)
        self.assertNotIn("`xPlayer.addMoney` / `xPlayer.removeMoney` / `xPlayer.getMoney`", self.prompt)

    def test_standalone_identity_and_persistence(self):
        self.assertIn("loop `GetPlayerIdentifiers(src)` for a `license:` identifier", self.prompt)
        self.assertIn("`LoadResourceFile` / `SaveResourceFile`", self.prompt)
        self.assertIn("**Never a database**", self.prompt)
        # The old advice (slot 0 is the license) is gone everywhere it was
        # stated as the standalone identity recipe.
        self.assertNotIn("use `GetPlayerIdentifier(src, 0)`, in-memory state", self.prompt)

    def test_cross_framework_money_gate_rule(self):
        self.assertIn("CROSS-FRAMEWORK RULE — gate every reward on the charge", self.prompt)
        self.assertIn("QBCore and Qbox return booleans — check them. But bank in QBCore (to\n"
                      "-5000) and Qbox (no floor) and every ESX account go negative instead of failing",
                      self.prompt)
        # And the pre-submit checklist enforces it.
        self.assertIn("**Every reward is gated on the charge succeeding?**", self.prompt)

    # ── ESX HUD defect class (conversion prompt; builds use the compact one) ──

    def test_identifier_rule_allows_top_level_state(self):
        # The shipped bug was a sibling function's local (`job` from render()
        # read in fillPauseInfo()); top-level `RESOURCE`/`state` is normal and
        # the prompt's own examples rely on it.
        self.assertIn("Declare every identifier in the function that uses it or at the "
                      "script's top level (`const RESOURCE`, `state`). Never read another "
                      "function's local", self.prompt)
        self.assertIn("declared in the function that reads it or\n    at top level "
                      "(never another function's local)", self.prompt)
        # backdrop-filter is not a Chromium 103 gap; it just cannot blur the game.
        self.assertIn("No `backdrop-filter`\n    either — it cannot blur the game.", self.prompt)

    def test_minimap_is_left_alone_unless_asked(self):
        self.assertIn("Never move\n  (`SetMinimapComponentPosition`) or hide (`DisplayRadar(false)`) "
                      "the minimap\n  unless the request asks", self.prompt)
        self.assertIn("undo it in `onResourceStop` (`DisplayRadar(true)`)", self.prompt)
        # Hiding just the bars costs the GPS distance, so it is never on by default.
        self.assertIn("goes behind a config toggle\n  that defaults to off, whose comment says "
                      "it also hides the GPS distance readout.", self.prompt)
        self.assertNotIn("or move/hide\n  it explicitly", self.prompt)
        self.assertIn("Notifications, if\n  the HUD shows any,", self.prompt)

    def test_nui_message_callback_and_focus_contracts(self):
        # The ESX HUD shipped `case 'open': break;` and an Escape gated on JS
        # state: a focused cursor with no menu and no way out.
        self.assertIn("13. Message contract: every `type`/`action` value Lua sends with "
                      "`SendNUIMessage` has a JS branch on the SAME key that does the work",
                      self.prompt)
        self.assertIn("An empty (`case 'open': break;`) or missing branch", self.prompt)
        self.assertIn("14. Callback contract: every name the page posts to", self.prompt)
        self.assertIn("15. Focus contract: Escape and the close button ALWAYS post the close "
                      "callback, even when JS state says nothing is open", self.prompt)
        # type(ESX.GetPlayerData) == 'function' is false for a funcref table.
        self.assertIn("32. **No `type(x) == 'function'` check on another resource's function",
                      self.prompt)

    def test_hud_stats_read_real_sources(self):
        # A living ped is 101-200 (female max 175): a plain ratio reads ~50% when downed.
        self.assertIn("(GetEntityHealth(ped) - 100) / (GetEntityMaxHealth(ped) - 100) * 100`\n"
                      "    clamped to 0-100, and 0 when `IsEntityDead(ped)`", self.prompt)
        self.assertIn("female freemode max is\n    175, not 200", self.prompt)
        # proximity is a table, not a number, and there is no range export.
        self.assertIn("`LocalPlayer.state.proximity` (`{ index, distance, mode }`,\n"
                      "    nil until Mumble connects)", self.prompt)
        self.assertIn("pma-voice has NO `getProximityRange` export.", self.prompt)
        self.assertIn("A value with no source on this server is hidden — never shown as `--` or a\n"
                      "    fake 0.", self.prompt)

    def test_screen_blur_is_cleared_on_resource_stop(self):
        self.assertIn("Screen blur is game-wide and survives a resource restart", self.prompt)
        self.assertIn("if res == GetCurrentResourceName() and blurOn then "
                      "TriggerScreenblurFadeOut(0.0) end", self.prompt)
        self.assertIn("Never fade out a blur this resource did not fade in", self.prompt)
        self.assertIn("fade out any\n    screen blur this resource turned on", self.prompt)

    def _callable_tables_good_example(self):
        section = self.prompt.split("## 🔗 FUNCTIONS FROM ANOTHER RESOURCE ARE CALLABLE TABLES 🔗", 1)[1]
        block = section.split("```lua", 1)[1].split("```", 1)[0]
        good = block.split("-- ✅ GOOD", 1)[1]
        return "\n".join(l for l in good.splitlines()[1:] if not l.lstrip().startswith("--"))

    def test_callable_tables_good_example_keeps_the_nil_guard(self):
        good = self._callable_tables_good_example()
        self.assertLess(good.index("if not ESX then return nil end"),
                        good.index("pcall(ESX.GetPlayerData)"))
        self.assertIn("guard\n`if not ESX` first, then call them", self.prompt)

    def test_callable_tables_good_example_runs_with_nil_esx(self):
        # pcall(ESX.GetPlayerData) indexes ESX before pcall runs: a nil ESX (an
        # async loader not done yet) threw outside the pcall and killed the loop.
        try:
            from lupa import lua54
        except ImportError:  # pragma: no cover - lupa is in requirements.txt
            self.skipTest("lupa not installed")
        lua = lua54.LuaRuntime()
        run = lua.eval("function(body) return load('local ESX = ...\\n' .. body) end")(
            self._callable_tables_good_example() + "\nreturn data")
        self.assertIsNone(run(None))                       # ESX not loaded yet
        self.assertIsNone(run(lua.table()))                # function missing
        funcref = lua.eval("setmetatable({}, {__call = function() return {job = 'police'} end})")
        data = run(lua.table(GetPlayerData=funcref))       # cross-resource funcref
        self.assertEqual(data["job"], "police")


if __name__ == "__main__":
    unittest.main(verbosity=2)
