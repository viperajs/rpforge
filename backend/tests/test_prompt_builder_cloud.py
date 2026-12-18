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
        self.assertEqual(client.messages.create.call_args.kwargs['max_tokens'],ai.PLAN_FIRST_MAX_TOKENS)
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
        kwargs, *_ = ai._plan_request(idea, kw.pop('framework', 'ESX'), **kw)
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

    def test_the_newest_message_about_a_ui_decides(self):
        # An early "no ui" used to win forever: the menu the user asked for
        # next was planned with no Look & feel.
        plan = 'Framework: ESX. /heal heals the nearest player. No UI.'
        system = self.system('/heal command only, no ui', previous_plan=plan,
                             revision='add a menu to pick the target',
                             classify_from=['/heal command only, no ui', 'add a menu to pick the target'])
        self.assertIn('Look & feel', system)
        # ... and a later "no ui" takes it away again.
        system = self.system('heal menu', previous_plan='Framework: ESX. A heal menu.\nLook & feel:\n- ...',
                             revision='drop the menu, no ui, just /heal',
                             classify_from=['heal menu', 'drop the menu, no ui, just /heal'])
        self.assertNotIn('Look & feel', system)
        # A revision that says nothing about a UI leaves the earlier word standing.
        system = self.system('/heal command only, no ui', previous_plan=plan,
                             revision='make the cooldown 30 seconds',
                             classify_from=['/heal command only, no ui', 'make the cooldown 30 seconds'])
        self.assertNotIn('Look & feel', system)
        # Nor does one whose "screen" is a notification's place or an effect.
        for change in ('show a notification on screen when healed', 'add a screen fade effect'):
            system = self.system('/heal command only, no ui', previous_plan=plan, revision=change,
                                 classify_from=['/heal command only, no ui', change])
            self.assertNotIn('Look & feel', system, change)


SHOP_SCREENSHOT = [{'media_type': 'image/jpeg', 'data': b'\xff\xd8\xff\xe0'}]


