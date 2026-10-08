"""Offline regression guards for delivery-audit generation defects."""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from script_validator import validate_generation_contract
from readme_generator import build_readme
import ai_generator


# The lines of the plan that tripped the database ban (see test_preprocess_and_validation).
INVENTORY_PLAN = (
    "- State: in memory per session; item data persisted in the existing `player_inventory` column via "
    "`QBCore.Functions.GetPlayer` and `Player.Functions.Save()`; ground/stash slots stored in oxmysql "
    "`stashes` table (id, label, slots JSON, maxweight).\n"
    "Dependencies: qb-core, oxmysql\n"
)


def resource(code, extra=()):
    return [
        {'name': 'fxmanifest.lua', 'content': "game 'gta5'\nname 'delivery_job'\nserver_script 'server/main.lua'"},
        {'name': 'server/main.lua', 'content': code},
        *extra,
    ]


def run_async(coro):
    # Preserve the suite's current loop; older suites use get_event_loop().
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class GenerationContractTests(unittest.TestCase):
    def test_network_lifecycle_registration_rejected(self):
        for registration in ('RegisterNetEvent', 'RegisterServerEvent'):
            for event in ('QBCore:Server:OnPlayerUnload', 'playerDropped', 'onResourceStop'):
                with self.subTest(registration=registration, event=event):
                    errors = validate_generation_contract(resource(f"{registration}('{event}', function(src) clearShift(src) end)"))
                    self.assertTrue(any('network-registered' in e for e in errors))

    def test_local_handler_and_job_network_event_allowed(self):
        self.assertEqual(validate_generation_contract(resource("""
AddEventHandler('QBCore:Server:OnPlayerUnload', function(src) clearShift(src) end)
RegisterNetEvent('delivery:start', function() start(source) end)
""")), [])

    def test_comments_and_string_examples_are_not_code(self):
        self.assertEqual(validate_generation_contract(resource('''
-- RegisterNetEvent('playerDropped')
--[=[ RegisterNetEvent('playerDropped') ]=]
local help = "RegisterNetEvent('playerDropped')"
local example = [=[ RegisterNetEvent('playerDropped') ]=]
''')), [])

    def test_long_string_event_and_comment_between_tokens(self):
        errors = validate_generation_contract(resource("RegisterNetEvent -- hi\n( [=[playerDropped]=], function() end)"))
        self.assertTrue(errors)

    def test_database_forbidden_by_explicit_request(self):
        for code in ("MySQL.query('SELECT 1')", "dependency 'oxmysql'", "server_script '@oxmysql/lib/MySQL.lua'"):
            with self.subTest(code=code):
                self.assertTrue(validate_generation_contract(resource(code), 'delivery job, no SQL'))
        self.assertTrue(validate_generation_contract(resource('print(1)', [{'name':'sql/install.sql', 'content':'CREATE TABLE t (id INT);'}]), 'no database'))

    def test_database_allowed_if_not_forbidden(self):
        self.assertEqual(validate_generation_contract(resource("MySQL.query('SELECT 1')"), 'persistent delivery job with SQL'), [])
        self.assertEqual(validate_generation_contract(resource("MySQL.query('SELECT 1')")), [])

    def test_database_comment_not_a_dependency(self):
        self.assertEqual(validate_generation_contract(resource('-- no oxmysql or MySQL required\nprint(1)'), 'no database'), [])

    def test_plan_storing_other_state_in_memory_is_no_ban(self):
        # 2026-10-08: an inventory plan's "State: in memory per session; …
        # oxmysql `stashes` table … Dependencies: qb-core, oxmysql" refused the
        # paid build for using the oxmysql it planned.
        for code in ("MySQL.query('SELECT 1')", "dependency 'oxmysql'"):
            with self.subTest(code=code):
                self.assertEqual(validate_generation_contract(resource(code), INVENTORY_PLAN), [])

    def test_planned_database_build_is_delivered(self):
        raw = ("-- === fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\n"
               "server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }\ndependency 'oxmysql'\n"
               "-- === server.lua ===\nMySQL.query('SELECT 1')\n")
        with patch.object(ai_generator, '_claude_complete', new=AsyncMock(return_value=(raw, False, {}))):
            result = run_async(ai_generator._finish_script([], raw, False, {'output_tokens': 10}, 'QBCore',
                                                           INVENTORY_PLAN, 'test-model'))
        self.assertEqual(result['validation_errors'], [])

    def test_readme_uses_manifest_identity(self):
        readme = build_readme(resource('print(1)'), 'QBCore', 'Create a complete delivery job', 'ensure delivery_job')
        self.assertIn('resources/delivery_job/', readme)
        self.assertIn('`ensure delivery_job`', readme)
        self.assertNotIn('ensure create_a', readme)

    def test_invalid_manifest_name_falls_back_safely(self):
        files = resource('print(1)')
        files[0]['content'] = "game 'gta5'\nname '../unsafe'"
        self.assertIn('resources/delivery/', build_readme(files, 'QBCore', 'delivery'))

    def test_retry_receives_failure_and_valid_correction_succeeds(self):
        bad = "-- === fxmanifest.lua ===\ngame 'gta5'\n-- === server.lua ===\nRegisterNetEvent('playerDropped', function() end)"
        good = bad.replace('RegisterNetEvent', 'AddEventHandler')
        with patch.object(ai_generator, '_claude_complete', new=AsyncMock(return_value=(good, False, {}))) as call:
            result = run_async(ai_generator._complete_validated([], bad, False, {}))
        self.assertTrue(result['validated'])
        self.assertIn('network-registered', call.call_args.args[0][-1]['content'])

    def test_failed_correction_is_rejected_and_usage_accumulated(self):
        bad = "-- === fxmanifest.lua ===\ngame 'gta5'\n-- === server.lua ===\nMySQL.query('SELECT 1')"
        with patch.object(ai_generator, '_claude_complete', new=AsyncMock(return_value=(bad, False, {'output_tokens':20}))):
            with self.assertRaises(ai_generator.UnusableOutputError) as caught:
                run_async(ai_generator._finish_script([], bad, False, {'output_tokens':10}, 'QBCore', 'delivery, no database', 'test-model'))
        self.assertEqual(caught.exception.usage['output_tokens'], 30)
        self.assertIn('forbids SQL', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
