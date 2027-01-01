"""item-check-then-wait (held_then_wait.py): an item or a balance is checked,
the handler waits, and only then is it taken, with nobody looking at whether
it was still there.

    python3 tests/test_held_then_wait.py
"""
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import security_scan  # noqa: E402
import verify_pipeline  # noqa: E402

RULE = "item-check-then-wait"
AS_GENERATED = HERE / "fixtures" / "as_generated"
MANIFEST = """fx_version 'cerulean'
game 'gta5'
client_scripts { 'client.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }
dependencies { 'oxmysql' }
"""
ESX_HEAD = "    local src = source\n    local xPlayer = ESX.GetPlayerFromId(src)\n    if not xPlayer then return end\n"
QB_HEAD = ("    local src = source\n    local Player = QBCore.Functions.GetPlayer(src)\n"
           "    if not Player then return end\n")
WAIT = "    local row = MySQL.single.await('SELECT 1', {})\n"
ITEM = "    local item = xPlayer.getInventoryItem('thermite')\n    if not item or item.count < 1 then return end\n"
TAKE = "    xPlayer.removeInventoryItem('thermite', 1)\n"


def scan(server, framework):
    files = [{"name": "fxmanifest.lua", "content": MANIFEST}, {"name": "client.lua", "content": "-- client"},
             {"name": "server.lua", "content": server}]
    return [f for f in security_scan.scan(files, framework) if f["rule"] == RULE]


def esx(body, before=""):
    return scan(f"{before}RegisterNetEvent('a:start', function(arg)\n{ESX_HEAD}{body}end)\n", "ESX")


def qb(body, before="", framework="QBCore"):
    return scan(f"{before}RegisterNetEvent('a:start', function(arg)\n{QB_HEAD}{body}end)\n", framework)


class FiringTest(unittest.TestCase):
    def test_esx_item(self):
        (f,) = esx(ITEM + WAIT + TAKE)
        self.assertEqual((f["severity"], f["file"], f["line"]), ("medium", "server.lua", 8))
        for word in ("'a:start'", "line 6", "line 7", "thermite"):
            self.assertIn(word, f["message"])

    def test_every_way_to_wait(self):
        for wait in ("Wait(5000)\n", "Citizen.Wait(0)\n", "local ok = lib.callback.await('a:minigame', src)\n",
                     "if not lib.callback.await('a:minigame', src) then return end\n",
                     "MySQL.Sync.fetchAll('SELECT 1', {})\n", "while busy do Wait(100) end\n",
                     "local r = Citizen.Await(p)\n", "if arg == 1 then Wait(1000) end\n",
                     "for i = 1, 3 do Wait(1000) end\n", "local n = loadRow(src)\n"):
            with self.subTest(wait.strip()):
                self.assertEqual(len(esx(ITEM + wait + TAKE, before=(
                    "local function loadRow(id)\n    return MySQL.single.await('SELECT 1', { id })\nend\n"))), 1)

    def test_esx_money(self):
        self.assertEqual(len(esx("    if xPlayer.getMoney() < Config.Price then return end\n" + WAIT
                                 + "    xPlayer.removeMoney(Config.Price)\n")), 1)
        self.assertEqual(len(esx("    if xPlayer.getAccount('bank').money < 50 then return end\n" + WAIT
                                 + "    xPlayer.removeAccountMoney('bank', 50)\n")), 1)

    def test_qbcore(self):
        self.assertEqual(len(qb("    local item = Player.Functions.GetItemByName('thermite')\n"
                                "    if not item then return end\n" + WAIT
                                + "    Player.Functions.RemoveItem('thermite', 1)\n")), 1)
        self.assertEqual(len(qb("    if Player.PlayerData.money.cash < 100 then return end\n" + WAIT
                                + "    Player.Functions.RemoveMoney('cash', 100, 'x')\n")), 1)
        self.assertEqual(len(qb("    if not QBCore.Functions.HasItem(src, 'thermite') then return end\n" + WAIT
                                + "    Player.Functions.RemoveItem('thermite', 1)\n")), 1)

    def test_ox_inventory(self):
        for check in ("exports.ox_inventory:GetItemCount(src, 'thermite') < 1",
                      "exports.ox_inventory:Search(src, 'count', 'thermite') < 1",
                      "exports['ox_inventory']:GetItem(src, 'thermite', nil, true) < 1"):
            with self.subTest(check):
                self.assertEqual(len(qb(f"    if {check} then return end\n" + WAIT
                                        + "    exports.ox_inventory:RemoveItem(src, 'thermite', 1)\n", framework="Qbox")), 1)

    def test_taken_inside_the_branch_that_checked(self):
        self.assertEqual(len(esx("    if xPlayer.getInventoryItem('thermite').count > 0 then\n        Wait(5000)\n"
                                 "        xPlayer.removeInventoryItem('thermite', 1)\n    end\n")), 1)

    def test_the_same_configured_item(self):
        self.assertEqual(len(esx("    if xPlayer.getInventoryItem(Config.Items.Drill).count < 1 then return end\n" + WAIT
                                 + "    xPlayer.removeInventoryItem(Config.Items.Drill, 1)\n")), 1)


