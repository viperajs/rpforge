"""platforms.py: which game a build is for, and that the two never mix.

    cd backend && python3 tests/test_platforms.py
"""
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import platforms as p  # noqa: E402
from tools import sync_sixm  # noqa: E402
import script_prompt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ON = mock.patch.dict(os.environ, {"RPFORGE_GTA6": "1"})
OFF = mock.patch.dict(os.environ, {"RPFORGE_GTA6": ""})


class RegistryTest(unittest.TestCase):
    def test_every_file_a_platform_reads_exists(self):
        for key, entry in p.registry()["platforms"].items():
            for path in entry["reads"] + entry["checks"]:
                self.assertTrue((ROOT / path).exists(), f"{key}: {path}")

    def test_no_file_belongs_to_two_platforms(self):
        five, six = (set(p.registry()["platforms"][k]["reads"]) for k in (p.GTA5, p.GTA6))
        self.assertFalse(five & six)

    def test_gta5_frameworks_are_the_ones_the_api_accepts(self):
        source = (ROOT / "backend" / "main.py").read_text(encoding="utf-8")
        listed = ", ".join(f'"{f}"' for f in p.registry()["platforms"][p.GTA5]["frameworks"])
        self.assertIn(f"FRAMEWORKS = ({listed})", source)


class OffTest(unittest.TestCase):
    """With the flag off every GTA V build goes through as before."""

    def test_gta6_is_off_by_default(self):
        with OFF:
            self.assertFalse(p.is_enabled(p.GTA6))
            self.assertRaises(ValueError, p.canonical, p.GTA6)

    def test_words_and_files_never_stop_a_gta5_build(self):
        with OFF:
            for text in ("a HUD for my GTA 6 server", "SixM shop", "ESX garage", ""):
                self.assertEqual(p.resolve(None, text), p.GTA5)
            self.assertEqual(p.resolve("", files=[{"name": "resource.toml", "content": ""}]), p.GTA5)


class ResolveTest(unittest.TestCase):
    def setUp(self):
        ON.start()
        self.addCleanup(ON.stop)

    def test_no_pick_is_gta5(self):
        self.assertEqual(p.resolve(None, "a coffee shop"), p.GTA5)
        self.assertEqual(p.resolve(p.GTA6, "a coffee shop"), p.GTA6)

    def test_an_unknown_platform_is_refused(self):
        self.assertRaises(ValueError, p.resolve, "gta7", "")

    def test_words(self):
        for text, want in (
                ("a shop for my SixM server", p.GTA6), ("GTA 6 garage", p.GTA6), ("gta vi taxi job", p.GTA6),
                ("ESX garage", p.GTA5), ("qb-core shop", p.GTA5), ("FiveM HUD", p.GTA5), ("GTA V taxi", p.GTA5),
                ("a taxi job", None), ("a HUD like in GTA 6", None), ("GTA 6 style HUD", None),
                ("port my ESX garage to SixM", p.GTA6), ("move this SixM shop to FiveM", p.GTA5),
                ("works on FiveM and SixM", None), ("a shop with 6 items", None), ("a vibrant shop", None)):
            self.assertEqual(p.named_in(text), want, text)

    def test_a_mismatch_stops_before_the_charge(self):
        with self.assertRaises(p.PlatformMismatch) as caught:
            p.resolve(p.GTA5, "a shop for my SixM server")
        self.assertIn("Nothing was charged", str(caught.exception))
        self.assertRaises(p.PlatformMismatch, p.resolve, p.GTA6, "an ESX garage")

    def test_the_files_decide_over_words(self):
        toml, lua = [{"name": "forge.x/resource.toml", "content": ""}], [{"name": "fxmanifest.lua", "content": ""}]
        self.assertEqual(p.of_files(toml), p.GTA6)
        self.assertEqual(p.of_files(lua), p.GTA5)
        self.assertEqual(p.of_files([{"name": "main.lua", "content": "msix.on('x', f)"}]), p.GTA6)
        self.assertEqual(p.of_files([{"name": "client.lua", "content": "CreateThread(function() end)"}]), p.GTA5)
        self.assertIsNone(p.of_files([{"name": "a.lua", "content": "local x = 1"}]))
        self.assertRaises(p.PlatformMismatch, p.resolve, p.GTA5, "", toml)

    def test_a_chat_keeps_its_game(self):
        self.assertEqual(p.resolve(None, "add a second item", stored=p.GTA6), p.GTA6)
        self.assertRaises(p.PlatformMismatch, p.resolve, p.GTA5, "", stored=p.GTA6)


