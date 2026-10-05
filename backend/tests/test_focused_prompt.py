import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ai_generator as ai
from script_prompt import generation_system_prompt, nui_design_prompt


class FocusedPromptTest(unittest.TestCase):
    def test_profiles_are_small_and_framework_specific(self):
        for framework in ('QBCore', 'Qbox', 'ESX', 'Standalone'):
            prompt = generation_system_prompt(framework)
            # Budget covers the NUI state-machine rules (view whitelist, stale
            # replies, remaining session time) that the personal-locker defect
            # class required. Raise it deliberately, never to silence a failure.
            # 11000 -> 11200 (2026-10-04) for the ESX HUD defect class: NUI
            # message/callback/focus contracts, cross-resource callable tables,
            # engine commands. Its layout and stat-source rules live in the NUI
            # design module, which only UI builds pay for. Measured: ESX 11129,
            # QBCore 11126, Qbox 11055, Standalone 10907 bytes.
            # 11200 -> 12500 (2026-10-05) for the qb-gopostal defect class,
            # which kept a generated job from starting or working on a real
            # server: runtime-detected interaction instead of a hard `interact`
            # dependency, tables created on start, failures printed to the
            # server console, work-vehicle keys for the server's plate (each
            # profile names its key export), a holstered weapon while carrying.
            # None of it is UI-only. Measured: ESX 12460, QBCore 12455,
            # Qbox 12347, Standalone 12106 bytes.
            self.assertLess(len(prompt.encode()), 12500)
            self.assertIn("never write `onesync 'on'`", prompt)
            self.assertIn('var VIEWS', prompt)
            self.assertIn('generation counter', prompt)
            self.assertIn('REMAINING session time', prompt)
            self.assertIn('NUI-ready callback is lifecycle synchronization', prompt)
            self.assertIn('server owns money', prompt)
            self.assertIn('atomic conditional UPDATE', prompt)
            self.assertIn('fxmanifest.lua', prompt)
            # The ESX HUD: `case 'open': break;` and an Escape gated on JS state
            # left a cursor and no menu; an undeclared name threw under strict.
            self.assertIn('non-empty JS branch on that key', prompt)
            self.assertIn('RegisterNUICallback of that exact name', prompt)
            self.assertIn('posts the close callback even if JS', prompt)
            self.assertIn('declared in the function that reads it', prompt)
            # ...without banning top-level state: the VIEWS template reads a
            # top-level `state`, and the scanner only flags a sibling's local.
            self.assertIn('or at top level', prompt)
            self.assertIn("never read another function's local", prompt)
            self.assertIn("var state = { mode: 'create' };", prompt)
            # type(ESX.GetPlayerData) ~= 'function' skipped every ESX read.
            self.assertIn("check type(fn) == 'function'", prompt)
            # pcall(ESX.GetPlayerData) still throws when ESX itself is nil.
            self.assertIn('nil-check the object, then call', prompt)
            self.assertIn('DropPlayer(source, reason)', prompt)
            self.assertNotIn('backdrop-filter:', prompt)
            # qb-gopostal hard-depended on darktrovx's `interact`, which the
            # test server did not have: FiveM refused to start the resource.
            text = ' '.join(prompt.split())
            self.assertIn("an integration detected at runtime (GetResourceState(name) == 'started') "
                          'is not one', text)
            self.assertIn('ox_target if started, else qb-target, else a proximity prompt '
                          '(lib.showTextUI when ox_lib is loaded, else native help text)', text)
            self.assertIn('never hard-depend on another interaction resource (e.g. interact)', text)
            # Its tables existed only in sql/install.sql: nothing read the
            # level, and no route ever started.
            self.assertIn("Create the resource's own tables on start (MySQL.ready, "
                          'CREATE TABLE IF NOT EXISTS) before the first query', text)
            self.assertIn('sql/install.sql is a copy, never a required import', text)
            # "Dispatch is unavailable" with nothing in the server console.
            self.assertIn('print why to the server console, not only to the player', text)
            # The van stayed locked: keys for a plate the client had not received.
            self.assertIn('Work vehicles: spawn on the server (CreateVehicleServerSetter, '
                          'wait for DoesEntityExist), set an 8-character uppercase plate there', text)
            self.assertIn('GiveKeys(plate, GetDisplayNameFromVehicleModel(GetEntityModel(veh)), true)', text)
            self.assertIn('then unlock it (SetVehicleDoorsLocked(veh, 1))', text)
            self.assertIn("Never key a plate the client guessed or read before the server's plate "
                          'replicated', text)
            # The parcel was carried with the weapon still in hand.
            self.assertIn("Holster the weapon before a carry animation (box, parcel): "
                          "SetCurrentPedWeapon(ped, GetHashKey('WEAPON_UNARMED'), true)", text)
        qb = generation_system_prompt('QBCore')
        self.assertIn("exports['qb-core']:GetCoreObject()", qb)
        self.assertNotIn('ESX.GetPlayerFromId', qb)
        self.assertNotIn('exports.qbx_core:GetPlayer', qb)
        esx = generation_system_prompt('ESX')
        self.assertIn('ESX.GetPlayerFromId', esx)
        self.assertNotIn("exports['qb-core']:GetCoreObject()", esx)
        self.assertIn('esx_status:onTick', esx)
        self.assertNotIn('esx_status:onTick', qb)
        # Each profile names its own key export. qb-vehiclekeys has had the
        # server GiveKeys(source, plate) export since 2023-07 and keeps
        # vehiclekeys:client:SetOwner only as a shim that looks the plate up on
        # the client (AcquireVehicleKeys took a network id in 2026-09);
        # qbx_vehiclekeys takes the vehicle entity.
        flat = {fw: ' '.join(generation_system_prompt(fw).split()) for fw in ('QBCore', 'Qbox', 'ESX')}
        self.assertIn("server exports['qb-vehiclekeys']:GiveKeys(src, plate)", flat['QBCore'])
        self.assertIn('not the deprecated client event vehiclekeys:client:SetOwner', flat['QBCore'])
        self.assertIn('exports.qbx_vehiclekeys:GiveKeys(src, vehicle) with the vehicle entity', flat['Qbox'])
        self.assertNotIn("exports['qb-vehiclekeys']", flat['Qbox'])
        self.assertIn('ESX has no standard vehicle-key resource', flat['ESX'])
        self.assertNotIn('vehiclekeys', generation_system_prompt('Standalone').split('## Selected framework')[1])

    def test_qb_vehiclekeys_integration_names_the_server_export(self):
        # qb-vehiclekeys 1.6: AcquireVehicleKeys takes a vehicle network id and
        # checks the player is within 7.5 m; a plate is rejected. Server code
        # grants with the GiveKeys export.
        phrase = ai._phrase_integration('keys', 'qb-vehiclekeys')
        self.assertIn("exports['qb-vehiclekeys']:GiveKeys(source, plate)", phrase)
        self.assertNotIn('AcquireVehicleKeys', phrase)

    def test_unknown_framework_fails_explicitly(self):
        with self.assertRaises(ValueError):
            generation_system_prompt('invented')

    def test_concurrent_generation_profiles_and_cleanup(self):
        seen = {}

        async def fake_complete(messages, model):
            await asyncio.sleep(0)
            seen[messages[0]['content']] = ai._load_system_prompt()[0]['text']
            return '', False, {}

        async def run():
            with mock.patch.object(ai, '_build_user_prompt', side_effect=lambda d, f, x: (d, f)), \
                 mock.patch.object(ai, '_claude_complete', side_effect=fake_complete), \
                 mock.patch.object(ai, '_finish_script', new=mock.AsyncMock(return_value={})): 
                await asyncio.gather(ai.generate_script('qb', 'QBCore'), ai.generate_script('esx', 'ESX'))
            self.assertIsNone(ai._generation_framework.get())

        asyncio.get_event_loop().run_until_complete(run())
        self.assertIn("exports['qb-core']", seen['qb'])
        self.assertNotIn('ESX.GetPlayerFromId', seen['qb'])
        self.assertIn('ESX.GetPlayerFromId', seen['esx'])

    def test_stream_and_validation_use_same_resolved_profile(self):
        seen = []

        async def fake_stream(*args, **kwargs):
            seen.append(ai._load_system_prompt()[0]['text'])
            yield 'chunk', 'partial'
            yield 'final', {'raw': 'partial', 'truncated': False, 'usage': {}}

        async def finish(*args, **kwargs):
            seen.append(ai._load_system_prompt()[0]['text'])
            raise ai.UnusableOutputError('test rejection')

        async def run():
            with mock.patch.object(ai, '_build_user_prompt', return_value=('description', 'ESX')), \
                 mock.patch.object(ai, '_claude_stream', fake_stream), \
                 mock.patch.object(ai, '_finish_script', side_effect=finish):
                with self.assertRaises(ai.UnusableOutputError):
                    async for _ in ai.stream_generate_script('description', 'QBCore'):
                        pass
            self.assertIsNone(ai._generation_framework.get())

        asyncio.get_event_loop().run_until_complete(run())
        self.assertEqual(seen[0], seen[1])
        self.assertIn('ESX.GetPlayerFromId', seen[0])