class QuietTest(unittest.TestCase):
    def test_taken_before_the_wait(self):
        self.assertEqual(esx(ITEM + TAKE + WAIT), [])

    def test_checked_again_after_it(self):
        self.assertEqual(esx(ITEM + WAIT + "    item = xPlayer.getInventoryItem('thermite')\n"
                                           "    if not item or item.count < 1 then return end\n" + TAKE), [])
        self.assertEqual(esx(WAIT + ITEM + TAKE), [])

    def test_the_result_is_looked_at(self):
        check = "    if not Player.Functions.GetItemByName('thermite') then return end\n"
        for take in ("    if not Player.Functions.RemoveItem('thermite', 1) then return end\n",
                     "    local ok = Player.Functions.RemoveItem('thermite', 1)\n    if not ok then return end\n",
                     "    return Player.Functions.RemoveItem('thermite', 1)\n",
                     "    done(Player.Functions.RemoveItem('thermite', 1))\n",
                     "    assert(Player.Functions.RemoveItem('thermite', 1))\n"):
            with self.subTest(take.strip()):
                self.assertEqual(qb(check + WAIT + take), [])

    def test_a_wait_only_where_the_handler_stops(self):
        self.assertEqual(esx(ITEM + "    if arg == 1 then\n        Wait(1000)\n        return\n    end\n" + TAKE), [])
        self.assertEqual(esx(ITEM + "    if arg == 1 then Wait(1000) error('no') end\n" + TAKE), [])

    def test_a_wait_in_a_thread_of_its_own(self):
        for thread in ("    CreateThread(function() Wait(5000) end)\n", "    SetTimeout(500, function() Wait(1) end)\n",
                       "    MySQL.query('SELECT 1', {}, function(rows) Wait(1) end)\n"):
            with self.subTest(thread.strip()):
                self.assertEqual(esx(ITEM + thread + TAKE), [])

    def test_something_else_is_taken(self):
        self.assertEqual(esx(ITEM + WAIT + "    xPlayer.removeInventoryItem('drill', 1)\n"), [])
        self.assertEqual(esx(ITEM + WAIT + "    xPlayer.removeMoney(50)\n"), [])
        self.assertEqual(esx("    if xPlayer.getAccount('bank').money < 50 then return end\n" + WAIT
                             + "    xPlayer.removeAccountMoney('black_money', 50)\n"), [])

    def test_someone_else_pays(self):
        self.assertEqual(esx("    local xTarget = ESX.GetPlayerFromId(arg)\n" + ITEM + WAIT
                             + "    xTarget.removeInventoryItem('thermite', 1)\n"), [])

    def test_a_name_that_changed_in_between(self):
        self.assertEqual(esx("    local name = 'a'\n    if xPlayer.getInventoryItem(name).count < 1 then return end\n"
                             "    name = 'b'\n" + WAIT + "    xPlayer.removeInventoryItem(name, 1)\n"), [])

    def test_a_look_that_refuses_nothing(self):
        self.assertEqual(esx("    if xPlayer.getInventoryItem('thermite').count > 4 then print('many') end\n" + WAIT + TAKE), [])
        self.assertEqual(esx("    print(xPlayer.getInventoryItem('thermite').count)\n" + WAIT + TAKE), [])

    def test_no_wait_and_no_check(self):
        self.assertEqual(esx(ITEM + TAKE), [])
        self.assertEqual(esx(WAIT + TAKE), [])

    def test_checked_in_one_branch_and_taken_in_the_other(self):
        self.assertEqual(esx("    if xPlayer.getInventoryItem('thermite').count > 0 then\n        print(1)\n    else\n"
                             "        Wait(10)\n        xPlayer.removeInventoryItem('thermite', 1)\n    end\n"), [])


class RealCaseTest(unittest.TestCase):
    def files(self, name):
        root = AS_GENERATED / name
        return [{"name": p.relative_to(root).as_posix(), "content": p.read_text(encoding="utf-8")}
                for p in sorted(root.rglob("*")) if p.is_file()]

    def test_the_heists_thermite(self):
        hits = [f for f in security_scan.scan(self.files("rpf_bankheist_esx"), "ESX") if f["rule"] == RULE]
        self.assertEqual([(f["file"], f["line"], f["severity"]) for f in hits], [("server.lua", 115, "medium")])
        self.assertIn("Config.ThermiteItem", hits[0]["message"])

    def test_it_never_asks_for_the_correction(self):
        report = verify_pipeline.static_report(self.files("rpf_bankheist_esx"), "ESX", None, "heist")
        self.assertIn(RULE, [f["rule"] for f in report["findings"]])
        self.assertNotIn(RULE, [f["rule"] for f in verify_pipeline.retry_findings(report)])


class CostTest(unittest.TestCase):
    def test_deep_and_long_handlers(self):
        deep = "    if arg then\n" * 150 + ITEM + WAIT + TAKE + "    end\n" * 150
        long = (ITEM + WAIT + TAKE) * 1500
        for body, n in ((deep, 1), (long, 1500)):
            started = time.process_time()
            self.assertEqual(len(esx(body)), n)
            self.assertLess(time.process_time() - started, 12.0)


if __name__ == "__main__":
    unittest.main()
