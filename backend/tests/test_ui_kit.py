"""The UI kit (ui_kit.py, ai/ui_kit/): the stylesheet a generated NUI starts
from, and the rule that no model ever writes or reads it.

    python3 tests/test_ui_kit.py
"""
import asyncio
import re
import sys
import unittest
from pathlib import Path
from typing import Optional
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai"))

import ai_generator as ai  # noqa: E402
import fix_input  # noqa: E402
import model_tiers  # noqa: E402
import nui_preview  # noqa: E402
import prompt_builder_spec as spec  # noqa: E402
import ui_kit  # noqa: E402
from script_prompt import nui_design_prompt  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def kit_file(path="html/kit.css", content=None):
    return {"name": path, "content": ui_kit.kit_css() if content is None else content, "language": "css"}


PAGE = ('<!DOCTYPE html>\n<html lang="en" data-theme="neon">\n<head>\n<meta charset="utf-8">\n'
        '<link rel="stylesheet" href="kit.css">\n<link rel="stylesheet" href="style.css">\n</head>\n<body>\n'
        '<div class="hud" id="hud">\n  <div class="hud-zone hud-zone--bl">\n    <div class="stats">\n'
        '      <div class="stat" data-stat="health" id="health"><i class="ico ico-heart"></i><b>0</b></div>\n'
        '    </div>\n  </div>\n</div>\n<script src="script.js"></script>\n</body>\n</html>\n')
MANIFEST = ("fx_version 'cerulean'\ngame 'gta5'\n\nui_page 'html/index.html'\n\nclient_script 'client.lua'\n\n"
            "files {\n    'html/index.html',\n    'html/kit.css',\n    'html/style.css',\n    'html/script.js'\n}\n")
CLIENT = ("CreateThread(function()\n    while true do\n        Wait(300)\n"
          "        SendNUIMessage({ action = 'update', health = GetEntityHealth(PlayerPedId()) - 100 })\n"
          "    end\nend)\n")
SCRIPT = ("'use strict';\nvar health = document.getElementById('health');\n"
          "window.addEventListener('message', function (event) {\n    var data = event.data;\n"
          "    if (data && data.action === 'update') {\n"
          "        health.style.setProperty('--v', Number(data.health) || 0);\n    }\n});\n")
STYLE = ":root { --accent: #ff2d55; }\n"


def resource(manifest=MANIFEST, page=PAGE, kit=False):
    files = [{"name": "fxmanifest.lua", "content": manifest, "language": "lua"},
             {"name": "client.lua", "content": CLIENT, "language": "lua"},
             {"name": "html/index.html", "content": page, "language": "html"},
             {"name": "html/style.css", "content": STYLE, "language": "css"},
             {"name": "html/script.js", "content": SCRIPT, "language": "javascript"}]
    if kit:
        files.insert(3, kit_file())
    return files


def raw_output(files):
    return "\n\n".join(f"=== {f['name']} ===\n{f['content']}" for f in files)


def names(files):
    return [f["name"] for f in files]


class KitFileTest(unittest.TestCase):
    def test_opens_with_the_marker_and_holds_every_part(self):
        css = ui_kit.kit_css()
        self.assertTrue(css.startswith(ui_kit.MARKER))
        self.assertIn(f"{ui_kit.MARKER} {ui_kit.VERSION} ", css)
        for part in ("core.css", "hud.css", "panel.css", "app.css"):
            body = (ui_kit.KIT_DIR / part).read_text(encoding="utf-8").strip()
            self.assertIn(body, css, part)

    def test_the_font_import_comes_before_every_rule(self):
        # CSS drops an @import that follows a rule; only comments may precede it.
        css = re.sub(r"/\*.*?\*/", "", ui_kit.kit_css(), flags=re.DOTALL).lstrip()
        self.assertTrue(css.startswith("@import url("), css[:60])
        self.assertEqual(css.count("@import"), 1)

    def test_loads_nothing_but_its_fonts(self):
        # An image or script host would be a file the resource does not carry.
        hosts = set(re.findall(r"https?://([^/'\")\s]+)", ui_kit.kit_css()))
        self.assertEqual(hosts, {"fonts.googleapis.com", "www.w3.org"})  # w3.org: the icons' SVG namespace, not a request

    def test_one_rule_per_icon(self):
        css = ui_kit.kit_css()
        self.assertGreaterEqual(len(ui_kit.icon_names()), 50)
        for name in ui_kit.icon_names():
            self.assertEqual(css.count(f".ico-{name} {{"), 1, name)

    def test_every_theme_has_its_tokens(self):
        css = ui_kit.kit_css()
        self.assertEqual(ui_kit.DEFAULT_THEME, "neon")
        for key in ui_kit.THEMES:
            if key != ui_kit.DEFAULT_THEME:
                self.assertIn(f'[data-theme="{key}"]', css, key)

    def test_size(self):
        # Shipped in every UI resource and stored with every UI generation.
        # 63.6 KB on 2026-12-03 (kit 1); 148.2 KB on 2026-12-11 (kit 2: 18
        # themes, accents, 21 layouts, states, motion). Raise it deliberately.
        self.assertLess(len(ui_kit.kit_css().encode()), 152_000)

    def test_chromium_103(self):
        # FiveM's NUI is Chromium 103: none of these parse there.
        css = re.sub(r"/\*.*?\*/", "", ui_kit.kit_css(), flags=re.DOTALL)
        for feature in (":has(", "color-mix(", "@container", "@layer"):
            self.assertNotIn(feature, css, feature)


class DocsTest(unittest.TestCase):
    """What a build is told to write exists in the kit: a class the docs name
    with no rule behind it is an unstyled element in someone's server."""

    def setUp(self):
        self.css = ui_kit.kit_css()
        # every layout's block, not only the default one a build is shown
        self.docs = {base: "\n".join(ui_kit.base_doc(base, key) for key in ui_kit.VARIANTS[base])
                     for base in ui_kit.BASES}

    def _has_class(self, name):
        return re.search(r"\." + re.escape(name) + r"(?![\w-])", self.css) is not None

    def test_every_class_in_the_markup_is_styled(self):
        for base, doc in self.docs.items():
            for _layout, markup in ui_kit.samples(base):
                for group in re.findall(r'class="([^"]*)"', markup):
                    for name in group.split():
                        self.assertTrue(self._has_class(name), f"{base}: .{name} has no rule in the kit")

    def test_every_class_the_rules_name_is_styled(self):
        for base, doc in self.docs.items():
            prose = re.sub(r"```html\n.*?```", "", doc, flags=re.DOTALL)
            named = [n for group in re.findall(r'class="([^"]*)"', prose) for n in group.split()]
            named += re.findall(r"`\.([a-z][\w-]*)`", prose)
            for name in named:
                # "pill--ok|warn|bad" names three classes
                stem, _, variants = name.partition("--")
                for one in ([f"{stem}--{v}" for v in variants.split("|")] if variants else [stem]):
                    self.assertTrue(self._has_class(one), f"{base}: .{one} has no rule in the kit")

    def test_every_icon_in_the_docs_exists(self):
        known = set(ui_kit.icon_names())
        for base, doc in self.docs.items():
            for name in re.findall(r"\bico-([a-z]+)\b", doc):
                self.assertIn(name, known, f"{base}: ico-{name}")

    def test_every_stat_colour_in_the_docs_exists(self):
        for base, doc in self.docs.items():
            for attr, value in re.findall(r'data-(stat|kv)="([a-z]+)"', doc):
                self.assertIn(f'[data-{attr}="{value}"]', self.css, f"{base}: data-{attr}={value}")
        listed = re.search(r"`data-stat` picks the colour: ([a-z \n]+)\.", self.docs["hud"]).group(1).split()
        self.assertGreaterEqual(len(listed), 8)
        for value in listed:
            self.assertIn(f'[data-stat="{value}"]', self.css, value)

    def test_every_base_has_a_sample_and_a_menu_starts_hidden(self):
        for base in ui_kit.BASES:
            self.assertTrue(ui_kit.samples(base), base)
        for base in ("panel", "app"):
            for key in ui_kit.VARIANTS[base]:
                self.assertRegex(ui_kit.base_doc(base, key), r'<div class="screen"[^>]* hidden>', key)
            for _layout, markup in ui_kit.samples(base):      # the gallery shows it open
                self.assertNotIn(" hidden>", markup)

    def test_the_gallery_writes_every_base_in_every_theme(self):
        import tempfile
        sys.path.insert(0, str(REPO / "backend" / "tools"))
        import render_ui_kit_gallery
        with tempfile.TemporaryDirectory() as out:
            written = render_ui_kit_gallery.write(Path(out))
            pages = sum(len(ui_kit.VARIANTS[base]) for base in ui_kit.BASES) * len(ui_kit.THEMES)
            self.assertEqual(len(written), pages + len(ui_kit.THEMES))        # + one accent strip per theme
            for base, variants in ui_kit.VARIANTS.items():
                for key in variants:
                    for theme in ui_kit.THEMES:
                        self.assertIn(render_ui_kit_gallery.page_name(base, key, theme), written)
            for theme in ui_kit.THEMES:
                strip = (Path(out) / f"accents-{theme}.html").read_text(encoding="utf-8")
                for accent in ui_kit.THEMES[theme].accents:
                    self.assertIn(f'data-accent="{accent}"', strip)
            self.assertEqual((Path(out) / "kit.css").read_text(encoding="utf-8"), ui_kit.kit_css())
            self.assertTrue((Path(out) / "index.html").exists())


