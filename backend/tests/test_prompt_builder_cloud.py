import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ai_generator as ai

def async_test(fn):
    def run(self):
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(fn(self))
        finally:
            loop.close()
    return run


class CloudBuilderTests(unittest.TestCase):
    async def call_builder(self, text, stop='end_turn'):
        response = SimpleNamespace(content=[SimpleNamespace(type='text',text=text)], stop_reason=stop,
            usage=SimpleNamespace(input_tokens=10,output_tokens=20,cache_read_input_tokens=0,cache_creation_input_tokens=0))
        client=SimpleNamespace(messages=SimpleNamespace(create=AsyncMock(return_value=response)))
        with patch.object(ai,'_get_anthropic_client',return_value=client), patch.object(ai,'_post',new=AsyncMock(side_effect=AssertionError('Local inference must not be called'))):
            result=await ai.expand_script_prompt('A simple cash HUD, no database','QBCore')
        self.assertEqual(client.messages.create.call_args.kwargs['max_tokens'],4096)
        return result

    @async_test
    async def test_success_uses_cloud_and_records_usage(self):
        result=await self.call_builder('Create a cash HUD for QBCore without a database.')
        self.assertIn('cash HUD',result['prompt'])
        self.assertEqual(result['usage']['output_tokens'],20)
        self.assertEqual(result['model'],'claude-sonnet-4-6')

    @async_test
    async def test_empty_output_rejected_with_usage(self):
        with self.assertRaises(ai.UnusableOutputError) as caught:
            await self.call_builder('')
        self.assertEqual(caught.exception.usage['output_tokens'],20)

    @async_test
    async def test_truncated_prompt_rejected(self):
        with self.assertRaises(ai.UnusableOutputError):
            await self.call_builder('partial prompt','max_tokens')


class PlanLookAndFeelTests(unittest.TestCase):
    """_plan_request adds the Look & feel rules for resources with an on-screen
    UI, decided by the same NUI detector the build uses."""

    def system(self, idea, **kw):
        kwargs, _, _ = ai._plan_request(idea, kw.pop('framework', 'ESX'), **kw)
        return kwargs['system']

    def test_ui_idea_gets_the_look_rules(self):
        self.assertIn('Look & feel', self.system('ESX HUD with health, armor, cash and bank'))
        self.assertIn('Look & feel', self.system('искам хъд със здраве и броня'))

    def test_idea_without_a_ui_does_not(self):
        self.assertNotIn('Look & feel', self.system('A /heal command with a 60 second cooldown'))
        self.assertNotIn('Look & feel', self.system('Status HUD drawn with natives, no NUI'))

    def test_revision_of_a_ui_plan_keeps_the_rules(self):
        plan = ('Framework: ESX. NUI panel opened with /heal ...\nLook & feel:\n'
                '- Direction: TACTICAL ...')
        system = self.system('A /heal command', previous_plan=plan, revision='make the cooldown 30 seconds',
                             classify_from=['A /heal command', 'make the cooldown 30 seconds'])
        self.assertIn('Look & feel', system)


class PlanShiftJobTests(unittest.TestCase):
    """_plan_request classifies a paid route job ECONOMIC and adds the shift
    rules, from the idea and every revision; a tablet is an on-screen UI."""

    def plan(self, idea, **kw):
        kwargs, _, rtype = ai._plan_request(idea, kw.pop('framework', 'QBCore'), **kw)
        return kwargs['system'], rtype

    def test_gopostal_job_with_a_tablet(self):
        system, rtype = self.plan('QBCore GoPostal job with levels and a tablet')
        self.assertEqual(rtype, 'ECONOMIC')
        self.assertIn('THIS IS A JOB WORKED ALONG A ROUTE OR OVER A SHIFT', system)
        self.assertIn('Look & feel', system)

    def test_bulgarian_courier_job(self):
        system, rtype = self.plan('куриерска работа с таблет, доставяш колети до къщи')
        self.assertEqual(rtype, 'ECONOMIC')
        self.assertIn('THIS IS A JOB WORKED ALONG A ROUTE OR OVER A SHIFT', system)
        self.assertIn('Look & feel', system)

    def test_a_shop_does_not_get_the_shift_rules(self):
        system, _ = self.plan('weapon shop with an NUI menu')
        self.assertNotIn('THIS IS A JOB WORKED ALONG A ROUTE OR OVER A SHIFT', system)


if __name__ == '__main__':
    unittest.main(verbosity=2)
