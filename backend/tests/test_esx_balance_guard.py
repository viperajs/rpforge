"""ESX purchases: what counts as a balance check before a removal.

ESX's removeMoney / removeAccountMoney / removeInventoryItem prove nothing by
their result, so the validator's "granted after an unchecked Remove" rule asks
for a check of the balance or item count before them (balance_guard.py). Until
2026-12-30 that check was only seen when the balance was read inside the `if`
itself: 7 of the 10 ESX coffee shops stored in benchmarks/results were refused,
all of them correct, and every RPForge first draft among them had paid a
correction retry for it.

Every rule has a case that must stay quiet and one that must be reported.

Run with:  cd backend && python3 tests/test_esx_balance_guard.py
"""
import glob
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import ai_generator  # noqa: E402
import verify_pipeline  # noqa: E402
from script_validator import find_unchecked_remove_then_add, validate_script_files  # noqa: E402

COFFEE_SHOPS = os.path.join(HERE, "..", "..", "benchmarks", "results", "*", "raw", "esx-coffee-shop", "*.txt")

PAY = ("    xPlayer.removeMoney(price, 'coffee')\n"
       "    xPlayer.addInventoryItem('coffee', 1)\n")


def handler(body, before=""):
    """A server callback that buys a coffee; `body` comes after the player lookup."""
    return (before + "ESX.RegisterServerCallback('shop:buy', function(source, cb, targetId)\n"
            "    local src = source\n"
            "    local xPlayer = ESX.GetPlayerFromId(src)\n"
            "    if not xPlayer then return cb(false) end\n"
            "    local price = Config.Price\n" + body + "    cb(true)\nend)\n")


class GuardCase(unittest.TestCase):
    def quiet(self, cases):
        for name, lua in cases.items():
            with self.subTest(name):
                self.assertEqual(find_unchecked_remove_then_add(lua), [])

    def reported(self, cases):
        for name, lua in cases.items():
            with self.subTest(name):
                self.assertEqual(len(find_unchecked_remove_then_add(lua)), 1)


class BalanceInALocalTest(GuardCase):
    def test_a_local_that_holds_the_balance_is_a_check(self):
        self.quiet({
            "getMoney": handler("    local cash = xPlayer.getMoney()\n"
                                "    if cash < price then return cb(false) end\n" + PAY),
            "getAccount().money": handler("    local cash = xPlayer.getAccount('money').money\n"
                                          "    if cash < price then return cb(false) end\n" + PAY),
            "the price on the left": handler("    local cash = xPlayer.getMoney()\n"
                                             "    if price > cash then return cb(false) end\n" + PAY),
            "with a default": handler("    local account = xPlayer.getAccount('money')\n"
                                      "    local cash = account and tonumber(account.money) or 0\n"
                                      "    if cash < price then return cb(false) end\n" + PAY),
            "getInventoryItem().count": handler(
                "    local have = xPlayer.getInventoryItem('fish').count\n"
                "    if have < 5 then return cb(false) end\n"
                "    xPlayer.removeInventoryItem('fish', 5)\n"
                "    xPlayer.addAccountMoney('money', 50)\n"),
            "the comparison in a local": handler("    local canPay = xPlayer.getMoney() >= price\n"
                                                 "    if not canPay then return cb(false) end\n" + PAY),
        })

    def test_a_balance_that_is_read_but_never_compared_is_not(self):
        self.reported({
            "no check": handler(PAY),
            "printed": handler("    local cash = xPlayer.getMoney()\n    print(cash)\n" + PAY),
            "another value compared": handler("    local cash = xPlayer.getMoney()\n"
                                              "    if price < 1 then return cb(false) end\n" + PAY),
            "the wrong way round": handler("    local cash = xPlayer.getMoney()\n"
                                           "    if cash > price then return cb(false) end\n" + PAY),
            # "some money" is not "enough money"
            "compared with zero": handler("    local cash = xPlayer.getMoney()\n"
                                          "    if cash <= 0 then return cb(false) end\n" + PAY),
        })


