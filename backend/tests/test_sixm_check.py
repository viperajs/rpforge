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
# forge.hud, the first real GTA VI build (2026-12-26): 5 of its 9 tests fail in SixM's offline kit.
HUD = ANSWER.with_name("hud_answer.txt")
_BLOCK = re.compile(r"^(?:--|<!--|/\*|//)?[ \t]*===[ \t]*([^\s=]+)[ \t]*===[^\n]*\n(.*?)"
                    r"(?=^(?:--|<!--|/\*|//)?[ \t]*===[ \t]*[^\s=]+[ \t]*===|^INSTALLATION:|\Z)", re.S | re.M)


def sample(answer: Path = ANSWER, **changes) -> "list[dict]":
    """The sample answer's files; changes: file=(old, new) replaces text, file=None drops the file."""
    files = {n: c for n, c in _BLOCK.findall(answer.read_text(encoding="utf-8"))}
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
        "ui-send-own-event": {
            "main.lua": ('msix.ui.emit({to = call.session, name', 'msix.ui.send({session = call.session, name'),
            "resource.toml": ('"ui.events"', '"sixm.ui.send"')},
        "ui-error-code": {"main.lua": ('msix.ui.error("no_character"', 'msix.ui.error("no-character"')},
        "ui-send-unknown-field": {
            "main.lua": ("local serial = 0", 'msix.ui.send({session = "s1", name = "online.objective", '
                         'data = {title = "Drive to the garage"}})\nlocal serial = 0'),
            "resource.toml": ('"ui.events"', '"ui.events", "sixm.ui.send"')},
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
        "test-command-as-console": {
            "main.lua": ('at the stand", function(args)',
                         'at the stand", function(args, invoker)\n  if invoker.console then return "Players only." end')},
        "test-stubs-events": {
            "test.lua": ('  s:stub("interact.show"', '  s:stub("ui.emit", function() return 1 end, "ui.events")\n  s:stub("interact.show"')},
        "test-ui-result": {"test.lua": ("test.ok(r.ok, r.message)", "test.eq(r.price, 500)")},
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
        self.assertEqual(set(re.findall(r'"((?:sixm|test|ui)-[a-z-]+)"', source)), set(self.CASES))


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


class UiSendTest(unittest.TestCase):
    """msix.ui.send takes SixM's own online.* events only. The second real build (2026-12-26) sent its
    whole HUD through it, inside a pcall: nothing ever reached the page, and nothing said so."""

    def found(self, main: str, config: str = "") -> "list[tuple]":
        files = [{"name": "resource.toml", "content": '[resource]\nid = "forge.x"\nversion = "1.0.0"\n'
                  'scripts = ["main.lua"]\nconfig = "config.toml"\npermissions = ["sixm.ui.send"]\n'},
                 {"name": "config.toml", "content": config}, {"name": "main.lua", "content": main}]
        return [(f["rule"], f["line"], f["blocking"]) for f in sixm_check.check(files)]

    THROUGH = ('local STATE = "%s"\nlocal function deliver(session, name, data)\n'
               '  return pcall(msix.ui.send, {session = session, name = name, data = data})\nend\ndeliver("s", STATE, {})\n')

    def test_a_name_of_the_resource_s_own_is_refused(self):
        self.assertEqual(self.found('msix.ui.send({session = "s", name = "forge.x.state", data = {}})'),
                         [("ui-send-own-event", 1, True)])
        self.assertEqual(self.found(self.THROUGH % "forge.x.state"), [("ui-send-own-event", 3, True)])

    def test_sixm_s_own_events_go_through(self):
        for main, config in (('msix.ui.send({session = "s", name = "online.notify", data = {text = "hi"}})', ""),
                             (self.THROUGH % "online.objective", ""),
                             ('msix.ui.send({session = "s", name = "online." .. what, data = {}})', ""),
                             ('msix.ui.send({session = "s", name = msix.config.event, data = {}})', 'event = "online.blips"')):
            self.assertEqual(self.found(main, config), [], main)

    OPEN = 'msix.ui.send({session = "s", name = "online.page.open", data = {page = "forge-x"}})\n'

    def test_opening_the_resource_s_own_page_goes_through(self):
        self.assertEqual(self.found(self.OPEN), [])
        self.assertEqual(self.found(self.THROUGH % "online.page.open"), [])

    def test_opening_the_page_does_not_excuse_an_event_of_the_resource_s_own(self):
        # Every resource with a page now has an online.* name in it, so that name
        # alone can not be what a variable elsewhere holds.
        self.assertEqual(self.found(self.OPEN + 'msix.ui.send({session = "s", name = "forge.x.state", data = {}})'),
                         [("ui-send-own-event", 2, True)])
        self.assertEqual(self.found(self.OPEN + self.THROUGH % "forge.x.state"), [("ui-send-own-event", 4, True)])


