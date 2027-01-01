"""Tests for security_scan: the FiveM security, manifest/framework and NUI
wiring rules (the NUI wiring analysers themselves: tests/test_nui_contract.py).

  * every rule is fully specified and sourced, and docs/security_rules.md is
    exactly what the catalog renders;
  * every rule has an original vulnerable + safe fixture pair: the vulnerable
    one triggers the rule at its severity, the safe one triggers nothing at
    critical/high (tests/fixtures/security/<rule>/). Pairs whose fixture.json
    says "requires": "tree-sitter" are skipped, never failed, without it;
  * analyser details (taint, validation, helpers, guards) on small snippets;
  * no critical/high findings on the repo's own reviewed resources.

Run directly:  python3 tests/test_security_scan.py
"""
import json
import os
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, "tools"))

import js_ast  # noqa: E402
import security_scan as ss  # noqa: E402
from fivem_lint import load_resource  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FIXTURES = HERE / "fixtures" / "security"

MANIFEST = """fx_version 'cerulean'
game 'gta5'
shared_scripts { '@ox_lib/init.lua', 'config.lua' }
client_scripts { 'client.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }
dependencies { 'qb-core', 'ox_lib', 'oxmysql' }
"""


def resource(server: str, client: str = "", config: str = "Config = {}", extra=()):
    return [
        {"name": "fxmanifest.lua", "content": MANIFEST},
        {"name": "config.lua", "content": config},
        {"name": "client.lua", "content": client or "-- client"},
        {"name": "server.lua", "content": "local QBCore = exports['qb-core']:GetCoreObject()\n" + server},
        *extra,
    ]


def rules(files, framework="QBCore"):
    return [(f["rule"], f["severity"]) for f in ss.scan(files, framework)]


class CatalogTest(unittest.TestCase):
    def test_every_rule_is_complete(self):
        for rid, rule in ss.RULES.items():
            with self.subTest(rid):
                self.assertEqual(rule["id"], rid)
                self.assertIn(rule["severity"], ss.SEVERITIES)
                self.assertIn(rule["stage"], ("security", "nui", "manifest"))
                for key in ("title", "detect", "fix_hint"):
                    self.assertGreater(len(rule[key]), 10)
                self.assertTrue(rule["source_url"].startswith("https://"))
                for extra in rule.get("also") or []:
                    self.assertTrue(extra.startswith("https://"))

    def test_minimum_rule_set_from_the_spec(self):
        required = {
            "net-event-client-chosen-player",   # server events with no player lookup from source
            "client-trusted-value",             # client-sent amount/price/item/count
            "reward-no-distance-or-cooldown",   # no distance or cooldown check on rewards
            "exec-command-injection", "dynamic-code-load", "sql-string-concat",
            "nui-text-input-no-focus",          # NUI text input without SetNuiFocus(true, true)
            "manifest-game-invalid",            # game 'gtav'
            "sandbox-restricted-library",       # package/io usage
            "save-resource-file-outside",
            "framework-wrong-export",
            "framework-funcref-type-check",     # type(ESX.Fn) == 'function' on a cross-resource funcref
            "nui-message-unhandled",            # SendNUIMessage type the page never (or emptily) handles
            "nui-callback-missing",             # page posts to a callback Lua never registers
            "nui-focus-trap",                   # SetNuiFocus(true) with no reachable release
            "nui-undeclared-identifier",        # NUI JS reads another function's local
        }
        self.assertTrue(required <= set(ss.RULES))

    def test_docs_match_the_catalog(self):
        doc = (REPO / "docs" / "security_rules.md").read_text(encoding="utf-8")
        self.assertEqual(doc, ss.render_rules_markdown(),
                         "docs/security_rules.md is stale — run python3 backend/tools/render_security_rules.py")
        for rid, rule in ss.RULES.items():
            self.assertIn(f"## `{rid}`", doc)
            self.assertIn(rule["source_url"], doc)


class ManifestLineTest(unittest.TestCase):
    """A directive's line is the keyword's own line: the directive regex's
    `^\\s*` can start on the blank line before it (fixed 2026-11-09 — a
    `game 'gtav'` after a blank line was reported one line too low)."""

    def test_game_after_a_blank_line(self):
        m = ss.Manifest("fx_version 'cerulean'\n\ngame 'gtav'\n\n\nclient_script 'client.lua'\n")
        self.assertEqual(m.games, [("gtav", 3)])
        files = [{"name": "fxmanifest.lua", "content": m.content}, {"name": "client.lua", "content": "print(1)"}]
        hit = next(f for f in ss.scan(files, "Standalone") if f["rule"] == "manifest-game-invalid")
        self.assertEqual(hit["line"], 3)

    def test_first_line_and_indented(self):
        self.assertEqual(ss.Manifest("game 'gta5'\n").games, [("gta5", 1)])
        self.assertEqual(ss.Manifest("\n\n    games { 'gta5', 'rdr3' }\n").games, [("gta5", 3), ("rdr3", 3)])


class OwnExportTest(unittest.TestCase):
    """A resource's own exports and the globals it defines itself are not
    undeclared dependencies or missing imports (2026-11-09: es_extended calls
    exports['es_extended'] in its imports.lua, qbx_core provides 'qb-core',
    ox_lib assigns `lib` and uses it everywhere)."""
    M = "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'\nserver_script 'server.lua'\n"

    def ids(self, files, resource_name=None):
        return [f["rule"] for f in ss.manifest_findings(files, resource_name)]

    def test_own_names(self):
        files = [{"name": "fxmanifest.lua", "content": self.M + "name 'es_extended'\nprovide 'qb-core'\n"},
                 {"name": "client.lua", "content": "exports['es_extended']:getSharedObject()\nexports['qb-core']:GetCoreObject()\n"
                                                   "exports['my-shop']:Open()\nexports['qb-target']:AddBoxZone()\n"}]
        self.assertEqual(self.ids(files, "my-shop"), ["manifest-undeclared-dependency"])
        self.assertEqual(ss.Manifest(files[0]["content"]).provides, ["qb-core"])
        self.assertEqual(ss.own_names(ss.Manifest(files[0]["content"]), "My-Shop"), frozenset({"my-shop", "es_extended", "qb-core"}))

    def test_globals_the_resource_assigns(self):
        files = [{"name": "fxmanifest.lua", "content": self.M},
                 {"name": "server.lua", "content": "lib = setmetatable({}, {})\n_ENV.MySQL = {}\nMySQL.query('x')\n"},
                 {"name": "client.lua", "content": "lib.notify({})\n"}]
        self.assertEqual(self.ids(files), [])
        files[1]["content"] = "local lib = {}\n"
        self.assertEqual(self.ids(files), ["manifest-missing-import"])   # a local in another file defines nothing

    def test_analyse_skips_the_resource_name_it_is_given(self):
        files = [{"name": "fxmanifest.lua", "content": self.M},
                 {"name": "client.lua", "content": "exports['my-shop']:Open()\n"}]
        self.assertEqual([f["rule"] for f in ss.scan(files, "Standalone", "my-shop")], [])
        self.assertEqual([f["rule"] for f in ss.scan(files, "Standalone", "other")], ["manifest-undeclared-dependency"])


class FixtureTest(unittest.TestCase):
    def test_every_rule_has_a_fixture_pair(self):
        self.assertEqual(sorted(p.name for p in FIXTURES.iterdir() if p.is_dir()), sorted(ss.RULES))

    def test_vulnerable_triggers_and_safe_is_clean(self):
        for rule_dir in sorted(p for p in FIXTURES.iterdir() if p.is_dir()):
            meta = json.loads((rule_dir / "fixture.json").read_text())
            with self.subTest(rule_dir.name):
                if meta.get("requires") == "tree-sitter" and not js_ast.available():
                    self.skipTest("tree-sitter not installed")
                vulnerable = ss.scan(load_resource(str(rule_dir / "vulnerable")), meta["framework"])
                hits = [f for f in vulnerable if f["rule"] == rule_dir.name]
                self.assertTrue(hits, f"{rule_dir.name}: vulnerable fixture not detected")
                self.assertIn(meta["severity"], {f["severity"] for f in hits})
                for f in hits:
                    self.assertTrue(f["line"] is None or f["line"] >= 1)
                    self.assertTrue(f["fix"] and f["source"])

                safe = ss.scan(load_resource(str(rule_dir / "safe")), meta["framework"])
                self.assertFalse([f for f in safe if f["rule"] == rule_dir.name])
                self.assertFalse([f for f in safe if f["severity"] in ("critical", "high")],
                                 f"{rule_dir.name}: safe fixture has critical/high findings")