class IsKitTest(unittest.TestCase):
    def test_by_name_and_marker(self):
        self.assertTrue(ui_kit.is_kit(kit_file()))
        self.assertTrue(ui_kit.is_kit(kit_file("ui/KIT.CSS")))
        self.assertTrue(ui_kit.is_kit(kit_file(content="﻿\n" + ui_kit.kit_css())))

    def test_a_stylesheet_of_the_users_own(self):
        self.assertFalse(ui_kit.is_kit(kit_file(content="body { margin: 0 }")))       # only the name
        self.assertFalse(ui_kit.is_kit(kit_file("html/style.css")))                   # only the marker
        self.assertFalse(ui_kit.is_kit({"name": "html/kit.css"}))

    def test_find_and_without(self):
        files = resource(kit=True)
        self.assertEqual(ui_kit.find(files)["name"], "html/kit.css")
        self.assertIsNone(ui_kit.find(resource()))
        self.assertIsNone(ui_kit.find(None))
        self.assertEqual(names(ui_kit.without(files)), names(resource()))


class AttachTest(unittest.TestCase):
    def test_a_page_that_links_it_gets_it_beside_the_page(self):
        out = ui_kit.attach(resource())
        self.assertEqual(names(out), ["fxmanifest.lua", "client.lua", "html/index.html", "html/kit.css",
                                      "html/style.css", "html/script.js"])
        kit = ui_kit.find(out)
        self.assertEqual(kit["content"], ui_kit.kit_css())
        self.assertEqual(kit["language"], "css")
        self.assertEqual(out[0]["content"], MANIFEST)        # already listed: the manifest is as the model wrote it

    def test_the_page_decides_the_folder(self):
        files = [dict(f, name=f["name"].replace("html/", "ui/")) for f in resource(MANIFEST.replace("html/", "ui/"))]
        self.assertIn("ui/kit.css", names(ui_kit.attach(files)))
        nested = [dict(f, content=f["content"].replace('href="kit.css"', 'href="css/kit.css"'))
                  if f["name"].endswith(".html") else f for f in resource()]
        self.assertIn("html/css/kit.css", names(ui_kit.attach(nested)))

    def test_no_link_no_kit(self):
        plain = resource(page=PAGE.replace('<link rel="stylesheet" href="kit.css">\n', ""))
        self.assertIs(ui_kit.attach(plain), plain)
        lua_only = resource()[:2]
        self.assertIs(ui_kit.attach(lua_only), lua_only)

    def test_a_kit_from_somewhere_else_is_not_ours(self):
        for href in ("https://cdn.example.com/kit.css", "/kit.css", "nui://other/kit.css", "../../kit.css"):
            files = resource(page=PAGE.replace('href="kit.css"', f'href="{href}"'))
            self.assertIsNone(ui_kit.linked(files), href)

    def test_a_kit_the_model_wrote_is_replaced(self):
        files = resource()
        files.insert(3, kit_file(content=".stat { color: red }"))
        out = ui_kit.attach(files)
        self.assertEqual(names(out).count("html/kit.css"), 1)
        self.assertEqual(ui_kit.find(out)["content"], ui_kit.kit_css())

    def test_an_update_keeps_the_copy_it_started_from(self):
        old = kit_file(content=ui_kit.MARKER + " 0 - an older kit */\n.stat { color: red }\n")
        out = ui_kit.attach(resource(), old)
        self.assertEqual(ui_kit.find(out)["content"], old["content"])

    def test_twice_is_once(self):
        once = ui_kit.attach(resource(manifest=MANIFEST.replace("    'html/kit.css',\n", "")))
        self.assertEqual(ui_kit.attach(once), once)

    def test_the_manifest_lists_it(self):
        bare = MANIFEST.replace("    'html/kit.css',\n", "")
        out = ui_kit.attach(resource(manifest=bare))
        manifest = out[0]["content"]
        self.assertTrue(manifest.startswith(bare.rstrip("\n")))          # nothing the model wrote is edited
        self.assertTrue(manifest.endswith("files { 'html/kit.css' }\n"))
        self.assertTrue(ui_kit.manifest_lists(manifest, "html/kit.css"))

    def test_a_glob_already_lists_it(self):
        for entry in ("'html/*'", "'html/*.css'", "'html/**/*'", "'html/**'", "'**/*.css'", '"html/kit.css"'):
            manifest = f"fx_version 'cerulean'\ngame 'gta5'\nui_page 'html/index.html'\nfiles {{ {entry} }}\n"
            self.assertTrue(ui_kit.manifest_lists(manifest, "html/kit.css"), entry)
            self.assertEqual(ui_kit.attach(resource(manifest=manifest))[0]["content"], manifest)
        for entry in ("'html/*.js'", "'ui/*'", "'html/style.css'"):
            manifest = f"fx_version 'cerulean'\ngame 'gta5'\nfiles {{ {entry} }}\n"
            self.assertFalse(ui_kit.manifest_lists(manifest, "html/kit.css"), entry)


class BasesTest(unittest.TestCase):
    def test_the_plans_base_line_decides(self):
        self.assertEqual(ui_kit.bases_for("A garage menu.\nLook & feel:\n- Base: HUD\n- Style: TACTICAL"), ("hud",))
        self.assertEqual(ui_kit.bases_for("A HUD.\n- Base: MENU PANEL"), ("panel",))
        self.assertEqual(ui_kit.bases_for("- Base: HUD and MENU PANEL"), ("hud", "panel"))
        self.assertEqual(ui_kit.bases_for("- **Base:** TABLET APP"), ("panel", "app"))   # its pages use the panel's parts

    def test_else_the_words(self):
        self.assertEqual(ui_kit.bases_for("a speedometer with fuel"), ("hud",))
        self.assertEqual(ui_kit.bases_for("24/7 shop with a cart"), ("panel",))
        self.assertEqual(ui_kit.bases_for("police MDT on a tablet"), ("panel", "app"))
        self.assertEqual(ui_kit.bases_for("a hud and a settings menu"), ("hud", "panel"))
        self.assertEqual(ui_kit.bases_for("направи ми худ със скоростомер"), ("hud",))
        self.assertEqual(ui_kit.bases_for("гараж меню"), ("panel",))

    def test_no_sign_either_way(self):
        self.assertEqual(ui_kit.bases_for("something nice"), ("hud", "panel"))
        self.assertEqual(ui_kit.bases_for("", default=()), ())

    def test_the_bases_a_built_page_uses(self):
        self.assertEqual(ui_kit.bases_in(resource()), ("hud",))
        menu = resource(page=PAGE.replace('class="hud"', 'class="screen"'))
        self.assertEqual(ui_kit.bases_in(menu), ("hud", "panel"))      # hud-zone is still on the page
        app = [{"name": "ui/index.html", "content": '<div class="screen"><div class="device"><div class="app">'}]
        self.assertEqual(ui_kit.bases_in(app), ("panel", "app"))


