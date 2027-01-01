"""The build the home page replays (frontend-react/src/lib/demos/coffeeShop.ts)
is what the pipeline itself makes of the benchmark's recorded run — its own
parser, validator and verification stages — and nothing typed by hand:

  * the committed file is exactly what tools/render_home_demo.py writes now;
  * the story the page tells with it still holds: the first draft has a finding
    about its stylesheet, the delivered files have none and pass every stage,
    and the before/after lines are cut from the two recorded drafts;
  * a tool that cannot build the page leaves the committed file as it was;
  * the page never shows the benchmark's own wrapper prompt, only the task.

Run directly:  python3 tests/test_home_demo.py
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))
sys.path.insert(0, os.path.join(HERE, os.pardir, "tools"))

import render_home_demo as tool  # noqa: E402


def _read(rel: str) -> str:
    with open(os.path.join(tool.REPO, rel), encoding="utf-8") as fh:
        return fh.read()


class HomeDemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = tool.build()

    def test_the_committed_file_is_what_the_tool_writes(self):
        self.assertEqual(
            _read("frontend-react/src/lib/demos/coffeeShop.ts"), tool.render(),
            "frontend-react/src/lib/demos/coffeeShop.ts is stale — run python3 backend/tools/render_home_demo.py")

    def test_the_first_draft_was_caught_and_the_delivered_one_is_clean(self):
        d = self.demo
        self.assertTrue(d["firstDraft"]["finding"].startswith(
            "The NUI stylesheet has no @keyframes and no transition properties"))
        self.assertEqual(d["firstDraft"]["file"], "html/style.css")
        self.assertIn(d["firstDraft"]["file"], [f["name"] for f in d["files"]])
        self.assertTrue(d["checks"]["retried"])
        self.assertEqual(d["checks"]["counts"], {"critical": 0, "high": 0, "medium": 0, "low": 0})
        self.assertEqual([s["id"] for s in d["checks"]["stages"]], ["validation", "lint", "security", "nui", "manifest"])
        self.assertEqual({s["status"] for s in d["checks"]["stages"]}, {"passed"})

    def test_the_excerpts_are_lines_of_the_recorded_drafts(self):
        d = self.demo["firstDraft"]
        first, final = _read(tool.FIRST), _read(tool.FINAL)
        self.assertIn("\n".join(d["before"]["lines"]), first)
        self.assertIn("\n".join(d["after"]["lines"]), final)
        # The same rule in both: still in the first draft, animated in the delivered file.
        before, after = "\n".join(d["before"]["lines"]), "\n".join(d["after"]["lines"])
        self.assertIn("#panel {", before)
        self.assertIn("#panel {", after)
        for animated in ("animation:", "@keyframes", "transition"):
            self.assertNotIn(animated, before)
        self.assertIn("animation: panelIn", after)
        self.assertIn("@keyframes panelIn", after)
        self.assertIn("@keyframes panelOut", after)

    def test_a_failed_run_keeps_the_committed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "coffeeShop.ts")
            with open(out, "w", encoding="utf-8") as fh:
                fh.write("the committed demo")
            with mock.patch.object(tool, "OUT", out), \
                    mock.patch.object(tool, "validate_script_files", return_value=[]):
                with self.assertRaises(SystemExit):
                    tool.main()
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "the committed demo")

    def test_every_file_is_the_recorded_output(self):
        final = _read(tool.FINAL)
        self.assertEqual(len(self.demo["files"]), 8)
        for f in self.demo["files"]:
            self.assertIn(f["content"], final, f["name"])

    def test_the_page_gets_the_task_not_the_benchmark_prompt(self):
        d = self.demo
        self.assertEqual(d["tier"], "standard")
        self.assertEqual(d["framework"], "ESX")
        self.assertNotIn("production-ready", d["description"])
        self.assertEqual(d["folder"], "coffee_counter")


if __name__ == "__main__":
    unittest.main()