class AnalyserTest(unittest.TestCase):
    def test_amount_from_client_is_critical(self):
        files = resource("""RegisterNetEvent('a:pay', function(amount)
    local Player = QBCore.Functions.GetPlayer(source)
    Player.Functions.AddMoney('cash', amount)
end)""")
        self.assertIn(("client-trusted-value", "critical"), rules(files))

    def test_taint_survives_tonumber_and_local_copies(self):
        files = resource("""RegisterNetEvent('a:pay', function(raw)
    local src = source
    local amount = tonumber(raw)
    local final = amount * 2
    local Player = QBCore.Functions.GetPlayer(src)
    Player.Functions.AddMoney('cash', final)
end)""")
        self.assertIn(("client-trusted-value", "critical"), rules(files))

    def test_bounded_amount_is_downgraded_not_dropped(self):
        files = resource("""RegisterNetEvent('a:pay', function(amount)
    local Player = QBCore.Functions.GetPlayer(source)
    if amount < 1 or amount > 100 then return end
    Player.Functions.AddMoney('cash', amount)
end)""")
        self.assertIn(("client-trusted-value", "high"), rules(files))

    def test_price_looked_up_server_side_is_clean(self):
        files = resource("""local busy = {}
RegisterNetEvent('shop:buy', function(item, count)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    local entry = Config.Items[item]
    if not entry then return end
    if count < 1 or count > 10 then return end
    if not Player.Functions.RemoveMoney('cash', entry.price * count) then return end
    Player.Functions.AddItem(item, count)
end)""")
        self.assertEqual([r for r in rules(files) if r[1] in ("critical", "high")], [])

    def test_server_price_times_count_in_a_local_is_clean(self):
        # Every Qbox shop build on 2026-10-28 (Standard, Advanced, RPForge 2.0)
        # wrote the total into a local first, and got a critical "client-
        # supplied price" for it: a correction retry on every one.
        for lookup in ("findItem(name)", "Config.Items[name]"):
            with self.subTest(lookup=lookup):
                files = resource(f"""local function findItem(name)
    for i = 1, #Config.Items do
        if Config.Items[i].name == name then return Config.Items[i] end
    end
end
lib.callback.register('shop:buy', function(source, name, qty)
    local src = source
    if type(name) ~= 'string' or type(qty) ~= 'number' or qty % 1 ~= 0 or qty < 1 or qty > 10 then
        return false
    end
    local item = {lookup}
    if not item then return false end
    local player = exports.qbx_core:GetPlayer(src)
    if not player then return false end
    local total = item.price * qty
    if (player.PlayerData.money.cash or 0) < total then return false end
    if not exports.ox_inventory:CanCarryItem(src, item.name, qty) then return false end
    if not exports.qbx_core:RemoveMoney(src, 'cash', total, 'shop') then return false end
    exports.ox_inventory:AddItem(src, item.name, qty)
    return true
end)""")
                self.assertEqual([r for r in rules(files, "Qbox") if r[1] in ("critical", "high")], [])

    def test_source_as_a_number_is_still_the_caller(self):
        # The Qbox profile says to pass source as a number, so Qbox builds
        # write `local src = tonumber(source)`: the refund after a failed
        # AddItem had read as free money (an RPForge 2.0 build, 2026-10-28).
        for line in ("local src = tonumber(source)", "local src = math.floor(source)"):
            with self.subTest(line=line):
                files = resource(f"""lib.callback.register('shop:buy', function(source, name, qty)
    {line}
    if type(name) ~= 'string' or type(qty) ~= 'number' then return false end
    qty = math.floor(qty)
    if qty < 1 or qty > 10 then return false end
    local item = Config.Items[name]
    if not item then return false end
    local player = exports.qbx_core:GetPlayer(src)
    if not player then return false end
    local price = item.price * qty
    if (player.PlayerData.money.cash or 0) < price then return false end
    local paid = exports.qbx_core:RemoveMoney(src, 'cash', price, 'shop')
    if not paid then return false end
    local added = exports.ox_inventory:AddItem(src, item.name, qty)
    if not added then
        exports.qbx_core:AddMoney(src, 'cash', price, 'shop-refund')
        return false
    end
    return true
end)""")
                self.assertEqual([r for r in rules(files, "Qbox") if r[1] in ("critical", "high")], [])

    def test_client_price_in_a_local_stays_critical(self):
        for line in ("local total = tonumber(price)", "local total = price * 2",
                     "local total = math.floor(tonumber(price) or 0)"):
            with self.subTest(line=line):
                files = resource(f"""RegisterNetEvent('shop:buy', function(item, price)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if not Config.Items[item] then return end
    {line}
    if not Player.Functions.RemoveMoney('cash', total) then return end
    Player.Functions.AddItem(item, 1)
end)""")
                self.assertIn(("client-trusted-value", "critical"), rules(files))

    def test_selling_items_the_player_gave_up_is_clean(self):
        # Server-side price (an `and` lookup), bounded quantity, and the
        # removal's success checked before paying: a sale, not free money.
        files = resource("""RegisterNetEvent('fish:sell', function(item, amount)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    local price = type(item) == 'string' and Config.Prices[item]
    if not price then return end
    amount = math.floor(tonumber(amount) or 0)
    if amount < 1 or amount > 100 then return end
    if not Player.Functions.RemoveItem(item, amount) then return end
    local total = price * amount
    Player.Functions.AddMoney('cash', total, 'fish-sale')
end)""")
        self.assertNotIn("client-trusted-value", [r for r, _ in rules(files)])

    def test_refund_of_what_was_charged_is_clean(self):
        files = resource("""local function charge(Player, amount)
    return Player.Functions.RemoveMoney('cash', amount, 'shop')
end
RegisterNetEvent('shop:buy', function(index, count)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    local entry = type(index) == 'number' and Config.Shop[index]
    if not entry then return end
    if count < 1 or count > 10 then return end
    local total = entry.price * count
    if not charge(Player, total) then return end
    if not Player.Functions.AddItem(entry.item, count) then
        Player.Functions.AddMoney('cash', total, 'shop-refund')
    end
end)""")
        self.assertNotIn("client-trusted-value", [r for r, _ in rules(files)])

    def test_payouts_not_covered_by_a_checked_removal_stay_flagged(self):
        base = """RegisterNetEvent('fish:sell', function(item, amount)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    local price = Config.Prices[item]
    if not price then return end
    if amount < 1 or amount > 100 then return end
    %s
    Player.Functions.AddMoney('cash', price * amount, 'fish-sale')
end)"""
        cases = {
            # removes one item, pays for any quantity
            "fixed removal": "if not Player.Functions.RemoveItem(item, 1) then return end",
            # removal result ignored: pays even when the player had nothing
            "unchecked removal": "Player.Functions.RemoveItem(item, amount)",
            # count checked, nothing removed: the same stack sells again and again
            "count check only": ("local have = Player.Functions.GetItemByName(item)\n"
                                 "    if not have or have.amount < amount then return end"),
            # removal checked, but its result is thrown away before the test
            "result overwritten": ("local ok = Player.Functions.RemoveItem(item, amount)\n"
                                   "    ok = true\n    if not ok then return end"),
        }
        for name, middle in cases.items():
            self.assertIn(("client-trusted-value", "high"), rules(resource(base % middle)), name)

    def test_sink_inside_if_does_not_validate_its_own_argument(self):
        files = resource("""RegisterNetEvent('shop:buy', function(price)
    local Player = QBCore.Functions.GetPlayer(source)
    if Player.Functions.RemoveMoney('cash', price) then
        Player.Functions.AddItem('water', 1)
    end
end)""")
        self.assertIn(("client-trusted-value", "critical"), rules(files))

    def test_cooldown_inside_a_local_helper_counts(self):
        files = resource("""local Cooldowns = {}
local function canAct(src, ms)
    local last = Cooldowns[src] or 0
    if GetGameTimer() - last < ms then return false end
    Cooldowns[src] = GetGameTimer()
    return true
end
RegisterNetEvent('job:pay', function()
    local src = source
    if not canAct(src, 5000) then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Spot) > 5.0 then return end
    local Player = QBCore.Functions.GetPlayer(src)
    Player.Functions.AddMoney('cash', Config.Pay)
end)""", config="Config = { Spot = vector3(1, 2, 3), Pay = 10 }")
        self.assertNotIn("reward-no-distance-or-cooldown", [r[0] for r in rules(files)])

    def test_payout_inside_a_helper_is_attributed_to_the_handler(self):
        files = resource("""local function pay(src, amount)
    local Player = QBCore.Functions.GetPlayer(src)
    Player.Functions.AddMoney('cash', amount)
end
RegisterNetEvent('job:pay', function(amount)
    pay(source, amount)
end)""")
        self.assertIn(("client-trusted-value", "critical"), rules(files))

    def test_state_read_through_a_local_alias_is_a_gate(self):
        files = resource("""local Shifts = {}
RegisterNetEvent('job:start', function() Shifts[source] = { done = false } end)
RegisterNetEvent('job:finish', function()
    local src = source
    local shift = Shifts[src]
    if not shift or shift.done then return end
    shift.done = true
    if #(GetEntityCoords(GetPlayerPed(src)) - Config.Spot) > 5.0 then return end
    local Player = QBCore.Functions.GetPlayer(src)
    Player.Functions.AddMoney('cash', Config.Pay)
end)""", config="Config = { Spot = vector3(1, 2, 3), Pay = 10 }")
        self.assertNotIn("reward-no-distance-or-cooldown", [r[0] for r in rules(files)])

    def test_role_check_does_not_authorise_choosing_your_own_pay(self):
        files = resource("""RegisterNetEvent('trucker:pay', function(amount)
    local Player = QBCore.Functions.GetPlayer(source)
    if Player.PlayerData.job.name ~= 'trucker' then return end
    Player.Functions.AddMoney('cash', amount)
end)""")
        self.assertIn(("client-trusted-value", "critical"), rules(files))

    def test_role_check_authorises_acting_on_another_player(self):
        files = resource("""RegisterNetEvent('police:fine', function(target, amount)
    local src = source
    local officer = QBCore.Functions.GetPlayer(src)
    if not officer or officer.PlayerData.job.name ~= 'police' then return end
    local T = QBCore.Functions.GetPlayer(target)
    if not T then return end
    T.Functions.RemoveMoney('bank', amount, 'fine')
end)""")
        self.assertEqual([r for r in rules(files) if r[1] in ("critical", "high")], [])

    def test_player_name_in_execute_command_is_high(self):
        files = resource("""RegisterNetEvent('x:y', function()
    ExecuteCommand('kick ' .. GetPlayerName(source))
end)""")
        self.assertIn(("exec-command-injection", "high"), rules(files))

    def test_sql_concat_without_client_input_is_high(self):
        files = resource("""local function load(cid)
    return MySQL.query.await('SELECT * FROM t WHERE cid = ' .. cid)
end""")
        self.assertIn(("sql-string-concat", "high"), rules(files))

    def test_sql_config_table_name_is_not_flagged(self):
        files = resource("""local function load(cid)
    return MySQL.query.await('SELECT * FROM ' .. Config.Table .. ' WHERE cid = ?', { cid })
end""")
        self.assertNotIn("sql-string-concat", [r[0] for r in rules(files)])

    def test_sql_constant_derived_from_config_is_not_flagged(self):
        # A generated qb-inventory replacement (2026-10-08): a column name from
        # Config, checked and defaulted once at the top — twice reported high.
        files = resource("""local COLUMN = (type(Config.InventoryColumn) == 'string' and Config.InventoryColumn:match('^[%w_]+$')) and Config.InventoryColumn or 'inventory'
local TABLE = Config.StashTable or 'stashes'
local function flush(cid, items)
    MySQL.prepare(('UPDATE players SET %s = ? WHERE citizenid = ?'):format(COLUMN), { json.encode(items), cid })
end
local function load(cid)
    return MySQL.single.await(('SELECT %s AS inv FROM players WHERE citizenid = ?'):format(COLUMN), { cid })
end
local function stash(id)
    return MySQL.single.await('SELECT * FROM ' .. TABLE .. ' WHERE id = ?', { id })
end
local function inline(id)
    return MySQL.single.await('SELECT * FROM ' .. (Config.StashTable or 'stashes') .. ' WHERE id = ?', { id })
end""")
        self.assertNotIn("sql-string-concat", [r[0] for r in rules(files)])

    def test_sql_name_that_is_not_a_server_constant_is_flagged(self):
        for label, server in (
            ("reassigned", """local TABLE = 'stashes'
RegisterNetEvent('x:table', function(name) TABLE = name end)
local function load(id) return MySQL.single.await('SELECT * FROM ' .. TABLE .. ' WHERE id = ?', { id }) end"""),
            ("shadowed by a parameter", """local COLUMN = 'inventory'
RegisterNetEvent('x:load', function(COLUMN)
    MySQL.single.await(('SELECT %s FROM players WHERE citizenid = ?'):format(COLUMN), { 'a' })
end)"""),
            ("from a call", """local who = GetPlayerName(1)
local function load() return MySQL.single.await("SELECT * FROM players WHERE name = '" .. who .. "'") end"""),
        ):
            with self.subTest(label):
                self.assertIn("sql-string-concat", [r[0] for r in rules(resource(server))])

    def test_sql_placeholders_are_clean(self):
        files = resource("""RegisterNetEvent('x:y', function(title)
    MySQL.query('SELECT * FROM t WHERE title = ?', { title })
end)""")
        self.assertNotIn("sql-string-concat", [r[0] for r in rules(files)])

    def test_require_without_ox_lib_is_low(self):
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\nserver_script 'server.lua'"},
                 {"name": "server.lua", "content": "local util = require('util')"}]
        self.assertIn(("sandbox-restricted-library", "low"), rules(files, "Standalone"))

    def test_own_resource_name_literal_is_allowed_for_save(self):
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\nname 'myres'\nserver_script 'server.lua'"},
                 {"name": "server.lua", "content": "SaveResourceFile('myres', 'data.json', '{}', -1)"}]
        self.assertNotIn("save-resource-file-outside", [f["rule"] for f in ss.scan(files, "Standalone", "myres")])

    def test_framework_mismatch_and_bridge(self):
        esx_in_qb = resource("local ESX = exports['es_extended']:getSharedObject()")
        self.assertIn(("framework-wrong-export", "high"), rules(esx_in_qb, "QBCore"))
        bridged = resource("if GetResourceState('es_extended') == 'started' then\n"
                           "  local ESX = exports['es_extended']:getSharedObject()\nend")
        self.assertNotIn("framework-wrong-export", [r[0] for r in rules(bridged, "QBCore")])
        qb_in_qbox = resource("-- uses the qbx_core qb-core bridge")
        self.assertNotIn("framework-wrong-export", [r[0] for r in rules(qb_in_qbox, "Qbox")])

    def test_framework_mismatch_reads_an_esx_resource(self):
        # Shown in the README, RPFORGE_FIX.md and the verification panel.
        qb_in_esx = resource("local QBCore = exports['qb-core']:GetCoreObject()")
        found = [f for f in ss.scan(qb_in_esx, "ESX") if f["rule"] == "framework-wrong-export"]
        self.assertEqual([f["message"] for f in found], ["QBCore API used in an ESX resource."])
        esx_in_qb = resource("local ESX = exports['es_extended']:getSharedObject()")
        found = [f for f in ss.scan(esx_in_qb, "QBCore") if f["rule"] == "framework-wrong-export"]
        self.assertEqual([f["message"] for f in found], ["ESX API used in a QBCore resource."])

    def test_nui_html_cases(self):
        cases = {
            "el.innerHTML = `<span>${data.name}</span>`;": True,
            "el.innerHTML = '<b>' + msg + '</b>';": True,
            "el.innerHTML = '<b>' + escapeHtml(msg) + '</b>';": False,
            "box.innerHTML = rows.map((r, i) => `<li style=\"--i:${i}\">${esc(r.title)}</li>`).join('');": False,
            "el.innerHTML = `${ok ? data.msg : ''}`;": True,
            "el.innerHTML = `${v.stolen ? ' <b>STOLEN</b>' : ''}`;": False,
            "$('#list').append(`<li>${item.label}</li>`);": True,
            "li.append(who, document.createTextNode(': ' + data.text));": False,
            "el.textContent = data.name;": False,
        }
        for src, flagged in cases.items():
            with self.subTest(src):
                found = [f for f in ss.scan([{"name": "html/script.js", "content": src}])
                         if f["rule"] == "nui-html-injection"]
                self.assertEqual(bool(found), flagged)

    def test_runtime_detected_integrations_are_not_undeclared_dependencies(self):
        # qb-gopostal hard-depended on darktrovx's `interact`; the server did
        # not have it and FiveM refused to start the resource. An integration
        # the code detects with GetResourceState first must stay out of
        # dependencies, so the scanner must not ask for it.
        def undeclared(client):
            return [f["message"] for f in ss.scan(resource("print('ok')", client=client))
                    if f["rule"] == "manifest-undeclared-dependency"]
        self.assertEqual(undeclared("""if GetResourceState('ox_target') == 'started' then
    exports.ox_target:addSphereZone({ coords = vec3(0, 0, 0), radius = 1.5 })
end"""), [])
        self.assertEqual(undeclared("""local function started(name) return GetResourceState(name) == 'started' end
if started('qb-target') then exports['qb-target']:AddCircleZone('depot', vector3(0, 0, 0), 1.5, {}) end"""), [])
        self.assertEqual(undeclared("exports.interact:AddInteraction({ coords = vec3(0, 0, 0) })"),
                         ["exports['interact'] is used but 'interact' is not in dependencies."])
        # Checking one resource does not excuse another.
        self.assertEqual(len(undeclared("""if GetResourceState('ox_target') == 'started' then
    exports.ox_target:addSphereZone({})
end
exports.interact:AddInteraction({})""")), 1)

    def test_funcref_type_checks(self):
        esx = "local ESX = exports['es_extended']:getSharedObject()\n"
        cases = {   # client source -> reported
            "framework global": ("if type(ESX.GetPlayerData) == 'function' then end", True),
            "export result": (esx + "if type(ESX.GetPlayerData) ~= 'function' then return end", True),
            "qb-core object": ("local QBCore = exports['qb-core']:GetCoreObject()\n"
                               "if type(QBCore.Functions.GetPlayerData) == 'function' then end", True),
            "pcall over the export + copy": ("local ok, obj = pcall(function() return "
                                             "exports['es_extended']:getSharedObject() end)\nlocal core = obj\n"
                                             "if type(core.TriggerServerCallback) == 'function' then end", True),
            "shared-object event callback": ("local core\nTriggerEvent('esx:getSharedObject', function(o) core = o end)\n"
                                             "if type(core.GetPlayerData) == 'function' then end", True),
            "any export result": ("local inv = exports.ox_inventory:GetInventory(1)\n"
                                  "if type(inv.addItem) == \"function\" then end", True),
            "also accepts a table": ("local t = type(ESX.GetPlayerData)\n"
                                     "if type(ESX.GetPlayerData) == 'function' or type(ESX.GetPlayerData) == 'table'"
                                     " then end", False),
            "compared with table only": (esx + "if type(ESX.PlayerData) == 'table' then end", False),
            "exports proxy is a real function": ("if type(exports.ox_inventory.Search) == 'function' then end", False),
            "resource builds its own ESX": ("ESX = {}\nfunction ESX.Helper() end\n"
                                            "if type(ESX.Helper) == 'function' then end", False),
            "local value": ("local helpers = { run = function() end }\n"
                            "if type(helpers.run) == 'function' then end", False),
            "parameter of unknown origin": ("local function call(obj) if type(obj.run) == 'function' then "
                                            "obj.run() end end", False),
        }
        for name, (src, reported) in cases.items():
            with self.subTest(name):
                files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\n"
                                                                "client_script 'client.lua'\n"},
                         {"name": "client.lua", "content": src}]
                found = [f for f in ss.scan(files, "ESX") if f["rule"] == "framework-funcref-type-check"]
                self.assertEqual(bool(found), reported, found)
                if reported:
                    self.assertEqual(found[0]["severity"], "high")
                    self.assertEqual(found[0]["stage"], "manifest")

    def test_funcref_aliases_and_conditions(self):
        """fn-funcref-alias / fp-funcref-or-chain: a local alias of the member
        or of its type() is the same check; another leaf that accepts a funcref
        of the same expression makes it fine; another leaf that decides the
        condition makes it medium (the guarded code can run)."""
        esx = "local ESX = exports['es_extended']:getSharedObject()\n"
        cases = {   # client source -> severity reported (None: not reported)
            "alias of the member": (esx + "local function getJob()\n  local getData = ESX.GetPlayerData\n"
                                    "  if type(getData) ~= 'function' then return nil end\n  return getData().job\nend",
                                    "high"),
            "alias of type()": (esx + "local t = type(ESX.GetPlayerData)\nif t ~= 'function' then return end", "high"),
            "or with a nil test decides": (esx + "if not ESX or type(ESX.GetPlayerData) ~= 'function' then return end",
                                           "high"),
            "and with a truthiness test": (esx + "if ESX.GetPlayerData and type(ESX.GetPlayerData) == 'function' "
                                           "then end", "high"),
            "IsFunctionReference through the alias": (esx + "local fn = ESX.GetPlayerData\n"
                                                      "if ESX.IsFunctionReference(fn) or "
                                                      "type(ESX.GetPlayerData) == 'function' then return fn() end", None),
            "getmetatable": (esx + "if type(ESX.GetPlayerData) == 'function' or "
                             "getmetatable(ESX.GetPlayerData) then end", None),
            "the member itself": (esx + "if type(ESX.GetPlayerData) == 'function' or ESX.GetPlayerData then end",
                                  None),
            "another leaf decides": (esx + "if type(ESX.GetPlayerData) == 'function' or ESX.PlayerData then end",
                                     "medium"),
            "alias bound twice is not followed": (esx + "local f = ESX.GetPlayerData\nf = function() end\n"
                                                  "if type(f) == 'function' then end", None),
            # recheck P2: the callable idiom lets a funcref through (~= 'table' is false for it).
            "and-chain with ~= 'table'": (esx + "local function get()\n  if type(ESX.GetPlayerData) ~= 'function' and "
                                          "type(ESX.GetPlayerData) ~= 'table' then return nil end\n"
                                          "  return ESX.GetPlayerData()\nend", None),
            "and-chain with ~= 'nil' still decides": (esx + "if type(ESX.GetPlayerData) == 'function' and "
                                                      "type(ESX.GetPlayerData) == 'nil' then end", "high"),
        }
        for name, (src, severity) in cases.items():
            with self.subTest(name):
                files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\n"
                                                                "client_script 'client.lua'\n"},
                         {"name": "client.lua", "content": src}]
                found = [f for f in ss.scan(files, "ESX") if f["rule"] == "framework-funcref-type-check"]
                self.assertEqual([f["severity"] for f in found], [severity] if severity else [], found)
                if severity == "medium":
                    self.assertIn("only the rest of this condition decides", found[0]["message"])
                    self.assertNotIn("never runs", found[0]["message"])
        # The message quotes the line as written and says what an alias stands for.
        for src, shown in ((esx + "local getData = ESX.GetPlayerData\nif type(getData) ~= 'function' then return end",
                            "type(getData) ~= 'function' (getData = ESX.GetPlayerData) is always true"),
                           (esx + "local t = type(ESX.GetPlayerData)\nif t ~= 'function' then return end",
                            "t ~= 'function' (t = type(ESX.GetPlayerData)) is always true"),
                           (esx + "if type(ESX.GetPlayerData) == 'function' then end",
                            "type(ESX.GetPlayerData) == 'function' is always false")):
            with self.subTest(shown):
                files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\n"
                                                                "client_script 'client.lua'\n"},
                         {"name": "client.lua", "content": src}]
                found = [f for f in ss.scan(files, "ESX") if f["rule"] == "framework-funcref-type-check"]
                self.assertTrue(found[0]["message"].startswith(shown), found[0]["message"])

    def test_deep_or_chains_do_not_recurse(self):
        """analyzer-exceptions-escape-verify: and/or chains of any length."""
        terms = " or ".join(f"v{i}" for i in range(3000))
        src = ("local ESX = exports['es_extended']:getSharedObject()\nlocal z = " + terms +
               "\nif type(z.a) == 'function' then end\nSendNUIMessage(" +
               " or ".join("{type='a%d'}" % i for i in range(3000)) + ")\n")
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\n"
                                                        "ui_page 'html/index.html'\nclient_script 'client.lua'\n"},
                 {"name": "client.lua", "content": src},
                 {"name": "html/index.html", "content": "<script src=\"s.js\"></script>"},
                 {"name": "html/s.js", "content": "window.addEventListener('message', (e) => {});"}]
        result = ss.analyse(files, "ESX")
        self.assertNotIn("internal analyser error", result["nui"]["note"])

    def test_analyser_failures_never_escape(self):
        """analyzer-exceptions-escape-verify: an exception in the NUI or
        funcref analysers skips them with a note; the other rules still run."""
        files = resource("RegisterNetEvent('shop:buy', function(amount)\n"
                         "    local Player = QBCore.Functions.GetPlayer(source)\n"
                         "    Player.Functions.AddMoney('cash', amount)\nend)")
        files[0]["content"] += "ui_page 'html/index.html'\n"
        with mock.patch.object(ss.nui_contract, "findings", side_effect=RuntimeError("boom")), \
                mock.patch.object(ss, "_funcref_findings", side_effect=RecursionError("deep")):
            with self.assertLogs("security_scan", level="ERROR"):
                result = ss.analyse(files, "QBCore")
        self.assertEqual(result["nui"]["status"], "skipped")
        self.assertIn("internal analyser error", result["nui"]["note"])
        self.assertIn("client-trusted-value", [f["rule"] for f in result["findings"]])

    def test_unparseable_file_is_reported_not_crashed(self):
        files = resource("RegisterNetEvent('a', function() if x then end")
        result = ss.analyse(files, "QBCore")
        self.assertEqual([p["file"] for p in result["parse_failures"]], ["server.lua"])