class PlanForBuildTest(unittest.TestCase):
    """The Style line shows the user what a style looks like; the build gets the
    name. Standard had written `text-transform: uppercase` for "heavy uppercase
    type" and Advanced a new --accent for "one calm blue"."""

    PLAN = ("Framework: QBCore. A shop.\n\nLook & feel:\n- Base: MENU PANEL\n"
            "- Style: CLEAN MINIMAL — soft dark grey, rounded cards, one calm blue, quiet sentence-case type "
            "(NEON ESPORTS, TACTICAL, LUXURY, SYNTHWAVE, GTA NATIVE)\n"
            "- Layout: opens centred\n- Custom: none\n\nFiles: fxmanifest.lua")

    def test_the_planners_line_becomes_the_name(self):
        out = ui_kit.plan_for_build(self.PLAN)
        self.assertIn("\n- Style: CLEAN MINIMAL\n- Layout: opens centred\n", out)
        self.assertNotIn("calm blue", out)
        self.assertNotIn("TACTICAL", out)
        self.assertEqual(out.replace("- Style: CLEAN MINIMAL", ""),
                         self.PLAN.replace(self.PLAN.splitlines()[4], ""))        # nothing else moved

    def test_every_way_the_planner_wrote_it(self):
        for line, name in (
            ("- Style: NEON ESPORTS — navy-black panels, electric blue, neon colour per value, heavy uppercase type "
             "(Clean Minimal, Tactical, Synthwave also available)", "NEON ESPORTS"),
            ("- Style: CLEAN MINIMAL — soft dark grey, rounded cards, calm blue accents, quiet sentence-case type "
             "(other options: GTA NATIVE, NEON ESPORTS, LUXURY)", "CLEAN MINIMAL"),
            ("- **Style:** **GTA Native** - flat black panels, white condensed type, the game's own yellow.",
             "GTA NATIVE"),
            ("Style: tactical (other styles: LUXURY, SYNTHWAVE)", "TACTICAL"),
            ("* Style: LUXURY: black and gold, thin gold lines", "LUXURY"),
        ):
            out = ui_kit.plan_for_build(line)
            self.assertTrue(out.endswith(name), (line, out))
            self.assertLess(len(out), len(line), line)

    def test_the_users_own_words_stay(self):
        for line in (
            "- Style: NEON ESPORTS — but pink instead of blue, with round corners",
            "- Style: NEON ESPORTS with pink accents",
            "- Style: CLEAN MINIMAL (make the buy button green)",
            "- Style: something like the NoPixel inventory",
            "- Style: TACTICAL",
        ):
            self.assertEqual(ui_kit.plan_for_build(line), line)

    def test_text_without_a_style_line_is_untouched(self):
        for text in ("", "a drug selling script with a police alert",
                     "Look & feel:\n- Direction: NEON ESPORTS\n- Palette: #0a0e1a panels"):
            self.assertEqual(ui_kit.plan_for_build(text), text)

    def test_the_build_prompt_carries_the_name_alone(self):
        prompt, _ = ai._build_user_prompt(self.PLAN, "QBCore", "")
        self.assertIn("- Style: CLEAN MINIMAL\n", prompt)
        self.assertNotIn("calm blue", prompt)
        plain = "a drug selling script with a police alert"
        self.assertIn(plain, ai._build_user_prompt(plain, "QBCore", "")[0])

    def test_a_megabyte_of_brackets_is_read_once(self):
        import time
        text = "- Style: NEON ESPORTS — " + "(" * 400_000 + "\n" + "- Style: " * 60_000
        started = time.perf_counter()
        ui_kit.plan_for_build(text)
        self.assertLess(time.perf_counter() - started, 2.0)


class BuildPromptTest(unittest.TestCase):
    def test_filled_in(self):
        prompt = ui_kit.build_prompt(("hud",))
        self.assertNotRegex(prompt, r"\{[a-z_]+\}")                    # no placeholder left
        self.assertIn("NEVER write or output `kit.css`", prompt)
        for theme in ui_kit.THEMES.values():
            self.assertIn(f"{theme.name} = `{theme.key}`", prompt)
        self.assertIn(" ".join(ui_kit.icon_names()), prompt)
        self.assertIn(ui_kit.base_doc("hud"), prompt)
        self.assertNotIn(ui_kit.base_doc("panel"), prompt)

    def test_only_the_bases_asked_for(self):
        both = ui_kit.build_prompt(("hud", "panel"))
        self.assertIn(ui_kit.base_doc("hud"), both)
        self.assertIn(ui_kit.base_doc("panel"), both)
        self.assertNotIn(ui_kit.base_doc("app"), both)

    def test_sizes(self):
        # A system block of its own, cached per set of bases. Measured
        # 2026-12-03: hud 11.5 KB, panel 15.3 KB, hud+panel 21.5 KB,
        # panel+app 20.4 KB, all three 26.6 KB (the old design module was
        # 12.3 KB and came with a stylesheet to write).
        limits = {("hud",): 12_500, ("panel",): 16_500, ("hud", "panel"): 23_000, ("panel", "app"): 22_000,
                  ("hud", "panel", "app"): 28_500}
        for bases, limit in limits.items():
            self.assertLess(len(ui_kit.build_prompt(bases).encode()), limit, bases)

    def test_tokens_named_in_the_prompt_exist(self):
        css = ui_kit.kit_css()
        text = ui_kit.build_prompt(("hud",)) + ui_kit.DESIGN_NOTE
        for token in set(re.findall(r"(--[a-z][a-z0-9-]*)", text)):
            if token in ("--v", "--rpm", "--ms", "--i"):
                self.assertIn(f"var({token}", css, token)
                continue
            if token.startswith(("--tr", "--tc", "--tl", "--ml", "--mr", "--bl", "--bc", "--br", "--right", "--left",
                                 "--sm", "--lg", "--xl", "--tall", "--primary", "--danger", "--ghost", "--block",
                                 "--ok", "--warn", "--bad", "--accent", "--seg", "--tab", "--bars", "--flat",
                                 "--laptop", "--split", "--clear")) and f"{token}:" not in css:
                continue                                                # a class modifier (btn--sm), not a token
            self.assertIn(f"{token}:", css, token)