class PromptTest(unittest.TestCase):
    """What the model reads: one platform only."""

    def test_gta5_keeps_its_own_prompt(self):
        self.assertIsNone(p.system_blocks(p.GTA5, "a shop"))
        for framework in p.registry()["platforms"][p.GTA5]["frameworks"]:
            prompt = script_prompt.generation_system_prompt(framework).lower()
            for word in ("msix", "sixm", "resource.toml"):
                self.assertNotIn(word, prompt)

    def test_gta6_never_gets_fivem_instructions(self):
        text = "\n".join(p.system_blocks(p.GTA6, "a police job with a shop, a garage and a menu page"))
        for word in ("GetCoreObject", "getSharedObject", "RegisterNetEvent", "game 'gta5'", "fx_version",
                     "oxmysql", "SetNuiFocus", "TriggerClientEvent"):
            self.assertNotIn(word, text)

    def test_the_first_block_is_the_same_for_every_build(self):
        one, two = p.system_blocks(p.GTA6, "a taxi job"), p.system_blocks(p.GTA6, "a clothing shop")
        self.assertEqual(one[0], two[0])
        self.assertNotEqual(one[1], two[1])

    def test_topics(self):
        self.assertIn("msix.shops", p.topics_for("a corner shop"))
        self.assertIn("msix.vehicles", p.topics_for("garage"))
        self.assertIn("msix.ui", p.topics_for("a scoreboard page"))
        self.assertLessEqual(len(p.topics_for(" ".join(x for x, _ in p._TOPICS).replace("|", " "))), p.MAX_TOPICS)

    def test_the_build_prompt_teaches_tests_the_offline_kit_can_run(self):
        # forge.hud's own tests failed on what the prompt showed: a command
        # without an invoker runs as the console, and s:ui returns a wrapper.
        prompt = (ROOT / "ai/platforms/gta6-sixm/system.md").read_text(encoding="utf-8")
        shown = re.findall(r"s:command\([^`]*\)", prompt)
        self.assertTrue(shown)
        for example in shown:
            self.assertIn("console = false", example)
        for fact in ("{ok = true, result = ...}", "{ok = false, code = ..., message = ...}", "r.result.cash"):
            self.assertIn(fact, prompt)

    def test_the_index_is_the_generated_one(self):
        folder = ROOT / "ai/platforms/gta6-sixm"
        version = json.loads((folder / "source/SOURCE.json").read_text(encoding="utf-8"))["sixm_version"]
        self.assertEqual((folder / "api_index.md").read_text(encoding="utf-8"),
                         sync_sixm.build_index(folder / "source/api", version))

    def test_a_page_is_sent_its_data_with_emit(self):
        # A plan is written from the index alone. It did not say that ui.send
        # refuses a resource's own event names, a plan picked it, and the build followed.
        folder = ROOT / "ai/platforms/gta6-sixm"
        line = next(x for x in (folder / "api_index.md").read_text(encoding="utf-8").splitlines() if "`msix.ui.send{" in x)
        self.assertIn("name (online.* only)", line)
        for prompt in ("system.md", "planner.md"):
            text = (folder / prompt).read_text(encoding="utf-8")
            self.assertIn("msix.ui.emit", text)
            self.assertRegex(text, r"`msix\.ui\.send`[^.]*`online\.\*`", prompt)

    def test_the_index_shows_the_format_of_an_error_code(self):
        # forge.coffee, the third real build, refused with "too-far": SixM raises on the hyphen.
        index = (ROOT / "ai/platforms/gta6-sixm/api_index.md").read_text(encoding="utf-8")
        self.assertIn("- `msix.ui.error(code ([a-z0-9_] only), message?)` [none]", index)
        for spec, shown in ((r"string ^online\.[a-z0-9_.]{1,60}$", " (online.* only)"),
                            ("string [a-z0-9_]{1,64}", " ([a-z0-9_] only)"),
                            ("table of 1-100 {[key] = value}", ""),
                            ("string (https://host[:port]/path?query, at most 2048 bytes)", ""),
                            ("string (a [[population.sites]] name; the site must be active)", ""),
                            ("number? 5-80 (default: [powers] flight_mps)", ""), ("string", "")):
            self.assertEqual(sync_sixm._format(spec), shown, spec)

    def test_a_refusal_s_code_has_no_hyphen(self):
        folder = ROOT / "ai/platforms/gta6-sixm"
        prompt = (folder / "system.md").read_text(encoding="utf-8")
        for code in re.findall(r'msix\.ui\.error\("([^"]*)"', prompt):
            self.assertRegex(code, r"^[a-z0-9_]{1,64}$")
        for name in ("system.md", "planner.md"):
            text = (folder / name).read_text(encoding="utf-8")
            self.assertIn("too_far", text, name)
            self.assertIn("insufficient-funds", text, name)     # SixM's own, never passed on

    def test_a_page_opens_for_the_player_who_asked(self):
        # The prompt said "Never `msix.ui.send`", and the build told its owner that
        # SixM can not open a page from a prompt.
        folder = ROOT / "ai/platforms/gta6-sixm"
        prompt = (folder / "system.md").read_text(encoding="utf-8")
        self.assertIn('msix.ui.send({session = session, name = "online.page.open", data = {page = "<page id>"}})', prompt)
        self.assertIn('msix.interact.page_key({session = session, page = "<page id>"})', prompt)
        for name in ("system.md", "planner.md"):
            text = (folder / name).read_text(encoding="utf-8")
            self.assertNotIn("Never `msix.ui.send`", text, name)
            for fact in ("online.page.open", "sixm.ui.send", "msix.interact.page_key"):
                self.assertIn(fact, text, f"{name}: {fact}")

    def test_the_map_events_have_their_form(self):
        # The prompt named them without a name or a field, so a build had to guess both.
        folder = ROOT / "ai/platforms/gta6-sixm"
        text = (folder / "system.md").read_text(encoding="utf-8")
        prompt = " ".join(text.split())
        for form in ('msix.ui.send({session = session, name = "online.player.waypoint", '
                     'data = {x = 10.0, y = 20.0, z = 3.0, name = "Garage"}})',
                     'name = "online.objective", data = {text = "Drive to the garage", x = 10.0, y = 20.0, z = 3.0}',
                     'name = "online.blips", data = {layer = "<resource id with _>", '
                     'blips = {{id = "depot", kind = "mission", x = 1.0, y = 2.0, z = 3.0}}}',
                     '`text = ""`', '`blips = {}`', "never on a timer"):
            self.assertIn(form, text)       # unbroken: a build copies it
        # SixM's list of kinds, developers/reach-players.md (0.2.47): a build can not look it up.
        kinds = re.search(r"`kind` is one of ([a-z_, ]+)\.", prompt)[1].split(", ")
        self.assertEqual(sorted(kinds), sorted("""player home vehicle race pool golf mission objective objective_minor
            race_finish courier taxi home_sale business_sale business supplier dealer pawn yard robbery mission_start
            car_meet""".split()))

    def test_a_plan_says_what_the_map_can_show(self):
        text = " ".join((ROOT / "ai/platforms/gta6-sixm/planner.md").read_text(encoding="utf-8").split())
        for word in ("waypoint", "objective line", "icons on the map", "sixm.ui.send"):
            self.assertIn(word, text)
        for form in ("online.player.waypoint", "online.objective", "online.blips"):     # in words: the build has the forms
            self.assertNotIn(form, text)

    def test_the_tests_leave_the_messages_to_the_kit(self):
        prompt = (ROOT / "ai/platforms/gta6-sixm/system.md").read_text(encoding="utf-8")
        self.assertRegex(prompt, r"Never stub `msix\.ui\.emit`, `msix\.ui\.send` or `msix\.players\.notify`")
        self.assertIn('s:messages({kind = "ui.emit", to = "s1"})', prompt)

    def test_a_page_with_money_stays_current(self):
        folder = ROOT / "ai/platforms/gta6-sixm"
        prompt = (folder / "system.md").read_text(encoding="utf-8")
        for fact in ("msix.timer.every", "3000 ms", "msix.session.list()", "rate_limited", "[client.hud]", "[ui]"):
            self.assertIn(fact, prompt)
        # The build follows the plan: one that calls live money impossible undoes the rule.
        self.assertIn("3000 ms", (folder / "planner.md").read_text(encoding="utf-8"))

    def test_sizes(self):
        base, topics = p.system_blocks(p.GTA6, "police job with a shop, garage, wanted level, money and a menu page")
        self.assertLess(len(base), 46_000)
        self.assertLess(len(topics), 30_000)

    def test_every_namespace_a_topic_names_exists(self):
        spaces = {n["name"] for n in json.loads((ROOT / "ai/platforms/gta6-sixm/source/api/namespaces.json")
                                               .read_text(encoding="utf-8"))["namespaces"]}
        for _, names in p._TOPICS:
            self.assertFalse(set(names) - spaces)

    def test_every_function_the_prompt_names_exists(self):
        import re
        import sixm_check
        cat = sixm_check.catalogue()
        text = (ROOT / "ai/platforms/gta6-sixm/system.md").read_text(encoding="utf-8")
        for name in set(re.findall(r"\bmsix(?:\.[a-z_]+)+", text)):
            known = (name in cat["functions"] or name in cat["fields"]
                     or name.startswith("msix.resource.") or name in ("msix.request",)
                     or any(f.startswith(name + ".") for f in cat["functions"]))
            self.assertTrue(known, name)


if __name__ == "__main__":
    unittest.main()
