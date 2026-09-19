import asyncio
import os
import sys
import unittest
from unittest import mock

# Всеки друг тест тук слага това; този го нямаше, така че документираният
# начин за пускане (cd backend && python3 tests/test_focused_prompt.py) гърми
# с ModuleNotFoundError и циклът „пусни всички" го брои за провал.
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
            self.assertLess(len(prompt.encode()), 11000)
            self.assertIn("never write `onesync 'on'`", prompt)
            self.assertIn('var VIEWS', prompt)
            self.assertIn('generation counter', prompt)
            self.assertIn('REMAINING session time', prompt)
            self.assertIn('NUI-ready callback is lifecycle synchronization', prompt)
            self.assertIn('server owns money', prompt)
            self.assertIn('atomic conditional UPDATE', prompt)
            self.assertIn('fxmanifest.lua', prompt)
        qb = generation_system_prompt('QBCore')
        self.assertIn("exports['qb-core']:GetCoreObject()", qb)
        self.assertNotIn('ESX.GetPlayerFromId', qb)
        self.assertNotIn('exports.qbx_core:GetPlayer', qb)
        esx = generation_system_prompt('ESX')
        self.assertIn('ESX.GetPlayerFromId', esx)
        self.assertNotIn("exports['qb-core']:GetCoreObject()", esx)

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