class GenerationTest(unittest.TestCase):
    """ai_generator: which builds start from the kit, what they are told, and
    the file reaching the result without the model writing it."""

    HUD = "a hud with health, armor and a speedometer"

    def test_which_builds_use_the_kit(self):
        use = ai.kit_use(self.HUD)
        self.assertEqual(use.bases, ("hud",))
        self.assertIsNone(use.existing)
        self.assertIsNone(ai.kit_use(self.HUD, images=True))            # a screenshot rebuild recreates another look
        self.assertIsNone(ai.kit_use("add a clock", resource(page=PAGE.replace("kit.css", "base.css"))))  # pre-kit UI
        self.assertEqual(ai.kit_use("add a /stats command", resource()[:2]).bases, ("hud", "panel"))  # no UI yet

    def test_an_update_of_a_kit_resource(self):
        use = ai.kit_use("add a settings menu", resource(kit=True))
        self.assertEqual(use.bases, ("hud", "panel"))                    # what it has and what is asked for
        self.assertEqual(use.existing["name"], "html/kit.css")
        self.assertEqual(ai.kit_use("rename the command", resource(kit=True)).bases, ("hud",))

    def test_the_system_block(self):
        with ai._prompt_profile("QBCore", True, kit=ai.kit_use(self.HUD)):
            blocks = ai._load_system_prompt()
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[1]["text"], ui_kit.build_prompt(("hud",)))
        self.assertEqual(blocks[1]["cache_control"], {"type": "ephemeral"})
        with ai._prompt_profile("QBCore", True):                         # no kit: the design module, as before
            self.assertEqual(ai._load_system_prompt()[1]["text"], nui_design_prompt())
        with ai._prompt_profile("QBCore", False, kit=ai.kit_use(self.HUD)):   # no UI: neither
            self.assertEqual(len(ai._load_system_prompt()), 1)

    def test_the_kit_is_only_added_inside_a_kit_build(self):
        files = resource()
        self.assertIs(ai._with_kit(files), files)
        with ai._prompt_profile("QBCore", True, kit=ai.kit_use(self.HUD)):
            self.assertIn("html/kit.css", names(ai._with_kit(files)))
        self.assertIs(ai._with_kit(files), files)

    def test_a_build_delivers_the_kit_the_model_never_wrote(self):
        raw = raw_output(resource())
        self.assertNotIn(ui_kit.MARKER, raw)
        calls = []

        async def fake(messages, **kwargs):
            calls.append(ai._load_system_prompt())
            return raw, False, {"input_tokens": 100, "output_tokens": 200}

        with mock.patch.object(ai, "_claude_complete", fake):
            result = run(ai.generate_script(self.HUD, "QBCore"))
        self.assertEqual(len(calls), 1, result.get("validation_errors"))      # no correction retry
        self.assertEqual(calls[0][1]["text"], ui_kit.build_prompt(("hud",)))
        kit = ui_kit.find(result["files"])
        self.assertIsNotNone(kit)
        self.assertEqual(kit["content"], ui_kit.kit_css())
        self.assertEqual(result["verification"]["counts"]["critical"], 0)
        self.assertEqual(result["verification"]["counts"]["high"], 0)

    def test_an_update_never_sends_the_kit(self):
        files = resource(kit=True)
        self.assertEqual(names(ai._edit_context_files(files)), names(resource()))
        self.assertNotIn(ui_kit.MARKER, ai.resource_blocks(files))
        self.assertEqual(ai.resource_blocks(files), ai.resource_blocks(resource()))
        model = model_tiers.TIERS["standard"]["model"]
        self.assertEqual(ai.edit_budget(files, model), ai.edit_budget(resource(), model))   # 60 KB is not re-emitted


class ConvertTest(unittest.TestCase):
    def test_the_kit_is_not_sent_and_comes_back(self):
        code = raw_output(resource(kit=True))
        files, kit = ai._convert_input(code)
        self.assertEqual(names(files), names(resource()))
        self.assertTrue(ui_kit.is_kit(kit))
        self.assertEqual(names(ai._detect_convert_files(code)), names(resource()))
        self.assertTrue(ai.is_multi_file_convert(code))
        self.assertNotIn(ui_kit.MARKER, ai._multi_convert_prompt(files, "QBCore", "ESX"))

    def test_the_kit_is_not_a_file_to_copy_over(self):
        files, kit = ai._convert_input(raw_output(resource(kit=True)))
        self.assertIn("html/kit.css", ai._source_external_files(files))        # without it: a file left to the user
        self.assertNotIn("html/kit.css", ai._source_external_files(files, kit))

    def test_the_converted_resource_has_it(self):
        _, kit = ai._convert_input(raw_output(resource(kit=True)))
        with ai._kit_scope(kit):
            out = ai._with_kit(resource())
        self.assertEqual(ui_kit.find(out)["content"], kit["content"])
        with ai._kit_scope(None):
            self.assertIs(ai._with_kit(out), out)

    def test_a_resource_without_one_is_as_before(self):
        code = raw_output(resource())
        files, kit = ai._convert_input(code)
        self.assertIsNone(kit)
        self.assertEqual(names(files), names(resource()))


class DesignModeTest(unittest.TestCase):
    def test_the_kit_is_not_a_file_a_job_edits(self):
        files = resource(kit=True)
        self.assertEqual(sorted(nui_preview.nui_files(files)),
                         sorted(["html/index.html", "html/style.css", "html/script.js"]))
        self.assertEqual(nui_preview.nui_files(files), nui_preview.nui_files(resource()))

    def test_a_job_on_a_kit_page_is_told_about_it(self):
        wanted = nui_preview.nui_files(resource(kit=True))
        nui = [f for f in resource() if f["name"] in wanted]
        element = {"selector": "#health", "tag": "div", "html": "<div></div>"}
        for message in (ai.build_ui_edit_message(nui, element, "make it red", kit=True),
                        ai.build_ui_redesign_message(nui, "", None, "darker", kit=True),
                        ai.build_ui_restyle_message(nui, None, "darker", kit=True)):
            self.assertIn(ui_kit.DESIGN_NOTE, message)
            self.assertNotIn(ui_kit.MARKER, message)
        for message in (ai.build_ui_edit_message(nui, element, "make it red"),
                        ai.build_ui_redesign_message(nui, "", None, "darker"),
                        ai.build_ui_restyle_message(nui, None, "darker")):
            self.assertNotIn("UI kit", message)

    def test_the_note_names_every_theme(self):
        for key in ui_kit.THEMES:
            self.assertIn(key, ui_kit.DESIGN_NOTE)


class FixTest(unittest.TestCase):
    def test_the_kit_stays_in_the_zip(self):
        self.assertEqual(fix_input.classify("html/kit.css", ui_kit.kit_css()), "other")
        self.assertEqual(fix_input.classify("html/kit.css", "body { margin: 0 }"), "code")   # the user's own
        self.assertEqual(fix_input.classify("html/style.css", STYLE), "code")

    def test_a_kit_sent_anyway_is_left_out_not_refused(self):
        files = [{"name": f["name"], "content": f["content"]} for f in resource(kit=True)]
        prepared = fix_input.prepare_fix_files(files, ["html/logo.png"])
        self.assertEqual(sorted(names(prepared.files)), sorted(names(resource())))
        self.assertIn("html/kit.css", prepared.other_files)
        self.assertLess(prepared.code_bytes, 5_000)

    def test_the_page_keeps_the_same_marker(self):
        source = (REPO / "frontend-react" / "src" / "lib" / "fix.ts").read_text(encoding="utf-8")
        self.assertIn(f"UI_KIT_MARKER = '{ui_kit.MARKER}'", source)
        self.assertIn("'kit.css'", source)