class UiSendFieldTest(unittest.TestCase):
    """The waypoint, the objective line and the map icons have fixed fields (developers/reach-players.md).
    The server passes on whatever it gets, so nothing else says that a field is made up."""

    def found(self, name: str, data: str, call: str = "msix.ui.send({") -> "list[dict]":
        files = [{"name": "resource.toml", "content": '[resource]\nid = "forge.x"\nversion = "1.0.0"\n'
                  'scripts = ["main.lua"]\npermissions = ["sixm.ui.send"]\n'},
                 {"name": "main.lua", "content": "local session, list, at, key = ...\n"
                  f"{call}session = session, name = {name}, data = {data}}})"}]
        return sixm_check.check(files)

    def test_a_field_the_form_does_not_have(self):
        for name, data, field in (
                ("online.player.waypoint", '{x = 1.0, y = 2.0, z = 3.0, label = "Garage"}', "label"),
                ("online.objective", '{title = "Drive to the garage"}', "title"),
                ("online.objective", '{text = "Go", coords = at}', "coords"),
                ("online.blips", '{layer = "forge_x", icons = {}}', "icons"),
                ("online.blips", '{layer = "forge_x", blips = {{id = "a", kind = "home", x = 1.0, y = 2.0, z = 3.0}, '
                                 '{id = "b", kind = "home", x = 1.0, y = 2.0, z = 3.0, label = "Depot"}}}', "label")):
            for call in ("msix.ui.send({", "pcall(msix.ui.send, {"):
                found = self.found(f'"{name}"', data, call)
                self.assertEqual([(f["rule"], f["severity"], f["line"], f["blocking"]) for f in found],
                                 [("ui-send-unknown-field", "medium", 2, False)], data)
                self.assertIn(name, found[0]["message"])
                self.assertIn(f"'{field}'", found[0]["message"])

    def test_the_forms_themselves_and_data_not_known(self):
        for name, data in (
                ('"online.player.waypoint"', '{x = 10.0, y = 20.0, z = 3.0, name = "Garage"}'),
                ('"online.objective"', '{text = "Drive to the garage", x = 10.0, y = 20.0, z = 3.0}'),
                ('"online.objective"', '{text = ""}'),
                ('"online.blips"', '{layer = "forge_x", blips = {{id = "depot", kind = "mission", x = 1.0, y = 2.0, z = 3.0}}}'),
                ('"online.blips"', '{layer = "forge_x", blips = {{id = "d", kind = "mission", as = "courier", x = 1.0, y = 2.0, z = 3.0}}}'),
                ('"online.blips"', '{layer = "forge_x", blips = {}}'),
                ('"online.blips"', '{layer = "forge_x", blips = list}'),
                ('"online.blips"', '{layer = "forge_x", blips = {at, list[1]}}'),
                ('"online.objective"', "at"),                                   # what it holds is not known
                ('"online.objective"', '{[key] = "Go"}'),
                ('"online.page.open"', '{page = "forge-x"}'),
                ('"online.notify"', '{text = "hi", colour = "red"}'),           # not one of the three
                ('"online." .. key', '{title = "Go"}')):
            self.assertEqual(self.found(name, data), [], data)


class UiErrorCodeTest(unittest.TestCase):
    """msix.ui.error raises on a code outside [a-z0-9_]. The third real build (forge.coffee, 2026-12-26)
    refused with "too-far": the page got handler_failed, and 3 of its 9 tests fail in SixM's offline kit."""

    def found(self, main: str) -> "list[dict]":
        files = [{"name": "resource.toml", "content": '[resource]\nid = "forge.x"\nversion = "1.0.0"\n'
                  'scripts = ["main.lua"]\npermissions = []\n'}, {"name": "main.lua", "content": main}]
        return sixm_check.check(files)

    def test_a_code_sixm_refuses(self):
        for code, corrected in (("too-far", "too_far"), ("insufficient-funds", "insufficient_funds"),
                                ("Sold Out!", "sold_out"), ("notYours", "not_yours"), ("", "refused"),
                                ("a" * 65, "a" * 64)):
            found = self.found(f'local function refuse()\n  return msix.ui.error("{code}", "No.")\nend\nrefuse()')
            self.assertEqual([(f["rule"], f["severity"], f["line"], f["blocking"]) for f in found],
                             [("ui-error-code", "critical", 2, True)], code)
            self.assertIn(f'"{corrected}"', found[0]["fix"])

    def test_every_place_is_named(self):
        # The one correction has to change them all.
        main = 'local a = msix.ui.error("too-far", "x")\nlocal b = msix.ui.error("too-far", "x")\nlocal c = msix.ui.error("sold-out")'
        self.assertEqual([(f["rule"], f["line"]) for f in self.found(main)], [("ui-error-code", n) for n in (1, 2, 3)])

    def test_a_right_code_or_one_not_known(self):
        for line in ('msix.ui.error("too_far", "Walk up to the stand first.")',
                     'msix.ui.error("e404")',
                     f'msix.ui.error("{"a" * 64}", "x")',
                     "local code = why() msix.ui.error(code, 'x')",
                     "msix.ui.error(CODES['insufficient-funds'], 'x')",
                     'msix.ui.error(far and "too-far" or "sold_out", "x")',
                     'error("not-found: no such ride", 0)',
                     'local ui = {error = print} ui.error("too-far")'):
            self.assertEqual(self.found(line), [], line)