class BalanceHelperTest(GuardCase):
    GET_CASH = ("local function getCash(xPlayer)\n"
                "    local account = xPlayer.getAccount('money')\n"
                "    return account and account.money or 0\n"
                "end\n")

    def test_a_local_helper_that_returns_the_balance_is_a_check(self):
        self.quiet({
            "in the condition": handler("    if getCash(xPlayer) < price then return cb(false) end\n" + PAY,
                                        self.GET_CASH),
            "through a local": handler("    local cash = getCash(xPlayer)\n"
                                       "    if cash < price then return cb(false) end\n" + PAY, self.GET_CASH),
            "nil when unknown": handler(
                "    local cash = getCash(xPlayer)\n"
                "    if not cash then return cb(false) end\n"
                "    if cash < price then return cb(false) end\n" + PAY,
                "local function getCash(xPlayer)\n"
                "    local account = xPlayer.getAccount('money')\n"
                "    if type(account) == 'table' and type(account.money) == 'number' then\n"
                "        return account.money\n"
                "    end\n"
                "    return nil\n"
                "end\n"),
            "the account as an argument": handler(
                "    if balance(xPlayer, 'money') < price then return cb(false) end\n" + PAY,
                "local function balance(player, account)\n"
                "    return player.getAccount(account).money\n"
                "end\n"),
            "an item count": handler(
                "    if itemCount(xPlayer, 'fish') < 5 then return cb(false) end\n"
                "    xPlayer.removeInventoryItem('fish', 5)\n"
                "    xPlayer.addAccountMoney('money', 50)\n",
                "local function itemCount(xPlayer, name)\n"
                "    local item = xPlayer.getInventoryItem(name)\n"
                "    return item and item.count or 0\n"
                "end\n"),
        })

    def test_a_local_helper_that_makes_the_comparison_is_a_check(self):
        self.quiet({
            "one comparison": handler(
                "    if not canAfford(xPlayer, price) then return cb(false) end\n" + PAY,
                "local function canAfford(xPlayer, amount)\n"
                "    return xPlayer.getMoney() >= amount\n"
                "end\n"),
            "every ingredient": handler(
                "    if not hasAll(xPlayer, Config.Recipe) then return cb(false) end\n"
                "    for _, need in ipairs(Config.Recipe) do\n"
                "        xPlayer.removeInventoryItem(need.name, need.count)\n"
                "    end\n"
                "    xPlayer.addInventoryItem('burger', 1)\n",
                "local function hasAll(xPlayer, recipe)\n"
                "    for _, need in ipairs(recipe) do\n"
                "        local item = xPlayer.getInventoryItem(need.name)\n"
                "        if not item or item.count < need.count then return false end\n"
                "    end\n"
                "    return true\n"
                "end\n"),
        })

    def test_a_helper_that_returns_something_else_is_not(self):
        self.reported({
            "a level": handler("    if getLevel(xPlayer) < price then return cb(false) end\n" + PAY,
                               "local function getLevel(xPlayer)\n"
                               "    return levels[xPlayer.identifier] or 0\n"
                               "end\n"),
            "another account": handler("    if balance(xPlayer, 'bank') < price then return cb(false) end\n" + PAY,
                                       "local function balance(player, account)\n"
                                       "    return player.getAccount(account).money\n"
                                       "end\n"),
            "a comparison nobody tests": handler(
                "    canAfford(xPlayer, price)\n" + PAY,
                "local function canAfford(xPlayer, amount)\n"
                "    return xPlayer.getMoney() >= amount\n"
                "end\n"),
            "always true": handler(
                "    if not canAfford(xPlayer, price) then return cb(false) end\n" + PAY,
                "local function canAfford(xPlayer, amount)\n"
                "    if xPlayer.getMoney() < amount then print('poor') end\n"
                "    return true\n"
                "end\n"),
        })

    def test_helpers_that_call_each_other_end(self):
        lua = handler("    if a(xPlayer) < price then return cb(false) end\n" + PAY,
                      "local b\nlocal function a(x) return b(x) end\nb = function(x) return a(x) end\n")
        self.assertEqual(len(find_unchecked_remove_then_add(lua)), 1)