class CrossFileHelperTest(unittest.TestCase):
    """A handler in one server file calling a global function another server
    file defines (a bridge of money wrappers: AddMoneyFunction(source,
    account, amount) in core/server-core.lua). Until 2026-11-10 only helpers
    of the handler's own file were read, so a client-chosen payout through
    such a wrapper reported nothing (docs/script-pack-study.md)."""

    BRIDGE = """local QBCore = exports['qb-core']:GetCoreObject()
function AddMoneyFunction(source, account, amount)
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player then return end
    Player.Functions.AddMoney(account, amount)
end

function IsAtCounter(src)
    return #(GetEntityCoords(GetPlayerPed(src)) - Config.Counter) < 5.0
end

local Cooldowns = {}
function CanCollect(src)
    if GetGameTimer() - (Cooldowns[src] or 0) < 60000 then return false end
    Cooldowns[src] = GetGameTimer()
    return true
end

local function secret(src, amount)
    local Player = QBCore.Functions.GetPlayer(src)
    Player.Functions.AddMoney('cash', amount)
end
"""

    def files(self, server, bridge=None, bridge_role="server"):
        files = resource(server, config="Config = { Counter = vector3(1, 2, 3), Pay = 50 }",
                         extra=[{"name": "core/bridge.lua", "content": self.BRIDGE if bridge is None else bridge}])
        entry = "'core/bridge.lua', 'server.lua'"
        manifest = MANIFEST.replace("'server.lua'", entry) if bridge_role == "server" else \
            MANIFEST.replace("client_scripts { 'client.lua' }", "client_scripts { 'core/bridge.lua', 'client.lua' }")
        files[0] = {"name": "fxmanifest.lua", "content": manifest}
        return files

    def test_a_payout_through_another_files_wrapper_is_the_handlers(self):
        files = self.files("""RegisterNetEvent('prison:server:pay', function(data)
    AddMoneyFunction(source, data.account, data.amount)
end)""")
        found = ss.scan(files, "QBCore")
        self.assertIn(("client-trusted-value", "critical"), [(f["rule"], f["severity"]) for f in found])
        hit = next(f for f in found if f["rule"] == "client-trusted-value")
        self.assertEqual(hit["file"], "server.lua")

    def test_guards_in_another_files_helpers_count_when_tested(self):
        files = self.files("""RegisterNetEvent('job:server:collect', function()
    local src = source
    if not IsAtCounter(src) then return end
    if not CanCollect(src) then return end
    AddMoneyFunction(src, 'cash', Config.Pay)
end)""")
        self.assertEqual([f for f in ss.scan(files, "QBCore") if f["severity"] in ("critical", "high", "medium")], [])
        unguarded = self.files("""RegisterNetEvent('job:server:collect', function()
    AddMoneyFunction(source, 'cash', Config.Pay)
end)""")
        self.assertIn(("reward-no-distance-or-cooldown", "high"), rules(unguarded))

    def test_a_local_function_stays_in_its_file(self):
        # `secret` is local to the bridge: the handler's `secret` is another (undefined) name.
        files = self.files("""RegisterNetEvent('x:server:pay', function(amount)
    secret(source, amount)
end)""")
        self.assertNotIn("client-trusted-value", [r[0] for r in rules(files)])

    def test_a_client_files_globals_are_not_the_servers(self):
        files = self.files("""RegisterNetEvent('x:server:pay', function(data)
    AddMoneyFunction(source, data.account, data.amount)
end)""", bridge_role="client")
        self.assertNotIn("client-trusted-value", [r[0] for r in rules(files)])

    def test_the_handlers_own_file_wins(self):
        # The same name defined in the handler's file is the one that runs there.
        files = self.files("""local function AddMoneyFunction(src, account, amount)
    print(('would pay %s'):format(tostring(amount)))
end
RegisterNetEvent('x:server:pay', function(data)
    AddMoneyFunction(source, data.account, data.amount)
end)""")
        self.assertNotIn("client-trusted-value", [r[0] for r in rules(files)])