class TestFileTest(unittest.TestCase):
    """test.lua's own mistakes: a case that can not pass in SixM's offline kit. Reported, never corrected."""

    COMMAND = """msix.commands.register("%s", "d", %s)"""
    REFUSES = """function(args, invoker)
  if invoker.console then return "Players only." end
  return "ok"
end"""

    def found(self, main: str, test: str, config: str = "") -> "list[tuple]":
        files = [{"name": "resource.toml", "content": '[resource]\nid = "forge.x"\nversion = "1.0.0"\n'
                  'scripts = ["main.lua"]\nconfig = "config.toml"\npermissions = ["commands.register"]\n'},
                 {"name": "config.toml", "content": config},
                 {"name": "main.lua", "content": main}, {"name": "test.lua", "content": test}]
        return [(f["rule"], f["line"]) for f in sixm_check.check(files) if f["rule"].startswith("test-")]

    def case(self, body: str, name: str = "a player is answered") -> str:
        return (f'test("{name}", function(s)\n  s:player({{session = "s1", name = "Ada", character_id = "c1"}})\n'
                f'  {body}\nend)\n')

    def test_the_first_real_build(self):
        found = sixm_check.check(sample(HUD))
        self.assertEqual([(f["rule"], f["line"]) for f in found],
                         [("test-stubs-events", 21), ("test-command-as-console", 62), ("test-command-as-console", 74),
                          ("test-command-as-console", 81), ("test-command-as-console", 91), ("test-ui-result", 99)])
        self.assertEqual({(f["severity"], f["blocking"], f["file"]) for f in found}, {("medium", False, "test.lua")})
        self.assertIn("refreshhud", found[1]["message"])
        self.assertIn("console = false", found[1]["fix"])
        self.assertIn("r.result.cash", found[-1]["fix"])

    def test_a_command_run_as_the_console(self):
        run = self.case('test.eq(s:command("go", {"s1"}), "ok")')
        for handler in (self.REFUSES,
                        self.REFUSES.replace("invoker.console", "invoker and invoker.console"),
                        self.REFUSES.replace("invoker.console", "not invoker or invoker.console == true")):
            self.assertEqual(self.found(self.COMMAND % ("go", handler), run), [("test-command-as-console", 3)], handler)
        named = "local function go" + self.REFUSES[len("function"):] + "\n" + self.COMMAND % ("go", "go")
        self.assertEqual(self.found(named, run), [("test-command-as-console", 3)])

    def test_a_command_run_right_or_not_known_to_be_wrong(self):
        run = 'test.eq(s:command("go", {"s1"}), "ok")'
        for why, handler, test in (
                ("run as the player", self.REFUSES, self.case(run.replace('{"s1"})', '{"s1"}, {name = "Ada", console = false})'))),
                ("another command", self.REFUSES, self.case(run.replace('"go"', '"other"'))),
                ("a computed name", self.REFUSES, self.case(run.replace('"go"', "name"))),
                ("the console on purpose, by its name", self.REFUSES, self.case(run, "the console is refused")),
                ("the console on purpose, by the answer", self.REFUSES, self.case(run.replace('"ok"', '"Players only."'))),
                ("no session is passed", self.REFUSES, self.case(run.replace('{"s1"}', "{}"))),
                ("a word, not a session", self.REFUSES, self.case(run.replace('{"s1"}', '{"all"}'))),
                ("the invoker is not asked", 'function(args) return "ok" end', self.case(run)),
                ("staff: the console may", self.REFUSES.replace("invoker.console", "not invoker.console"), self.case(run)),
                ("operators: only the console may", self.REFUSES.replace("invoker.console", "invoker.console ~= true"),
                 self.case(run)),
                ("one of two reasons", self.REFUSES.replace("invoker.console", "invoker.console and closed"), self.case(run)),
                ("the console has an answer of its own", self.REFUSES.replace('"Players only."', "report(args[1])"),
                 self.case(run)),
                ("the console goes on", self.REFUSES.replace('return "Players only."', "msix.log.info(1)"), self.case(run)),
                ("a handler from elsewhere", "handlers.go", self.case(run))):
            self.assertEqual(self.found(self.COMMAND % ("go", handler), test), [], why)

    def test_the_console_answer_may_come_from_the_config(self):
        handler = self.REFUSES.replace('"Players only."', "msix.config.texts.players_only")
        run = self.case('test.eq(s:command("go", {"s1"}), "Only in the game.")')
        config = '[texts]\nplayers_only = "Only in the game."\n'
        self.assertEqual(self.found(self.COMMAND % ("go", handler), run, config), [])
        self.assertEqual(self.found(self.COMMAND % ("go", handler), run, config.replace("Only", "Just")),
                         [("test-command-as-console", 3)])

    def test_a_stub_over_what_the_kit_checks(self):
        for name in ("ui.emit", "ui.send", "players.notify"):
            stub = f's:stub("{name}", function() return 1 end, "x")'
            self.assertEqual(self.found("", self.case(stub)), [("test-stubs-events", 3)], name)
            self.assertEqual(self.found("", f"local function world(s)\n  {stub}\nend\n"), [("test-stubs-events", 2)], name)

    def test_other_stubs_and_the_kit_s_own_messages(self):
        for body in ('s:stub("economy.balance", function() return {balance = 1} end, "economy.read")',
                     's:stub("store.set", function() error("unavailable", 0) end, "store")',
                     's:stub(name, function() end)',
                     'test.eq(#s:messages({kind = "ui.emit", to = "s1"}), 1)',
                     'local box = {} box:stub("ui.emit")'):
            self.assertEqual(self.found("", self.case(body)), [], body)

    def test_a_field_read_beside_the_result(self):
        for body in ('local r = s:ui("forge.x.get", {}, "s1")\n  test.eq(r.cash, 1)',
                     'local r = s:ui("forge.x.get", {}, "s1")\n  test.eq(r["cash"], 1)',
                     'local r\n  r = s:ui("forge.x.get", {}, "s1") test.eq(r.cash, 1)'):
            self.assertEqual(self.found("", self.case(body)), [("test-ui-result", 4)], body)
        self.assertEqual(self.found("", self.case('test.eq(s:ui("forge.x.get", {}, "s1").cash, 1)')), [("test-ui-result", 3)])

    def test_a_result_read_right_or_not_known_to_be_wrong(self):
        get = 's:ui("forge.x.get", {}, "s1")'
        for body in (f"local r = {get} test.eq(r.result.cash, 1)",
                     f"local r = {get} test.ok(r.ok, r.message) test.eq(r.code, r.error)",
                     f"test.eq({get}.code, 'cooldown')",
                     f"local r = {get}.result test.eq(r.cash, 1)",
                     f"local r = {get} r = r.result test.eq(r.cash, 1)",
                     f"local r = {get} do local r = {{cash = 1}} test.eq(r.cash, 1) end",
                     f"local r = {get} local function f(r) return r.cash end f(r.result)",
                     f"local r = {get} r.seen = true",
                     f"local r = unwrap({get}) test.eq(r.cash, 1)",
                     "local w = {cash = 1} test.eq(w.cash, 1)",
                     "local h = helper() local r = h:ui('x') test.eq(r.cash, 1)"):
            self.assertEqual(self.found("", self.case(body)), [], body)

    def test_one_case_s_name_is_not_another_s(self):
        self.assertEqual(self.found("", self.case('local r = s:ui("forge.x.get", {}, "s1") test.ok(r.ok)')
                                    + self.case("local r = {cash = 1} test.eq(r.cash, 1)")), [])

    def test_only_test_lua_is_read(self):
        self.assertEqual(self.found('local function f(s) local r = s:ui("a", {}, "s1") return r.cash end f({})', ""), [])

    def test_a_broken_test_file_is_the_compiler_s_to_report(self):
        self.assertEqual(self.found("", "test("), [])


@unittest.skipUnless(os.environ.get("SIXM_CLONES"), "SIXM_CLONES is not set")
class OfficialResourcesTest(unittest.TestCase):
    """SixM's own working resources, whose tests pass: a blocking or high finding, or any
    finding about a test or a message to a player, is our bug."""

    def test_no_false_errors(self):
        seen = 0
        for base in ("resources/resources", "docs/cookbook/resources", "resource-template/resources",
                     "sdk/template/resources"):
            for manifest in sorted(Path(os.environ["SIXM_CLONES"], base).glob("*/resource.toml")):
                folder = manifest.parent
                files = [{"name": f.relative_to(folder).as_posix(), "content": f.read_text("utf-8", "replace")}
                         for f in folder.rglob("*") if f.is_file()]
                bad = [f for f in sixm_check.check(files)
                       if f["severity"] in ("critical", "high") or f["rule"].startswith(("test-", "ui-"))]
                self.assertEqual(bad, [], folder.name)
                seen += 1
        self.assertGreater(seen, 30)


if __name__ == "__main__":
    unittest.main()