class TheCheckStopsThePurchaseTest(GuardCase):
    def test_every_way_of_stopping_counts(self):
        cash = "    local cash = xPlayer.getMoney()\n"
        pay = PAY.replace("    x", "        x")
        self.quiet({
            "the purchase in the branch that can pay": handler(
                cash + "    if cash >= price then\n" + pay + "    end\n"),
            "the purchase in the else": handler(
                cash + "    if cash < price then\n        cb(false)\n    else\n" + pay + "    end\n"),
            "an elseif chain": handler(
                cash + "    if not Config.Open then\n        cb(false)\n    elseif cash < price then\n"
                "        cb(false)\n    else\n" + pay + "    end\n"),
            "break out of a block": handler(
                "    repeat\n" + cash + "    if cash < price then code = 'poor'; break end\n" + pay + "    until true\n"),
            "a flag": handler(
                "    local ok = true\n" + cash + "    if cash < price then ok = false end\n"
                "    if not ok then return cb(false) end\n" + PAY),
            "an error text": handler(
                "    local problem\n" + cash + "    if cash < price then problem = 'poor' end\n"
                "    if problem then return cb(false) end\n" + PAY),
            "error()": handler(cash + "    if cash < price then error('poor') end\n" + PAY),
            "assert()": handler(cash + "    assert(cash >= price, 'poor')\n" + PAY),
            "paid in cash or from the bank": handler(
                "    local method = targetId == 1 and 'money' or 'bank'\n"
                "    if method == 'money' then\n"
                "        if xPlayer.getMoney() < price then return cb(false) end\n"
                "    else\n"
                "        if xPlayer.getAccount('bank').money < price then return cb(false) end\n"
                "    end\n"
                "    if method == 'money' then\n"
                "        xPlayer.removeMoney(price)\n"
                "    else\n"
                "        xPlayer.removeAccountMoney('bank', price)\n"
                "    end\n"
                "    xPlayer.addInventoryItem('coffee', 1)\n"),
            "inside pcall": handler(
                cash + "    if cash < price then return cb(false) end\n"
                "    pcall(function()\n" + pay + "    end)\n"),
        })

    def test_a_check_whose_result_is_ignored_is_reported(self):
        self.reported({
            "only a message": handler(
                "    if xPlayer.getMoney() < price then\n        xPlayer.showNotification('poor')\n    end\n" + PAY),
            "cb without return": handler(
                "    local cash = xPlayer.getMoney()\n    if cash < price then cb(false) end\n" + PAY),
            "stored, never tested": handler("    local canPay = xPlayer.getMoney() >= price\n" + PAY),
            "a flag nobody tests": handler(
                "    local ok = true\n    if xPlayer.getMoney() < price then ok = false end\n" + PAY),
            "break out of a loop, then pay": handler(
                "    for i = 1, 3 do\n        if xPlayer.getMoney() < price then break end\n    end\n" + PAY),
            "the purchase in the branch that cannot pay": handler(
                "    if xPlayer.getMoney() < price then\n" + PAY + "    end\n"),
        })

    def test_the_check_comes_before_the_removal_in_the_same_handler(self):
        self.reported({
            "after the removal": handler(
                "    xPlayer.removeMoney(price)\n"
                "    if xPlayer.getMoney() < 0 then return cb(false) end\n"
                "    xPlayer.addInventoryItem('coffee', 1)\n"),
            "in another handler": (
                "ESX.RegisterServerCallback('shop:canBuy', function(source, cb)\n"
                "    local xPlayer = ESX.GetPlayerFromId(source)\n"
                "    if xPlayer.getMoney() < Config.Price then return cb(false) end\n"
                "    cb(true)\n"
                "end)\n" + handler(PAY)),
        })


class SameAccountTest(GuardCase):
    def test_the_same_account_however_it_is_written(self):
        self.quiet({
            "getMoney and the money account": handler(
                "    if xPlayer.getMoney() < price then return cb(false) end\n"
                "    xPlayer.removeAccountMoney('money', price)\n"
                "    xPlayer.addInventoryItem('coffee', 1)\n"),
            "from the config": handler(
                "    if xPlayer.getAccount(Config.Account).money < price then return cb(false) end\n"
                "    xPlayer.removeAccountMoney(Config.Account, price)\n"
                "    xPlayer.addInventoryItem('coffee', 1)\n"),
            # which account this is cannot be read off the code: not reported
            "an account this file does not name": handler(
                "    local name = pickAccount(targetId)\n"
                "    if xPlayer.getAccount(Config.Account).money < price then return cb(false) end\n"
                "    xPlayer.removeAccountMoney(name, price)\n"
                "    xPlayer.addInventoryItem('coffee', 1)\n"),
            "the player looked up twice": handler(
                "    local buyer = ESX.GetPlayerFromId(source)\n"
                "    if buyer.getMoney() < price then return cb(false) end\n" + PAY),
            "a society account": (
                "RegisterNetEvent('boss:withdraw', function(amount)\n"
                "    local xPlayer = ESX.GetPlayerFromId(source)\n"
                "    TriggerEvent('esx_addonaccount:getSharedAccount', 'society_police', function(account)\n"
                "        if account.money < amount then return end\n"
                "        account.removeMoney(amount)\n"
                "        xPlayer.addAccountMoney('money', amount)\n"
                "    end)\n"
                "end)\n"),
        })

    def test_a_check_of_another_account_is_reported(self):
        self.reported({
            "bank checked, cash taken": handler(
                "    if xPlayer.getAccount('bank').money < price then return cb(false) end\n" + PAY),
            "through a local": handler(
                "    local bank = xPlayer.getAccount('bank').money\n"
                "    if bank < price then return cb(false) end\n" + PAY),
            "another item": handler(
                "    if xPlayer.getInventoryItem('bread').count < 5 then return cb(false) end\n"
                "    xPlayer.removeInventoryItem('fish', 5)\n"
                "    xPlayer.addAccountMoney('money', 50)\n"),
            "items checked, money taken": handler(
                "    if xPlayer.getInventoryItem('bread').count < 5 then return cb(false) end\n" + PAY),
            "another player": handler(
                "    local xTarget = ESX.GetPlayerFromId(targetId)\n"
                "    if xTarget.getMoney() < price then return cb(false) end\n" + PAY),
        })


