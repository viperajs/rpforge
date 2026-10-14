"""Unit tests for the auto-derived ScriptForge README.md (readme_generator).

Run directly:  python3 tests/test_readme_generator.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from readme_generator import (
    build_fix_notes,
    build_readme,
    build_readme_file,
    extract_config_entries,
    extract_database_info,
    extract_dependencies,
    extract_items,
    extract_money_accounts,
    extract_required_jobs,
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

    def test_upsert_column_is_not_a_table_across_lines_or_spaces(self):
        # Generated queries are often written over several lines in a [[ ]]
        # string: `KEY` and `UPDATE` then sit apart, as they may with two spaces.
        for gap in ("\n  ", "  ", "\t", " \r\n    "):
            code = ("MySQL.prepare([[\n  INSERT INTO stashes (id, label) VALUES (?, ?)\n"
                    f"  ON DUPLICATE KEY{gap}UPDATE label = VALUES(label)\n]], {{ id, label }})")
            files = [{"name": "server.lua", "language": "lua", "content": code}]
            self.assertEqual(extract_database_info(files, [])["tables"], ["stashes"], repr(gap))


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
        self.assertNotIn("config.lua", md)

    def test_config_step_only_names_a_config_the_resource_has(self):
        """The last install step said "Review `config.lua`" for every resource,
        also one that ships none (the server owner looked for a file that does
        not exist). It names the resource's own config — in a folder too, or
        one a conversion's upload left out — and otherwise just restarts."""
        manifest = {"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'"}
        code = [{"name": "client.lua", "content": CLIENT},
                {"name": "server.lua", "content": "RegisterCommand('lab', function(source) end)\n"}]
        md = build_readme([manifest] + code, "QBCore", "Lab")
        self.assertNotIn("config.lua", md)
        self.assertIn("3. Restart the server (or `refresh` + `ensure lab`).", md)

        md = build_readme(make_files(), "QBCore", "Lab")
        self.assertIn("Review `config.lua`, then restart the server (or `refresh` + `ensure lab`).", md)

        nested = [manifest, {"name": "shared/config.lua", "content": CONFIG}] + code
        md = build_readme(nested, "QBCore", "Lab")
        self.assertIn("3. Review `shared/config.lua`, then restart the server (or `refresh` + `ensure lab`).", md)

        md = build_readme([manifest] + code, "QBCore", "Lab", keep_files=["config.lua"])
        self.assertIn("Review `config.lua`, then restart the server", md)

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


class FixNotesTest(unittest.TestCase):
    def test_article_before_the_framework(self):
        # ESX is said letter by letter ("ee-ess-ex"): an ESX resource.
        def head(framework):
            notes = build_fix_notes("Fix: shop.zip", framework, {"wrong": ["x"], "changed": ["y"]}, [])
            return notes["content"].splitlines()[2]
        self.assertEqual(head("ESX"), "Fixed by RP Forge ScriptForge (Fix my script) — an ESX resource.")
        for framework in ("QBCore", "Qbox", "Standalone"):
            with self.subTest(framework=framework):
                self.assertEqual(head(framework),
                                 f"Fixed by RP Forge ScriptForge (Fix my script) — a {framework} resource.")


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


