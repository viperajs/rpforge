import asyncio
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import ai_generator as ai
from script_prompt import generation_system_prompt


class FocusedPromptTest(unittest.TestCase):
    def test_profiles_are_small_and_framework_specific(self):
        for framework in ('QBCore', 'Qbox', 'ESX', 'Standalone'):
            prompt = generation_system_prompt(framework)
            # Budget covers the NUI state-machine rules (view whitelist, stale
            # replies, remaining session time) that the personal-locker defect
            # class required. Raise it deliberately, never to silence a failure.
            # 11000 -> 12100 (2026-10-04) for the ESX HUD defect class — NUI
            # message/callback/focus contracts, HUD layout and real stat
            # sources (the exact health and pma-voice formulas, minimap left
            # alone unless asked), cross-resource callable tables, engine
            # commands, Chromium 103. 12100 -> 12112 (2026-10-04): the bar-hiding
            # toggle defaults off and health is clamped 0-100 (an unclamped
            # formula gave -5/150/inf/nan on edge values). Measured: ESX 12111,
            # QBCore 12108, Qbox 12037, Standalone 11889 bytes.
            self.assertLess(len(prompt.encode()), 12112)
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
            self.assertIn("minimap", prompt)
            # Moving/hiding the minimap fights other HUDs and drops the map:
            # only on request; hiding just its bars costs the GPS distance, so
            # that toggle is off unless the server owner turns it on.
            self.assertIn('minimap only if asked', prompt)
            self.assertIn('needs a config toggle, default\noff, noting it also hides the GPS distance',
                          prompt)
            self.assertIn('HideHudComponentThisFrame', prompt)
            # Notifications are a layout rule, never a feature to add.
            self.assertIn('Notifications, if any, get a corner', prompt)
            self.assertIn('GetPlayerSprintStaminaRemaining(PlayerId())', prompt)
            # A living ped is 101-200 (female max 175): without the -100
            # offset health reads 50% when downed; dead reads 0, and the clamp
            # keeps odd max-health values from showing -5%, 150% or NaN.
            self.assertIn('(GetEntityHealth - 100) / (GetEntityMaxHealth - 100) * 100 clamped\n0-100',
                          prompt)
            self.assertIn('0 when IsEntityDead', prompt)
            self.assertIn('female max is 175', prompt)
            # proximity is a table {index, distance, mode}, nil before Mumble.
            self.assertIn('LocalPlayer.state.proximity\nis a table', prompt)
            self.assertIn('{index, distance, mode}, nil until Mumble connects', prompt)
            self.assertIn('pma-voice has no\ngetProximityRange', prompt)
            self.assertIn("never show '--' or a fake 0", prompt)
            self.assertIn('Chromium 103', prompt)
            self.assertNotIn('backdrop-filter:', prompt)
        qb = generation_system_prompt('QBCore')
        self.assertIn("exports['qb-core']:GetCoreObject()", qb)
        self.assertNotIn('ESX.GetPlayerFromId', qb)
        self.assertNotIn('exports.qbx_core:GetPlayer', qb)
        esx = generation_system_prompt('ESX')
        self.assertIn('ESX.GetPlayerFromId', esx)
        self.assertNotIn("exports['qb-core']:GetCoreObject()", esx)
        self.assertIn('esx_status:onTick', esx)
        self.assertNotIn('esx_status:onTick', qb)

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


if __name__ == '__main__':
    unittest.main(verbosity=2)