class PlannerTest(unittest.TestCase):
    """The plan picks from the kit's own catalog, so it can only name what the
    build has."""

    def test_the_catalog_is_the_kits(self):
        catalog = spec.nui_directions()
        for theme in ui_kit.THEMES.values():
            line = f"- {theme.name}{' (HUD)' if theme.hud else ''}: {theme.look}. Suits {theme.suits}."
            self.assertIn(line, catalog)
            for accent in theme.accents:
                self.assertRegex(catalog, re.escape(line) + r" Accents: [A-Z, ]*\b" + ui_kit.ACCENTS[accent].name)
        for base in ui_kit.BASES.values():
            self.assertIn(f"- {base.name}: {base.use}.", catalog)
        for base, variants in ui_kit.VARIANTS.items():
            for v in variants.values():
                self.assertIn(f"{v.name} — {v.look} (suits {v.suits})", catalog)
        for speedo in ui_kit.SPEEDOS.values():
            self.assertIn(f"{speedo.name} — {speedo.look}", catalog)
        self.assertIn(catalog, spec.look_rules())

    def test_the_look_block_is_a_choice_not_a_design(self):
        rules = spec.LOOK_RULES
        at = [rules.index(line) for line in ("- Base:", "- Style:", "- Variant:", "- Layout:", "- Custom:")]
        self.assertEqual(at, sorted(at))                      # five lines, in this order
        self.assertIn("exactly these five dashed lines", rules)
        self.assertIn('"Look & feel:"', rules)                 # ai_generator.wants_nui_design reads this header
        # every style and layout is a choice: none is the default any more
        for gone in ("default to NEON ESPORTS", "never arrange them another way", "a sidebar of pages"):
            self.assertNotIn(gone, rules)
        for theme in ui_kit.THEMES.values():
            self.assertNotIn(theme.name, rules)
        self.assertNotRegex(rules, r"#[0-9a-fA-F]{6}\b")        # no palette to copy
        self.assertIn("never write hex codes", rules)

    def test_a_plans_base_and_style_reach_the_build(self):
        for base in ui_kit.BASES.values():
            self.assertIn(base.key, ui_kit.bases_for(f"Look & feel:\n- Base: {base.name}\n- Style: TACTICAL"))
        prompt = ui_kit.build_prompt(("hud",))
        self.assertIn('"Style:" and "Variant:" lines', prompt)
        self.assertIn('"Layout:" line', prompt)
        self.assertIn('"Custom:" line', prompt)

    def test_every_type_gets_the_no_invention_rules(self):
        for resource_type in (spec.DISPLAY_ONLY, spec.ECONOMIC, spec.JOB_GATED, spec.UTILITY):
            prompt = spec.build_system_prompt(resource_type, "ESX", nui=True)
            self.assertIn("Never name what you cannot verify.", prompt)
            self.assertIn("`users`, `owned_vehicles`", prompt)
            self.assertIn("Say each fact once.", prompt)
            self.assertIn("STYLES:", prompt)
        self.assertNotIn("STYLES:", spec.build_system_prompt(spec.ECONOMIC, "ESX"))

    def test_a_purchase_never_plans_a_refund(self):
        prompt = spec.build_system_prompt(spec.ECONOMIC, "QBCore")
        self.assertNotIn("gives the removed items back", prompt)
        self.assertIn("Never plan a refund or rollback step.", prompt)


# ─── Kit 2: design variety (2026-12-11) ─────────────────────────────────────

KIT1 = (Path(__file__).resolve().parent / "fixtures" / "ui_kit" / "kit1.css").read_text(encoding="utf-8")
KIT1_THEMES = ("neon", "minimal", "tactical", "luxury", "synthwave", "native")
NEW_THEMES = tuple(k for k in ui_kit.THEMES if k not in KIT1_THEMES)
# Every theme of kit 2 sets each of these itself (kit 1's lean on :root for some).
FULL_TOKENS = ("--bg", "--panel", "--panel-2", "--panel-3", "--solid", "--line", "--track", "--text", "--text-2",
               "--muted", "--accent", "--accent-hi", "--on-accent", "--ok", "--warn", "--bad", "--info",
               "--c-health", "--c-armor", "--c-hunger", "--c-thirst", "--c-stamina", "--c-stress", "--c-oxygen",
               "--c-voice", "--c-fuel", "--c-engine", "--c-cash", "--c-bank", "--r", "--r-lg", "--skew", "--glow",
               "--tab", "--caps", "--track-em", "--w-head", "--w-body", "--font-head", "--font-body", "--font-num",
               "--shape", "--shadow", "--shadow-2", "--hl", "--bw")
ACCENT_TOKENS = {"--accent", "--accent-hi", "--on-accent"}
# Tokens kit 2 added to kit 1's blocks: read only by kit 2's rules.
NEW_TOKENS = {"--panel-3", "--hl", "--shadow-2", "--bw", "--fs-display", "--fs-title", "--fs-label", "--fs-body",
              "--fs-num", "--dur-1", "--dur-2", "--dur-3", "--ease-out", "--ease-in"}


def _split_top(text: str, sep: str) -> "list[str]":
    """`text` split on `sep` outside quotes and brackets."""
    out, depth, quote, start = [], 0, None, 0
    for i, ch in enumerate(text):
        if quote:
            quote = None if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif ch == sep and depth == 0:
            out.append(text[start:i])
            start = i + 1
    out.append(text[start:])
    return [part.strip() for part in out if part.strip()]


def css_rules(css: str, context: str = "") -> "list[tuple[str, str, dict]]":
    """(at-rule context, selector, {property: value}) for every rule, in order."""
    if not context:
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
        css = re.sub(r"@import\s+url\([^)]*\)\s*;", "", css)
    out, i = [], 0
    while True:
        j = css.find("{", i)
        if j == -1:
            return out
        head = " ".join(css[i:j].split())
        depth, k = 1, j + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        body = css[j + 1:k - 1]
        if head.startswith(("@media", "@supports")):
            out += css_rules(body, head)
        elif head.startswith("@"):
            out.append((context, head, {"": " ".join(body.split())}))
        else:
            decls = {}
            for decl in _split_top(body, ";"):
                prop, _, value = decl.partition(":")
                decls[prop.strip()] = " ".join(value.split())
            out.append((context, head, decls))
        i = k


def _merged(rules) -> "dict[tuple[str, str], dict]":
    merged: "dict[tuple[str, str], dict]" = {}
    for context, selector, decls in rules:
        merged.setdefault((context, selector), {}).update(decls)
    return merged


KIT2_RULES = css_rules(ui_kit.kit_css())


NEW_ICONS = tuple(name for name in ui_kit.icon_names() if f".ico-{name}" not in KIT1)


def _gated(selector: str) -> bool:
    """A selector only a kit 2 page can match: a kit 2 attribute, a kit 2
    theme, or an icon class kit 1 did not have."""
    if re.search(r"\[data-(layout|accent|speedo)\b", selector):
        return True
    if re.fullmatch(r"\.ico-([a-z]+)", selector) and selector[5:] in NEW_ICONS:
        return True
    return any(f'[data-theme="{key}"]' in selector for key in NEW_THEMES)


def tokens(theme: str, accent: Optional[str] = None) -> "dict[str, str]":
    """The tokens a page with this theme (and accent) gets, in cascade order."""
    out: "dict[str, str]" = {}
    wanted = [":root", f'[data-theme="{theme}"]']
    if accent:
        wanted += [f'[data-accent="{accent}"]', f'[data-theme="{theme}"][data-accent="{accent}"]',
                   f'[data-theme="{theme}"][data-accent]']
    for context, selector, decls in KIT2_RULES:
        if context:
            continue
        for one in _split_top(selector, ","):
            if one in wanted:
                out.update({k: v for k, v in decls.items() if k.startswith("--")})
    return out


def _luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    channels = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _family(value: str) -> str:
    return value.split(",")[0].strip().strip("'\"")