class GoPostalReadmeTest(unittest.TestCase):
    """qb-gopostal: its README never said the `gopostal` job had to be added
    to qb-core/shared/jobs.lua, asked for a manual sql/install.sql import, and
    a source-zip ox_lib ("Unable to load UI") took `interact` down with it."""

    GOPOSTAL_SERVER = """local QBCore = exports['qb-core']:GetCoreObject()
MySQL.ready(function()
    MySQL.query.await([[CREATE TABLE IF NOT EXISTS `gopostal_profiles` (
        `citizenid` VARCHAR(50) NOT NULL PRIMARY KEY,
        `level` INT NOT NULL DEFAULT 1
    )]])
end)
RegisterNetEvent('qb-gopostal:server:start', function()
    local Player = QBCore.Functions.GetPlayer(source)
    if not Player or Player.PlayerData.job.name ~= Config.Job then return end
end)
"""
    MANIFEST = """fx_version 'cerulean'
game 'gta5'
shared_scripts { '@ox_lib/init.lua', 'config.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }
dependencies { 'qb-core', 'ox_lib', 'oxmysql' }
"""
    SQL = """CREATE TABLE IF NOT EXISTS `gopostal_profiles` (
    `citizenid` VARCHAR(50) NOT NULL PRIMARY KEY,
    `level` INT NOT NULL DEFAULT 1
);
"""

    def _files(self, server=None, sql=True, config="Config = {}\nConfig.Job = 'gopostal'\n"):
        files = [{"name": "fxmanifest.lua", "content": self.MANIFEST},
                 {"name": "config.lua", "content": config},
                 {"name": "server.lua", "content": server or self.GOPOSTAL_SERVER}]
        if sql:
            files.append({"name": "sql/install.sql", "content": self.SQL})
        return files

    def test_release_only_dependencies_name_the_release_zip(self):
        readme = build_readme(self._files(), "QBCore", "GoPostal job")
        self.assertIn("- `ox_lib` — install the release build "
                      "(https://github.com/overextended/ox_lib/releases/latest/download/ox_lib.zip), "
                      "not GitHub's \"Code → Download ZIP\"", readme)
        self.assertIn("https://github.com/overextended/oxmysql/releases/latest/download/oxmysql.zip", readme)
        self.assertIn("- `qb-core`\n", readme)

    def test_job_the_framework_does_not_ship_gets_a_setup_section(self):
        files = self._files()
        self.assertEqual(extract_required_jobs(files, "QBCore"), ["gopostal"])
        readme = build_readme(files, "QBCore", "GoPostal job")
        self.assertIn("## Job Setup", readme)
        self.assertIn("This script checks for the `gopostal` job, which QBCore does not ship.", readme)
        self.assertIn("add it to `QBCore.Shared.Jobs` in `qb-core/shared/jobs.lua` and restart the server", readme)
        self.assertIn("gopostal = { label = 'Gopostal', defaultDuty = true, offDutyPay = false, "
                      "grades = { ['0'] = { name = 'Employee', payment = 50 } } },", readme)
        self.assertIn("`/setjob <id> gopostal 0`", readme)
        self.assertIn("Add the job from Job Setup if your server does not have it yet.", readme)

    def test_job_setup_per_framework(self):
        literal = "if xPlayer.job.name ~= 'gopostal' then return end"
        esx = build_readme([{"name": "server.lua", "content": literal}], "ESX", "GoPostal")
        self.assertIn("INSERT INTO `jobs` (`name`, `label`) VALUES ('gopostal', 'Gopostal');", esx)
        self.assertIn("VALUES ('gopostal', 0, 'employee', 'Employee', 50, '{}', '{}');", esx)
        self.assertIn("`/refreshjobs`", esx)
        qbox = build_readme([{"name": "server.lua", "content": "if QBX.PlayerData.job.name == 'gopostal' then end"}],
                            "Qbox", "GoPostal")
        self.assertIn("`qbx_core/shared/jobs.lua`", qbox)
        self.assertIn("['gopostal'] = { label = 'Gopostal', defaultDuty = true, offDutyPay = false, "
                      "grades = { [0] = { name = 'Employee', payment = 50 } } },", qbox)
        reversed_check = [{"name": "server.lua", "content": "if 'courier' == xPlayer.getJob().name then end"}]
        self.assertEqual(extract_required_jobs(reversed_check, "ESX"), ["courier"])
        self.assertEqual(extract_required_jobs(reversed_check, "Standalone"), [])

    def test_jobs_the_framework_ships_need_no_setup(self):
        for framework, job in (("QBCore", "garbage"), ("QBCore", "police"), ("Qbox", "bcso"),
                               ("ESX", "ambulance")):
            with self.subTest(framework=framework, job=job):
                files = [{"name": "server.lua", "content": f"if Player.PlayerData.job.name == '{job}' then end"}]
                self.assertEqual(extract_required_jobs(files, framework), [])
                self.assertNotIn("## Job Setup", build_readme(files, framework, "x"))
        # A commented-out check is not one.
        commented = [{"name": "server.lua", "content": "-- if PlayerData.job.name == 'gopostal' then end"}]
        self.assertEqual(extract_required_jobs(commented, "QBCore"), [])

    def test_tables_created_on_start_need_no_import(self):
        files = self._files()
        db = extract_database_info(files, ["oxmysql"])
        self.assertEqual(db["auto_tables"], ["gopostal_profiles"])
        readme = build_readme(files, "QBCore", "GoPostal job")
        self.assertIn("It creates its tables (`gopostal_profiles`) itself when it starts, "
                      "so there is nothing to import.", readme)
        self.assertIn("`sql/install.sql` has the same schema if you prefer to create them yourself.", readme)
        self.assertNotIn("Run the included", readme)
        self.assertNotIn("Apply the database setup above.", readme)

    def test_a_schema_the_code_never_runs_still_needs_the_import(self):
        # Only in sql/install.sql, or only in a Lua comment: nothing creates it.
        query_only = self.GOPOSTAL_SERVER.split("RegisterNetEvent", 1)[1]
        for server in ("RegisterNetEvent" + query_only,
                       "--[[ CREATE TABLE IF NOT EXISTS `gopostal_profiles` (`citizenid` VARCHAR(50)) ]]\n"
                       "MySQL.scalar.await('SELECT level FROM gopostal_profiles WHERE citizenid = ?', { 'x' })"):
            with self.subTest(server=server[:40]):
                files = self._files(server=server)
                self.assertEqual(extract_database_info(files, ["oxmysql"])["auto_tables"], [])
                readme = build_readme(files, "QBCore", "GoPostal job")
                self.assertIn("Run the included `sql/install.sql` against your server database", readme)
                self.assertIn("Apply the database setup above.", readme)
        # A .sql table the Lua does not create keeps the import, too.
        extra = self.SQL + "CREATE TABLE IF NOT EXISTS `gopostal_routes` (`id` INT);\n"
        files = self._files()[:-1] + [{"name": "sql/install.sql", "content": extra}]
        self.assertEqual(extract_database_info(files, ["oxmysql"])["auto_tables"], [])

    def test_a_sql_file_with_more_than_the_schema_still_needs_the_import(self):
        """The Lua creating every table a .sql defines made the README call the
        file an optional copy, "nothing to import" — also when it held the
        items, a new column or seed rows (or held only those: no CREATE TABLE
        at all), which then never reached the owner's database."""
        for name, sql in (
                ("sql/install.sql", self.SQL + "-- the packages\n"
                                    "ALTER TABLE `users` ADD COLUMN `courier_xp` INT NOT NULL DEFAULT 0;\n"
                                    "INSERT INTO `items` (`name`, `label`, `weight`) VALUES ('package', 'Package', 1);\n"),
                ("items.sql", "INSERT INTO `items` (`name`, `label`, `weight`) VALUES ('package', 'Package', 1);\n")):
            with self.subTest(name=name):
                files = self._files()[:-1] + [{"name": name, "content": sql}]
                self.assertEqual(extract_database_info(files, ["oxmysql"])["auto_tables"], [])
                readme = build_readme(files, "ESX", "Courier job")
                self.assertNotIn("nothing to import", readme)
                self.assertIn(f"Run the included `{name}` against your server database", readme)
                self.assertIn("Apply the database setup above.", readme)
        # Comments and blank lines next to the schema are still just the schema.
        files = self._files()[:-1] + [{"name": "sql/install.sql",
                                       "content": "/* GoPostal */\n-- profiles\n" + self.SQL + "\n# end\n"}]
        self.assertEqual(extract_database_info(files, ["oxmysql"])["auto_tables"], ["gopostal_profiles"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