class PlayerActionTest(unittest.TestCase):
    """player-action-without-caller-check: a net event that moves, freezes,
    strips, cuffs, jails or revives the player the client named, with no
    check on the caller at all. Read off an admin report tool whose bring,
    freeze and revive asked nothing of the sender, and two job resources
    whose custody and medical events were plain relays
    (docs/script-pack-study.md). Any guard silences it."""
    RULE = "player-action-without-caller-check"

    def hits(self, server, **kw):
        return [f for f in ss.scan(resource(server, **kw), "QBCore") if f["rule"] == self.RULE]

    def test_a_custody_action_relayed_to_the_named_player(self):
        hits = self.hits("""RegisterNetEvent('police:server:cuff', function(target)
    TriggerClientEvent('police:client:getCuffed', target, source)
end)""")
        self.assertEqual([(f["severity"], f["line"]) for f in hits], [("high", 3)])
        self.assertIn("'police:server:cuff'", hits[0]["message"])
        for event in ("ambulance:client:revive", "ambulance:client:RevivePlayer", "admin:client:freezePlayer",
                      "prison:client:jailed", "police:client:drag", "police:client:escort_player",
                      "admin:client:Teleport", "admin:client:kill", "hospital:client:HealPlayer"):
            with self.subTest(event):
                self.assertTrue(self.hits("RegisterNetEvent('x:server:do', function(id)\n"
                                          f"    TriggerClientEvent('{event}', id)\nend)"))

    def test_the_named_players_ped_moved_or_frozen(self):
        self.assertTrue(self.hits("""RegisterNetEvent('reports:server:bring', function(playerId)
    local c = GetEntityCoords(GetPlayerPed(source))
    SetEntityCoords(GetPlayerPed(playerId), c.x, c.y, c.z)
end)"""))
        self.assertTrue(self.hits("""RegisterNetEvent('reports:server:freeze', function(playerId)
    local ped = GetPlayerPed(playerId)
    FreezeEntityPosition(ped, true)
end)"""))
        self.assertTrue(self.hits("""QBCore.Functions.CreateCallback('admin:server:kick', function(source, cb, id, reason)
    DropPlayer(id, reason)
    cb(true)
end)"""))
        self.assertTrue(self.hits("""RegisterNetEvent('x:server:bucket', function(id, bucket)
    SetPlayerRoutingBucket(tonumber(id), 5)
end)"""))

    def test_a_vehicle_or_object_the_client_named_is_not_a_player(self):
        # qb-mechanicjob's spray booth freezes the car, qbx_police's object
        # spawner the prop: entity natives count only on a ped got from
        # GetPlayerPed(<client id>).
        self.assertEqual(self.hits("""RegisterNetEvent('mechanic:server:spray', function(netId, color)
    local vehicle = NetworkGetEntityFromNetworkId(netId)
    FreezeEntityPosition(vehicle, true)
    SetEntityCoords(vehicle, 0.0, 0.0, 0.0)
end)
local function spawnObject(model, coords)
    local object = CreateObject(model, coords.x, coords.y, coords.z, true, true, false)
    FreezeEntityPosition(object, true)
end
RegisterNetEvent('police:server:spawnObject', function(model, coords)
    spawnObject(model, coords)
end)"""), [])
        # the ped handed to a helper is still the named player's
        self.assertTrue(self.hits("""local function hold(ped)
    FreezeEntityPosition(ped, true)
end
RegisterNetEvent('reports:server:freeze', function(playerId)
    hold(GetPlayerPed(playerId))
end)"""))

    def test_the_named_players_inventory_cleared(self):
        self.assertTrue(self.hits("""RegisterNetEvent('jail:server:strip', function(target)
    exports.ox_inventory:ClearInventory(target)
end)"""))
        self.assertTrue(self.hits("""RegisterNetEvent('jail:server:strip', function(target)
    local Target = QBCore.Functions.GetPlayer(target)
    if not Target then return end
    Target.Functions.ClearInventory()
end)"""))

    def test_any_check_on_the_caller_silences_it(self):
        guarded = {
            "job": """RegisterNetEvent('police:server:cuff', function(target)
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player or Player.PlayerData.job.name ~= 'police' then return end
    TriggerClientEvent('police:client:getCuffed', target, source)
end)""",
            "ace": """RegisterNetEvent('reports:server:bring', function(playerId)
    if not IsPlayerAceAllowed(source, 'reports.staff') then return end
    local c = GetEntityCoords(GetPlayerPed(source))
    SetEntityCoords(GetPlayerPed(playerId), c.x, c.y, c.z)
end)""",
            "distance": """RegisterNetEvent('carry:server:start', function(target)
    local src = source
    if #(GetEntityCoords(GetPlayerPed(src)) - GetEntityCoords(GetPlayerPed(target))) > 3.0 then return end
    TriggerClientEvent('carry:client:drag', target, src)
end)""",
            "item": """RegisterNetEvent('ambulance:server:revive', function(target)
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player or not Player.Functions.RemoveItem('medkit', 1) then return end
    TriggerClientEvent('ambulance:client:revive', target)
end)""",
            "state": """local Dead = {}
RegisterNetEvent('x:server:markDead', function() Dead[source] = true end)
RegisterNetEvent('ambulance:server:revive', function(target)
    if not Dead[target] then return end
    Dead[target] = nil
    TriggerClientEvent('ambulance:client:revive', target)
end)""",
            "helper": """local function isStaff(src)
    return IsPlayerAceAllowed(src, 'reports.staff')
end
RegisterNetEvent('reports:server:freeze', function(playerId)
    if not isStaff(source) then return end
    FreezeEntityPosition(GetPlayerPed(playerId), true)
end)""",
        }
        for name, server in guarded.items():
            with self.subTest(name):
                self.assertEqual(self.hits(server), [])

    def test_acting_on_the_caller_is_not_reported(self):
        self.assertEqual(self.hits("""RegisterNetEvent('hospital:server:respawn', function()
    local src = source
    SetEntityCoords(GetPlayerPed(src), Config.Hospital.x, Config.Hospital.y, Config.Hospital.z)
    TriggerClientEvent('hospital:client:revive', src)
end)""", config="Config = { Hospital = vector3(1, 2, 3) }"), [])

    def test_ordinary_relays_and_broadcasts_are_not_reported(self):
        self.assertEqual(self.hits("""RegisterNetEvent('phone:server:send', function(target, text)
    TriggerClientEvent('phone:client:receive', target, source, text)
end)
RegisterNetEvent('trade:server:offer', function(target)
    TriggerClientEvent('trade:client:request', target, source)
    TriggerClientEvent('QBCore:Notify', target, 'Trade request', 'primary')
end)
RegisterNetEvent('zone:server:lock', function(coords)
    TriggerClientEvent('zone:client:freeze', -1, coords)
end)"""), [])

    def test_event_names_are_read_by_word(self):
        for event in ("x:client:bankUpdate", "x:client:skillUp", "x:client:healthBar", "x:client:urbanBanner",
                      "x:client:dragonSpawn", "x:client:jailbreakAlarm", "x:client:freezerDoor", "x:client:kicker",
                      "revive:client:openMenu"):
            with self.subTest(event):
                self.assertEqual(self.hits("RegisterNetEvent('x:server:do', function(id)\n"
                                           f"    TriggerClientEvent('{event}', id)\nend)"), [])

    def test_one_finding_a_handler_and_none_for_a_restricted_command(self):
        hits = self.hits("""RegisterNetEvent('reports:server:act', function(playerId)
    FreezeEntityPosition(GetPlayerPed(playerId), true)
    TriggerClientEvent('reports:client:revive', playerId)
end)""")
        self.assertEqual(len(hits), 1)
        self.assertEqual(self.hits("""RegisterCommand('bring', function(source, args)
    local c = GetEntityCoords(GetPlayerPed(source))
    SetEntityCoords(GetPlayerPed(tonumber(args[1])), c.x, c.y, c.z)
end, true)"""), [])