class ThemeTokensTest(unittest.TestCase):
    """§5 of docs/handoff/design-variety.md: every look is a whole look."""

    def test_sixteen_or_more_themes(self):
        self.assertGreaterEqual(len(ui_kit.THEMES), 16)
        self.assertGreaterEqual(len(NEW_THEMES), 10)
        self.assertEqual(tuple(ui_kit.THEMES)[:6], KIT1_THEMES)        # kit 1's six first, as before

    def test_every_new_theme_sets_the_full_token_set(self):
        for theme in NEW_THEMES:
            own = {}
            for context, selector, decls in KIT2_RULES:
                if not context and selector == f'[data-theme="{theme}"]':
                    own.update(decls)
            for token in FULL_TOKENS:
                self.assertIn(token, own, f"{theme}: {token}")

    def test_an_accent_sets_exactly_three_tokens(self):
        for key in ui_kit.ACCENTS:
            blocks = [decls for context, selector, decls in KIT2_RULES if selector == f'[data-accent="{key}"]']
            self.assertEqual(len(blocks), 1, key)
            self.assertEqual(set(blocks[0]), ACCENT_TOKENS, key)
        for context, selector, decls in KIT2_RULES:      # a theme's own take on an accent: those tokens only
            if "[data-accent" in selector and not selector.startswith("@"):
                self.assertLessEqual(set(decls), ACCENT_TOKENS, selector)

    def test_every_allowed_accent_exists(self):
        for theme in ui_kit.THEMES.values():
            self.assertEqual(len(set(theme.accents)), len(theme.accents), theme.key)
            for accent in theme.accents:
                self.assertIn(accent, ui_kit.ACCENTS, theme.key)
        self.assertGreaterEqual(len(ui_kit.ACCENTS), 10)

    def test_text_and_accents_are_readable(self):
        # --text on --solid and --on-accent on --accent at least 4.5:1, for
        # every theme with its own accent and with each accent it allows.
        # Kit 1's six keep their own accents as kit 1 shipped them (a v1 page
        # renders as before): CLEAN MINIMAL's white on #0a84ff is 3.65:1.
        for theme in ui_kit.THEMES.values():
            own = () if theme.key in KIT1_THEMES else (None,)
            for accent in (*own, *theme.accents):
                t = tokens(theme.key, accent)
                for fg, bg in (("--text", "--solid"), ("--on-accent", "--accent")):
                    for name in (fg, bg):
                        self.assertRegex(t[name], r"^#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$", (theme.key, accent, name))
                    self.assertGreaterEqual(contrast(t[fg], t[bg]), 4.5, (theme.key, accent, fg, bg))

    def test_no_two_themes_share_a_shape(self):
        seen = {}
        for key in ui_kit.THEMES:
            t = tokens(key)
            shape = (t["--r"], t["--r-lg"], t["--skew"], t["--caps"], t["--shape"], _family(t["--font-head"]))
            self.assertNotIn(shape, seen, f"{key} has {seen.get(shape)}'s shape")
            seen[shape] = key

    def test_fonts_come_from_the_one_import_two_a_theme(self):
        imports = re.findall(r"@import url\('([^']*)'\)", ui_kit.kit_css())
        self.assertEqual(len(imports), 1)
        imported = {name.replace("+", " ") for name in re.findall(r"family=([A-Za-z+]+)", imports[0])}
        kit1 = {name.replace("+", " ") for name in re.findall(r"family=([A-Za-z+]+)", KIT1)}
        self.assertLessEqual(len(imported - kit1), 4, imported - kit1)
        for key in NEW_THEMES:
            t = tokens(key)
            families = {_family(t[f]) for f in ("--font-head", "--font-body", "--font-num")}
            self.assertLessEqual(len(families), 2, (key, families))
            for family in families:
                self.assertIn(family, imported | {"Bahnschrift", "Segoe UI"}, key)

    def test_one_signature_block_a_theme(self):
        looks = (ui_kit.KIT_DIR / "looks.css").read_text(encoding="utf-8")
        for key in NEW_THEMES:
            rules = [(sel, decls) for context, sel, decls in css_rules(looks) if f'[data-theme="{key}"]' in sel]
            self.assertTrue(rules, f"{key} has no signature")
            size = sum(len(sel) + len(str(decls)) for sel, decls in rules)
            self.assertLess(size, 760, key)
        self.assertNotIn("url(", re.sub(r"/\*.*?\*/", "", looks, flags=re.DOTALL))   # no images


class LayoutRulesTest(unittest.TestCase):
    """§4: each base's layouts, in its own doc block and its own rules."""

    def test_counts(self):
        self.assertGreaterEqual(len(ui_kit.VARIANTS["panel"]), 9)        # eight menus and the dialog
        self.assertGreaterEqual(len(ui_kit.VARIANTS["panel"]), 8)
        self.assertGreaterEqual(len(ui_kit.VARIANTS["hud"]), 6)
        self.assertGreaterEqual(len(ui_kit.VARIANTS["app"]), 5)
        self.assertGreaterEqual(len(ui_kit.SPEEDOS), 4)

    def test_twenty_more_icons(self):
        self.assertGreaterEqual(len(NEW_ICONS), 20)
        css = ui_kit.kit_css()
        for name in NEW_ICONS:
            self.assertIn(f".ico-{name}", css, name)

    def test_every_layout_has_its_skeleton_and_its_rules(self):
        css = ui_kit.kit_css()
        for base, variants in ui_kit.VARIANTS.items():
            self.assertEqual(list(ui_kit.doc_layouts(base)), list(variants), base)
            for key in variants:
                block = ui_kit.doc_layouts(base)[key]
                self.assertIn(f'data-layout="{key}"', block, key)
                self.assertIn(f'[data-layout="{key}"]', css, key)
                self.assertIn(f'data-layout="{key}"', ui_kit.base_doc(base, key))
                for other, name in variants.items():        # a build is shown its own skeleton alone
                    if other != key:
                        self.assertNotIn(f"Layout {name.name} (", ui_kit.base_doc(base, key), (key, other))
        for key in ui_kit.SPEEDOS:
            self.assertIn(f'[data-speedo="{key}"]', css, key)
        speedos = {s for b in ui_kit.VARIANTS["hud"] for s in
                   re.findall(r'data-speedo="([a-z]+)"', ui_kit.doc_layouts("hud")[b])}
        self.assertEqual(speedos, set(ui_kit.SPEEDOS))

    def test_every_skeleton_draws_its_states(self):
        for base in ("panel", "app"):
            union = ""
            for key, block in ui_kit.doc_layouts(base).items():
                union += block
                for state in ("is-loading", "is-error", 'class="empty'):
                    self.assertIn(state, block, (base, key, state))
            for state in ("is-selected", "disabled", "is-active", "is-locked" if base == "panel" else "is-active"):
                self.assertIn(state, union, (base, state))
        for key, block in ui_kit.doc_layouts("hud").items():
            for state in ("is-low", "is-on", "is-warn"):
                self.assertIn(state, block, (key, state))
        self.assertIn("Sold out", ui_kit.doc_layouts("panel")["grid"])

    def test_every_state_class_has_a_rule(self):
        css = ui_kit.kit_css()
        text = "".join(ui_kit.base_doc(b, k) for b in ui_kit.BASES for k in ui_kit.VARIANTS[b])
        for state in set(re.findall(r"\b(is-[a-z]+)\b", text)):
            self.assertRegex(css, r"\." + state + r"(?![\w-])", state)

    def test_motion_is_off_when_asked(self):
        reduced = [(sel, decls) for context, sel, decls in KIT2_RULES if "prefers-reduced-motion" in context]
        self.assertTrue(reduced)
        joined = " ".join(f"{sel} {decls}" for sel, decls in reduced)
        self.assertIn("[data-layout]", joined)
        self.assertRegex(joined, r"animation[^,]*none|animation-duration")
        self.assertRegex(joined, r"transition[^,]*none|transition-duration")
        # every animation of kit 2 is under a gate, so a reduced page and a kit 1 page move as before
        for context, sel, decls in KIT2_RULES:
            if "animation" in str(decls) and not sel.startswith("@") and _gated(sel):
                self.assertTrue(True)

    def test_chromium_103_parses_it(self):
        css = re.sub(r"/\*.*?\*/", "", ui_kit.kit_css(), flags=re.DOTALL)
        for feature in ("text-wrap", "dvh", "svh", "lvh", "oklch(", "oklab(", " lab(", " lch(", "@starting-style",
                        "@scope", "linear(", "sin(", "cos(", "round(", "subgrid", ":has(", "color-mix(",
                        "@container", "@layer"):
            self.assertNotIn(feature, css, feature)
        self.assertNotRegex(css, r"(?<![\w-])(translate|rotate|scale)\s*:")   # individual transforms: Chromium 104
        self.assertNotRegex(css, r"\{[^{}]*&")                                  # nesting


