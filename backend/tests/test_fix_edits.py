"""Fix my script — reading the model's answer and applying it (fix_edits.py,
2026-10-08): the WHAT WAS WRONG / WHAT I CHANGED summary, SEARCH/REPLACE edits,
new files, each file's own BOM and line endings, diffs, and judging only the
problems a fix introduced.

Run directly:  python3 tests/test_fix_edits.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import fix_edits
from fix_edits import apply_fix, parse_fix_response

CLIENT = """local QBCore = exports['qb-core']:GetCoreObjet()

RegisterNetEvent('shop:open', function()
    local data = QBCore.Functions.GetPlayerData()
    print(data.citizenid)
end)
"""

ANSWER = """WHAT WAS WRONG
- client.lua line 1: GetCoreObjet is not a qb-core export (typo), so QBCore is nil.
- server.lua line 4: the function is never closed.

WHAT I CHANGED
- client.lua: GetCoreObject.
- server.lua: added the missing `end)`.

=== client.lua ===
<<<<<<< SEARCH
local QBCore = exports['qb-core']:GetCoreObjet()
=======
local QBCore = exports['qb-core']:GetCoreObject()
>>>>>>> REPLACE

=== server.lua ===
<<<<<<< SEARCH
    print('paid')
=======
    print('paid')
