"""Tests for lua_ast: the Lua 5.4 + CfxLua parser and the CfxLua -> Lua 5.4
rewrite the lint stage feeds to the real Lua compiler.

Every case is checked against Lua 5.4 itself (lupa) so the parser can never
quietly drift from the reference grammar.

Run directly:  python3 tests/test_lua_ast.py
"""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import lua_ast  # noqa: E402

try:
    from lupa import lua54
except ImportError:  # pragma: no cover
    lua54 = None

REPO = Path(__file__).resolve().parents[2]


def _compiles(src: str):
    rt = lua54.LuaRuntime(register_eval=False, register_builtins=False, unpack_returned_tuples=True)
    check = rt.eval("function(s) local f, e = load(s, '=t', 't', {}) return f ~= nil, e end")
    return check(src)


VALID = {
    "hash literal": "local h = `WEAPON_PISTOL`\nlocal t = { [`a`] = 1 }",
    "compound ops": "local x = 1\nx += 2\nx -= 1\nx *= 3\nx /= 2\nx ^= 2\nx &= 3\nx |= 4\nx <<= 1\nx >>= 1",
    "compound on index": "local t = {a={b=1}}\nt.a.b += 5\nt['a'].b <<= 1\nlocal function f() return t end\nf().a.b += 1",
    "safe navigation": "local t\nprint(t?.a?.b)\nlocal v = t?.x",
    # qbx_core, ox_inventory, ox_doorlock and qb-target all ship `?[`; it was
    # once reported as Lua that does not compile, blocking a working resource.
    "safe index": "local t\nprint(t?[1]?[2])\nif not t.grades?[g] then end\nlocal v = t?['k']?.x or 1",
    "local in": "local t = {a=1,b=2}\nlocal a, b in t\nprint(a, b)",
    "set constructor": "local s = { .a, .b, c = 1 }",
    "c comment": "local x = 1 /* inline */ + 2\n/* multi\nline */\nprint(x)",
    "lua 5.4": "local x <const> = 5\nlocal f <close> = nil\nprint(7 // 2, 5 & 3, 5 | 1, 5 ~ 1, ~5, 1 << 2, 8 >> 1)\ngoto skip\n::skip::",
    "long strings": "local s = [==[\n]] still ]=] in ]==]\nlocal c = --[[ x ]] 1",
    "escapes": "local s = 'a\\z\n   b\\x41\\65\\u{48}\\\n'",
    "method chains": "local a = obj:method(1):other{1}:third'x'",
    "varargs": "local function f(...) return select('#', ...) end",
    "paren prefix": "local t = {}\n(t).x = 1\n;(print)('a')",
    "numbers": "local a, b, c, d = 0x1F, 1e10, .5, 0x1p4",
    "return last": "do return end\nlocal x = 1",
    "lua-style floor division that looks like a JS comment": "local comment = 2\nlocal x = 1 // comment",
}

INVALID = {
    "js not-equal": "if a != b then end",
    "js and": "if a && b then end",
    "missing end": "function f()\n if x then\n end\n",
    "continue": "for i=1,3 do\n continue\nend",
    "let": "let x = 1",
    "stray end": "local x = 1\nend",
    "vararg outside vararg function": "local function f() return ... end",
    "assign to call": "f() = 1",
    "unfinished string": "local s = 'abc\nprint(s)",
    "unknown attribute": "local x <foo> = 1",
    "ternary": "local x = a ? b : c",
    "increment": "x++",
    "concat compound (not CfxLua)": "local s = ''\ns ..= 'a'",
    "statement after return": "return 1\nlocal x = 2",
}