class RepoResourcesTest(unittest.TestCase):
    """RP Forge's own reviewed generations must not produce critical/high
    findings — the false-positive budget for the rules."""

    def test_no_critical_or_high_on_reviewed_resources(self):
        roots = ["generated/rpf_bankheist", "generated/rpf_bankheist_esx", "generated/rpf_hud",
                 "generated/rpf_mdt", "docs/delivery-audit/original", "docs/hud-audit/original",
                 "docs/locker-audit/original",
                 "docs/locker-audit/rp_personal_locker", "docs/repair-audit/original",
                 "docs/repair-audit/rp_repair_station", "companion/rpforge_deploy"]
        for root in roots:
            with self.subTest(root):
                findings = ss.scan(load_resource(str(REPO / root)))
                self.assertEqual([(f["rule"], f["file"], f["line"]) for f in findings
                                  if f["severity"] in ("critical", "high")], [])


class MoneyMovementTest(unittest.TestCase):
    """Players moving their own money or items are not client-chosen prices,
    and gifts of what the caller paid for need no permission. Run over 162
    official QBCore/Qbox/ESX resources (2026-10-05), the analyser called
    qb-banking's withdraw/deposit, esx_policejob's isPolice()-gated
    confiscation and qbx_vehiclesales' sell-back critical; the flagged cases
    below are the exploits those same shapes must still catch."""

    RULES = {"client-trusted-value", "net-event-client-chosen-player", "command-no-permission",
             "reward-no-distance-or-cooldown", "purchase-without-balance-check"}

    def serious(self, server, framework="QBCore"):
        return sorted({r for r, sev in rules(resource(server), framework)
                       if sev in ("critical", "high") and r in self.RULES})

    CLEAN = {
        "give cash after a balance check": """RegisterNetEvent('a:give', function(targetId, amount)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    local Target = QBCore.Functions.GetPlayer(tonumber(targetId))
    amount = tonumber(amount)
    if not Player or not Target or not amount or amount <= 0 then return end
    if Player.PlayerData.money.cash < amount then return end
    Player.Functions.RemoveMoney('cash', amount, 'give-cash')
    Target.Functions.AddMoney('cash', amount, 'give-cash')
end)""",
        "esx transfer: balance read first, removal reports nothing": """RegisterNetEvent('a:transfer', function(targetId, amount)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    local xTarget = ESX.GetPlayerFromId(tonumber(targetId))
    amount = math.floor(tonumber(amount) or 0)
    if not xPlayer or not xTarget or amount <= 0 then return end
    if xPlayer.getAccount('bank').money < amount then return end
    xPlayer.removeAccountMoney('bank', amount, 'transfer')
    xTarget.addAccountMoney('bank', amount, 'transfer')
end)""",
        "withdraw own bank money": """QBCore.Functions.CreateCallback('a:withdraw', function(source, cb, amount)
    local Player = QBCore.Functions.GetPlayer(source)
    amount = tonumber(amount)
    if not Player or not amount or amount <= 0 then return cb(false) end
    if Player.PlayerData.money.bank < amount then return cb(false) end
    if not Player.Functions.RemoveMoney('bank', amount, 'withdraw') then return cb(false) end
    Player.Functions.AddMoney('cash', amount, 'withdraw')
    cb(true)
end)""",
        "boss deposits into the society account": """RegisterNetEvent('a:deposit', function(amount)
    local Player = QBCore.Functions.GetPlayer(source)
    amount = tonumber(amount)
    if not Player or not amount or amount <= 0 then return end
    if not Player.PlayerData.job.isboss then return end
    if not Player.Functions.RemoveMoney('cash', amount, 'society') then return end
    exports['qb-banking']:AddMoney(Player.PlayerData.job.name, amount, 'deposit')
end)""",
        "boss withdraws from the society account": """RegisterNetEvent('a:withdraw', function(amount)
    local Player = QBCore.Functions.GetPlayer(source)
    amount = tonumber(amount)
    if not Player or not amount or amount <= 0 then return end
    if not Player.PlayerData.job.isboss then return end
    if not exports['qb-banking']:RemoveMoney(Player.PlayerData.job.name, amount, 'withdraw') then return end
    Player.Functions.AddMoney('cash', amount, 'society-withdraw')
end)""",
        "esx give item after a count check": """RegisterNetEvent('a:giveItem', function(targetId, item, count)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    local xTarget = ESX.GetPlayerFromId(tonumber(targetId))
    count = math.floor(tonumber(count) or 0)
    if not xPlayer or not xTarget or count <= 0 then return end
    local inv = xPlayer.getInventoryItem(item)
    if not inv or inv.count < count then return end
    if not xTarget.canCarryItem(item, count) then return end
    xPlayer.removeInventoryItem(item, count)
    xTarget.addInventoryItem(item, count)
end)""",
        "ox_inventory gift via exports": """RegisterNetEvent('a:give', function(targetId, item, count)
    local src = source
    local target = exports.qbx_core:GetPlayer(tonumber(targetId))
    count = math.floor(tonumber(count) or 0)
    if not target or count <= 0 then return end
    if exports.ox_inventory:GetItemCount(src, item) < count then return end
    exports.ox_inventory:RemoveItem(src, item, count)
    exports.ox_inventory:AddItem(target.PlayerData.source, item, count)
end)""",
        "price from a local lookup helper": """local function getPrice(item)
    local entry = Config.Items[item]
    return entry and entry.price
end
RegisterNetEvent('a:buy', function(item, amount)
    local Player = QBCore.Functions.GetPlayer(source)
    amount = tonumber(amount)
    if not Player or not amount or amount < 1 or amount > 10 then return end
    local price = getPrice(item)
    if not price then return end
    if not Player.Functions.RemoveMoney('cash', price * amount, 'shop') then return end
    Player.Functions.AddItem(item, amount)
end)""",
        "player from a local helper": """local function getPlayer(src)
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return nil end
    return Player
end
RegisterNetEvent('a:withdraw', function(amount)
    local src = source
    local Player = getPlayer(src)
    amount = tonumber(amount)
    if not Player or not amount or amount <= 0 then return end
    if Player.PlayerData.money.bank < amount then return end
    Player.Functions.RemoveMoney('bank', amount, 'withdraw')
    Player.Functions.AddMoney('cash', amount, 'withdraw')
end)""",
        "price from a database row looked up by id": """RegisterNetEvent('a:buyProperty', function(propertyId)
    local src = source
    local player = exports.qbx_core:GetPlayer(src)
    if not player then return end
    local property = MySQL.single.await('SELECT owner, price FROM properties WHERE id = ?', { propertyId })
    if not property or property.owner then return end
    if player.PlayerData.money.bank < property.price then return end
    if not exports.qbx_core:RemoveMoney(src, 'bank', property.price, 'property') then return end
    MySQL.update.await('UPDATE properties SET owner = ? WHERE id = ?', { player.PlayerData.citizenid, propertyId })
end)""",
        "sell-back paid once the checked DELETE claimed the row": """RegisterNetEvent('a:sellBack', function(plate)
    local src = source
    local player = exports.qbx_core:GetPlayer(src)
    if not player then return end
    local row = MySQL.single.await('SELECT vehicle FROM player_vehicles WHERE plate = ? AND citizenid = ?', { plate, player.PlayerData.citizenid })
    if not row then return end
    local price = Config.Prices[row.vehicle]
    if not price then return end
    local deleted = MySQL.update.await('DELETE FROM player_vehicles WHERE plate = ? AND citizenid = ?', { plate, player.PlayerData.citizenid })
    if deleted < 1 then return end
    exports.qbx_core:AddMoney(src, 'bank', math.floor(price * 0.5), 'sell-back')
end)""",
        "role check inside a predicate helper": """local function isPolice(xPlayer)
    return xPlayer and xPlayer.getJob().name == 'police'
end
RegisterNetEvent('a:confiscate', function(target, amount)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    local xTarget = ESX.GetPlayerFromId(target)
    amount = math.floor(tonumber(amount) or 0)
    if not isPolice(xPlayer) or not xTarget or amount <= 0 then return end
    if #(GetEntityCoords(GetPlayerPed(src)) - GetEntityCoords(GetPlayerPed(target))) > 3.0 then return end
    if xTarget.getAccount('black_money').money < amount then return end
    xTarget.removeAccountMoney('black_money', amount, 'confiscated')
end)""",
        "admin allowlist helper": """local function isAuthorized(citizenId)
    for i = 1, #Config.AuthorizedIds do
        if Config.AuthorizedIds[i] == citizenId then return true end
    end
    return false
end
lib.addCommand('hire', { help = 'hire', params = { { name = 'target', type = 'playerId' } } }, function(source, args)
    local player = exports.qbx_core:GetPlayer(source)
    if not player or not isAuthorized(player.PlayerData.citizenid) then return end
    local target = exports.qbx_core:GetPlayer(args.target)
    if target then target.Functions.SetJob('mechanic', 0) end
end)""",
        "esx command restricted by a config group": """ESX.RegisterCommand('bonus', Config.AdminGroups, function(xPlayer, args)
    args.playerId.addAccountMoney('bank', args.amount, 'admin bonus')
end, false, { help = 'bonus' })""",
        "qbcore command restricted by a config permission": """QBCore.Commands.Add('bonus', 'bonus', { { name = 'id' }, { name = 'amount' } }, true, function(source, args)
    local Target = QBCore.Functions.GetPlayer(tonumber(args[1]))
    if Target then Target.Functions.AddMoney('bank', tonumber(args[2]), 'admin bonus') end
end, Config.AdminPermission)""",
        "givecash command funded by the caller": """QBCore.Commands.Add('givecash', 'Give cash', { { name = 'id' }, { name = 'amount' } }, true, function(source, args)
    local Player = QBCore.Functions.GetPlayer(source)
    local Target = QBCore.Functions.GetPlayer(tonumber(args[1]))
    local amount = tonumber(args[2])
    if not Player or not Target or not amount or amount <= 0 then return end
    if Player.PlayerData.money.cash < amount then return end
    Player.Functions.RemoveMoney('cash', amount, 'give')
    Target.Functions.AddMoney('cash', amount, 'give')
end)""",
        "esx boss withdraws from the shared account it checked": """local function hasBossAccess(xPlayer, society)
    return xPlayer.job.name == society.name and xPlayer.job.grade_name == 'boss'
end
RegisterNetEvent('a:withdraw', function(societyName, amount)
    local src = source
    local society = Config.Societies[societyName]
    if not society then return end
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end
    amount = math.floor(tonumber(amount) or 0)
    if amount <= 0 then return end
    if not hasBossAccess(xPlayer, society) then return end
    TriggerEvent('esx_addonaccount:getSharedAccount', society.account, function(account)
        if account and account.money >= amount then
            account.removeMoney(amount)
            xPlayer.addAccountMoney('money', amount, 'society withdraw')
        end
    end)
end)""",
    }

    FLAGGED = {
        # the client picks the price of goods
        "client price for an item": ("""RegisterNetEvent('a:buy', function(item, price)
    local Player = QBCore.Functions.GetPlayer(source)
    price = tonumber(price)
    if not Player or not price or price <= 0 then return end
    if not Config.Items[item] then return end
    if not Player.Functions.RemoveMoney('cash', price, 'shop') then return end
    Player.Functions.AddItem(item, 1)
end)""", "client-trusted-value"),
        # nothing checks the caller had the money: the target is paid regardless
        "unbounded, unchecked transfer": ("""RegisterNetEvent('a:give', function(targetId, amount)
    local Player = QBCore.Functions.GetPlayer(source)
    local Target = QBCore.Functions.GetPlayer(tonumber(targetId))
    if not Player or not Target then return end
    Player.Functions.RemoveMoney('cash', amount, 'give')
    Target.Functions.AddMoney('cash', amount, 'give')
end)""", "net-event-client-chosen-player"),
        # the TARGET's balance was checked, not the payer's
        "someone else's balance checked": ("""RegisterNetEvent('a:give', function(targetId, amount)
    local Player = QBCore.Functions.GetPlayer(source)
    local Target = QBCore.Functions.GetPlayer(tonumber(targetId))
    amount = tonumber(amount)
    if not Player or not Target or not amount or amount <= 0 then return end
    if Target.PlayerData.money.cash < amount then return end
    Player.Functions.RemoveMoney('cash', amount, 'give')
    Target.Functions.AddMoney('cash', amount, 'give')
end)""", "net-event-client-chosen-player"),
        # the balance can be spent during the Wait; ESX then goes negative
        "balance checked, then a yield, then an unchecked removal": ("""RegisterNetEvent('a:transfer', function(targetId, amount)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    local xTarget = ESX.GetPlayerFromId(tonumber(targetId))
    amount = math.floor(tonumber(amount) or 0)
    if not xPlayer or not xTarget or amount <= 0 then return end
    if xPlayer.getAccount('bank').money < amount then return end
    Wait(5000)
    xPlayer.removeAccountMoney('bank', amount, 'transfer')
    xTarget.addAccountMoney('bank', amount, 'transfer')
end)""", "net-event-client-chosen-player"),
        # any player empties the society account
        "society withdrawal without a boss check": ("""RegisterNetEvent('a:withdraw', function(amount)
    local Player = QBCore.Functions.GetPlayer(source)
    amount = tonumber(amount)
    if not Player or not amount or amount <= 0 then return end
    if not exports['qb-banking']:RemoveMoney(Player.PlayerData.job.name, amount, 'withdraw') then return end
    Player.Functions.AddMoney('cash', amount, 'society-withdraw')
end)""", "client-trusted-value"),
        # the count checked is another player's, and nobody may take it
        "taking another player's items": ("""RegisterNetEvent('a:take', function(targetId, item, amount)
    local Player = QBCore.Functions.GetPlayer(source)
    local Target = QBCore.Functions.GetPlayer(tonumber(targetId))
    amount = tonumber(amount)
    if not Player or not Target or not amount or amount <= 0 then return end
    local have = Target.Functions.GetItemByName(item)
    if not have or have.amount < amount then return end
    Target.Functions.RemoveItem(item, amount)
    Player.Functions.AddItem(item, amount)
end)""", "net-event-client-chosen-player"),
        # a helper nested inside the sink's arguments validates nothing
        "client price passed through a helper": ("""local function pick(a, b) return a or b end
RegisterNetEvent('a:buy', function(item, price)
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player or not Config.Items[item] then return end
    if not Player.Functions.RemoveMoney('cash', pick(price, 100), 'shop') then return end
    Player.Functions.AddItem(item, 1)
end)""", "client-trusted-value"),
        # a helper returning a job field is not a role check
        "robbery gated by a value helper": ("""local function bonusFor(Player)
    return Player.PlayerData.job.payment * 2
end
RegisterNetEvent('a:rob', function(targetId)
    local Target = QBCore.Functions.GetPlayer(tonumber(targetId))
    local Player = QBCore.Functions.GetPlayer(source)
    if not Target or not Player then return end
    Target.Functions.RemoveMoney('cash', bonusFor(Player), 'robbed')
end)""", "net-event-client-chosen-player"),
        # an unchecked insert claims nothing
        "reward after an unchecked insert": ("""RegisterNetEvent('a:claim', function()
    local src = source
    MySQL.insert.await('INSERT INTO claims (src) VALUES (?)', { src })
    exports.qbx_core:AddMoney(src, 'cash', 500, 'claim')
end)""", "reward-no-distance-or-cooldown"),
        # the boss passed, but the account checked is not the one emptied
        "boss check, but another account's balance checked": ("""RegisterNetEvent('a:withdraw', function(amount)
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer or xPlayer.job.grade_name ~= 'boss' then return end
    amount = math.floor(tonumber(amount) or 0)
    if amount <= 0 then return end
    TriggerEvent('esx_addonaccount:getSharedAccount', 'society_police', function(police)
        TriggerEvent('esx_addonaccount:getSharedAccount', 'society_ambulance', function(ems)
            if police.money >= amount then
                ems.removeMoney(amount)
                xPlayer.addAccountMoney('money', amount, 'withdraw')
            end
        end)
    end)
end)""", "client-trusted-value"),
    }

    def test_players_moving_their_own_money_or_items_are_clean(self):
        for name, server in self.CLEAN.items():
            with self.subTest(name):
                self.assertEqual(self.serious(server), [])

    def test_the_exploits_those_shapes_resemble_stay_flagged(self):
        for name, (server, rule) in self.FLAGGED.items():
            with self.subTest(name):
                self.assertIn(rule, self.serious(server))

    def test_manifest_call_form_is_read(self):
        # esx_core's own manifests: server_scripts({ ... }), game("gta5")
        m = ss.Manifest('fx_version("cerulean")\ngame("gta5")\nshared_scripts({\n  "@es_extended/imports.lua",\n})\n'
                        'server_scripts({\n  "@oxmysql/lib/MySQL.lua",\n  "server/*.lua",\n})\n')
        self.assertTrue(m.has_import("@oxmysql/lib/MySQL.lua"))
        self.assertTrue(m.imports_resource("es_extended"))
        self.assertEqual(m.role_of("server/main.lua"), "server")
        self.assertEqual(m.games, [("gta5", 2)])