class NoWaitInBetweenTest(GuardCase):
    CHECK = "    if xPlayer.getMoney() < price then return cb(false) end\n"

    def test_a_wait_before_the_check_or_for_a_refused_player_is_fine(self):
        self.quiet({
            "before the check": handler(
                "    local row = MySQL.single.await('SELECT 1 FROM shops WHERE id = ?', { targetId })\n"
                "    if not row then return cb(false) end\n" + self.CHECK + PAY),
            "in the refusal": handler(
                "    if xPlayer.getMoney() < price then\n        Wait(500)\n        return cb(false)\n    end\n" + PAY),
            "after the purchase": handler(self.CHECK + PAY + "    Wait(500)\n"),
            # a query that is only sent does not make the handler wait
            "a log entry nobody waits for": handler(
                self.CHECK + "    MySQL.insert('INSERT INTO log (who) VALUES (?)', { src })\n" + PAY),
            "checked again after it": handler(self.CHECK + "    Wait(500)\n" + self.CHECK + PAY),
        })

    def test_a_wait_or_a_query_between_the_check_and_the_removal_is_reported(self):
        self.reported({
            "Wait": handler(self.CHECK + "    Wait(500)\n" + PAY),
            "Citizen.Wait": handler(self.CHECK + "    Citizen.Wait(500)\n" + PAY),
            ".await": handler(
                self.CHECK + "    MySQL.update.await('UPDATE shops SET stock = stock - 1 WHERE id = ?', { 1 })\n" + PAY),
            "MySQL.Sync": handler(
                self.CHECK + "    MySQL.Sync.execute('UPDATE shops SET sales = sales + 1', {})\n" + PAY),
            "Citizen.Await": handler(self.CHECK + "    Citizen.Await(p)\n" + PAY),
            "a MySQL callback": handler(
                self.CHECK + "    MySQL.scalar('SELECT stock FROM shops', {}, function(stock)\n"
                "        xPlayer.removeMoney(price)\n"
                "        xPlayer.addInventoryItem('coffee', 1)\n"
                "    end)\n"),
            "SetTimeout": handler(
                self.CHECK + "    SetTimeout(5000, function()\n"
                "        xPlayer.removeMoney(price)\n"
                "        xPlayer.addInventoryItem('coffee', 1)\n"
                "    end)\n"),
            "a local helper that waits": handler(
                self.CHECK + "    logSale(src)\n" + PAY,
                "local function logSale(src)\n"
                "    MySQL.insert.await('INSERT INTO log (who) VALUES (?)', { src })\n"
                "end\n"),
            # what it compares is what the player had before the wait
            "the balance read before it": handler(
                "    local cash = xPlayer.getMoney()\n    Wait(500)\n"
                "    if cash < price then return cb(false) end\n" + PAY),
        })