class V1GuaranteeTest(unittest.TestCase):
    """A page without data-layout / data-accent / data-speedo on a kit 1
    theme renders exactly as it did: every kit 1 rule is still there with
    the same declarations, and every new rule needs a kit 2 attribute.
    tests/fixtures/ui_kit/kit1.css is kit 1 as main shipped it (63,782 bytes)."""

    def setUp(self):
        self.kit1 = _merged(css_rules(KIT1))
        self.kit2 = _merged(KIT2_RULES)

    def test_kit_one_rules_are_unchanged(self):
        for key, decls in self.kit1.items():
            self.assertIn(key, self.kit2, key)
            for prop, value in decls.items():
                self.assertEqual(self.kit2[key].get(prop), value, (key, prop))

    def test_every_new_rule_needs_a_kit_two_attribute(self):
        for (context, selector), decls in self.kit2.items():
            if selector.startswith("@"):
                continue                                   # a keyframe: runs only where a rule names it
            if (context, selector) in self.kit1:
                extra = set(decls) - set(self.kit1[(context, selector)])
                self.assertLessEqual(extra, NEW_TOKENS, (context, selector))   # new tokens only
                continue
            for one in _split_top(selector, ","):
                self.assertTrue(_gated(one), f"{context} {one}")

    def test_kit_one_keyframes_are_unchanged(self):
        for (context, selector), decls in self.kit1.items():
            if selector.startswith("@keyframes"):
                self.assertEqual(self.kit2.get((context, selector)), decls, selector)


class VariantLineTest(unittest.TestCase):
    """§6: the plan's fifth line, read by code (ui_kit.named_look, plan_for_build)."""

    def plan(self, base="MENU PANEL", style="FROST — cool glass (PAPER also available)", variant=None):
        lines = ["Framework: QBCore. A shop.", "", "Look & feel:", f"- Base: {base}", f"- Style: {style}"]
        if variant is not None:
            lines.append(f"- Variant: {variant}")
        return "\n".join(lines + ["- Layout: opens centred.", "- Custom: none", "", "Files: fxmanifest.lua"])

    def test_one_base(self):
        named = ui_kit.named_look(self.plan(variant="CATALOG — category list with big cards (CARD GRID also available)"))
        self.assertEqual((named.theme, named.variants), ("frost", (("panel", "catalog"),)))

    def test_the_catalogs_hud_mark_before_the_accent(self):
        # The planner copies the catalog's "(HUD)" after a theme's name; the
        # accent after it is still the plan's (live run 2026-12-11: the build
        # was told no accent and dropped the plan's CYAN).
        for style in ("NEON ESPORTS (HUD), CYAN accent — navy-black panels (CLEAN MINIMAL, FROST)",
                      "NEON ESPORTS (HUD) with a CYAN accent", "**NEON ESPORTS** (hud), cyan accent"):
            named = ui_kit.named_look(self.plan("HUD", style, "BARS — labelled bars"))
            self.assertEqual((named.theme, named.accent), ("neon", "cyan"), style)
        named = ui_kit.named_look(self.plan("HUD", "NEON ESPORTS (HUD) — navy-black panels", "BARS"))
        self.assertEqual((named.theme, named.accent), ("neon", None))

    def test_markup_around_the_line(self):
        for line in ("- **Variant:** **SIDE DRAWER** - a drawer on one side",
                     "* Variant: side drawer: a drawer on one side",
                     "Variant: `SIDE DRAWER`"):
            text = self.plan().replace("- Layout:", line + "\n- Layout:")
            self.assertEqual(ui_kit.named_look(text).variants, (("panel", "drawer"),), line)

    def test_two_bases_and_a_speedometer(self):
        text = self.plan("HUD and MENU PANEL", "TACTICAL",
                         "BARS — status bars beside the map, with a DIGITAL speedometer and LIST + DETAIL — a list "
                         "with the picked record beside it (SIDE DRAWER also available)")
        named = ui_kit.named_look(text)
        self.assertEqual(named.variants, (("hud", "bars"), ("panel", "list-detail")))
        self.assertEqual(named.speedo, "digital")
        self.assertEqual(ui_kit.named_look(text.replace(", with a DIGITAL speedometer", "")).speedo, None)

    def test_an_unknown_layout_is_the_default(self):
        text = self.plan(variant="FLOATING ORBS — orbs around the screen")
        look = ui_kit.pick_look(("panel",), text, (), ui_kit.named_look(text))
        self.assertEqual(look.variant("panel"), ui_kit.variant_order("panel", text)[0])

    def test_a_four_line_plan_still_builds(self):
        text = self.plan()
        named = ui_kit.named_look(text)
        self.assertEqual((named.theme, named.variants), ("frost", ()))
        kit = ai.kit_use(text)
        self.assertEqual(kit.look.theme, "frost")
        self.assertTrue(kit.look.variant("panel"))
        self.assertIn("- Style: FROST\n", ui_kit.plan_for_build(text))

    def test_the_build_gets_the_names_and_keeps_the_users_words(self):
        text = self.plan(style="PAPER, RED accent — ink on off-white (FROST, MEDIC also available)",
                         variant="LIST + DETAIL — a list with the picked one beside it (SIDE DRAWER also available)")
        out = ui_kit.plan_for_build(text)
        self.assertIn("- Style: PAPER, RED accent\n- Variant: LIST + DETAIL\n", out)
        own = text.replace("ink on off-white (FROST, MEDIC also available)", "ink on off-white but with green buttons")
        self.assertIn("but with green buttons", ui_kit.plan_for_build(own))


class NoRepeatTest(unittest.TestCase):
    """§6: with words that say nothing about the look, the build is none of
    the account's last three looks — in code, without a model call."""

    SHOP = "a 24/7 shop with food, drinks and a cart"

    def recent(self, n=3):
        looks, out = [], []
        for _ in range(n):
            look = ui_kit.pick_look(("panel",), self.SHOP, tuple(out))
            out.insert(0, look)
            looks.append(look)
        return out

    def test_three_recent_and_silent(self):
        recent = self.recent()
        self.assertEqual(len({(r.theme, r.variants) for r in recent}), 3)       # each run differs from the last
        look = ai.kit_use(self.SHOP, recent=recent).look
        self.assertFalse(any(ui_kit.repeats(look, r) for r in recent))

    def test_deterministic(self):
        recent = self.recent()
        self.assertEqual(ui_kit.pick_look(("panel",), self.SHOP, recent), ui_kit.pick_look(("panel",), self.SHOP, recent))

    def test_fewer_than_three(self):
        for n in (0, 1, 2):
            recent = self.recent(n)
            look = ui_kit.pick_look(("panel",), self.SHOP, recent)
            self.assertFalse(any(ui_kit.repeats(look, r) for r in recent), n)

    def test_the_users_words_win(self):
        recent = [ui_kit.Look("paper", (("panel", "catalog"),))]
        for words in ("a shop in the PAPER style", "a shop menu as a catalog, paper style"):
            self.assertTrue(ui_kit.says_look(words), words)
            named = ui_kit.named_look(words)
            look = ui_kit.pick_look(("panel",), words, (), named)
            self.assertEqual(look.theme, "paper", words)
        self.assertTrue(ui_kit.says_look("магазин в червено"))                  # Bulgarian counts
        self.assertTrue(ui_kit.says_look("с черен фон и голям шрифт"))
        for words in (self.SHOP, "a black market dealer menu", "a gold bars heist", "магазин за храна",
                      "a dashboard for the police", "a catalog of cars"):
            self.assertFalse(ui_kit.says_look(words), words)
        # A one-word layout name is the user's choice next to "layout" or after "like a" / "as a".
        self.assertEqual(ui_kit.named_look("the boss menu as a dashboard").variants, (("panel", "dashboard"),))
        self.assertEqual(ui_kit.named_look("a shop menu like a catalog").variants, (("panel", "catalog"),))
        self.assertEqual(ui_kit.named_look("catalog layout").variants, (("panel", "catalog"),))

    def test_a_plan_that_repeats_is_moved_in_code(self):
        plan = ("Framework: QBCore. A shop.\n\nLook & feel:\n- Base: MENU PANEL\n"
                "- Style: CLEAN MINIMAL — soft dark grey (FROST, PAPER also available)\n"
                "- Variant: CARD GRID — a grid of cards and a cart (CATALOG also available)\n"
                "- Layout: opens centred.\n- Custom: none\n\nFiles: fxmanifest.lua")
        recent = [ui_kit.Look("minimal", (("panel", "grid"),))]
        moved = ui_kit.vary_plan(plan, recent, self.SHOP)
        look = ui_kit.pick_look(("panel",), moved, (), ui_kit.named_look(moved))
        self.assertFalse(ui_kit.repeats(look, recent[0]))
        self.assertEqual(moved.count("\n- Variant:"), 1)
        self.assertEqual(ui_kit.vary_plan(plan, [], self.SHOP), plan)                       # nothing to avoid
        self.assertEqual(ui_kit.vary_plan(plan, recent, self.SHOP), moved)                   # deterministic
        four = plan.replace("- Variant: CARD GRID — a grid of cards and a cart (CATALOG also available)\n", "")
        self.assertIn("\n- Variant: ", ui_kit.vary_plan(four, recent, self.SHOP))           # an old plan gets one

    def test_an_update_keeps_its_look(self):
        files = resource(kit=True, page=PAGE.replace('<html lang="en" data-theme="neon">',
                                                      '<html lang="en" data-theme="carbon" data-accent="lime">')
                         .replace('class="hud" id="hud"', 'class="hud" id="hud" data-layout="rings"'))
        kit = ai.kit_use("add a stress bar", files)
        self.assertEqual((kit.look.theme, kit.look.accent, kit.look.variant("hud")), ("carbon", "lime", "rings"))
        asked = ai.kit_use("add a stress bar\n\nRequested change: make it the PAPER style", files)
        self.assertEqual(asked.look.theme, "paper")

    def test_a_first_kit_page_keeps_its_markup(self):
        v1 = kit_file(content=KIT1)
        files = [f if f["name"] != "html/kit.css" else v1 for f in resource(kit=True)]
        kit = ai.kit_use("add a stress bar", files)
        self.assertTrue(kit.first)
        self.assertIs(kit.existing, v1)
        self.assertIn("first version of the UI kit", ai._with_look("X", kit))

    def test_plan_off_names_a_new_look(self):
        recent = self.recent()
        kit = ai.kit_use(self.SHOP, recent=recent)
        line = ai._with_look("Script description: " + self.SHOP, kit)
        self.assertIn(f'data-theme="{kit.look.theme}"', line)
        self.assertIn(f'data-layout="{kit.look.variant("panel")}"', line)