class PlanTypeTests(unittest.TestCase):
    """Which template a plan gets: a revision never moves the type below the
    idea's, and a screenshot whose words name no type lets the planner pick."""

    def plan(self, idea, **kw):
        kwargs, *_ = ai._plan_request(idea, kw.pop('framework', 'QBCore'), **kw)
        return kwargs

    def revise(self, requests, previous_plan='Framework: QBCore. A plan.', **kw):
        return self.plan(requests[0], previous_plan=previous_plan, revision=requests[-1],
                         classify_from=requests, **kw)['system']

    def test_a_revision_never_drops_below_the_idea(self):
        # Read together, each pair was DISPLAY-ONLY: the MDT lost its job
        # check, the inventory its server.lua, the command its server side.
        for requests, label in ((['police MDT', 'add a clock in the corner'], 'JOB-GATED'),
                                (['custom inventory system with stashes', 'add a weight indicator'], 'ECONOMIC'),
                                (['/report command', 'add a toast notification'], 'UTILITY')):
            system = self.revise(requests)
            self.assertIn(f'RESOURCE TYPE: {label}', system, requests)
            self.assertNotIn('RESOURCE TYPE: DISPLAY-ONLY', system, requests)

    def test_a_revision_still_moves_the_type_up(self):
        self.assertIn('RESOURCE TYPE: ECONOMIC', self.revise(['custom hud', 'add a button to buy upgrades for $500']))
        self.assertIn('RESOURCE TYPE: JOB-GATED', self.revise(['police HUD', 'make it police-only']))
        # An idea that names no type sets no floor.
        self.assertIn('RESOURCE TYPE: DISPLAY-ONLY',
                      self.revise(['something cool for my server', 'make it a speedometer HUD']))

    def test_a_screenshot_with_no_type_in_its_words_lets_the_planner_pick(self):
        for idea in ('make this for my server', 'rebuild this ui for my server',
                     'make this exactly like the picture'):
            kwargs = self.plan(idea, images=SHOP_SCREENSHOT)
            system = kwargs['system']
            for label in ('DISPLAY-ONLY', 'ECONOMIC', 'JOB-GATED', 'UTILITY'):
                self.assertIn(f'RESOURCE TYPE: {label}', system, idea)
            self.assertIn('"Resource type: <TYPE>"', system, idea)
            self.assertNotIn('has already been decided for you', system, idea)
            self.assertIn('Look & feel', system, idea)
            turn = kwargs['messages'][0]['content'][-1]['text']
            self.assertNotIn('already classified', turn, idea)

    def test_a_screenshot_lets_the_planner_raise_what_the_words_say(self):
        """Only words that named no type at all let the planner, which sees the
        screenshot, pick: "recreate this UI exactly, with a notification when
        something is bought" with a shop screenshot was decided DISPLAY-ONLY by
        its "notification" — no server.lua, no server validation, no database
        for a shop (2026-10-10). With a screenshot, the words' type is now the
        least the plan is, and the planner picks it or a type above it."""
        for idea in ('recreate this UI exactly, with a notification when something is bought',
                     'make this menu for my server, show a toast after checkout',
                     'I want this with a clock in the corner'):
            kwargs = self.plan(idea, images=SHOP_SCREENSHOT)
            system = kwargs['system']
            self.assertIn('"Resource type: <TYPE>"', system, idea)
            self.assertNotIn('has already been decided for you', system, idea)
            for label in ('ECONOMIC', 'JOB-GATED', 'UTILITY', 'DISPLAY-ONLY'):
                self.assertIn(f'RESOURCE TYPE: {label}', system, idea)
            # Without the screenshot the words decide, as before.
            self.assertIn('has already been decided for you', self.plan(idea)['system'], idea)
        # Never below what the words say: a command is offered no display template.
        kwargs = self.plan('a /menu command that opens this', images=SHOP_SCREENSHOT)
        system = kwargs['system']
        self.assertIn('"Resource type: <TYPE>"', system)
        self.assertIn('at least UTILITY', ' '.join(system.split()))
        for label in ('ECONOMIC', 'JOB-GATED', 'UTILITY'):
            self.assertIn(f'RESOURCE TYPE: {label}', system)
        self.assertNotIn('RESOURCE TYPE: DISPLAY-ONLY', system)
        self.assertIn('at least UTILITY', kwargs['messages'][0]['content'][-1]['text'])

    def test_words_that_name_a_type_still_decide_with_a_screenshot(self):
        system = self.plan('make this shop for my server', images=SHOP_SCREENSHOT)['system']
        self.assertIn('RESOURCE TYPE: ECONOMIC', system)
        self.assertNotIn('RESOURCE TYPE: UTILITY', system)
        self.assertNotIn('"Resource type: <TYPE>"', system)

    def test_without_a_screenshot_nothing_changes(self):
        spec = ai._prompt_builder_spec()
        kwargs = self.plan('make this for my server')
        self.assertEqual(kwargs['system'], spec.build_system_prompt(spec.UTILITY, 'QBCore', nui=False))
        self.assertIn('already classified — use this template): UTILITY', kwargs['messages'][0]['content'])

    def test_a_revision_keeps_the_type_the_planner_picked(self):
        plan = 'Resource type: ECONOMIC\nFramework: QBCore. A corner shop with a cart and a pay button.'
        for images in (SHOP_SCREENSHOT, None):
            system = self.revise(['make this for my server', 'add a clock in the corner'],
                                 previous_plan=plan, images=images)
            self.assertIn('RESOURCE TYPE: ECONOMIC', system)
            self.assertNotIn('RESOURCE TYPE: DISPLAY-ONLY', system)
            self.assertNotIn('"Resource type: <TYPE>"', system)
        # Words that rank higher still move it up.
        hud = 'Resource type: DISPLAY-ONLY\nFramework: QBCore. A status HUD.'
        self.assertIn('RESOURCE TYPE: ECONOMIC',
                      self.revise(['make this for my server', 'add a button to buy armor'], previous_plan=hud))


class _Stream:
    def __init__(self, text):
        self._text = text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    @property
    def text_stream(self):
        async def gen():
            yield self._text
        return gen()

    async def get_final_message(self):
        return SimpleNamespace(stop_reason='end_turn', usage=SimpleNamespace(
            input_tokens=10, output_tokens=20, cache_read_input_tokens=0, cache_creation_input_tokens=0))