class NuiDesignModuleTest(unittest.TestCase):
    """Builds of resources with an on-screen UI get the NUI design module as a
    second system block; every other build keeps the common prompt alone."""

    HUD = 'ESX HUD showing health, armor, cash and bank'
    COMMAND = 'A /heal command with a 60 second cooldown, chat command only'

    def test_module_budget_and_content(self):
        module = nui_design_prompt()
        # The direction catalog, the FiveM rendering facts and the craft rules.
        # Raise deliberately, never to silence a failure. 6500 -> 6800
        # (2026-10-04): HUD layout and real stat sources moved here from the
        # common prompt (measured 6683). 6800 -> 7800 (2026-10-05): the job
        # and route tracker rules from qb-gopostal (measured 7692).
        self.assertLess(len(module.encode()), 7800)
        for needle in ('NEON ESPORTS', 'CLEAN MINIMAL', 'TACTICAL', 'LUXURY', 'SYNTHWAVE',
                       'GTA NATIVE', 'Look & feel', 'backdrop-filter', 'TriggerScreenblurFadeOut',
                       'Bahnschrift', 'tabular-nums', 'GetParentResourceName', 'minimap'):
            self.assertIn(needle, module)
        # Told to "avoid a generic look", the build models swap one default
        # look for another; they follow a list of the specific defaults.
        self.assertIn('violet or indigo accent pill', module)
        self.assertIn('Inter, Roboto, Arial, Segoe UI or system-ui', module)

    def test_module_carries_the_hud_layout_and_stat_sources(self):
        # The ESX HUD sat on the minimap, stacked toasts over its info card and
        # showed '--' for a stamina it read from ESX 'stress'.
        text = ' '.join(nui_design_prompt().split())
        # Moving/hiding the minimap fights other HUDs and drops the map: only
        # on request; hiding just its bars costs the GPS distance, so that
        # toggle is off unless the server owner turns it on.
        self.assertIn('Move or hide the minimap (DisplayRadar) only if asked', text)
        self.assertIn('needs a config toggle, default off, noting it also hides the GPS distance', text)
        self.assertIn('HideHudComponentThisFrame', text)
        # Notifications are a layout rule, never a feature to add.
        self.assertIn('notifications, if any, get a corner no other panel uses', text)
        self.assertIn('stamina = 100 - GetPlayerSprintStaminaRemaining(PlayerId())', text)
        # A living ped is 101-200 (female max 175): without the -100 offset
        # health reads 50% when downed; dead reads 0, and the clamp keeps odd
        # max-health values from showing -5%, 150% or NaN.
        self.assertIn('(GetEntityHealth - 100) / (GetEntityMaxHealth - 100) * 100 clamped 0-100', text)
        self.assertIn('0 when IsEntityDead (female max is 175)', text)
        # proximity is a table {index, distance, mode}, nil before Mumble.
        self.assertIn('LocalPlayer.state.proximity is a table {index, distance, mode}, '
                      'nil until Mumble connects', text)
        self.assertIn('pma-voice has no getProximityRange', text)
        self.assertIn("never show '--' or a fake 0", text)
        self.assertIn('Chromium (103)', text)

    def test_module_carries_the_job_tracker_rules(self):
        # qb-gopostal: the tracker was hidden until E (the interaction key and
        # the horn), sat top-centre over the road, left out the next stop,
        # progress and earnings, showed "Paid to bank" when AddMoney threw,
        # ran "ROUTE COMPLETE" into the amount under a fallback font, kept an
        # Escape handler on a page that never takes focus, and wore orange.
        text = ' '.join(nui_design_prompt().split())
        self.assertIn('### Jobs and route trackers', nui_design_prompt())
        self.assertIn('up from the start of the route to its summary; no key shows it', text)
        self.assertIn('Never bind a UI key to E: E is the interaction key and the horn', text)
        self.assertIn('Right edge, vertically centred, so it never covers the road ahead', text)
        self.assertIn('what to do now, the next stop and its distance, progress (3/8 stops), '
                      'earned so far', text)
        self.assertIn('lists each pay line and the total, and points back to the depot', text)
        self.assertIn("server's string (paid, failed, unknown), each with its own text and color; "
                      'only paid reads as paid', text)
        self.assertIn('Never reduce it to true/false', text)
        self.assertIn('label and its value are separate block elements', text)
        self.assertIn('Keyboard handlers belong to panels that take NUI focus', text)
        self.assertIn("in-game company's colors (GoPostal: blue and white with a red stripe", text)
        # The planner's direction catalog stops before the build-only rules.
        self.assertNotIn('route trackers', ai._prompt_builder_spec().nui_directions())

    def test_module_is_its_own_cached_block(self):
        with ai._prompt_profile('ESX', True):
            blocks = ai._load_system_prompt()
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[0]['text'], generation_system_prompt('ESX'))
        self.assertEqual(blocks[1]['text'], nui_design_prompt())
        for block in blocks:
            self.assertEqual(block['cache_control'], {'type': 'ephemeral'})
        with ai._prompt_profile('ESX', False):
            self.assertEqual([b['text'] for b in ai._load_system_prompt()], [generation_system_prompt('ESX')])
        self.assertIsNone(ai._generation_framework.get())
        self.assertFalse(ai._generation_nui.get())

    def test_wants_nui_design(self):
        self.assertTrue(ai.wants_nui_design(self.HUD))
        self.assertTrue(ai.wants_nui_design('make me a speedometer'))      # resource-type default
        self.assertTrue(ai.wants_nui_design('искам хъд със скорост и гориво'))  # Bulgarian
        self.assertFalse(ai.wants_nui_design(self.COMMAND))
        self.assertFalse(ai.wants_nui_design('a /heal command, no UI'))
        page = [{'name': 'fxmanifest.lua'}, {'name': 'html/index.html'}]
        lua = [{'name': 'fxmanifest.lua'}, {'name': 'client.lua'}]
        self.assertTrue(ai.wants_nui_design('Rename the command to /stats', page))
        self.assertFalse(ai.wants_nui_design('Rename the command to /stats', lua))
        self.assertFalse(ai.wants_nui_design('Remove the UI, no UI', page))   # the plan says so
        self.assertTrue(ai.wants_nui_design('A /stats command.\nLook & feel:\n- Direction: TACTICAL'))

    def _system_seen(self, run):
        seen = []

        async def fake_complete(messages, model):
            seen.append(ai._load_system_prompt())
            return '', False, {}

        async def fake_stream(*args, **kwargs):
            seen.append(ai._load_system_prompt())
            yield 'final', {'raw': '', 'truncated': False, 'usage': {}}

        async def go():
            with mock.patch.object(ai, '_claude_complete', side_effect=fake_complete), \
                 mock.patch.object(ai, '_claude_stream', fake_stream), \
                 mock.patch.object(ai, '_finish_script', new=mock.AsyncMock(return_value={})):
                await run()

        loop = asyncio.new_event_loop()   # leaves the global loop the older tests use alone
        try:
            loop.run_until_complete(go())
        finally:
            loop.close()
        self.assertIsNone(ai._generation_framework.get())
        self.assertFalse(ai._generation_nui.get())
        return seen[0]

    def test_ui_build_gets_the_module_and_a_command_does_not(self):
        hud = self._system_seen(lambda: ai.generate_script(self.HUD, 'ESX'))
        self.assertEqual(len(hud), 2)
        self.assertIn('NEON ESPORTS', hud[1]['text'])
        command = self._system_seen(lambda: ai.generate_script(self.COMMAND, 'ESX'))
        self.assertEqual(len(command), 1)

        async def stream_hud():
            async for _ in ai.stream_generate_script(self.HUD, 'ESX'):
                pass
        self.assertEqual(len(self._system_seen(stream_hud)), 2)

    def test_edit_of_a_ui_resource_keeps_the_module(self):
        files = [{'name': 'fxmanifest.lua', 'content': "fx_version 'cerulean'"},
                 {'name': 'client.lua', 'content': 'print(1)'},
                 {'name': 'html/index.html', 'content': '<!DOCTYPE html>'}]

        async def edit():
            async for _ in ai.stream_edit_script(files, 'Rename the command to /stats', 'QBCore'):
                pass
        blocks = self._system_seen(edit)
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[1]['text'], nui_design_prompt())


if __name__ == '__main__':
    unittest.main(verbosity=2)