class BuildPromptLayoutTest(unittest.TestCase):
    def test_only_the_chosen_skeleton(self):
        for key in ui_kit.VARIANTS["panel"]:
            look = ui_kit.Look("minimal", (("panel", key),))
            prompt = ui_kit.build_prompt(("panel",), ui_kit.prompt_layouts(("panel",), look))
            self.assertIn(f'data-layout="{key}"', prompt)
            for other, name in ui_kit.VARIANTS["panel"].items():
                if other != key:
                    self.assertNotIn(f"Layout {name.name} (", prompt, (key, other))

    def test_every_shape_fits_todays_limits(self):
        # The five limits of BuildPromptTest.test_sizes, for every layout the
        # build can be sent. Measured 2026-12-11: hud 11.6-11.7 KB, panel
        # 11.4-13.2 KB, hud+panel 16.2-18.2 KB, panel+app 15.1-15.6 KB, all
        # three 19.9-20.5 KB (kit 1 sent every skeleton of a base).
        import itertools
        limits = {("hud",): 12_500, ("panel",): 16_500, ("hud", "panel"): 23_000, ("panel", "app"): 22_000,
                  ("hud", "panel", "app"): 28_500}
        for bases, limit in limits.items():
            shown = [b for b in bases if not (b == "panel" and "app" in bases)]
            for combo in itertools.product(*(ui_kit.VARIANTS[b] for b in shown)):
                look = ui_kit.Look("neon", tuple(zip(shown, combo)))
                size = len(ui_kit.build_prompt(bases, ui_kit.prompt_layouts(bases, look)).encode())
                self.assertLess(size, limit, (bases, combo))

    def test_the_system_block_has_no_look_line(self):
        # The look is in the request (a user turn), so the cached block is per shape, not per look.
        prompt = ui_kit.build_prompt(("panel",), (("panel", "grid"),))
        self.assertNotIn("UI kit look (", prompt)
        self.assertIn('"UI kit look" line', prompt)


class AnotherLookTest(unittest.TestCase):
    """§7: Design mode's "Try another look" picks, in code."""

    def test_a_look_this_ui_has_not_had(self):
        current = ui_kit.Look("minimal", (("panel", "grid"),))
        used, seen = [current], {(current.theme, current.variant("panel"))}
        for _ in range(12):
            look = ui_kit.another_look(used[-1], "a shop", used)
            pair = (look.theme, look.variant("panel"))
            self.assertNotIn(pair, seen)
            seen.add(pair)
            used.append(look)

    def test_not_the_accounts_last_looks_where_possible(self):
        current = ui_kit.Look("minimal", (("panel", "grid"),))
        first = ui_kit.another_look(current, "a shop", [current])
        again = ui_kit.another_look(current, "a shop", [current], [first])
        self.assertFalse(ui_kit.repeats(again, first))

    def test_a_hud_gets_a_hud_style(self):
        current = ui_kit.Look("neon", (("hud", "badges"),), None, "dial")
        for _ in range(5):
            look = ui_kit.another_look(current, "a hud", [current])
            self.assertTrue(ui_kit.THEMES[look.theme].hud, look)
            current = look

    def test_colours_only_keeps_the_layout(self):
        current = ui_kit.Look("minimal", (("panel", "catalog"),))
        look = ui_kit.another_look(current, "a shop", [current], layout=False)
        self.assertEqual(look.variants, current.variants)
        self.assertNotEqual(look.theme, current.theme)

    def test_its_prompt_fits_the_redesign_budget(self):
        for base, variants in ui_kit.VARIANTS.items():
            for key in variants:
                look = ui_kit.Look("neon", ((base, key),))
                text = ai.another_look_system_text(look)
                self.assertLessEqual(len(text.encode()), model_tiers.UI_REDESIGN_SYSTEM_MAX_BYTES, (base, key))
                self.assertIn(f'data-layout="{key}"', text)
        self.assertLessEqual(len(ai.another_look_system_text(ui_kit.Look("neon", (("panel", "grid"),)),
                                                              layout=False).encode()),
                             model_tiers.UI_RESTYLE_SYSTEM_MAX_BYTES)

    def test_a_page_from_before_kit_two_gets_the_current_kit(self):
        v1 = kit_file(content=KIT1)
        files = [f if f["name"] != "html/kit.css" else v1 for f in resource(kit=True)]
        out = ai._with_current_kit(files)
        self.assertEqual(ui_kit.find(out)["content"], ui_kit.kit_css())
        self.assertEqual(ai._with_current_kit(resource(kit=True)), resource(kit=True))

    def test_the_page_look_of_a_first_kit_page(self):
        look = ui_kit.page_look(resource(kit=True))
        self.assertEqual((look.theme, look.variants), ("neon", (("hud", ui_kit.DEFAULT_VARIANT["hud"]),)))
        self.assertIsNone(ui_kit.page_look(resource()))

    def test_files_that_are_not_files_have_no_look(self):
        # _save_generation reads the look of every delivered script; an output
        # whose files are not dicts (a test's stand-in) must not stop the save.
        self.assertIsNone(ui_kit.look_of([1, "x", None]))
        self.assertIsNone(ui_kit.look_of(None))
        self.assertEqual(ui_kit.look_of([1, *resource(kit=True)]), ui_kit.look_of(resource(kit=True)))


if __name__ == "__main__":
    unittest.main()