class PurchaseBalanceTest(unittest.TestCase):
    """qbx_core only keeps cash and crypto from going negative (RemoveMoney on
    'bank' always returns true), QBCore's bank goes to -5000 and ESX's
    removeAccountMoney never checks: a purchase there must read the balance."""

    def found(self, server):
        return ("purchase-without-balance-check", "high") in rules(resource(server))

    def test_bank_purchase_gated_on_the_boolean_alone(self):
        self.assertTrue(self.found("""RegisterNetEvent('a:buy', function()
    local src = source
    if not exports.qbx_core:RemoveMoney(src, 'bank', Config.Price, 'shop') then return end
    exports.ox_inventory:AddItem(src, 'phone', 1)
end)"""))

    def test_vehicle_row_bought_from_qbcore_bank(self):
        self.assertTrue(self.found("""RegisterNetEvent('a:buyCar', function(model)
    local Player = QBCore.Functions.GetPlayer(source)
    local price = Config.Cars[model]
    if not Player or not price then return end
    if not Player.Functions.RemoveMoney('bank', price, 'car') then return end
    MySQL.insert.await('INSERT INTO player_vehicles (citizenid, vehicle) VALUES (?, ?)', { Player.PlayerData.citizenid, model })
end)"""))

    def test_bank_to_cash_on_the_boolean_mints_cash(self):
        # Qbox: bank has no floor, so this ATM pays out cash forever
        self.assertTrue(self.found("""RegisterNetEvent('a:atm', function(amount)
    local src = source
    amount = math.floor(tonumber(amount) or 0)
    if amount <= 0 then return end
    if not exports.qbx_core:RemoveMoney(src, 'bank', amount, 'atm') then return end
    exports.qbx_core:AddMoney(src, 'cash', amount, 'atm')
end)"""))

    def test_esx_purchase_without_a_balance_read(self):
        self.assertTrue(self.found("""RegisterNetEvent('a:buy', function()
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer then return end
    xPlayer.removeAccountMoney('money', Config.Price, 'shop')
    xPlayer.addInventoryItem('phone', 1)
end)"""))

    HELPER_BUY = """%s
RegisterNetEvent('a:buy', function(targetId)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    local xTarget = ESX.GetPlayerFromId(targetId)
    if not xPlayer or not xTarget then return end
    %s
    xPlayer.removeAccountMoney('money', Config.Price, 'shop')
    xPlayer.addInventoryItem('phone', 1)
end)"""
    GET_CASH = """local function getCash(xPlayer)
    local account = xPlayer.getAccount('money')
    return account and account.money or 0
end"""

    def test_a_local_helper_that_returns_the_callers_balance_is_a_read(self):
        # Both ESX coffee shops by raw Claude in benchmarks/results compare
        # getCash(xPlayer) with the price: a high finding until 2026-12-30.
        cases = {
            "in the condition": (self.GET_CASH, "if getCash(xPlayer) < Config.Price then return end"),
            "through a local": (self.GET_CASH, "local cash = getCash(xPlayer)\n    if cash < Config.Price then return end"),
            "two returns": ("""local function getCash(xPlayer)
    local account = xPlayer.getAccount('money')
    if account and account.money then return account.money end
    return xPlayer.getMoney and xPlayer.getMoney() or 0
end""", "if getCash(xPlayer) < Config.Price then return end"),
            "nil when unknown": ("""local function getCash(xPlayer)
    local account = xPlayer.getAccount('money')
    if type(account) == 'table' then return account.money end
    return nil
end""", "local cash = getCash(xPlayer)\n    if not cash or cash < Config.Price then return end"),
            "by server id": ("""local function getCash(id)
    local xPlayer = ESX.GetPlayerFromId(id)
    return xPlayer.getMoney()
end""", "if getCash(src) < Config.Price then return end"),
        }
        for name, (helper, check) in cases.items():
            with self.subTest(name):
                self.assertFalse(self.found(self.HELPER_BUY % (helper, check)))

    def test_a_qbox_helper_that_returns_the_bank_balance_is_a_read(self):
        buy = """local function bankOf(src)
    return %s
end
RegisterNetEvent('a:buy', function()
    local src = source
    if bankOf(src) < Config.Price then return end
    if not exports.qbx_core:RemoveMoney(src, 'bank', Config.Price, 'shop') then return end
    exports.ox_inventory:AddItem(src, 'phone', 1)
end)"""
        self.assertFalse(self.found(buy % "exports.qbx_core:GetMoney(src, 'bank')"))
        self.assertTrue(self.found(buy % "Limits[src]"))

    def test_a_helper_that_proves_nothing_about_the_callers_balance(self):
        level = "local function getLevel(xPlayer)\n    return levels[xPlayer.identifier] or 0\nend"
        cases = {
            "someone else's balance": (self.GET_CASH, "if getCash(xTarget) < Config.Price then return end"),
            "printed only": (self.GET_CASH, "print(getCash(xPlayer))"),
            "another number": (level, "if getLevel(xPlayer) < Config.Price then return end"),
            "sometimes another number": ("""local function getCash(xPlayer)
    if Config.Free then return Config.Price end
    return xPlayer.getMoney()
end""", "if getCash(xPlayer) < Config.Price then return end"),
        }
        for name, (helper, check) in cases.items():
            with self.subTest(name):
                self.assertTrue(self.found(self.HELPER_BUY % (helper, check)))

    def test_balance_read_first_cash_or_no_grant_is_clean(self):
        cases = {
            "qbox bank, balance read": """RegisterNetEvent('a:buy', function()
    local src = source
    local player = exports.qbx_core:GetPlayer(src)
    if not player or player.PlayerData.money.bank < Config.Price then return end
    if not exports.qbx_core:RemoveMoney(src, 'bank', Config.Price, 'shop') then return end
    exports.ox_inventory:AddItem(src, 'phone', 1)
end)""",
            "esx getAccount read": """RegisterNetEvent('a:buy', function()
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer then return end
    local account = xPlayer.getAccount('bank')
    if not account or account.money < Config.Price then return end
    xPlayer.removeAccountMoney('bank', Config.Price, 'shop')
    xPlayer.addInventoryItem('phone', 1)
end)""",
            # cash cannot go below zero in QBCore/Qbox: the boolean is enough
            "qbcore cash on the boolean": """RegisterNetEvent('a:buy', function()
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player then return end
    if not Player.Functions.RemoveMoney('cash', Config.Price, 'shop') then return end
    Player.Functions.AddItem('phone', 1)
end)""",
            # a fine with nothing granted: going into debt is the design
            "fine, no grant": """RegisterNetEvent('a:payFine', function()
    exports.qbx_core:RemoveMoney(source, 'bank', 500, 'fine')
end)""",
            # ...and a hospital bill paid into the society account (qb-ambulancejob)
            "bill paid to the society": """RegisterNetEvent('a:bill', function()
    local Player = exports['qb-core']:GetPlayer(source)
    Player.RemoveMoney('bank', Config.BillCost, 'hospital')
    exports['qb-banking']:AddMoney('ambulance', Config.BillCost, 'treatment')
end)""",
        }
        for name, server in cases.items():
            with self.subTest(name):
                self.assertFalse(self.found(server))


