"""lua_ascii: typographic punctuation in generated Lua put right before the checks.

Generation #266 (2026-12-06, a conversion on Advanced) failed with
"output.lua line 7: Lua 5.4 compile error: unexpected symbol near '—'": the
model wrote an em dash where a comment's `--` belonged, and the correction
retry wrote it again. The pass puts such characters right — in code only,
never inside a string, a long string, a comment or a CfxLua hash.
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

import asyncio  # noqa: E402
from unittest import mock  # noqa: E402

import ai_generator  # noqa: E402
import lua_ascii  # noqa: E402
import lua_lint  # noqa: E402


def straight(text: str) -> str:
    return lua_ascii.straighten(text)[0]


def compiles(text: str) -> bool:
    if lua_lint._lupa54 is None:
        return True  # without lupa there is no real compiler to ask
    report = lua_lint.lua_syntax([{"name": "t.lua", "content": text}])
    return not report["findings"]


class DashTest(unittest.TestCase):
    def test_an_em_dash_that_starts_a_comment_line(self):
        # #266's shape: line 7 opened with an em dash instead of `--`.
        source = ("local QBCore = exports['qb-core']:GetCoreObject()\n\n"
                  "— Vehicle shop callbacks\n"
                  "RegisterNetEvent('shop:buy', function() end)\n")
        fixed = straight(source)
        self.assertIn("\n-- Vehicle shop callbacks\n", fixed)
        self.assertTrue(compiles(fixed))
        self.assertEqual(lua_ascii.straighten(source)[1], 1)

    def test_an_indented_en_dash_comment(self):
        self.assertEqual(straight("if x then\n    – keep the old price\nend\n"),
                         "if x then\n    -- keep the old price\nend\n")

    def test_an_em_dash_after_code_followed_by_words_is_a_comment(self):
        fixed = straight("local price = 100 — the price in dollars\n")
        self.assertEqual(fixed, "local price = 100 -- the price in dollars\n")
        self.assertTrue(compiles(fixed))

    def test_a_dash_between_two_operands_is_a_minus(self):
        self.assertEqual(straight("local total = price – discount\n"), "local total = price - discount\n")
        self.assertEqual(straight("local n = —1\n"), "local n = -1\n")

    def test_a_run_of_dashes_is_a_comment(self):
        self.assertEqual(straight("—- Config\nlocal a = 1\n"), "-- Config\nlocal a = 1\n")
        self.assertEqual(straight("-— Config\n"), "-- Config\n")
        self.assertEqual(straight("—— Config\n"), "-- Config\n")

    def test_a_dash_comment_opening_a_long_comment(self):
        fixed = straight("—[[ a block\n   that spans lines — still the comment ]]\nlocal a = 1\n")
        self.assertEqual(fixed, "--[[ a block\n   that spans lines — still the comment ]]\nlocal a = 1\n")
        self.assertTrue(compiles(fixed))

    def test_an_em_dash_inside_a_string_stays(self):
        source = 'local msg = "Bought — enjoy your car"\nprint(\'a – b\')\n'
        self.assertEqual(straight(source), source)

    def test_an_em_dash_inside_a_comment_stays(self):
        source = "-- Config — edit these\n--[[ a — b ]]\nlocal a = 1 -- one — two\n"
        self.assertEqual(straight(source), source)

    def test_an_em_dash_inside_a_long_string_stays(self):
        source = "local s = [[ a — b ]]\nlocal t = [==[ “quoted” — ]==]\n"
        self.assertEqual(straight(source), source)


class QuoteTest(unittest.TestCase):
    def test_smart_double_quotes_around_a_string(self):
        fixed = straight("print(“Vehicle bought”)\n")
        self.assertEqual(fixed, 'print("Vehicle bought")\n')
        self.assertTrue(compiles(fixed))

    def test_smart_single_quotes_around_a_string(self):
        fixed = straight("local job = ‘police’\n")
        self.assertEqual(fixed, "local job = 'police'\n")
        self.assertTrue(compiles(fixed))

    def test_an_apostrophe_inside_the_text_stays(self):
        self.assertEqual(straight("print(“don’t”)\n"), 'print("don’t")\n')
        self.assertEqual(straight("print(‘don’t go’)\n"), "print('don’t go')\n")

    def test_a_straight_string_closed_by_a_curly_quote(self):
        # The shape that leaves a string open to the end of the file (#265).
        fixed = straight('print("You paid $” .. amount)\nlocal a = 1\n')
        self.assertEqual(fixed, 'print("You paid $" .. amount)\nlocal a = 1\n')
        self.assertTrue(compiles(fixed))

    def test_curly_quotes_inside_a_string_stay(self):
        source = "local s = \"He said “hi”\"\nlocal t = 'it’s'\n"
        self.assertEqual(straight(source), source)

    def test_a_lone_curly_quote_without_a_closer_is_left(self):
        source = "local a = 1 ” b\n"
        self.assertEqual(straight(source), source)


class CfxLuaTest(unittest.TestCase):
    def test_cfxlua_syntax_is_never_touched(self):
        source = "\n".join([
            "local count = 0",
            "count += 1",
            "count -= 2",
            "local name = data?.player?.name",
            "local item = data?['item']",
            "local hash = `adder`",
            "local half = (count - 1) // 2",
            "// a C-style comment — with an em dash",
            "/* a block — “quoted” */",
            "local a, b in tbl",
            "for _, v in each(list) do print(v) end",
            "",
        ])
        self.assertEqual(lua_ascii.straighten(source), (source, 0))

    def test_a_floor_division_is_not_a_comment(self):
        # `a // b — c` would hide `— c` if `//` were read as a comment here.
        self.assertEqual(straight("local x = a // b — the half\n"), "local x = a // b -- the half\n")

    def test_a_backtick_hash_with_a_dash_stays(self):
        source = "local h = `prop—name`\n"
        self.assertEqual(straight(source), source)


class WrittenLinesTest(unittest.TestCase):
    def test_lines_the_before_text_had_are_kept(self):
        before = "local a = 1\nprint(“mine”)\n"
        after = "local a = 1\nprint(“mine”)\n— new\nprint(“new”)\n"
        self.assertEqual(lua_ascii.straighten_written(before, after),
                         ('local a = 1\nprint(“mine”)\n-- new\nprint("new")\n', 2))

    def test_a_long_comment_the_edit_opened_is_read_in_context(self):
        before = "local a = 1\n"
        after = "—[[ added\nprint(“inside the comment”)\n]]\nlocal a = 1\n"
        self.assertEqual(lua_ascii.straighten_written(before, after)[0],
                         "--[[ added\nprint(“inside the comment”)\n]]\nlocal a = 1\n")

    def test_nothing_to_do(self):
        self.assertEqual(lua_ascii.straighten_written("a\n", "b\n"), ("b\n", 0))


class PassTest(unittest.TestCase):
    def test_ascii_text_comes_back_unchanged(self):
        source = "local a = 1\nprint(a)\n"
        out, changes = lua_ascii.straighten(source)
        self.assertIs(out, source)
        self.assertEqual(changes, 0)

    def test_it_is_idempotent(self):
        source = "— header\nprint(“x”)\nlocal y = a – b\nprint(\"p ” .. y)\n"
        once = straight(source)
        self.assertEqual(straight(once), once)

    def test_line_count_never_changes(self):
        source = "— a\n“b”\n—[[ c\nd ]]\nprint(\"e ”)\n"
        self.assertEqual(straight(source).count("\n"), source.count("\n"))

    def test_linear_on_a_long_line_of_dashes(self):
        source = ("local a = 1 " + "— " * 100_000 + "\n" + "“x” " * 50_000 + "\n"
                  + "“ " * 100_000 + "\n" + "‘a’b" * 50_000 + "\n")
        start = time.perf_counter()
        straight(source)
        self.assertLess(time.perf_counter() - start, 5.0)

    def test_every_lua_file_in_the_repository_comes_back_unchanged(self):
        # Hand-written and official-shaped Lua, CfxLua extensions included:
        # none of it holds a typographic character in code, so none may change.
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
        seen = 0
        for folder, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ("node_modules", ".git", "venv", ".venv", "dist", "worktrees")]
            for name in names:
                if name.endswith(".lua"):
                    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as fh:
                        text = fh.read()
                    seen += 1
                    self.assertEqual(lua_ascii.straighten(text)[1], 0, os.path.join(folder, name))
        self.assertGreater(seen, 50)

    def test_files_only_touches_lua(self):
        files = [{"name": "client.lua", "content": "— hi\n"},
                 {"name": "html/app.js", "content": "// — hi\n"},
                 {"name": "README.md", "content": "— hi\n"}]
        out, changed = lua_ascii.straighten_files(files)
        self.assertEqual([f["content"] for f in out], ["-- hi\n", "// — hi\n", "— hi\n"])
        self.assertEqual(changed, {"client.lua": 1})
        self.assertEqual(files[0]["content"], "— hi\n")  # the input list is not changed


class PipelineTest(unittest.TestCase):
    """#266 end to end: a converted file whose comment line opens with an em
    dash compiles after the pass, with no correction call."""

    RAW = ("-- === fxmanifest.lua ===\nfx_version 'cerulean'\ngame 'gta5'\n"
           "server_scripts {\n    'server.lua'\n}\n\n"
           "-- === server.lua ===\nlocal QBCore = exports['qb-core']:GetCoreObject()\n\n"
           "— Vehicle shop callbacks\n"
           "QBCore.Functions.CreateCallback('vehicleshop:getPrice', function(source, cb, model)\n"
           "    cb(“unknown”)\n"
           "end)\n")

    def test_the_em_dash_never_reaches_the_compiler(self):
        async def no_retry(*args, **kwargs):
            raise AssertionError("a correction call was made")

        with mock.patch.object(ai_generator, "_claude_complete", no_retry):
            result = asyncio.run(ai_generator._complete_validated(
                [{"role": "user", "content": "convert"}], self.RAW, False, {"output_tokens": 100},
                require_fxmanifest=False, framework="QBCore", model="claude-opus-4-8"))
        server = next(f for f in result["files"] if f["name"] == "server.lua")["content"]
        self.assertIn("\n-- Vehicle shop callbacks\n", server)
        self.assertIn('cb("unknown")', server)
        self.assertEqual([f for f in result["verification"]["findings"] if f["rule"] == "lua-syntax-error"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