class ParserTest(unittest.TestCase):
    def test_a_digit_lua_does_not_know_is_a_syntax_error_not_a_crash(self):
        # str.isdigit is true for '²' and for other scripts' digits, which no
        # number starts with in Lua: the tokenizer went on to read a number,
        # found none and raised AttributeError — a 500 on the public checker.
        for src in ("x = ²", "local a = ٣ + 1", 'x = "\\²"', "x = .²", "return １"):
            with self.subTest(src=src):
                with self.assertRaises(lua_ast.LuaSyntaxError):
                    lua_ast.tokenize(src)
                with self.assertRaises(lua_ast.LuaSyntaxError):
                    lua_ast.parse(src)
        self.assertEqual([t.value for t in lua_ast.tokenize('x = "a²"') if t.type == "str"], ["a²"])   # inside a string it is text

    def test_valid_programs_parse(self):
        for name, src in VALID.items():
            with self.subTest(name):
                lua_ast.parse(src)

    def test_invalid_programs_raise_with_a_line(self):
        for name, src in INVALID.items():
            with self.subTest(name):
                with self.assertRaises(lua_ast.LuaSyntaxError) as caught:
                    lua_ast.parse(src)
                self.assertGreaterEqual(caught.exception.line, 1)

    def test_error_line_points_at_the_problem(self):
        with self.assertRaises(lua_ast.LuaSyntaxError) as caught:
            lua_ast.parse("local a = 1\nlocal b = 2\nif a != b then end\n")
        self.assertEqual(caught.exception.line, 3)

    def test_walk_is_source_ordered(self):
        chunk = lua_ast.parse("local a = 1\nprint(a)\nlocal b = 2\n")
        lines = [n.line for n in lua_ast.walk(chunk) if n.kind in ("Local", "CallStat")]
        self.assertEqual(lines, sorted(lines))

    def test_ast_shape_for_a_net_event(self):
        chunk = lua_ast.parse("RegisterNetEvent('a:b', function(amount) local src = source end)")
        call = chunk.body[0].call
        self.assertEqual(call.kind, "Call")
        self.assertEqual(call.func.name, "RegisterNetEvent")
        self.assertEqual(call.args[0].value, "a:b")
        self.assertEqual(call.args[1].kind, "Function")
        self.assertEqual(call.args[1].params, ["amount"])

    def test_table_field_named_fields_does_not_break_traversal(self):
        chunk = lua_ast.parse("local t = { fields = 1, 'x', [2] = 3 }")
        kinds = [n.kind for n in lua_ast.walk(chunk)]
        self.assertIn("Table", kinds)
        self.assertEqual(kinds.count("Field"), 3)


@unittest.skipIf(lua54 is None, "lupa not installed")
class AgreementWithLua54Test(unittest.TestCase):
    """The parser and the real compiler (on the rewritten source) agree."""

    def _verdicts(self, src):
        try:
            lua_ast.parse(src)
            mine = True
        except lua_ast.LuaSyntaxError:
            mine = False
        try:
            real = bool(_compiles(lua_ast.to_lua54(src))[0])
        except lua_ast.LuaSyntaxError:
            real = False
        return mine, real

    def test_valid_cases_compile(self):
        for name, src in VALID.items():
            with self.subTest(name):
                self.assertEqual(self._verdicts(src), (True, True))

    def test_invalid_cases_rejected_by_both(self):
        for name, src in INVALID.items():
            with self.subTest(name):
                self.assertEqual(self._verdicts(src), (False, False))

    def test_every_lua_file_in_the_repo(self):
        # tests/fixtures/fix holds resources that are broken on purpose (Fix my
        # script's test input), so they are left out.
        files = [p for p in REPO.rglob("*.lua")
                 if not {"node_modules", "venv", ".venv"} & set(p.parts)
                 and "fixtures/fix/" not in p.as_posix()]
        self.assertGreater(len(files), 40)
        for path in files:
            with self.subTest(str(path.relative_to(REPO))):
                src = path.read_text(encoding="utf-8", errors="replace")
                self.assertEqual(self._verdicts(src), (True, True))


