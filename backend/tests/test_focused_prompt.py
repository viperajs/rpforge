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
            # 11200 -> 12500 (2026-10-05) for the framework profiles checked
            # against each framework's source: bank goes negative in QBCore
            # and Qbox, ESX removals never check the balance, qb-inventory's
            # RemoveItem adds items for a negative count, society money moved
            # to qb-banking, live data arrives as OnPlayerUpdated, the
            # lib.callback.await delay argument. Measured: QBCore 12422,
            # Qbox 12087, ESX 12004, Standalone 10922 bytes.
            # 12500 -> 13700 (2026-10-05): builds came out bare — timed actions
            # with no animation, jobs needing a car with no spawn or keys. The
            # common section plus each profile's verified spawn/keys/progress
            # calls. Measured: QBCore 13593, Qbox 13108, ESX 13151, Standalone 11750.
            # 2026-10-08: QBCore's CanAddItem-before-charging clause (a build
            # rolled a purchase back instead and failed validation) — 13670.
            # 13700 -> 14500 (2026-11-09): job management (a job check is not a
            # rank check, duty unknown is off), state moved with UPDATE ... WHERE
            # status = <from>, a vehicle found by its stored plate and a mod
            # persisted from the server's record — read off a commercial job base
            # (docs/sky-systems-study.md). Measured: QBCore 14369, Qbox 13807,
            # ESX 13850, Standalone 12449.
            # 14500 -> 15100 (2026-11-10): actions on another player (cuff, jail,
            # bill, revive, a staff bring) — the caller's role, the distance
            # between the two peds and the target's state checked on the server
            # before anything is relayed — read off a pack of commercial police,
            # ambulance and report resources where each was an open relay
            # (docs/script-pack-study.md).
            self.assertLess(len(prompt.encode()), 15100)
            self.assertIn('Actions on another player', prompt)
            self.assertIn('the client sends only the\ntarget\'s server id', prompt)
            self.assertIn('never revives, releases or pays', prompt)
            self.assertIn('## Activities, animations and vehicles', prompt)
            self.assertIn('give keys\nthrough the key resource the server runs', prompt)
            # '/onesync' went next to qb-core even in ESX and Qbox builds.
            self.assertNotIn("'qb-core', '/onesync'", prompt)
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
        qb = generation_system_prompt('QBCore')
        self.assertIn("exports['qb-core']:GetCoreObject()", qb)
        self.assertNotIn('ESX.GetPlayerFromId', qb)
        self.assertNotIn('exports.qbx_core:GetPlayer', qb)
        # Verified against the frameworks' source (docs/framework-research/).
        flat = lambda text: ' '.join(text.split())
        for needle in ("exports['qb-banking']:AddMoney/ RemoveMoney/GetAccountBalance(jobName)",
                       "qb-management has no money exports",
                       "compare Player.PlayerData.money.bank >= price before a bank charge",
                       "a negative amount ADDS items, so client counts must be >= 1",
                       "QBCore:Client:OnPlayerUpdated(key, val)",
                       "'qb-inventory:client:ItemBox'"):
            self.assertIn(needle, flat(qb), needle)
        for needle in ("QBCore.Functions.CreateVehicle(src, model, 'automobile', coords, warp)",
                       "exports['qb-vehiclekeys']:GiveKeys(src, plate)",
                       "{animDict = d, anim = clip, flags = 49}",
                       # read as "the framework consumes it": items used forever
                       "using does not consume it, so the callback must remove the item"):
            self.assertIn(needle, flat(qb), needle)
        qbox = generation_system_prompt('Qbox')
        self.assertIn("anim = {dict, clip}", flat(qbox))
        for needle in ("bank has no floor", "compare player.PlayerData.money.bank >= price first",
                       "lib.callback.await(name, false, ...) - the second argument is a delay",
                       "exports.qbx_vehiclekeys:GiveKeys(source, vehicle) take the entity",
                       "pass source as a number"):
            self.assertIn(needle, flat(qbox), needle)
        esx = generation_system_prompt('ESX')
        for needle in ("removeAccountMoney never checks the balance", "never 'cash'",
                       "check ESX.DoesJobExist(job, grade) before xPlayer.setJob",
                       "animation = {type = 'anim', dict = d, lib = clip}",
                       "ESX.OneSync.SpawnVehicle(model, coords, heading, {plate = plate}",
                       "ESX ships no key system"):
            self.assertIn(needle, flat(esx), needle)
        self.assertIn('ESX.GetPlayerFromId', esx)
        self.assertNotIn("exports['qb-core']:GetCoreObject()", esx)
        self.assertIn('esx_status:onTick', esx)
        self.assertNotIn('esx_status:onTick', qb)

    def test_unknown_framework_fails_explicitly(self):
        with self.assertRaises(ValueError):
            generation_system_prompt('invented')

    def test_concurrent_generation_profiles_and_cleanup(self):
        seen = {}

        async def fake_complete(messages, model, **_):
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
        # common prompt (measured 6683). 6800 -> 7600 (2026-10-05): store/list
        # and vehicle-cluster patterns from public FiveM UI designs
        # (docs/framework-research/README.md, "Designs"), measured 7465; 7574 with the tablet holding animation.
        self.assertLess(len(module.encode()), 7600)
        text = ' '.join(module.split())
        self.assertIn('the primary button names the outcome and the number ("Buy for $28,000"), '
                      'never "Confirm"', text)
        self.assertIn('the last two in the critical color', text)
        self.assertIn('dash lamps (engine, lights, seatbelt) lit only by real state', text)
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

        async def fake_complete(messages, model, **_):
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