end)
>>>>>>> REPLACE
"""

SERVER = "RegisterNetEvent('shop:buy', function()\n    local src = source\n\n    print('paid')\n"


def originals(**extra):
    files = [{"name": "client.lua", "content": CLIENT, "encoding": "utf-8"},
             {"name": "server.lua", "content": SERVER, "encoding": "utf-8"}]
    for name, content in extra.items():
        files.append({"name": name.replace("__", "/").replace("_dot_", "."), "content": content,
                      "encoding": "utf-8"})
    return files


class ParseTest(unittest.TestCase):
    def test_summary_and_blocks(self):
        parsed = parse_fix_response(ANSWER)
        self.assertEqual(parsed.wrong, [
            "client.lua line 1: GetCoreObjet is not a qb-core export (typo), so QBCore is nil.",
            "server.lua line 4: the function is never closed."])
        self.assertEqual(parsed.changed, ["client.lua: GetCoreObject.", "server.lua: added the missing `end)`."])
        self.assertEqual([b.name for b in parsed.blocks], ["client.lua", "server.lua"])
        self.assertEqual(parsed.blocks[1].edits[0].replace, "    print('paid')\nend)")
        self.assertEqual(parsed.errors, [])

    def test_headings_with_markdown_and_colons(self):
        parsed = parse_fix_response("## What was wrong:\n* one\n  continued\n**What I changed**\n1. two\n")
        self.assertEqual(parsed.wrong, ["one continued"])
        self.assertEqual(parsed.changed, ["two"])
        self.assertEqual(parsed.blocks, [])

    def test_header_looking_lines_inside_an_edit_stay_code(self):
        text = ("WHAT WAS WRONG\n- x\nWHAT I CHANGED\n- y\n\n=== config.lua ===\n<<<<<<< SEARCH\n"
                "-- === Settings ===\nConfig.A = 1\n=======\n-- === Settings ===\nConfig.A = 2\n>>>>>>> REPLACE\n")
        parsed = parse_fix_response(text)
        self.assertEqual([b.name for b in parsed.blocks], ["config.lua"])
        self.assertEqual(parsed.blocks[0].edits[0].search, "-- === Settings ===\nConfig.A = 1")

    def test_new_file_block_and_code_fences(self):
        text = ("WHAT WAS WRONG\n- missing file\nWHAT I CHANGED\n- added it\n\n=== config.lua ===\n"
                "```lua\nConfig = {}\nConfig.Price = 5\n```\n")
        block = parse_fix_response(text).blocks[0]
        self.assertEqual(block.edits, [])
        self.assertEqual(block.content, "Config = {}\nConfig.Price = 5")

    def test_unterminated_edit_is_an_error(self):
        parsed = parse_fix_response("WHAT WAS WRONG\n- a\n\n=== client.lua ===\n<<<<<<< SEARCH\nlocal x\n=======\nlocal y\n")
        self.assertTrue(parsed.errors)
        self.assertIn("client.lua", parsed.errors[0])

    def test_markers_with_other_lengths(self):
        text = "=== a.lua ===\n<<<<<<<< SEARCH\nx = 1\n========\nx = 2\n>>>>>>>> REPLACE\n"
        self.assertEqual(parse_fix_response(text).blocks[0].edits[0].replace, "x = 2")


class ApplyTest(unittest.TestCase):
    def test_happy_path_keeps_untouched_files_identical(self):
        files = originals(**{"html__index_dot_html": "<p>hi</p>\r\n"})
        applied = apply_fix(files, parse_fix_response(ANSWER))
        self.assertEqual(applied.errors, [])
        self.assertEqual(applied.changed, ["client.lua", "server.lua"])
        self.assertEqual(applied.added, [])
        by = {f["name"]: f["content"] for f in applied.files}
        self.assertIn("GetCoreObject()", by["client.lua"])
        self.assertTrue(by["server.lua"].endswith("    print('paid')\nend)\n"))
        self.assertIs(by["html/index.html"], files[2]["content"])          # the very same string
        self.assertEqual([f["name"] for f in applied.files], ["client.lua", "server.lua", "html/index.html"])

    def test_crlf_and_bom_survive_a_change(self):
        crlf = "﻿" + CLIENT.replace("\n", "\r\n")
        files = [{"name": "client.lua", "content": crlf, "encoding": "utf-8"}]
        answer = ANSWER.split("=== server.lua ===")[0]
        applied = apply_fix(files, parse_fix_response(answer))
        out = applied.files[0]["content"]
        self.assertTrue(out.startswith("﻿local QBCore = exports['qb-core']:GetCoreObject()\r\n"))
        self.assertNotIn("\n", out.replace("\r\n", ""))
        self.assertEqual(out.count("\r\n"), crlf.count("\r\n"))

    def test_trailing_whitespace_and_indentation_tolerated(self):
        files = [{"name": "a.lua", "content": "if x then   \n\tprint(1)\nend\n", "encoding": "utf-8"}]
        text = "=== a.lua ===\n<<<<<<< SEARCH\nif x then\n    print(1)\n=======\nif x then\n    print(2)\n>>>>>>> REPLACE\n"
        applied = apply_fix(files, parse_fix_response(text))
        self.assertEqual(applied.errors, [])
        self.assertEqual(applied.files[0]["content"], "if x then\n\tprint(2)\nend\n")

    def test_missing_and_ambiguous_search_are_errors(self):
        files = [{"name": "a.lua", "content": "end\nend\nlocal y = 2\n", "encoding": "utf-8"}]
        missing = "=== a.lua ===\n<<<<<<< SEARCH\nlocal z = 3\n=======\nlocal z = 4\n>>>>>>> REPLACE\n"
        ambiguous = "=== a.lua ===\n<<<<<<< SEARCH\nend\n=======\nend -- x\n>>>>>>> REPLACE\n"
        for text, word in ((missing, "doesn't match"), (ambiguous, "matches 2 places")):
            applied = apply_fix(files, parse_fix_response(text))
            self.assertEqual(len(applied.errors), 1, text)
            self.assertIn(word, applied.errors[0])
            self.assertIn("a.lua", applied.errors[0])
            self.assertEqual(applied.changed, [])

    def test_edits_to_a_file_not_in_the_resource_are_errors(self):
        text = "=== nope.lua ===\n<<<<<<< SEARCH\nx\n=======\ny\n>>>>>>> REPLACE\n"
        applied = apply_fix(originals(), parse_fix_response(text))
        self.assertIn("nope.lua", applied.errors[0])

    def test_a_resource_prefix_on_the_path_is_understood(self):
        text = ANSWER.replace("=== client.lua ===", "=== qb-shop/client.lua ===")
        applied = apply_fix(originals(), parse_fix_response(text))
        self.assertEqual(applied.errors, [])
        self.assertIn("client.lua", applied.changed)

    def test_a_new_file_is_its_full_content(self):
        applied = apply_fix(originals(), parse_fix_response("=== config.lua ===\nConfig = {}\n"))
        self.assertEqual(applied.errors, [])
        self.assertEqual(applied.added, ["config.lua"])
        by = {f["name"]: f for f in applied.files}
        self.assertEqual(by["config.lua"]["content"], "Config = {}\n")
        self.assertEqual(by["config.lua"]["encoding"], "utf-8")

    def test_an_existing_file_is_never_rewritten_whole(self):
        """A whole-file block would not keep the untouched lines — and a garbled
        SEARCH marker turned an edit of index.html into the marker text itself,
        which nothing checks for .html (a Lua file would at least not compile)."""
        files = originals(**{"html__index_dot_html": "<div id=\"app\"></div>\n<script src=\"app.js\"></script>\n"})
        garbled = ("=== html/index.html ===\n<<<<<<< SEARCH (html/index.html)\n<div id=\"app\"></div>\n=======\n"
                   "<div id=\"app\" class=\"hidden\"></div>\n>>>>>>> REPLACE\n")
        for text in ("=== server.lua ===\nprint('rewritten')\n", garbled):
            applied = apply_fix(files, parse_fix_response(text))
            self.assertEqual(len(applied.errors), 1, text)
            self.assertIn("SEARCH", applied.errors[0])
            self.assertEqual(applied.changed, [])
            self.assertEqual([f["content"] for f in applied.files], [f["content"] for f in files])

    def test_a_new_file_with_marker_lines_is_refused(self):
        text = "=== config.lua ===\nConfig = {}\n=======\nConfig = { a = 1 }\n>>>>>>> REPLACE\n"
        applied = apply_fix(originals(), parse_fix_response(text))
        self.assertIn("marker lines", applied.errors[0])
        self.assertEqual(applied.added, [])

    def test_an_edit_missing_its_replace_marker_never_writes_marker_lines(self):
        """An answer that forgot one >>>>>>> REPLACE between two edits carried the
        second edit's <<<<<<< SEARCH and ======= lines into the first edit's
        replacement: it applied without an error, and an HTML or CSS file (no
        syntax check) would have shipped with conflict markers in it."""
        page = "<div>a</div>\n<p>x</p>\n"
        files = [{"name": "html/index.html", "content": page, "encoding": "utf-8"}]
        text = ("=== html/index.html ===\n<<<<<<< SEARCH\n<div>a</div>\n=======\n<div>b</div>\n"
                "<<<<<<< SEARCH\n<p>x</p>\n=======\n<p>y</p>\n>>>>>>> REPLACE\n")
        applied = apply_fix(files, parse_fix_response(text))
        self.assertEqual(len(applied.errors), 1, applied.errors)
        self.assertIn("REPLACE", applied.errors[0])
        self.assertEqual(applied.changed, [])
        self.assertEqual(applied.files[0]["content"], page)

    def test_a_new_file_may_not_take_the_name_of_a_file_that_was_not_sent(self):
        text = "=== html/app.js ===\nconsole.log('rebuilt');\n"
        applied = apply_fix(originals(), parse_fix_response(text), other_files=["html/App.js", "stream/car.ytd"])
        self.assertIn("already in the resource", applied.errors[0])
        self.assertEqual(applied.added, [])
        self.assertEqual(apply_fix(originals(), parse_fix_response(text)).added, ["html/app.js"])

    def test_an_empty_replace_deletes_the_lines(self):
        files = [{"name": "a.lua", "content": "a()\nprint('debug')\nb()\n", "encoding": "utf-8"}]
        text = "=== a.lua ===\n<<<<<<< SEARCH\nprint('debug')\n=======\n>>>>>>> REPLACE\n"
        applied = apply_fix(files, parse_fix_response(text))
        self.assertEqual(applied.errors, [])
        self.assertEqual(applied.files[0]["content"], "a()\nb()\n")
        blank = "=== a.lua ===\n<<<<<<< SEARCH\nprint('debug')\n=======\n\n>>>>>>> REPLACE\n"
        self.assertEqual(apply_fix(files, parse_fix_response(blank)).files[0]["content"], "a()\n\nb()\n")

    def test_mixed_line_endings_stay_as_they_were_on_untouched_lines(self):
        mostly_crlf = "local a = 1\r\nlocal b = 2\nlocal c = 3\r\nprint(a)\r\nprint(b)\r\n"
        mostly_lf = "local a = 1\nlocal b = 2\r\nlocal c = 3\nprint(a)\nprint(b)\n"
        text = "=== a.lua ===\n<<<<<<< SEARCH\nprint(a)\n=======\nprint(a + c)\nprint(c)\n>>>>>>> REPLACE\n"
        for original, usual in ((mostly_crlf, "\r\n"), (mostly_lf, "\n")):
            files = [{"name": "a.lua", "content": "\ufeff" + original, "encoding": "utf-8"}]
            out = apply_fix(files, parse_fix_response(text)).files[0]["content"]
            head, tail = original.split("print(a)")
            self.assertEqual(out, "\ufeff" + head + f"print(a + c){usual}print(c){tail}", repr(original))

    def test_a_new_file_must_be_code_with_a_safe_path(self):
        for name in ("../evil.lua", "stream/x.ytd", "notes.txt"):
            applied = apply_fix(originals(), parse_fix_response(f"=== {name} ===\nhello\n"))
            self.assertTrue(applied.errors, name)

    def test_an_edit_that_changes_nothing_is_not_a_change(self):
        text = "=== client.lua ===\n<<<<<<< SEARCH\nend)\n=======\nend)\n>>>>>>> REPLACE\n"
        applied = apply_fix(originals(), parse_fix_response(text))
        self.assertEqual((applied.errors, applied.changed), ([], []))


class AsciiPassTest(unittest.TestCase):
    """The fixer's own lines go through lua_ascii (an em dash where `--`
    belongs, curly quotes around a string) — never the user's untouched ones."""

    def test_only_the_lines_the_edit_wrote_are_straightened(self):
        user = "local a = 1\nprint(“theirs”)\nlocal b = 2\n"   # the user's own line, left as it is
        files = [{"name": "a.lua", "content": user, "encoding": "utf-8"}]
        text = ("=== a.lua ===\n<<<<<<< SEARCH\nlocal b = 2\n=======\n— the fixed value\n"
                "local b = 3\nprint(“ours”)\n>>>>>>> REPLACE\n")
        applied = apply_fix(files, parse_fix_response(text))
        self.assertEqual(applied.errors, [])
        self.assertEqual(applied.files[0]["content"],
                         'local a = 1\nprint(“theirs”)\n-- the fixed value\nlocal b = 3\nprint("ours")\n')

    def test_a_new_lua_file_is_straightened_and_other_types_are_not(self):
        files = [{"name": "a.lua", "content": "local a = 1\n", "encoding": "utf-8"}]
        text = ("=== b.lua ===\n— helper\nreturn ‘x’\n\n=== html/app.js ===\n// — note\n"
                "const s = '—';\n")
        applied = apply_fix(files, parse_fix_response(text))
        self.assertEqual(applied.errors, [])
        by = {f["name"]: f["content"] for f in applied.files}
        self.assertEqual(by["b.lua"], "-- helper\nreturn 'x'\n")
        self.assertEqual(by["html/app.js"], "// — note\nconst s = '—';\n")

    def test_crlf_survives_the_pass(self):
        files = [{"name": "a.lua", "content": "local a = 1\r\nlocal b = 2\r\n", "encoding": "utf-8"}]
        text = "=== a.lua ===\n<<<<<<< SEARCH\nlocal b = 2\n=======\nlocal b = 3 — the new price\n>>>>>>> REPLACE\n"
        applied = apply_fix(files, parse_fix_response(text))
        self.assertEqual(applied.files[0]["content"], "local a = 1\r\nlocal b = 3 -- the new price\r\n")


