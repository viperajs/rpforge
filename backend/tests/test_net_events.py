"""net-event-not-registered (net_events.py) and its data
(data/framework_contracts.json, written by tools/sync_framework_contracts.py).

    python3 tests/test_net_events.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tools"))

import native_check  # noqa: E402
import security_scan  # noqa: E402
import sync_framework_contracts as sync  # noqa: E402
import verify_pipeline  # noqa: E402

RULE = "net-event-not-registered"
DATA = BACKEND / "data" / "framework_contracts.json"
AS_GENERATED = HERE / "fixtures" / "as_generated"

MANIFEST = """fx_version 'cerulean'
game 'gta5'
shared_scripts { '@ox_lib/init.lua', 'config.lua' }
client_scripts { 'client.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }
dependencies { 'qb-core', 'ox_lib', 'oxmysql' }
"""
ESX_MANIFEST = MANIFEST.replace("'qb-core'", "'es_extended'")
QBOX_MANIFEST = MANIFEST.replace("'qb-core'", "'qbx_core'")
LOADED = "AddEventHandler('QBCore:Client:OnPlayerLoaded', function() print('hi') end)\n"


def load(root: Path) -> "list[dict]":
    return [{"name": p.relative_to(root).as_posix(), "content": p.read_text(encoding="utf-8")}
            for p in sorted(root.rglob("*")) if p.is_file()]


def found(client="", framework="QBCore", manifest=MANIFEST, server="-- server", config="Config = {}", extra=()):
    files = [{"name": "fxmanifest.lua", "content": manifest}, {"name": "config.lua", "content": config},
             {"name": "client.lua", "content": client}, {"name": "server.lua", "content": server}, *extra]
    return [f for f in security_scan.scan(files, framework) if f["rule"] == RULE]


class FiringTest(unittest.TestCase):
    def test_a_qbcore_event_with_addeventhandler_alone(self):
        (f,) = found("local x = 1\n" + LOADED)
        self.assertEqual((f["severity"], f["file"], f["line"]), ("high", "client.lua", 2))
        self.assertIn("QBCore:Client:OnPlayerLoaded", f["message"])
        self.assertIn("RegisterNetEvent", f["fix"])

    def test_an_esx_event(self):
        for name in ("esx:playerLoaded", "esx:setJob"):
            with self.subTest(name):
                self.assertEqual(len(found(f"AddEventHandler('{name}', function(p) end)", "ESX", ESX_MANIFEST)), 1)

    def test_a_qbox_event(self):
        self.assertEqual(len(found("AddEventHandler('QBCore:Client:OnJobUpdate', function(job) end)",
                                   "Qbox", QBOX_MANIFEST)), 1)

    def test_one_finding_an_event_names_the_other_lines(self):
        (f,) = found(LOADED * 3)
        self.assertEqual(f["line"], 1)
        self.assertIn("lines 2, 3", f["message"])

    def test_registering_it_on_the_server_does_not_help_the_client(self):
        self.assertEqual(len(found(LOADED, server="RegisterNetEvent('QBCore:Client:OnPlayerLoaded')")), 1)

    def test_the_framework_comes_from_the_manifest_when_nobody_names_it(self):
        self.assertEqual(len(found(LOADED, None)), 1)


class QuietTest(unittest.TestCase):
    def test_registered_in_the_same_file_or_another_client_script(self):
        reg = "RegisterNetEvent('QBCore:Client:OnPlayerLoaded')\n"
        self.assertEqual(found(reg + LOADED), [])
        self.assertEqual(found(LOADED + reg), [])
        self.assertEqual(found(LOADED, config=reg), [])
        self.assertEqual(found("RegisterNetEvent('QBCore:Client:OnPlayerLoaded', function() end)\n" + LOADED), [])
        self.assertEqual(found("RegisterServerEvent('QBCore:Client:OnPlayerLoaded')\n" + LOADED), [])

    def test_registered_by_a_loop_over_names(self):
        self.assertEqual(found("for _, e in ipairs({ 'QBCore:Client:OnPlayerLoaded' }) do RegisterNetEvent(e) end\n"
                               + LOADED), [])
        self.assertEqual(found("for _, e in ipairs(Config.Events) do RegisterNetEvent(e) end\n" + LOADED), [])

    def test_registered_by_esx_securenetevent(self):
        self.assertEqual(found("ESX.SecureNetEvent('esx:setJob', function() end)\n"
                               "AddEventHandler('esx:setJob', function() end)", "ESX", ESX_MANIFEST), [])

    def test_registered_by_the_frameworks_own_import(self):
        # es_extended/imports.lua runs in this resource and registers esx:playerLoaded.
        manifest = ESX_MANIFEST.replace("'@ox_lib/init.lua'", "'@ox_lib/init.lua', '@es_extended/imports.lua'")
        self.assertEqual(found("AddEventHandler('esx:playerLoaded', function() end)", "ESX", manifest), [])
        self.assertEqual(len(found("AddEventHandler('esx:setJob', function() end)", "ESX", manifest)), 1)
        manifest = QBOX_MANIFEST.replace("{ 'client.lua' }", "{ '@qbx_core/modules/playerdata.lua', 'client.lua' }")
        unload = "AddEventHandler('QBCore:Client:OnPlayerUnload', function() end)"
        self.assertEqual(found(unload, "Qbox", manifest), [])
        self.assertEqual(len(found(unload, "Qbox", QBOX_MANIFEST)), 1)
        self.assertEqual(found("local QBX = require '@qbx_core.modules.playerdata'\n" + unload, "Qbox",
                               QBOX_MANIFEST), [])

    def test_an_import_nobody_knows_may_register_it(self):
        self.assertEqual(found(LOADED, manifest=MANIFEST.replace("'client.lua'", "'@my_bridge/client.lua', 'client.lua'")), [])
        self.assertEqual(found("require '@my_bridge.client'\n" + LOADED), [])
        # … but a server import runs on the other side.
        self.assertEqual(len(found(LOADED, manifest=MANIFEST.replace("'server.lua'", "'@my_bridge/server.lua', 'server.lua'"))), 1)

    def test_an_event_the_framework_fires_on_the_client_itself(self):
        # qbx_core triggers OnPlayerLoaded locally, qb-core OnJobUpdate.
        self.assertEqual(found(LOADED, "Qbox", QBOX_MANIFEST), [])
        self.assertEqual(found("AddEventHandler('QBCore:Client:OnJobUpdate', function() end)"), [])
        self.assertEqual(found("AddEventHandler('QBCore:Player:SetPlayerData', function() end)"), [])
        self.assertEqual(found("AddEventHandler('esx:onPlayerDeath', function() end)", "ESX", ESX_MANIFEST), [])

    def test_a_resource_for_both_frameworks(self):
        self.assertEqual(found(LOADED, "QBCore", MANIFEST.replace("'qb-core'", "'qb-core', 'qbx_core'")), [])

    def test_an_event_the_resource_fires_itself(self):
        self.assertEqual(found(LOADED + "TriggerEvent('QBCore:Client:OnPlayerLoaded')"), [])

    def test_other_events_and_other_sides(self):
        self.assertEqual(found("AddEventHandler('onResourceStop', function() end)\n"
                               "AddEventHandler('my-shop:client:open', function() end)\n"
                               "AddEventHandler(Config.LoadedEvent, function() end)"), [])
        self.assertEqual(found("", server=LOADED), [])
        self.assertEqual(found("", config=LOADED), [])          # both sides load config.lua

    def test_another_frameworks_event(self):
        self.assertEqual(found("AddEventHandler('esx:playerLoaded', function() end)"), [])
        self.assertEqual(found(LOADED, "Standalone", MANIFEST.replace("'qb-core', ", "")), [])

    def test_a_script_that_cannot_be_read_may_register_it(self):
        broken = {"name": "events.lua", "content": "RegisterNetEvent('QBCore:Client:OnPlayerLoaded' ("}
        manifest = MANIFEST.replace("{ 'client.lua' }", "{ 'events.lua', 'client.lua' }")
        self.assertEqual(found(LOADED, manifest=manifest, extra=[broken]), [])
        self.assertEqual(found(LOADED, manifest=manifest), [])                     # listed, and not among the files

    def test_no_manifest_and_red_dead(self):
        files = [{"name": "client.lua", "content": LOADED}]
        self.assertEqual([f for f in security_scan.scan(files, "QBCore") if f["rule"] == RULE], [])
        self.assertEqual(found(LOADED, manifest=MANIFEST.replace("gta5", "rdr3")), [])


class RealCaseTest(unittest.TestCase):
    def test_the_huds_saved_settings_never_load(self):
        files = load(AS_GENERATED / "rpf_hud")
        for framework in ("QBCore", None):
            with self.subTest(framework):
                hits = [f for f in security_scan.scan(files, framework) if f["rule"] == RULE]
                self.assertEqual([(f["file"], f["line"], f["severity"]) for f in hits], [("client.lua", 23, "high")])

    def test_it_joins_the_one_correction(self):
        report = verify_pipeline.static_report(load(AS_GENERATED / "rpf_hud"), "QBCore", None, "hud")
        self.assertIn(RULE, [f["rule"] for f in verify_pipeline.retry_findings(report)])
        self.assertNotIn(RULE, " ".join(verify_pipeline.blocking_errors(report)))


class SyncTest(unittest.TestCase):
    """What the tool reads out of the official resources, on small copies."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

        def write(name, text):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

        esx = "esx-framework/esx_core/[core]/es_extended"
        write(f"{esx}/fxmanifest.lua", "client_script 'client.lua'\nserver_scripts { 'server.lua', 'player.lua' }\n")
        write(f"{esx}/server.lua",
              "xPlayer.triggerEvent('esx:playerLoaded', xPlayer)\nTriggerEvent('esx:playerLoaded', src)\n"
              "TriggerClientEvent('esx:onBoth', -1)\nTriggerClientEvent('chat:addMessage', -1)\n"
              "-- TriggerClientEvent('esx:commentedOut', -1)\n")
        write(f"{esx}/player.lua",
              "function self.triggerEvent(eventName, ...)\n  TriggerClientEvent(eventName, self.source, ...)\nend\n"
              "function self.setJob()\n  self.triggerEvent('esx:setJob', job)\nend\n")
        write(f"{esx}/client.lua", "TriggerEvent('esx:onBoth')\n")
        write(f"{esx}/imports.lua", "RegisterNetEvent('esx:playerLoaded', function() end)\n"
                                    "ESX.SecureNetEvent('esx:onPlayerLogout', function() end)\n")
        write(f"{esx}/es_extended.sql", "CREATE TABLE IF NOT EXISTS `users` (\n `identifier` VARCHAR(60)\n);\n")
        write("qbcore-framework/qb-core/fxmanifest.lua", "server_script 'server.lua'\n")
        write("qbcore-framework/qb-core/server.lua", "TriggerClientEvent('QBCore:Client:OnPlayerLoaded', src)\n")
        write("qbcore-framework/qb-spawn/fxmanifest.lua", "client_script 'client.lua'\n")
        write("qbcore-framework/qb-spawn/client.lua", "TriggerEvent('QBCore:Client:OnPlayerLoaded')\n")
        write("Qbox-project/qbx_core/fxmanifest.lua", "server_script 'server.lua'\n")
        write("Qbox-project/qbx_core/server.lua", "TriggerClientEvent('QBCore:Client:SetDuty', src, true)\n")
        self.data = sync.build(self.root)

    def test_events_sent_from_the_server_also_through_the_frameworks_own_function(self):
        self.assertEqual(self.data["events"]["ESX"]["from_server"], ["esx:onBoth", "esx:playerLoaded", "esx:setJob"])
        self.assertEqual(self.data["events"]["Qbox"]["from_server"], ["QBCore:Client:SetDuty"])

    def test_events_any_of_its_resources_fires_on_the_client(self):
        self.assertEqual(self.data["events"]["ESX"]["on_the_client"], ["esx:onBoth"])
        self.assertEqual(self.data["events"]["QBCore"]["on_the_client"], ["QBCore:Client:OnPlayerLoaded"])

    def test_what_an_import_registers(self):
        self.assertEqual(self.data["imports"]["@es_extended/imports.lua"], ["esx:onPlayerLogout", "esx:playerLoaded"])

    def test_the_tables_the_official_resources_create(self):
        self.assertEqual(self.data["tables"], ["users"])


class DataTest(unittest.TestCase):
    """The committed lists."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(DATA.read_text(encoding="utf-8"))

    def test_it_names_the_pinned_commits(self):
        pinned = {row["repo"]: row["commit"] for row in sync.framework_corpus.sources()}
        named = {s["repo"]: s["commit"] for s in self.data["sources"]}
        for repo in ("qbcore-framework/qb-core", "Qbox-project/qbx_core", "esx-framework/esx_core"):
            self.assertEqual(named[repo], pinned[repo])
        self.assertEqual(named, {repo: pinned[repo] for repo in named})

    def test_events_everyone_knows(self):
        events = self.data["events"]
        self.assertIn("QBCore:Client:OnPlayerLoaded", events["QBCore"]["from_server"])
        self.assertNotIn("QBCore:Client:OnPlayerLoaded", events["QBCore"]["on_the_client"])
        self.assertIn("QBCore:Client:OnPlayerLoaded", events["Qbox"]["on_the_client"])
        for name in ("esx:playerLoaded", "esx:setJob", "esx:setAccountMoney"):
            self.assertIn(name, events["ESX"]["from_server"])
            self.assertNotIn(name, events["ESX"]["on_the_client"])

    def test_every_import_the_native_check_knows_is_listed(self):
        self.assertEqual({k.lower() for k in self.data["imports"]}, set(native_check.IMPORTS))

    def test_the_frameworks_own_tables(self):
        for name in ("players", "player_vehicles", "users", "owned_vehicles"):
            self.assertIn(name, self.data["tables"])


if __name__ == "__main__":
    unittest.main()
