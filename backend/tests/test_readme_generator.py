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
    extract_runtime_constraints,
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

    def test_dependency_call_form(self):
        # esx_core's own manifests write dependencies({ ... }); a manifest is Lua.
        manifest = 'game("gta5")\ndependencies({\n\t"es_extended",\n\t"oxmysql",\n})\ndependency("ox_lib")\n'
        self.assertEqual(extract_dependencies(manifest), ["es_extended", "oxmysql", "ox_lib"])

    def test_runtime_constraints_are_not_installable_resources(self):
        manifest = ("dependencies { '/onesync', '/server:4500', 'ox_lib' }\n"
                    "dependency '/gameBuild:h4'\n"
                    "dependency '/native:0xE27C97A0'\n"
                    "dependencies { '/policy:subdir_file_mapping', '/onesync', 'qb-core' }")
        self.assertEqual(extract_dependencies(manifest), ["ox_lib", "qb-core"])
        self.assertEqual(set(extract_runtime_constraints(manifest)), {
            "/onesync", "/server:4500", "/gameBuild:h4", "/native:0xE27C97A0",
            "/policy:subdir_file_mapping",
        })
        readme = build_readme([{"name": "fxmanifest.lua", "content": manifest}], "QBCore", "audit")
        dependencies, requirements = readme.split("## Server Requirements")
        self.assertNotIn("onesync", dependencies)
        self.assertNotIn("server:4500", dependencies)
        self.assertIn("FXServer build 4500 or newer", requirements)
        self.assertIn("OneSync state awareness must be enabled", requirements)
        self.assertEqual(requirements.count("`/onesync`"), 1)

    def test_constraints_only_do_not_request_installation(self):
        files = [{"name": "fxmanifest.lua", "content": "dependency '/onesync'"}]
        readme = build_readme(files, "Standalone", "audit")
        self.assertIn("## Server Requirements", readme)
        self.assertNotIn("resources are installed and started", readme)
        self.assertNotIn("dependencies above are started", readme)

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

    def test_upsert_column_is_not_a_table(self):
        # A generated grid inventory's README listed `label` as a table.
        code = ("MySQL.prepare('INSERT INTO stashes (id, label) VALUES (?, ?) "
                "ON DUPLICATE KEY UPDATE label = VALUES(label)', { id, label })\n"
                "MySQL.prepare('UPDATE players SET inventory = ? WHERE citizenid = ?', { a, b })")
        files = [{"name": "server.lua", "language": "lua", "content": code}]
        self.assertEqual(sorted(extract_database_info(files, [])["tables"]), ["players", "stashes"])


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
        self.assertIn("ensure drug-lab-script", md)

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


class ReadmeAuditRegressionTest(unittest.TestCase):
    def test_installation_name_is_the_shared_resource_name(self):
        # The chat zip folder and Deploy to Server use resource_name() too, so
        # the README's `ensure` always names the folder the user actually has.
        from resource_name import resource_name
        for title, folder in (("police-hud", "police-hud"), ("Police  HUD", "police-hud"),
                              ("HUD!", "hud"), ("a" * 50, "a" * 24), ("", "resource")):
            with self.subTest(title=title):
                self.assertEqual(resource_name(title), folder)
                readme = build_readme([], "Standalone", title)
                self.assertIn(f"resources/{folder}/", readme)
                self.assertIn(f"ensure {folder}`", readme)

    def test_declared_manifest_name_wins_when_it_is_a_safe_folder_name(self):
        from resource_name import resource_name
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\nname 'qb-drug-lab'"}]
        self.assertEqual(resource_name("Drug lab with stations", files), "qb-drug-lab")
        self.assertIn("ensure qb-drug-lab`", build_readme(files, "QBCore", "Drug lab with stations"))
        unsafe = [{"name": "fxmanifest.lua", "content": "name 'Drug Lab Resource With A Long Name'"}]
        self.assertEqual(resource_name("Drug lab", unsafe), "drug-lab")

    def test_inline_sql_preserves_nested_types_quotes_and_options(self):
        sql = ("CREATE TABLE IF NOT EXISTS balances (id INT PRIMARY KEY, "
               "amount DECIMAL(10,2) DEFAULT 0, label VARCHAR(40) DEFAULT ') ; (', "
               "CHECK (amount >= (0))) ENGINE=InnoDB;")
        files = [{"name": "server.lua", "content": f"MySQL.query.await([[{sql}]])"}]
        readme = build_readme(files, "QBCore", "bank")
        self.assertIn(sql, readme)

    def test_sql_with_comments_and_multiple_tables(self):
        first = "CREATE TABLE a (id INT, /* ) */ amount DECIMAL(10,2));"
        second = "CREATE TABLE b (id INT, -- )\n name VARCHAR(20));"
        files = [{"name": "schema.sql", "content": first + "\n" + second}]
        self.assertEqual(extract_database_info(files, [])["create_statements"], [first, second])

    def test_incomplete_create_table_is_not_offered_for_execution(self):
        files = [{"name": "server.lua", "content": "MySQL.query.await([[CREATE TABLE a (amount DECIMAL(10,2)]])"}]
        self.assertEqual(extract_database_info(files, [])["create_statements"], [])

    def test_a_plan_title_gives_a_one_line_heading_and_a_slug_from_the_request(self):
        # The chat builds from a Prompt Builder plan that opens with a
        # "Framework: …" line; description[:80] made that the H1 and the
        # fallback folder ("# Framework: ESX (…).\n\nBuild a premi",
        # `ensure framework-esx-es`). script_title() is what the pipeline passes.
        from resource_name import resource_name, script_title
        plan = ("Framework: ESX (es_extended, Legacy dual-compat import required).\n\n"
                "Build a premium ESX HUD with circle, square and hexagon status shapes, a settings menu "
                "(/hudsettings), a custom pause menu and notifications.")
        title = script_title(plan)
        readme = build_readme([], "ESX", title)
        self.assertEqual(readme.split("\n\n", 1)[0],
                         "# Premium ESX HUD with circle, square and hexagon status shapes, a settings menu")
        self.assertEqual(resource_name(title), "premium-esx-hud-with")
        self.assertIn("ensure premium-esx-hud-with`", readme)
        self.assertNotIn("framework-esx", readme)


if __name__ == "__main__":
    unittest.main(verbosity=2)