class DiffTest(unittest.TestCase):
    def test_unified_diff_per_changed_file(self):
        files = originals()
        applied = apply_fix(files, parse_fix_response(ANSWER))
        diffs = fix_edits.unified_diffs(files, applied)
        self.assertEqual([d["name"] for d in diffs], ["client.lua", "server.lua"])
        client = diffs[0]
        self.assertEqual((client["status"], client["added"], client["removed"]), ("modified", 1, 1))
        self.assertIn("-local QBCore = exports['qb-core']:GetCoreObjet()", client["diff"])
        self.assertIn("+local QBCore = exports['qb-core']:GetCoreObject()", client["diff"])
        self.assertTrue(client["diff"].startswith("--- a/client.lua\n+++ b/client.lua\n@@"))

    def test_added_file_diff(self):
        applied = apply_fix(originals(), parse_fix_response("=== config.lua ===\nA = 1\nB = 2\n"))
        diff = fix_edits.unified_diffs(originals(), applied)[0]
        self.assertEqual((diff["name"], diff["status"], diff["added"], diff["removed"]), ("config.lua", "added", 2, 0))


class NewProblemsTest(unittest.TestCase):
    def test_only_errors_the_fix_introduced_count(self):
        before = ["client.lua line 12 has an if-block whose body is only a comment", "x declares 'local QBCore' twice"]
        after = ["client.lua line 14 has an if-block whose body is only a comment",
                 "client.lua line 30 has an if-block whose body is only a comment",
                 "fxmanifest.lua is missing the game 'gta5' declaration."]
        self.assertEqual(fix_edits.new_errors(before, after), [
            "client.lua line 30 has an if-block whose body is only a comment",
            "fxmanifest.lua is missing the game 'gta5' declaration."])

    def test_new_findings_only_in_changed_files(self):
        def finding(file, line, rule="client-trusted-price", severity="high"):
            return {"file": file, "line": line, "rule": rule, "severity": severity, "message": f"bad at {line}"}
        before = {"findings": [finding("server.lua", 10)]}
        after = {"findings": [finding("server.lua", 12), finding("server.lua", 40, rule="no-distance-check"),
                              finding("client.lua", 3, rule="no-distance-check"),
                              finding("server.lua", 50, rule="lint-unused", severity="low")]}
        got = fix_edits.new_findings(before, after, {"server.lua"})
        self.assertEqual([(f["rule"], f["line"]) for f in got], [("no-distance-check", 40)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
