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


if __name__ == "__main__":
    unittest.main(verbosity=2)