class RewriteTest(unittest.TestCase):
    def test_line_count_preserved(self):
        for name, src in VALID.items():
            with self.subTest(name):
                self.assertEqual(lua_ast.to_lua54(src).count("\n"), src.count("\n"))

    def test_rewrites(self):
        self.assertEqual(lua_ast.to_lua54("local h = `A`"), "local h = 0")
        self.assertEqual(lua_ast.to_lua54("x += 1"), "x = x + 1")
        self.assertEqual(lua_ast.to_lua54("t.a[`k`] *= 2"), "t.a[0] = t.a[0] * 2")
        self.assertEqual(lua_ast.to_lua54("print(a?.b)"), "print(a.b)")
        self.assertEqual(lua_ast.to_lua54("print(a?[1]?.b)"), "print(a[1].b)")
        self.assertEqual(lua_ast.to_lua54("t?[k] += 1"), "t[k] = t[k] + 1")
        self.assertEqual(lua_ast.to_lua54("local a, b in t"), "local a, b = t")
        self.assertEqual(lua_ast.to_lua54("for k in pairs(t) do end"), "for k in pairs(t) do end")
        self.assertEqual(lua_ast.to_lua54("local s = { .a }"), "local s = { a = true }")

    def test_strings_and_comments_untouched(self):
        src = "local s = 'x += `y` ?. z ?[' -- a += b ?[\nlocal t = [[ `q` ]]"
        self.assertEqual(lua_ast.to_lua54(src), src)


class CStyleLineCommentTest(unittest.TestCase):
    """CfxLua's `//` line comment (2026-11-09) against Lua's `//` floor
    division: a `//` with no operand before it is a comment."""

    def test_comment_where_no_operand_precedes(self):
        src = "// top comment\nlocal a = 1\nlocal b = // nothing yet\n  2\nlocal t = { .a }\n// after a table\nprint(a, b, t)\n"
        toks = [(t.type, t.value) for t in lua_ast.tokenize(src)]
        self.assertNotIn(("op", "//"), toks)
        kept = [t.value for t in lua_ast.tokenize(src, keep_comments=True) if t.type == "comment"]
        self.assertEqual(kept, ["// top comment", "// nothing yet", "// after a table"])
        out = lua_ast.to_lua54(src)
        self.assertEqual(out.count("\n"), src.count("\n"))
        self.assertNotIn("//", out)

    def test_floor_division_after_an_operand_stays(self):
        for src in ("local h = n // 2\n", "local h = (n) // 2\n", "local h = t[1] // 2\n", "local h = 7 // 2\n",
                    "local h = ... // 2\n", "local h = 'a' // 2\n", "print(a) // 2\n"):
            toks = [(t.type, t.value) for t in lua_ast.tokenize(src)]
            self.assertIn(("op", "//"), toks, src)
            self.assertEqual(lua_ast.to_lua54(src), src)


class RewriteCostTest(unittest.TestCase):
    """to_lua54 on broken code: brackets nothing opens before a compound
    assignment were each looked up by walking back to the start (105 KB of
    `) += 1` took ten seconds), and nested left sides were each copied with
    everything inside them (quadratic output). 2026-11-09."""

    def test_unmatched_brackets_before_a_compound_assignment(self):
        import time
        for line in (") += 1\n", "] += 1\n", "} += 1\n", "x[1) += 1\n"):
            started = time.perf_counter()
            lua_ast.to_lua54(line * 40000)
            took = time.perf_counter() - started
            self.assertLess(took, 3.0, f"{line!r}: {took:.1f} s")

    def test_nested_left_sides_do_not_multiply(self):
        depth = 20000
        src = "(" * depth + "a" + ") += 1" * depth
        out = lua_ast.to_lua54(src)
        self.assertLess(len(out), 4 * len(src))

    def test_real_compound_assignments_are_still_rewritten(self):
        self.assertEqual(lua_ast.to_lua54("a.b[c(1)].d += 2"), "a.b[c(1)].d = a.b[c(1)].d + 2")
        self.assertEqual(lua_ast.to_lua54("(f()).x -= 1\nt?[k] *= 2"), "(f()).x = (f()).x - 1\nt[k] = t[k] * 2")


if __name__ == "__main__":
    unittest.main()
