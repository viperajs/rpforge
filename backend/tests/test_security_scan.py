"""Tests for security_scan: the FiveM security + manifest/framework rules.

  * every rule is fully specified and sourced, and docs/security_rules.md is
    exactly what the catalog renders;
  * every rule has an original vulnerable + safe fixture pair: the vulnerable
    one triggers the rule at its severity, the safe one triggers nothing at
    critical/high (tests/fixtures/security/<rule>/);
  * analyser details (taint, validation, helpers, guards) on small snippets;
  * no critical/high findings on the repo's own reviewed resources.

Run directly:  python3 tests/test_security_scan.py
"""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, "tools"))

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
                self.assertIn(rule["stage"], ("security", "manifest"))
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
        }
        self.assertTrue(required <= set(ss.RULES))

    def test_docs_match_the_catalog(self):
        doc = (REPO / "docs" / "security_rules.md").read_text(encoding="utf-8")
        self.assertEqual(doc, ss.render_rules_markdown(),
                         "docs/security_rules.md is stale — run python3 backend/tools/render_security_rules.py")
        for rid, rule in ss.RULES.items():
            self.assertIn(f"## `{rid}`", doc)
            self.assertIn(rule["source_url"], doc)


class FixtureTest(unittest.TestCase):
    def test_every_rule_has_a_fixture_pair(self):
        self.assertEqual(sorted(p.name for p in FIXTURES.iterdir() if p.is_dir()), sorted(ss.RULES))

    def test_vulnerable_triggers_and_safe_is_clean(self):
        for rule_dir in sorted(p for p in FIXTURES.iterdir() if p.is_dir()):
            meta = json.loads((rule_dir / "fixture.json").read_text())
            with self.subTest(rule_dir.name):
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

    def test_unparseable_file_is_reported_not_crashed(self):
        files = resource("RegisterNetEvent('a', function() if x then end")
        result = ss.analyse(files, "QBCore")
        self.assertEqual([p["file"] for p in result["parse_failures"]], ["server.lua"])


class RepoResourcesTest(unittest.TestCase):
    """RP Forge's own reviewed generations must not produce critical/high
    findings — the false-positive budget for the rules."""

    def test_no_critical_or_high_on_reviewed_resources(self):
        roots = ["generated/rpf_bankheist", "generated/rpf_bankheist_esx", "generated/rpf_hud",
                 "generated/rpf_mdt", "docs/delivery-audit/original", "docs/locker-audit/original",
                 "docs/locker-audit/rp_personal_locker", "docs/repair-audit/original",
                 "docs/repair-audit/rp_repair_station", "companion/rpforge_deploy"]
        for root in roots:
            with self.subTest(root):
                findings = ss.scan(load_resource(str(REPO / root)))
                self.assertEqual([(f["rule"], f["file"], f["line"]) for f in findings
                                  if f["severity"] in ("critical", "high")], [])


if __name__ == "__main__":
    unittest.main()