class NegativeCountTest(unittest.TestCase):
    """qb-inventory's RemoveItem checks `have < amount` and subtracts: -5
    passes and adds five. Only a lower bound (>= 1) keeps a client count safe;
    comparing it with what the player holds does not."""

    SELL = """RegisterNetEvent('a:sell', function(item, amount)
    local Player = QBCore.Functions.GetPlayer(source)
    local price = Config.Prices[item]
    if not Player or not price then return end
    amount = tonumber(amount)
    if not amount then return end
    %s
    local have = Player.Functions.GetItemByName(item)
    if not have or have.amount < amount then return end
    if not Player.Functions.RemoveItem(item, amount) then return end
    Player.Functions.AddMoney('cash', price * amount, 'sell')
end)"""

    def high(self, middle):
        return [m for r, sev in rules(resource(self.SELL % middle))
                for m in [r] if r == "client-trusted-value" and sev in ("critical", "high")]

    def test_holding_check_alone_lets_negative_counts_through(self):
        self.assertTrue(self.high("-- no lower bound"))

    def test_esx_and_ox_inventory_refuse_negative_counts(self):
        # removeInventoryItem raises below 1 (es_extended player.lua:521-535)
        # and ox_inventory's RemoveItem returns false, 'negative_count': the
        # missing bound is worth a note, not a retry.
        for removal in ("xPlayer.removeInventoryItem(item, amount)",
                        "exports.ox_inventory:RemoveItem(source, item, amount)"):
            with self.subTest(removal):
                server = f"""RegisterNetEvent('a:drop', function(item, amount)
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer or not Config.Items[item] then return end
    {removal}
end)"""
                found = [(r, sev) for r, sev in rules(resource(server)) if r == "client-trusted-value"]
                self.assertIn(("client-trusted-value", "medium"), found)
                self.assertNotIn(("client-trusted-value", "high"), found)

    def test_a_lower_bound_keeps_it_clean(self):
        for bound in ("if amount < 1 then return end", "if amount <= 0 then return end",
                      "if not (amount > 0) then return end", "amount = math.max(1, math.floor(amount))"):
            with self.subTest(bound):
                self.assertEqual(self.high(bound), [])


