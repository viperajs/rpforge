"""Unit tests for the auto-derived ScriptForge README.md (readme_generator).

Run directly:  python3 tests/test_readme_generator.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from readme_generator import (
    build_readme,
    build_readme_file,
    extract_config_entries,
    extract_database_info,
    extract_dependencies,
    extract_items,
    extract_money_accounts,
)


MANIFEST = """fx_version 'cerulean'
game 'gta5'

shared_scripts { '@ox_lib/init.lua', 'config.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }
client_script 'client.lua'

dependencies {
    'qb-core',
    'ox_lib',
    'oxmysql',
}
"""

CONFIG = """Config = {}

Config.RequiredJob = 'chemist'      -- job needed to craft
Config.CraftTime = 30000            -- progress bar ms
Config.RewardItem = 'coke_brick'
Config.PoliceAlertChance = 75       -- % chance to alert police
Config.Locations = {
    vector3(1089.2, -3101.4, -39.0),
}
"""

SERVER = """local QBCore = exports['qb-core']:GetCoreObject()

RegisterNetEvent('drualab:craft', function()
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    local item = Player.Functions.GetItemByName('coca_leaf')
    if not item then return end
    local removed = Player.Functions.RemoveItem('coca_leaf', 5)
    if not removed then return end
    Player.Functions.AddItem(Config.RewardItem, 1)
    Player.Functions.AddMoney('black_money', 500, 'drug-lab')
    MySQL.insert('INSERT INTO drug_lab_stats (citizenid, crafted) VALUES (?, ?)', { Player.PlayerData.citizenid, 1 })
end)
"""

CLIENT = """local QBCore = exports['qb-core']:GetCoreObject()
-- client logic here
"""

SQL_FILE = """CREATE TABLE IF NOT EXISTS `drug_lab_stats` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `citizenid` VARCHAR(50) NOT NULL,
    `crafted` INT DEFAULT 0
);
"""


def make_files(with_sql=False):
    files = [
        {"name": "fxmanifest.lua", "language": "lua", "content": MANIFEST},
        {"name": "config.lua", "language": "lua", "content": CONFIG},
        {"name": "server.lua", "language": "lua", "content": SERVER},
        {"name": "client.lua", "language": "lua", "content": CLIENT},
    ]
    if with_sql:
        files.append({"name": "schema.sql", "language": "sql", "content": SQL_FILE})
    return files


# ─── Dependencies ─────────────────────────────────────────────────────────────

class DependenciesTest(unittest.TestCase):
    def test_dependencies_block(self):
        deps = extract_dependencies(MANIFEST)
        self.assertIn("qb-core", deps)
        self.assertIn("ox_lib", deps)
        self.assertIn("oxmysql", deps)

    def test_at_imports_counted_once(self):
        # '@ox_lib/init.lua' must not duplicate the block entry.
        deps = extract_dependencies(MANIFEST)
        self.assertEqual(deps.count("ox_lib"), 1)

    def test_dependency_single_line(self):
        deps = extract_dependencies("dependency 'ox_target'\ngame 'gta5'")
        self.assertEqual(deps, ["ox_target"])

    def test_no_dependencies(self):
        self.assertEqual(extract_dependencies("fx_version 'cerulean'\ngame 'gta5'"), [])


# ─── Items ────────────────────────────────────────────────────────────────────

class ItemsTest(unittest.TestCase):
    def test_direct_item_refs(self):
        items = extract_items(make_files())
        self.assertIn("coca_leaf", items)

    def test_config_indirect_item_resolved(self):
        # AddItem(Config.RewardItem, 1) → 'coke_brick' via config.lua
        items = extract_items(make_files())
        self.assertIn("coke_brick", items)

    def test_no_duplicates(self):
        items = extract_items(make_files())
        self.assertEqual(len(items), len({i.lower() for i in items}))

    def test_ox_inventory_source_first(self):
        files = [{
            "name": "server.lua", "language": "lua",
            "content": "exports.ox_inventory:AddItem(src, 'lockpick', 1)",
        }]
        self.assertIn("lockpick", extract_items(files))

    def test_variable_arg_ignored(self):
        files = [{
            "name": "server.lua", "language": "lua",
            "content": "Player.Functions.AddItem(itemName, amount)",
        }]
        self.assertEqual(extract_items(files), [])


# ─── Money accounts ───────────────────────────────────────────────────────────

class MoneyAccountsTest(unittest.TestCase):
    def test_accounts_found(self):
        self.assertEqual(extract_money_accounts(make_files()), ["black_money"])

    def test_esx_account_money(self):
        files = [{
            "name": "server.lua", "language": "lua",
            "content": "xPlayer.addAccountMoney('bank', 100)\nxPlayer.removeAccountMoney('black_money', 50)",
        }]
        accounts = extract_money_accounts(files)
        self.assertIn("bank", accounts)
        self.assertIn("black_money", accounts)


# ─── Database ─────────────────────────────────────────────────────────────────

class DatabaseTest(unittest.TestCase):
    def test_db_detected_from_code_and_deps(self):
        db = extract_database_info(make_files(), ["oxmysql"])
        self.assertTrue(db["uses_db"])
        self.assertIn("drug_lab_stats", db["tables"])

    def test_sql_file_preferred(self):
        db = extract_database_info(make_files(with_sql=True), [])
        self.assertTrue(db["uses_db"])
        self.assertEqual(db["sql_files"], ["schema.sql"])
        self.assertTrue(any("drug_lab_stats" in s for s in db["create_statements"]))

    def test_no_db(self):
        files = [{"name": "client.lua", "language": "lua", "content": "print('hi')"}]
        self.assertFalse(extract_database_info(files, [])["uses_db"])


# ─── Config entries ───────────────────────────────────────────────────────────

class ConfigEntriesTest(unittest.TestCase):
    def test_entries_with_comments(self):
        entries = dict(
            (k, (v, c)) for k, v, c in extract_config_entries(make_files())
        )
        self.assertEqual(entries["Config.RequiredJob"], ("'chemist'", "job needed to craft"))
        self.assertEqual(entries["Config.CraftTime"][0], "30000")

    def test_multiline_table_placeholder(self):
        entries = dict((k, v) for k, v, _ in extract_config_entries(make_files()))
        self.assertEqual(entries["Config.Locations"], "{ … }")


# ─── Full README assembly ─────────────────────────────────────────────────────

class BuildReadmeTest(unittest.TestCase):
    def test_all_sections_present(self):
        md = build_readme(make_files(), "QBCore", "Drug lab script")
        self.assertIn("## Dependencies", md)
        self.assertIn("- `qb-core`", md)
        self.assertIn("## Required Items", md)
        self.assertIn("qb-core/shared/items.lua", md)
        self.assertIn("['coca_leaf']", md)
        self.assertIn("['coke_brick']", md)
        self.assertIn("## Money Accounts", md)
        self.assertIn("`black_money`", md)
        self.assertIn("not a standard QBCore account", md)
        self.assertIn("## Database Setup", md)
        self.assertIn("## Configuration", md)
        self.assertIn("Config.RequiredJob", md)
        self.assertIn("## Installation", md)
        self.assertIn("ensure drug_lab_script", md)

    def test_esx_items_as_sql(self):
        files = [{
            "name": "server.lua", "language": "lua",
            "content": "xPlayer.addInventoryItem('bread', 1)\nESX.RegisterUsableItem('bread', function() end)",
        }]
        md = build_readme(files, "ESX", "Bread script")
        self.assertIn("INSERT INTO `items`", md)
        self.assertIn("'bread'", md)

    def test_minimal_script_still_has_install(self):
        files = [{"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'\ngame 'gta5'"}]
        md = build_readme(files, "Standalone", "Tiny script")
        self.assertIn("## Installation", md)
        self.assertNotIn("## Required Items", md)
        self.assertNotIn("## Money Accounts", md)
        self.assertNotIn("## Database Setup", md)

    def test_installation_notes_appended(self):
        md = build_readme(make_files(), "QBCore", "Lab", "1. Do the thing")
        self.assertIn("## Notes from the Generator", md)
        self.assertIn("Do the thing", md)


class BuildReadmeFileTest(unittest.TestCase):
    def test_returns_file_dict(self):
        f = build_readme_file(make_files(), "QBCore", "Drug lab")
        self.assertEqual(f["name"], "README.md")
        self.assertEqual(f["language"], "markdown")
        self.assertTrue(f["content"].startswith("# Drug lab"))

    def test_skips_when_readme_exists(self):
        files = make_files() + [{"name": "README.md", "language": "markdown", "content": "hi"}]
        self.assertIsNone(build_readme_file(files, "QBCore", "x"))

    def test_skips_empty_output(self):
        self.assertIsNone(build_readme_file([], "QBCore", "x"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
