"""sixm_check.py: a correct SixM resource passes, a FiveM habit does not.

    cd backend && python3 tests/test_sixm_check.py
    SIXM_CLONES=/tmp/sixm python3 tests/test_sixm_check.py   # also every official resource
"""
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sixm_check  # noqa: E402

ANSWER = Path(__file__).resolve().parent / "fixtures" / "sixm" / "answer.txt"
_BLOCK = re.compile(r"^(?:--|<!--|/\*|//)?[ \t]*===[ \t]*([^\s=]+)[ \t]*===[^\n]*\n(.*?)"
                    r"(?=^(?:--|<!--|/\*|//)?[ \t]*===[ \t]*[^\s=]+[ \t]*===|^INSTALLATION:|\Z)", re.S | re.M)


def sample(**changes) -> "list[dict]":
    """The sample answer's files; changes: file=(old, new) replaces text, file=None drops the file."""
    files = {n: c for n, c in _BLOCK.findall(ANSWER.read_text(encoding="utf-8"))}
    for name, change in changes.pop("edit", {}).items():
        if change is None:
            del files[name]
        elif isinstance(change, str):
            files[name] = change
        else:
            assert change[0] in files[name], change[0]
            files[name] = files[name].replace(*change)
    return [{"name": n, "content": c} for n, c in files.items()]


def rules(edit: dict) -> "set[str]":
    return {f["rule"] for f in sixm_check.check(sample(edit=edit))}


class SampleTest(unittest.TestCase):
    def test_a_correct_resource_has_no_findings(self):
        self.assertEqual(sixm_check.check(sample()), [])

    def test_shape(self):
        found = sixm_check.check([])
        self.assertTrue(found[0]["blocking"])
        self.assertEqual(set(found[0]), {"rule", "severity", "stage", "file", "line", "message", "fix", "source",
                                         "blocking"})


class RuleTest(unittest.TestCase):
    """One break of the sample per rule: only that rule fires."""

    CASES = {
        "sixm-no-manifest": {"resource.toml": None},
        "sixm-fivem-manifest": {"fxmanifest.lua": "fx_version 'cerulean'"},
        "sixm-toml": {"config.toml": ("price = 500", "price = = 500")},
        "sixm-unknown-function": {"main.lua": ("msix.economy.balance(", "msix.economy.get_money(")},
        "sixm-unknown-field": {"main.lua": ('kind = "cash", reason = "coffee",', 'account = "cash", reason = "coffee",')},
        "sixm-fivem-api": {"main.lua": ("local serial = 0", "CreateThread(function() end)\nlocal serial = 0")},
        "sixm-sandbox": {"main.lua": ("local serial = 0", 'local f = io.open("x")\nlocal serial = 0')},
        "sixm-missing-permission": {"resource.toml": ('"world.read", ', "")},
        "sixm-unknown-permission": {"resource.toml": ('"world.read"', '"world.read", "money.all"')},
        "sixm-unused-permission": {"resource.toml": ('"world.read"', '"world.read", "store"')},
        "sixm-no-request-key": {"main.lua": (", request_key = key}", "}")},
        "sixm-unknown-event": {"main.lua": ('"session.character_activated"', '"session.joined"')},
        "sixm-reserved-event": {"main.lua": ("local serial = 0", 'msix.emit("session.closed", {})\nlocal serial = 0')},
        "sixm-command-name": {"main.lua": ('register("forge-coffee",', 'register("Forge Coffee",')},
        "sixm-undeclared-dependency": {
            "main.lua": ("local serial = 0", 'msix.resources.call("roleplay.jobs", "job_of", 1)\nlocal serial = 0')},
        "sixm-page-missing": {"resource.toml": ('"ui/coffee"', '"ui/coffee", "ui/other"')},
        "sixm-page-json": {"ui/coffee/api.json": "{"},
        "sixm-page-manifest": {"ui/coffee/manifest.json": None},
        "sixm-page-entry": {"ui/coffee/manifest.json": ('"index.html"', '"home.html"')},
        "sixm-page-id": {"ui/coffee/manifest.json": ('"id": "forge-coffee"', '"id": "bank"')},
        "sixm-page-permission": {"ui/coffee/manifest.json": ('"ui.focus"', '"ui.focus", "app.call:bank.transfer"')},
        "sixm-page-api": {"ui/coffee/api.json": ('"forge.coffee.buy": {', '"forge.coffee.sell": {')},
        "sixm-page-inline-code": {"ui/coffee/index.html": ('<button id="buy"', '<button onclick="go()" id="buy"')},
        "sixm-page-not-sent": {"resource.toml": ('[client]\nui = ["ui/coffee"]', "")},
        "sixm-manifest": {"resource.toml": ('scripts = ["main.lua"]', 'scripts = ["main.lua", "test.lua"]')},
    }

    def test_each_rule(self):
        for rule, edit in self.CASES.items():
            edit = dict(edit)
            if rule == "sixm-fivem-manifest":
                files = sample() + [{"name": "fxmanifest.lua", "content": edit["fxmanifest.lua"]}]
                got = {f["rule"] for f in sixm_check.check(files)}
            else:
                got = rules(edit)
            allowed = {rule, "sixm-page-api"} if rule == "sixm-page-json" else {rule}
            self.assertIn(rule, got, rule)
            self.assertLessEqual(got, allowed, rule)

    def test_every_rule_has_a_case(self):
        source = Path(sixm_check.__file__).read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r'"(sixm-[a-z-]+)"', source)), set(self.CASES))


class SilentTest(unittest.TestCase):
    """What must not be reported."""

    def check_line(self, line: str) -> "set[str]":
        return rules({"main.lua": ("local serial = 0", line + "\nlocal serial = 0")})

    def test_quiet(self):
        for line in ('local lib = require("lib.util"); lib.go()',
                     "local function Wait() end Wait()",
                     'local t = os.date("%H")',
                     'if msix.has_permission("store") then msix.store.set("a", 1) end',
                     "local q = {}; q.account = 1; pcall(msix.economy.balance, q)",
                     'print(msix.resource.id, msix.config.price)',
                     'msix.on("forge.coffee.done", function() end)'):
            self.assertEqual(self.check_line(line), set(), line)


@unittest.skipUnless(os.environ.get("SIXM_CLONES"), "SIXM_CLONES is not set")
class OfficialResourcesTest(unittest.TestCase):
    """SixM's own working resources: a blocking or high finding is our bug."""

    def test_no_false_errors(self):
        seen = 0
        for base in ("resources/resources", "docs/cookbook/resources", "resource-template/resources",
                     "sdk/template/resources"):
            for manifest in sorted(Path(os.environ["SIXM_CLONES"], base).glob("*/resource.toml")):
                folder = manifest.parent
                files = [{"name": f.relative_to(folder).as_posix(), "content": f.read_text("utf-8", "replace")}
                         for f in folder.rglob("*") if f.is_file()]
                bad = [f for f in sixm_check.check(files) if f["severity"] in ("critical", "high")]
                self.assertEqual(bad, [], folder.name)
                seen += 1
        self.assertGreater(seen, 30)


if __name__ == "__main__":
    unittest.main()