class PromptProfileContextTest(unittest.TestCase):
    """A build stream whose consumer stops at its 'done' event (or breaks off
    mid-loop) is left suspended inside _prompt_profile. asyncio then closes it
    from a task of its own — another Context, where the profile's tokens can't
    be reset. That raised ValueError ("was created in a different Context")
    into a task nobody awaits: "Task exception was never retrieved" in the log."""

    def test_a_stream_dropped_inside_the_profile_closes_quietly(self):
        async def build():
            with ai._prompt_profile('ESX', True, True):
                yield 'done', ai._generation_framework.get()
                yield 'never', None

        async def take_done():
            async for kind, payload in build():
                if kind == 'done':
                    return payload   # drops the generator: asyncio's finaliser closes it

        async def go():
            problems = []
            asyncio.get_running_loop().set_exception_handler(lambda loop, context: problems.append(context))
            self.assertEqual(await take_done(), 'ESX')
            for _ in range(5):
                await asyncio.sleep(0)   # the finaliser's aclose() task runs
            return problems

        loop = asyncio.new_event_loop()
        try:
            problems = loop.run_until_complete(go())
            loop.run_until_complete(loop.shutdown_asyncgens())
        finally:
            loop.close()
        import gc
        gc.collect()   # a task whose exception nobody retrieved reports it when it is collected
        self.assertEqual(problems, [])

    def test_a_stream_closed_from_another_task_resets_nothing_there(self):
        async def build():
            with ai._prompt_profile('Qbox', True):
                yield 'chunk'

        async def go():
            gen = build()
            await gen.__anext__()
            await asyncio.ensure_future(gen.aclose())   # raised ValueError before

        asyncio.new_event_loop().run_until_complete(go())
        # Closed in its own Context, the profile is undone as before.
        async def same_context():
            gen = build()
            await gen.__anext__()
            self.assertEqual(ai._generation_framework.get(), 'Qbox')
            await gen.aclose()
            self.assertIsNone(ai._generation_framework.get())
            self.assertFalse(ai._generation_nui.get())
        asyncio.new_event_loop().run_until_complete(same_context())


if __name__ == '__main__':
    unittest.main(verbosity=2)