class PlanTypeLineTests(unittest.TestCase):
    """What a plan stores: its type on its first line — the planner's pick, or
    the type Python decided — so the next revision's floor reads back right."""

    def stored(self, text, idea='make this for my server', **kw):
        client = SimpleNamespace(messages=SimpleNamespace(stream=lambda **_: _Stream(text)))

        async def run():
            events = [e async for e in ai.stream_expand_script_prompt(idea, 'QBCore', **kw)]
            return events[-1][1]
        with patch.object(ai, '_get_anthropic_client', return_value=client):
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(run())
            finally:
                loop.close()

    def test_the_planners_pick_is_stored_on_the_first_line(self):
        result = self.stored('**Resource type:** economic\nFramework: QBCore. A corner shop with a cart.',
                             images=SHOP_SCREENSHOT)
        self.assertTrue(result['prompt'].startswith('Resource type: ECONOMIC\nFramework: QBCore. A corner shop'))
        self.assertEqual(result['resource_type'], 'ECONOMIC')

    def test_a_framework_line_run_onto_the_pick_is_stored(self):
        result = self.stored('Resource type: ECONOMIC. Framework: QBCore. A corner shop with a cart.\n- Items: water',
                             images=SHOP_SCREENSHOT)
        self.assertTrue(result['prompt'].startswith(
            'Resource type: ECONOMIC\nFramework: QBCore. A corner shop with a cart.\n- Items: water'), result['prompt'])

    def test_a_pick_is_never_below_what_the_words_say(self):
        for text, label in (('Resource type: DISPLAY-ONLY\nFramework: QBCore. A menu.', 'UTILITY'),
                            ('Framework: QBCore. A menu.', 'UTILITY'),
                            ('Resource type: ECONOMIC\nFramework: QBCore. A shop menu.', 'ECONOMIC')):
            result = self.stored(text, idea='a /menu command that opens this', images=SHOP_SCREENSHOT)
            self.assertEqual(result['resource_type'], label, text)
            self.assertTrue(result['prompt'].startswith(f'Resource type: {label}\nFramework: QBCore.'), text)

    def test_a_pick_left_out_is_not_invented(self):
        result = self.stored('Framework: QBCore. A corner shop with a cart.', images=SHOP_SCREENSHOT)
        self.assertTrue(result['prompt'].startswith('Framework: QBCore.'))
        self.assertIsNone(result['resource_type'])

    def test_a_revision_states_the_type_python_decided(self):
        plan = 'Resource type: DISPLAY-ONLY\nFramework: QBCore. A status HUD.'
        result = self.stored('Resource type: DISPLAY-ONLY\nFramework: QBCore. A status HUD with an armor shop.',
                             previous_plan=plan, revision='add a button to buy armor',
                             classify_from=['make this for my server', 'add a button to buy armor'])
        self.assertTrue(result['prompt'].startswith('Resource type: ECONOMIC\nFramework: QBCore.'))
        self.assertEqual(result['prompt'].count('Resource type:'), 1)
        # Dropped by the planner, the line comes back.
        result = self.stored('Framework: QBCore. A status HUD, now blue.', previous_plan=plan,
                             revision='make it blue', classify_from=['make this for my server', 'make it blue'])
        self.assertTrue(result['prompt'].startswith('Resource type: DISPLAY-ONLY\nFramework: QBCore.'))

    def test_every_plan_states_its_type(self):
        # Python's type too: the next revision's floor (2026-10-10).
        result = self.stored('Framework: QBCore. A weapon shop.', idea='a weapon shop')
        self.assertTrue(result['prompt'].startswith('Resource type: ECONOMIC\nFramework: QBCore. A weapon shop.'))
        self.assertEqual(result['resource_type'], 'ECONOMIC')

    def test_a_type_an_earlier_revision_raised_is_the_next_ones_floor(self):
        """Only the idea and a "Resource type:" line were floors, and only a
        plan whose type the planner picked had that line. Read together, a
        third request could drop the type an earlier revision raised: "give
        the reporter $100 cash" made a /report command ECONOMIC, then "show a
        notification" made the words a display again, and the plan that pays
        $100 was re-written on the UTILITY template (2026-10-10)."""
        for requests, rtype in (
                (['/report command', 'give the reporter $100 cash as a thank you',
                  'show a notification when it is sent'], 'ECONOMIC'),
                (['/911 command', 'only police and EMS receive it', 'show it as a notification with a blip'],
                 'JOB-GATED'),
                (['something cool for my server', 'give players $100 cash every hour they are online',
                  'add a notification'], 'ECONOMIC')):
            with self.subTest(requests[1]):
                plan = self.stored(f'Framework: QBCore. {requests[0]}.', idea=requests[0])['prompt']
                second = self.stored(f'Framework: QBCore. {requests[0]}; {requests[1]}.', idea=requests[0],
                                     previous_plan=plan, revision=requests[1], classify_from=requests[:2])
                self.assertEqual(second['resource_type'], rtype)
                kwargs, _, third, _ = ai._plan_request(requests[0], 'QBCore', previous_plan=second['prompt'],
                                                    revision=requests[2], classify_from=requests)
                self.assertEqual(ai._prompt_builder_spec().TYPE_LABELS[third], rtype)
                self.assertIn(f'RESOURCE TYPE: {rtype}', str(kwargs['system']))