class OtherFrameworksTest(GuardCase):
    def test_a_qbcore_or_qbox_removal_needs_its_result_tested(self):
        # Those removals return a boolean: a balance check does not replace it.
        self.reported({
            "QBCore money": (
                "RegisterNetEvent('shop:buy', function()\n"
                "    local Player = QBCore.Functions.GetPlayer(source)\n"
                "    local cash = Player.PlayerData.money.cash\n"
                "    if cash < Config.Price then return end\n"
                "    Player.Functions.RemoveMoney('cash', Config.Price)\n"
                "    Player.Functions.AddItem('coffee', 1)\n"
                "end)\n"),
            "Qbox money": (
                "RegisterNetEvent('shop:buy', function()\n"
                "    local cash = exports.qbx_core:GetMoney(source, 'cash')\n"
                "    if cash < Config.Price then return end\n"
                "    exports.qbx_core:RemoveMoney(source, 'cash', Config.Price)\n"
                "    exports.ox_inventory:AddItem(source, 'coffee', 1)\n"
                "end)\n"),
            "an item": (
                "RegisterNetEvent('shop:sell', function()\n"
                "    local have = exports.ox_inventory:GetItemCount(source, 'fish')\n"
                "    if have < 5 then return end\n"
                "    exports.ox_inventory:RemoveItem(source, 'fish', 5)\n"
                "    exports.qbx_core:AddMoney(source, 'cash', 50)\n"
                "end)\n"),
        })

    def test_a_tested_result_stays_quiet(self):
        self.quiet({"Qbox money": (
            "RegisterNetEvent('shop:buy', function()\n"
            "    if not exports.qbx_core:RemoveMoney(source, 'cash', Config.Price) then return end\n"
            "    exports.ox_inventory:AddItem(source, 'coffee', 1)\n"
            "end)\n")})


class UnparsedFileTest(GuardCase):
    def test_a_file_that_does_not_parse_keeps_the_line_by_line_check(self):
        check = "    if xPlayer.getMoney() < price then return cb(false) end\n"
        self.quiet({"checked": handler(check + PAY) + "end)\n"})
        self.reported({"unchecked": handler(PAY) + "end)\n"})


class ErrorTextTest(unittest.TestCase):
    """The message is the correction the model gets."""

    def message(self, server, framework):
        files = [{"name": "fxmanifest.lua", "language": "lua",
                  "content": "fx_version 'cerulean'\ngame 'gta5'\nserver_script 'server.lua'\n"},
                 {"name": "server.lua", "language": "lua", "content": server}]
        found = [e for e in validate_script_files(files, framework=framework) if "grants money/items" in e]
        self.assertEqual(len(found), 1, found)
        return found[0]

    def test_esx_asks_for_a_balance_check_never_for_the_result(self):
        text = self.message(handler(PAY), "ESX")
        self.assertIn("server.lua line 7", text)
        self.assertIn("line 6", text)
        for wanted in ("getAccount", "getInventoryItem", "before the removal", "Wait"):
            self.assertIn(wanted, text)
        for never in ("capture", "local removed", "return value"):
            self.assertNotIn(never, text)

    def test_qbcore_keeps_its_text(self):
        text = self.message("RegisterNetEvent('shop:buy', function()\n"
                            "    local Player = QBCore.Functions.GetPlayer(source)\n"
                            "    Player.Functions.RemoveMoney('cash', 5)\n"
                            "    Player.Functions.AddItem('coffee', 1)\n"
                            "end)\n", "QBCore")
        self.assertIn("without checking the removal's return value — capture it (local removed = ...Remove...) "
                      "and return early when false", text)


class StoredCoffeeShopsTest(unittest.TestCase):
    """The ten ESX coffee shops of the two October runs, all of them correct:
    a simulator took the money once and gave nothing to a player without it
    (docs/fivem-forge-trial.md)."""

    def shops(self):
        paths = sorted(glob.glob(COFFEE_SHOPS))
        self.assertEqual(len(paths), 10)
        for path in paths:
            with open(path, encoding="utf-8") as fh:
                files, _ = ai_generator.parse_script_output(fh.read())
            yield os.path.relpath(path, os.path.join(HERE, "..", "..", "benchmarks", "results")), files

    def test_the_validator_reports_none_of_them(self):
        for name, files in self.shops():
            with self.subTest(name):
                self.assertEqual([(f["name"], hit) for f in files if f["name"].endswith(".lua")
                                  for hit in find_unchecked_remove_then_add(f["content"])], [])

    def test_the_security_scan_reports_none_of_them(self):
        for name, files in self.shops():
            with self.subTest(name):
                report = verify_pipeline.static_report(files, "ESX", None)
                self.assertEqual([f for f in report["findings"] if f["rule"] == "purchase-without-balance-check"], [])


if __name__ == "__main__":
    unittest.main()
