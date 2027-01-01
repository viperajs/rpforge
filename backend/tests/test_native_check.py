"""The FiveM native check (native_check.py) and its data
(data/natives_gta5.json, written by tools/sync_natives.py).

    python3 tests/test_native_check.py
"""
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tools"))

import native_check  # noqa: E402
import security_scan  # noqa: E402
import sync_natives  # noqa: E402

DATA = BACKEND / "data" / "natives_gta5.json"
LICENSE = BACKEND / "data" / "NATIVES_GTA5_LICENSE.txt"


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class SyncTest(unittest.TestCase):
    """What the tool reads out of the two repositories, on small copies of
    their files."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addon, self.docs = Path(tmp.name) / "addon", Path(tmp.name) / "docs"
        natives = "library/natives"
        _write(self.addon, "LICENSE", "MIT License\n\nCopyright (c) 2022 Overextended\n")
        _write(self.addon, f"{natives}/GTAV/HUD.lua",
               "---@meta\n\n---**`HUD` `client`**  \n---[Native Documentation](x)  \n---function Fake() end\n"
               "---@param text string\nfunction BeginTextCommandDisplayText(text) end\n\n"
               "SetTextEntry = BeginTextCommandDisplayText\n\n"
               "---**`HUD` `client`**  \nfunction AddBlipForCoord(x, y, z) end\n")
        _write(self.addon, f"{natives}/CFX-NATIVE/CFX.lua",
               "---@meta\n\n---**`CFX` `server`**  \nfunction DropPlayer(playerSrc, reason) end\n\n"
               "---**`CFX` `shared`**  \nfunction RegisterCommand(a, b, c) end\n\n"
               "---**`CFX` `server`**  \nfunction AddBlipForCoord(x, y, z) end\n")
        _write(self.addon, f"{natives}/RDR3/HUD.lua", "---**`HUD` `client`**  \nfunction OnlyInRedDead() end\n")
        _write(self.docs, "HUD/BeginTextCommandDisplayText.md",
               '---\nns: HUD\naliases: ["0xABCDEF01","_SET_TEXT_ENTRY"]\n---\n\n## BEGIN_TEXT_COMMAND_DISPLAY_TEXT\n')
        _write(self.docs, "WATER/RemoveExtraCalmingQuad.md", "---\nns: WATER\n---\n\n## REMOVE_EXTRA_CALMING_QUAD\n")
        self.data = sync_natives.build(self.addon, self.docs)

    def test_the_side_comes_from_the_comment_above_each_function(self):
        n = self.data["natives"]
        self.assertEqual((n["BeginTextCommandDisplayText"], n["DropPlayer"], n["RegisterCommand"]),
                         ("client", "server", "shared"))
        self.assertNotIn("Fake", n)

    def test_a_name_in_both_folders_gets_both_sides(self):
        self.assertEqual(self.data["natives"]["AddBlipForCoord"], "shared")

    def test_red_dead_is_never_read(self):
        self.assertNotIn("OnlyInRedDead", self.data["natives"])

    def test_aliases_of_both_repositories_name_the_native_they_stand_for(self):
        self.assertEqual(self.data["aliases"], {"SetTextEntry": "BeginTextCommandDisplayText",
                                                "N_0xabcdef01": "BeginTextCommandDisplayText"})

    def test_a_native_only_the_documentation_has_is_known(self):
        self.assertEqual(self.data["natives"]["RemoveExtraCalmingQuad"], "client")

    def test_the_commits_are_written_down(self):
        commits = {s["repo"]: s["commit"] for s in self.data["sources"]}
        self.assertEqual(commits["https://github.com/overextended/fivem-lls-addon"], sync_natives.ADDON_COMMIT)
        self.assertEqual(commits["https://github.com/citizenfx/natives"], sync_natives.DOCS_COMMIT)
        for commit in commits.values():
            self.assertRegex(commit, r"^[0-9a-f]{40}$")

    def test_a_file_whose_layout_changed_stops_the_sync(self):
        # A function with no side above it means the addon's format moved: guessing would
        # put every native on the wrong side.
        _write(self.addon, "library/natives/GTAV/PED.lua", "function PlayerPedId() end\n")
        with self.assertRaises(SystemExit):
            sync_natives.build(self.addon, self.docs)


class LuaNameTest(unittest.TestCase):
    """FiveM's own rule for a native's Lua name (ext/natives/codegen_out_lua.lua)."""

    def test_names(self):
        for native, lua in (("SET_TEXT_FONT", "SetTextFont"), ("_DRAW_TEXT", "DrawText"),
                            ("0x25FBB336DF1804CB", "N_0x25fbb336df1804cb"), ("_DRAW_LINE_2D", "DrawLine_2d"),
                            ("GET_PLAYER_INVINCIBLE_2", "GetPlayerInvincible_2"), ("WAIT", "Wait")):
            self.assertEqual(sync_natives.lua_name(native), lua)


MANIFEST = """fx_version 'cerulean'
game 'gta5'
client_scripts { 'client.lua' }
server_scripts { 'server.lua' }
shared_scripts { 'shared.lua' }
"""


def judge(client="", server="", shared="", manifest=MANIFEST, whole=True, **more):
    """The check over a small resource; more={'lib/x.lua': …} adds files."""
    files = {"client.lua": client, "server.lua": server, "shared.lua": shared, **more}
    m = security_scan.Manifest(manifest) if manifest is not None else None
    return native_check.judge([security_scan.LuaFile(n, c, "shared") for n, c in files.items()], m, whole=whole)


def found(*args, **kwargs):
    return [(f.rule, f.file, f.line, f.name) for f in judge(*args, **kwargs).findings]


UNKNOWN, WRONG = "native-unknown", "native-wrong-side"


class UnknownNativeTest(unittest.TestCase):
    def test_a_name_that_is_no_native(self):
        self.assertEqual(found(client="local x = 1\nSetTextProminent(true)\n"),
                         [(UNKNOWN, "client.lua", 2, "SetTextProminent")])

    def test_on_the_server_and_in_a_shared_file_too(self):
        self.assertEqual(found(server="GetEntityCoordinates(1)"), [(UNKNOWN, "server.lua", 1, "GetEntityCoordinates")])
        self.assertEqual(found(shared="GetEntityCoordinates(1)"), [(UNKNOWN, "shared.lua", 1, "GetEntityCoordinates")])

    def test_the_closest_real_name_is_suggested_when_one_is_close(self):
        def message(code):
            (f,) = judge(client=code).findings
            return f.message
        self.assertIn("GetEntityCoords", message("GetEntityCoordinates(1)"))
        self.assertIn("PlayerPedId", message("PlayerPedID()"))
        self.assertIn("SetVehicleNumberPlateText", message("SetVehicleNumberplateText(1, 'A')"))
        self.assertNotIn("closest", message("ShowTheBigHeistPanel()"))

    def test_a_name_that_says_something_else_is_not_suggested(self):
        # Close in letters, another thing in the game: the correction would teleport nobody.
        for name, wrong in (("SetEntityPosition", "SetEntityRotation"), ("StartPlayerSwitching", "StopPlayerSwitch"),
                            ("GetVehicleDoorLocked", "SetVehicleDoorsLocked")):
            with self.subTest(name):
                self.assertNotIn(wrong, judge(client=f"{name}(1)").findings[0].message)
        for name, native in (("NetworkDoesNetIdExist", "NetworkDoesNetworkIdExist"),
                             ("TaskPlayAnimation", "TaskPlayAnim"), ("SetPedArmor", "SetPedArmour"),
                             ("GetClosestVehicles", "GetClosestVehicle")):
            with self.subTest(name):
                self.assertIn(f"`{native}`", judge(client=f"{name}(1)").findings[0].message)

    def test_the_suggestion_runs_on_the_files_side(self):
        # DropPlayer is the server's; a client file is not told to call it.
        (f,) = judge(client="DropPlayers(1, 'x')").findings
        self.assertNotIn("DropPlayer`", f.message)
        (f,) = judge(server="DropPlayers(1, 'x')").findings
        self.assertIn("`DropPlayer`", f.message)

    def test_one_finding_per_name_and_file_with_the_other_lines(self):
        (f,) = judge(client="SetTextProminent(1)\nSetTextProminent(2)\n\nSetTextProminent(3)\n").findings
        self.assertEqual(f.line, 1)
        self.assertIn("lines 2, 4", f.message)

    def test_real_natives_old_names_and_the_runtime_are_known(self):
        self.assertEqual(found(client="""
            SetTextFont(4) AddTextComponentString('x') SetTextEntry('STRING') DrawText(0.5, 0.5)
            N_0x25fbb336df1804cb('STRING') DrawLine_2d(1, 1, 1, 1, 1, 1, 1, 1, 1) Wait(0)
            CreateThread(function() end) SetTimeout(1, function() end) TriggerServerEvent('a')
            RegisterNUICallback('a', function() end) SendNUIMessage({}) RegisterNetEvent('a') Entity(1) Player(1)
            """, server="""
            Wait(0) TriggerClientEvent('a', 1) GetPlayers() GetPlayerIdentifiers(1) PerformHttpRequest('x', print)
            RconPrint('x') RegisterServerEvent('a') TriggerEvent('a') SetPlayerName(1, 'a') SetPedHairColor(1, 1, 1)
            """), [])

    def test_only_a_direct_call_of_a_camelcase_name(self):
        self.assertEqual(found(client="""
            Config.OpenThing(1) QBCore.Functions.DoThing() obj:DoThing() exports['x']:DoThing()
            do_thing(1) dothing(1) DO_THING(1) Some_Thing(1) drawText3D(1)
            local x = DoThing
            """), [])


class DefinedInTheResourceTest(unittest.TestCase):
    def quiet(self, **files):
        self.assertEqual(found(**files), [])

    def test_a_function_of_any_file(self):
        self.quiet(client="ShowHelp('x')", shared="function ShowHelp(t) print(t) end")
        self.quiet(client="ShowHelp('x')", shared="ShowHelp = function(t) print(t) end")
        self.quiet(client="ShowHelp('x')", shared="_G.ShowHelp = print")
        self.quiet(client="ShowHelp('x')", shared="_G['ShowHelp'] = print")
        self.quiet(client="ShowHelp('x')", shared="function _G.ShowHelp(t) end")
        self.quiet(client="ShowHelp('x')", shared="rawset(_G, 'ShowHelp', print)")

    def test_a_resources_own_version_of_a_native(self):
        self.quiet(server="function PlayerPedId() return 1 end\nPlayerPedId()")

    def test_locals_parameters_and_loop_variables(self):
        self.quiet(client="local function ShowHelp() end\nShowHelp()")
        self.quiet(client="local ShowHelp = exports.x.ShowHelp\nShowHelp()")
        self.quiet(client="local function run(Callback) Callback() end")
        self.quiet(client="for _, Fn in pairs({}) do Fn() end")
        self.quiet(server="local function run(DrawMarker) DrawMarker() end")

    def test_a_name_that_is_tested(self):
        self.quiet(client="if ShowHelp then ShowHelp() end")
        self.quiet(client="local ok = ShowHelp and ShowHelp()")
        self.quiet(client="if type(ShowHelp) == 'function' then ShowHelp() end")
        self.quiet(client="if _G.ShowHelp then ShowHelp() end")
        self.quiet(client="if rawget(_G, 'ShowHelp') then ShowHelp() end")
        self.quiet(server="if DrawMarker then DrawMarker() end")

    def test_globals_the_code_makes_at_runtime(self):
        for code in ("for k, v in pairs(t) do _G[k] = v end", "for k, v in pairs(t) do rawset(_G, k, v) end",
                     "setmetatable(_G, { __index = t })", "local _ENV = t", "load(text)()"):
            with self.subTest(code):
                self.quiet(client="ShowHelp()", shared=code)

    def test_a_file_that_does_not_parse_may_define_it(self):
        self.quiet(client="ShowHelp()", shared="function ShowHelp( print('x' end")

    def test_a_script_that_was_not_sent_may_define_it(self):
        manifest = MANIFEST.replace("'client.lua'", "'client.lua', 'client/helpers.lua'")
        self.quiet(client="ShowHelp()", manifest=manifest)
        # … on its own side: the server's scripts are all here.
        self.assertEqual(found(server="ShowHelp()", manifest=manifest), [(UNKNOWN, "server.lua", 1, "ShowHelp")])
        # a page's script defines no Lua global
        page = MANIFEST.replace("'client.lua'", "'client.lua', 'client/helpers.js'")
        self.assertEqual(found(client="ShowHelp()", manifest=page), [(UNKNOWN, "client.lua", 1, "ShowHelp")])

    def test_a_pattern_may_name_files_that_were_not_sent(self):
        manifest = MANIFEST.replace("'client.lua'", "'*.lua'")
        self.quiet(client="ShowHelp()", manifest=manifest, whole=False)
        self.assertTrue(judge(client="ShowHelp()", manifest=manifest, whole=False).partial)
        self.assertEqual(len(found(client="ShowHelp()", manifest=manifest, whole=True)), 1)

    def test_no_manifest_says_nothing(self):
        self.quiet(client="ShowHelp()", server="PlayerPedId()", manifest=None)

    def test_a_file_the_manifest_does_not_load(self):
        self.quiet(**{"docs/items.lua": "ShowHelp()"})


class ImportTest(unittest.TestCase):
    def with_import(self, path, directive="shared_script"):
        return MANIFEST + f"{directive} '{path}'\n"

    def test_another_resources_file_may_define_it(self):
        for path in ("@PolyZone/client.lua", "@qb-core/shared/main.lua", "@qbx_core/modules/utils.lua"):
            with self.subTest(path):
                self.assertEqual(found(client="ShowHelp()", server="ShowHelp()", manifest=self.with_import(path)), [])

    def test_on_the_side_that_loads_it(self):
        manifest = self.with_import("@PolyZone/client.lua", "client_script")
        self.assertEqual(found(client="ShowHelp()", server="ShowHelp()", manifest=manifest),
                         [(UNKNOWN, "server.lua", 1, "ShowHelp")])

    def test_what_ox_lib_oxmysql_and_the_frameworks_define_is_known(self):
        for path, code in (("@ox_lib/init.lua", "SetInterval(print, 1) ClearInterval(1)"),
                           ("@es_extended/locale.lua", "TranslateCap('x') Translate('x')"),
                           ("@es_extended/imports.lua", ""), ("@oxmysql/lib/MySQL.lua", ""),
                           ("@qb-core/shared/locale.lua", ""), ("@qbx_core/modules/lib.lua", ""),
                           ("@qbx_core/modules/playerdata.lua", "")):
            with self.subTest(path):
                manifest = self.with_import(path)
                self.assertEqual(found(client=code, manifest=manifest), [])
                self.assertEqual(len(found(client="ShowHelp()", manifest=manifest)), 1)
        # … and only with the import
        self.assertEqual(found(client="SetInterval(print, 1)"), [(UNKNOWN, "client.lua", 1, "SetInterval")])

    def test_a_file_required_from_another_resource(self):
        for module, known in (("@some_lib.utils", False), ("@qbx_core.modules.utils", False),
                              ("@ox_lib.init", True), ("@qbx_core.modules.logger", True),
                              ("@qbx_core/modules/hooks", True), ("modules.own", True)):
            with self.subTest(module):
                code = f"local m = require '{module}'\nShowHelp()"
                self.assertEqual(len(found(server=code)), int(known))
                self.assertEqual(len(found(server=code.replace("require", "lib.load"))), int(known))

    def test_ox_libs_server_side_getactiveplayers(self):
        self.assertEqual(found(server="GetActivePlayers()"), [(WRONG, "server.lua", 1, "GetActivePlayers")])
        self.assertEqual(found(server="GetActivePlayers()", manifest=self.with_import("@ox_lib/init.lua")), [])


class WrongSideTest(unittest.TestCase):
    def test_client_natives_in_a_server_file(self):
        self.assertEqual(found(server="local ped = PlayerPedId()\nDrawMarker(1)\n"),
                         [(WRONG, "server.lua", 1, "PlayerPedId"), (WRONG, "server.lua", 2, "DrawMarker")])

    def test_a_server_native_in_a_client_file(self):
        self.assertEqual(found(client="DropPlayer(1, 'x')"), [(WRONG, "client.lua", 1, "DropPlayer")])

    def test_an_old_name_has_its_natives_side(self):
        self.assertEqual(found(server="DrawText(0.5, 0.5)"), [(WRONG, "server.lua", 1, "DrawText")])

    def test_natives_of_both_sides(self):
        both = "GetEntityCoords(1) CreateVehicle(1) GetHashKey('x') RegisterCommand('x', print) SetEntityCoords(1)"
        self.assertEqual(found(client=both, server=both), [])

    def test_shared_files_stay_quiet(self):
        self.assertEqual(found(shared="PlayerPedId() DropPlayer(1, 'x')"), [])
        both = MANIFEST.replace("server_scripts { 'server.lua' }", "server_scripts { 'server.lua', 'client.lua' }")
        self.assertEqual(found(client="PlayerPedId()", manifest=both), [])

    def test_code_that_asks_which_side_it_is_on(self):
        self.assertEqual(found(server="if not IsDuplicityVersion() then PlayerPedId() end"), [])

    def test_the_side_is_the_manifests_never_the_file_name(self):
        swapped = MANIFEST.replace("'client.lua'", "'TMP'").replace("'server.lua'", "'client.lua'").replace("'TMP'", "'server.lua'")
        self.assertEqual(found(server="PlayerPedId()", manifest=swapped), [])

    def test_it_does_not_need_every_file(self):
        manifest = MANIFEST.replace("'server.lua'", "'server.lua', 'server/*.lua'")
        self.assertEqual(found(server="PlayerPedId()", manifest=manifest, whole=False),
                         [(WRONG, "server.lua", 1, "PlayerPedId")])


class OtherGamesTest(unittest.TestCase):
    def test_redm_is_not_judged(self):
        for game in ("game 'rdr3'", "games { 'rdr3', 'gta5' }", "game 'common'",
                     "game 'gta5'\nrdr3_warning 'I acknowledge that this is a prerelease build of RedM'"):
            with self.subTest(game):
                self.assertEqual(found(client="CitizenDoThing()", server="PlayerPedId()",
                                       manifest=MANIFEST.replace("game 'gta5'", game)), [])

    def test_a_manifest_that_misspells_or_forgets_the_game_is(self):
        for game in ("game 'gtav'", ""):
            with self.subTest(game):
                self.assertEqual(len(found(server="PlayerPedId()", manifest=MANIFEST.replace("game 'gta5'", game))), 1)


class GeneratedResourceTest(unittest.TestCase):
    """The two heists of generated/ as the model wrote them: their report said PASS."""

    def test_the_bank_heists_settextprominent(self):
        for folder, line in (("rpf_bankheist", 9), ("rpf_bankheist_esx", 8)):
            with self.subTest(folder):
                root = Path(__file__).resolve().parent / "fixtures" / "as_generated" / folder
                files = [{"name": p.relative_to(root).as_posix(), "content": p.read_text(encoding="utf-8")}
                         for p in sorted(root.rglob("*.lua"))]
                hits = [f for f in security_scan.scan(files, None) if f["rule"] in (UNKNOWN, WRONG)]
                self.assertEqual([(f["rule"], f["severity"], f["file"], f["line"]) for f in hits],
                                 [(UNKNOWN, "high", "client.lua", line)])
                self.assertIn("SetTextProminent", hits[0]["message"])


class CostTest(unittest.TestCase):
    """The Script Checker is public: a crafted file must not cost more than a
    pass over it."""

    def test_a_file_of_nothing_but_unknown_names(self):
        code = "\n".join(f"SetVehicleThingNumber{i}Of{i * 7}(1)" for i in range(20_000))
        files = [security_scan.LuaFile("client.lua", code, "client")]
        started = time.process_time()
        result = native_check.judge(files, security_scan.Manifest(MANIFEST.replace("'server.lua'", "").replace(
            "'shared.lua'", "")), whole=True)
        self.assertEqual(len(result.findings), 20_000)
        self.assertLess(time.process_time() - started, 6.0)

    def test_a_name_as_long_as_the_file(self):
        # "Aaa…a_" was tried from every letter by a pattern with two stars.
        for name in ("A" + "a" * 100_000 + "_", "A" + "a" * 100_000, "A" * 100_000 + "a"):
            with self.subTest(name[-2:]):
                started = time.process_time()
                for f in judge(client=f"{name}(1)").findings:
                    self.assertLess(len(f.message), 380)
                self.assertLess(time.process_time() - started, 2.0)

    def test_one_name_called_everywhere_names_a_few_lines(self):
        (f,) = judge(client="SetTextProminent(1)\n" * 5000).findings
        self.assertLess(len(f.message), 380)


class DataTest(unittest.TestCase):
    """The committed list."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(DATA.read_text(encoding="utf-8"))

    def test_it_is_the_pinned_sync(self):
        commits = {s["repo"].rsplit("/", 1)[-1]: s["commit"] for s in self.data["sources"]}
        self.assertEqual(commits["fivem-lls-addon"], sync_natives.ADDON_COMMIT)
        self.assertEqual(commits["natives"], sync_natives.DOCS_COMMIT)
        self.assertGreaterEqual(len(self.data["natives"]), 7272)
        self.assertEqual(set(self.data["natives"].values()), {"client", "server", "shared"})

    def test_names_everyone_knows(self):
        n = self.data["natives"]
        for name, side in (("PlayerPedId", "client"), ("DrawMarker", "client"), ("DropPlayer", "server"),
                           ("GetEntityCoords", "shared"), ("CreateVehicle", "shared"), ("GetHashKey", "shared"),
                           ("RegisterCommand", "shared"), ("SetPlayerName", "server")):
            self.assertEqual(n.get(name), side, name)
        for name in ("SetTextProminent", "SetVehicleFuelPercentage", "GetEntityCoordinates"):
            self.assertNotIn(name, n)
            self.assertNotIn(name, self.data["aliases"])

    def test_the_old_names_are_known(self):
        for alias in ("AddTextComponentString", "SetTextEntry", "DrawText", "DrawNotification", "SetPedHairColor"):
            self.assertIn(alias, self.data["aliases"])
        for alias, native in self.data["aliases"].items():
            self.assertIn(native, self.data["natives"], alias)
            self.assertNotIn(alias, self.data["natives"])

    def test_the_licence_is_beside_it(self):
        text = LICENSE.read_text(encoding="utf-8")
        self.assertIn("MIT License", text)
        self.assertIn("Overextended", text)
        self.assertIn(sync_natives.ADDON_COMMIT, text)
        self.assertIn(sync_natives.DOCS_COMMIT, text)


if __name__ == "__main__":
    unittest.main()