class ReviewRegressionTest(unittest.TestCase):
    """Cases a code review of the 2026-10-05 analyser changes found: missed
    exploits first, then false criticals/highs on correct code."""

    def found(self, server, framework="QBCore"):
        return {(r, sev) for r, sev in rules(resource(server), framework)}

    def test_item_validator_named_is_allowed_is_not_a_permission(self):
        found = self.found("""local function isAllowedItem(i) return Config.Items[i] ~= nil end
RegisterNetEvent('a:sell', function(item, price)
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player then return end
    if not isAllowedItem(item) then return end
    Player.Functions.AddMoney('cash', price)
end)""")
        self.assertIn(("client-trusted-value", "critical"), found)

    def test_helper_looping_over_a_client_count_is_not_server_data(self):
        found = self.found("""local function payout(n) local t = 0 for i = 1, n do t = t + 100 end return t end
RegisterNetEvent('a:finish', function(stops)
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player then return end
    Player.Functions.AddMoney('cash', payout(stops))
end)""")
        self.assertIn(("client-trusted-value", "critical"), found)

    def test_balance_checked_inside_a_tested_helper(self):
        found = self.found("""local function hasBank(src, price)
    local p = QBCore.Functions.GetPlayer(src)
    return p.PlayerData.money.bank >= price
end
RegisterNetEvent('a:buy', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if not hasBank(src, Config.Price) then return end
    if not Player.Functions.RemoveMoney('bank', Config.Price) then return end
    Player.Functions.AddItem('lockpick', 1)
end)""")
        self.assertNotIn(("purchase-without-balance-check", "high"), found)

    def test_check_before_a_yield_carries_into_the_helper_that_removes(self):
        found = self.found("""local function move(src, Target, amount)
    local Player = QBCore.Functions.GetPlayer(src)
    Player.Functions.RemoveMoney('cash', amount, 'give')
    Target.Functions.AddMoney('cash', amount, 'give')
end
RegisterNetEvent('a:give', function(targetId, amount)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    local Target = QBCore.Functions.GetPlayer(tonumber(targetId))
    amount = tonumber(amount)
    if not Player or not Target or not amount or amount <= 0 then return end
    local row = MySQL.single.await('SELECT 1 FROM players WHERE citizenid = ?', { Player.PlayerData.citizenid })
    if not row then return end
    if Player.PlayerData.money.cash < amount then return end
    move(src, Target, amount)
end)""")
        self.assertNotIn(("net-event-client-chosen-player", "critical"), found)
        self.assertNotIn(("client-trusted-value", "high"), found)

    def test_qbox_player_remove_item_wraps_ox_inventory(self):
        found = self.found("""RegisterNetEvent('a:sell', function(count)
    local src = source
    local player = exports.qbx_core:GetPlayer(src)
    count = tonumber(count)
    if not player or not count or count > 50 then return end
    if not player.Functions.RemoveItem('fish', count) then return end
    exports.qbx_core:AddMoney(src, 'cash', count * Config.FishPrice, 'fish')
end)""", "Qbox")
        self.assertNotIn(("client-trusted-value", "high"), found)

    def test_fines_paid_into_a_society_or_logged_are_not_purchases(self):
        cases = {
            "esx shared account": ("""RegisterNetEvent('a:fine', function()
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer then return end
    xPlayer.removeAccountMoney('bank', 250)
    TriggerEvent('esx_addonaccount:getSharedAccount', 'society_police', function(account) account.addMoney(250) end)
end)""", "ESX"),
            "qb-banking plus a log row": ("""RegisterNetEvent('a:bill', function()
    local Player = exports['qb-core']:GetPlayer(source)
    if not Player then return end
    Player.RemoveMoney('bank', 250, 'bill')
    exports['qb-banking']:AddMoney('police', 250, 'bill')
    MySQL.insert('INSERT INTO bill_log (citizenid, amount) VALUES (?, ?)', { Player.PlayerData.citizenid, 250 })
end)""", "QBCore"),
        }
        for name, (server, framework) in cases.items():
            with self.subTest(name):
                self.assertNotIn(("purchase-without-balance-check", "high"), self.found(server, framework))

    def test_a_log_insert_is_not_a_once_only_claim(self):
        found = self.found("""RegisterNetEvent('a:claim', function()
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player then return end
    local id = MySQL.insert.await('INSERT INTO reward_log (cid) VALUES (?)', { Player.PlayerData.citizenid })
    if id then Player.Functions.AddMoney('cash', 500) end
end)""")
        self.assertIn(("reward-no-distance-or-cooldown", "high"), found)

    def test_an_untested_helper_check_guards_nothing(self):
        server = """local pos = vector3(0.0, 0.0, 0.0)
local function isNear(src) return #(GetEntityCoords(GetPlayerPed(src)) - pos) < 5.0 end
RegisterNetEvent('a:pay', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    %s
    Player.Functions.AddMoney('cash', 500)
end)"""
        self.assertIn(("reward-no-distance-or-cooldown", "high"), self.found(server % "isNear(src)"))
        # tested directly, or through a local tested later: the distance counts
        for tested in ("if not isNear(src) then return end",
                       "local near = isNear(src)\n    if not near then return end"):
            with self.subTest(tested):
                self.assertNotIn(("reward-no-distance-or-cooldown", "high"), self.found(server % tested))

    def test_printing_the_balance_is_not_a_check(self):
        found = self.found("""RegisterNetEvent('a:buy', function()
    local xPlayer = ESX.GetPlayerFromId(source)
    if not xPlayer then return end
    print(xPlayer.getAccount('bank').money)
    xPlayer.removeAccountMoney('bank', 500)
    xPlayer.addInventoryItem('lockpick', 1)
end)""", "ESX")
        self.assertIn(("purchase-without-balance-check", "high"), found)


class ManifestRoleTest(unittest.TestCase):
    """Manifest.role_of reads a file's role off the script entries. It tried
    the name against every entry with fnmatch — each entry compiled as a
    pattern, twice — for every file (2026-11-18: a megabyte of entries and
    fifty files took minutes). Plain names are looked up now and patterns
    built once; what it answers has not changed."""

    @staticmethod
    def old_role_of(manifest, name):
        import fnmatch
        roles = {role for pattern, role in manifest.patterns
                 if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(name.lower(), pattern.lower())}
        if not roles:
            return None
        if "shared" in roles or roles == {"client", "server"}:
            return "shared"
        return roles.pop()

    def test_answers_what_trying_every_entry_answered(self):
        import random
        rng = random.Random(1118)
        parts = ["a", "b", "/", "*", "?", ".lua", "A", "client", "Server", "[ab]", "[", "**/", "sv_"]
        directives = ["client_script", "server_scripts", "shared_script", "client_scripts", "server_script"]
        checked = answered = 0
        for _ in range(1500):
            entries = []
            for _ in range(rng.randint(1, 6)):
                pattern = "".join(rng.choice(parts) for _ in range(rng.randint(1, 5)))
                entries.append(f"{rng.choice(directives)} {{ '{pattern}' }}")
            manifest = ss.Manifest("fx_version 'cerulean'\n" + "\n".join(entries) + "\n")
            for _ in range(12):
                name = "".join(rng.choice(["a", "b", "/", ".lua", "A", "client", "server", "sv_", "x"])
                               for _ in range(rng.randint(1, 5)))
                expected = self.old_role_of(manifest, name)
                self.assertEqual(manifest.role_of(name), expected, (entries, name))
                checked += 1
                answered += expected is not None
        self.assertGreater(answered, checked // 20)

    def test_what_manifests_write(self):
        m = ss.Manifest("client_scripts { 'client/*.lua', 'Config.lua' }\nserver_script 'server/main.lua'\n"
                        "shared_script '@ox_lib/init.lua'\nserver_scripts { 'config.lua' }\n")
        self.assertEqual([m.role_of(n) for n in ("client/main.lua", "CLIENT/Main.lua", "server/main.lua",
                                                 "config.lua", "other.lua")],
                         ["client", "client", "server", "shared", None])

    def test_many_entries_and_many_files_take_one_pass(self):
        import time
        content = "client_scripts {" + ",".join(f"'c{i}.lua','d{i}/*.lua'" for i in range(30000)) + "}\n"
        started = time.perf_counter()
        m = ss.Manifest(content)
        roles = [m.role_of(f"c{i}.lua") for i in range(300)] + [m.role_of(f"d{i}/x.lua") for i in range(300)]
        self.assertLess(time.perf_counter() - started, 5.0)
        self.assertEqual(set(roles[:300]), {"client"})


if __name__ == "__main__":
    unittest.main()