import ui_kit  # noqa: E402

SHOP_PLAN = ("Framework: QBCore. A 24/7 shop with a cart.\n- Items: water, bread\n\nLook & feel:\n"
             "- Base: MENU PANEL\n- Style: CLEAN MINIMAL — soft dark grey (FROST, PAPER also available)\n"
             "- Variant: CARD GRID — a grid of cards and a cart (CATALOG also available)\n"
             "- Layout: opens centred.\n- Custom: none\n\nFiles: fxmanifest.lua, html/index.html")
RECENT = (ui_kit.Look("minimal", (("panel", "grid"),)), ui_kit.Look("frost", (("panel", "catalog"),), "cyan"),
          ui_kit.Look("paper", (("panel", "list-detail"),)))


class PlanRecentLooksTests(unittest.TestCase):
    """Design variety (2026-12-11): the planner is told the account's last
    looks in its user turn — the cached system block stays the same for every
    account — and a plan that still repeats one is moved in code."""

    def test_the_recent_looks_go_in_the_user_turn(self):
        kwargs, *_ = ai._plan_request('a 24/7 shop menu with a cart', 'QBCore', recent_looks=RECENT)
        turn = str(kwargs['messages'])
        self.assertIn("Recent looks (this account's last UIs): CLEAN MINIMAL · CARD GRID;", turn)
        self.assertIn('FROST, CYAN accent · CATALOG', turn)
        self.assertNotIn('Recent looks', str(kwargs['system']))
        plain, *_ = ai._plan_request('a 24/7 shop menu with a cart', 'QBCore')
        self.assertEqual(plain['system'], kwargs['system'])

    def test_none_for_a_resource_without_a_ui_or_with_a_screenshot(self):
        kwargs, *_ = ai._plan_request('A /heal command with a 60 second cooldown', 'QBCore', recent_looks=RECENT)
        self.assertNotIn('Recent looks', str(kwargs['messages']))
        kwargs, *_ = ai._plan_request('recreate this shop menu', 'QBCore', recent_looks=RECENT,
                                      images=SHOP_SCREENSHOT)
        self.assertNotIn('Recent looks', str(kwargs['messages']))

    def stored(self, text, idea, **kw):
        client = SimpleNamespace(messages=SimpleNamespace(stream=lambda **_: _Stream(text)))

        async def run():
            events = [e async for e in ai.stream_expand_script_prompt(idea, 'QBCore', **kw)]
            return events[-1][1]
        with patch.object(ai, '_get_anthropic_client', return_value=client):
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(run())
            finally:
                loop.close()

    def test_a_plan_that_repeats_a_recent_look_is_moved(self):
        result = self.stored(SHOP_PLAN, 'a 24/7 shop menu with a cart', recent_looks=RECENT)
        look = ui_kit.pick_look(('panel',), result['prompt'], (), ui_kit.named_look(result['prompt']))
        self.assertFalse(any(ui_kit.repeats(look, r) for r in RECENT), look)
        self.assertEqual(result['prompt'].count('\n- Variant:'), 1)
        self.assertIn('- Items: water, bread', result['prompt'])

    def test_a_plan_is_left_as_written_without_recent_looks(self):
        result = self.stored(SHOP_PLAN, 'a 24/7 shop menu with a cart')
        self.assertIn('- Style: CLEAN MINIMAL — soft dark grey', result['prompt'])
        self.assertIn('- Variant: CARD GRID — a grid', result['prompt'])

    def test_the_users_words_keep_their_look(self):
        # "minimal" is the user's word: the plan's CLEAN MINIMAL stays even though it is recent.
        result = self.stored(SHOP_PLAN, 'a clean minimal 24/7 shop menu as a card grid', recent_looks=RECENT)
        self.assertIn('- Style: CLEAN MINIMAL', result['prompt'])
        self.assertIn('- Variant: CARD GRID', result['prompt'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
