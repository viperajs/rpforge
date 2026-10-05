"""Unit tests for the Prompt Builder's resource-type classification (TASK 3).

Each test here maps to a real failure from the Ollama builder:
  * HUD components listed under "Items involved"
  * server-side validation demanded for a display-only HUD
  * a drug script gated behind the police job
  * a QBCore "mission system" referenced, which does not exist

Classification runs in Python, before the model, so these are deterministic.

Run directly:  python3 tests/test_prompt_builder_spec.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, "ai"))

from prompt_builder_spec import (  # noqa: E402
    DISPLAY_ONLY, ECONOMIC, JOB_GATED, UTILITY,
    LOOK_RULES, OUTPUT_FORMAT_RULES, TYPE_LABELS, UNIVERSAL_RULES,
    build_system_prompt, build_user_message, classify_resource_type,
    ensure_output_format, framework_api_reference, nui_directions,
)


class ClassificationTest(unittest.TestCase):
    def test_verification_cases(self):
        # The two cases named in the task.
        self.assertEqual(classify_resource_type("drug script"), ECONOMIC)
        self.assertEqual(classify_resource_type("custom hud"), DISPLAY_ONLY)

    def test_display_only(self):
        for idea in ("custom hud", "speedometer with fuel gauge", "a minimap overlay",
                     "seatbelt icon", "notification UI redesign", "player nameplates",
                     "I want HUD with speed and fuel"):
            self.assertEqual(classify_resource_type(idea), DISPLAY_ONLY, idea)

    def test_economic(self):
        for idea in ("a weapon shop", "sell weed to NPCs", "bank heist",
                     "fishing job with payouts", "chop shop for stolen cars",
                     "illegal weapon crafting bench", "drug script"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_job_gated(self):
        for idea in ("police impound lot", "ems revive tool", "mechanic repair kit",
                     "mdt for the sheriff department"):
            self.assertEqual(classify_resource_type(idea), JOB_GATED, idea)

    def test_utility(self):
        for idea in ("/teleport admin command", "chat prefix for admins",
                     "a staff spectate tool", "whitelist checker"):
            self.assertEqual(classify_resource_type(idea), UTILITY, idea)

    def test_police_hud_stays_display_only(self):
        # A job word must not turn a HUD into a job-gated resource — that is
        # how the police gate ended up on things that never needed one.
        for idea in ("police hud", "ems status hud", "hud showing your job"):
            self.assertEqual(classify_resource_type(idea), DISPLAY_ONLY, idea)

    def test_money_beats_a_police_mention(self):
        # "drug" + "police alert" must classify ECONOMIC, not JOB_GATED: the
        # police are the alert target, never the permission gate.
        self.assertEqual(
            classify_resource_type("sell drugs to NPCs, police alert 25% chance"),
            ECONOMIC,
        )

    def test_a_hud_that_charges_money_is_economic(self):
        # Display words lose the moment a real stake shows up.
        self.assertEqual(
            classify_resource_type("hud shop where you buy upgrades for $500"),
            ECONOMIC,
        )

    def test_displayed_account_values_do_not_imply_transactions(self):
        for idea in ("HUD showing cash and bank balance", "money HUD",
                     "HUD showing salary and cash", "police HUD showing only bank balance"):
            with self.subTest(idea=idea):
                rtype = classify_resource_type(idea)
                self.assertEqual(rtype, DISPLAY_ONLY)
                prompt = build_system_prompt(rtype, "QBCore")
                self.assertIn("RESOURCE TYPE: DISPLAY-ONLY", prompt)
                self.assertNotIn("RESOURCE TYPE: ECONOMIC", prompt)

    def test_actual_transactions_still_require_economic_template(self):
        for idea in ("HUD with deposit and withdraw buttons", "HUD charging $50 to open",
                     "HUD for buying upgrades", "HUD with a transfer money button",
                     "HUD that costs $50 to open",
                     "shop overlay for police", "HUD shop where you buy upgrades for $500"):
            with self.subTest(idea=idea):
                self.assertEqual(classify_resource_type(idea), ECONOMIC)

    def test_explicit_job_restrictions_survive_display_words(self):
        for idea in ("police dispatch overlay restricted to on-duty officers",
                     "police-only HUD", "HUD only for police", "overlay limited to EMS",
                     "HUD for on-duty officers"):
            with self.subTest(idea=idea):
                rtype = classify_resource_type(idea)
                self.assertEqual(rtype, JOB_GATED)
                prompt = build_system_prompt(rtype, "QBCore")
                self.assertIn("SERVER-SIDE on every action", prompt)
                self.assertNotIn('a "police HUD" is still just a HUD', prompt)

    def test_incidental_job_or_only_word_does_not_add_access_gate(self):
        for idea in ("police hud showing only speed", "ems status hud", "HUD showing your job"):
            self.assertEqual(classify_resource_type(idea), DISPLAY_ONLY, idea)

    def test_paid_civilian_jobs_are_economic(self):
        # qb-gopostal: "QBCore gopostal job with nui tablet" was planned as a
        # UTILITY (no server-side payout check) and "garbage job with a HUD
        # tracker" as DISPLAY-ONLY, whose template forbids a server.lua.
        for idea in ("QBCore gopostal job with nui tablet", "garbage job with a HUD tracker",
                     "a GoPostal delivery job with a tablet", "Post OP job", "postal job",
                     "courier job", "parcel delivery with a van", "taxi job with a meter HUD",
                     "bus driver job", "trash route with a tracker", "lumberjack job",
                     "fisherman job", "hot dog stand job", "tow job",
                     # Any other "<noun> job" is civilian work too.
                     "ESX electrician job", "electrician job with a HUD tracker",
                     "side job HUD", "nightclub job with tracker hud"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_job_words_that_are_not_a_paid_job(self):
        for idea, rtype in (
                # A nearest-postal HUD shows map postcodes.
                ("nearest postal HUD", DISPLAY_ONLY),
                # The player's job as a displayed value.
                ("HUD showing your job", DISPLAY_ONLY), ("player's job HUD", DISPLAY_ONLY),
                ("HUD with cash bank job and gang", DISPLAY_ONLY), ("job HUD", DISPLAY_ONLY),
                ("HUD showing the job name", DISPLAY_ONLY), ("second job HUD", DISPLAY_ONLY),
                ("HUD showing job for each player", DISPLAY_ONLY),
                ("a HUD that shows job and grade", DISPLAY_ONLY),
                # Service jobs stay job tools; job administration is a utility.
                ("police job", JOB_GATED), ("mechanic job with repair kits", JOB_GATED),
                ("boss menu for the mechanic job", JOB_GATED), ("whitelisted job menu", JOB_GATED),
                ("QBCore job center", UTILITY), ("multi job system", UTILITY),
                ("a job for everyone", UTILITY), ("admin job menu", UTILITY)):
            self.assertEqual(classify_resource_type(idea), rtype, idea)

    def test_word_boundaries(self):
        # "workshop" must not fire the shop signal, "copy" must not fire "cop".
        self.assertNotEqual(classify_resource_type("a copy of the tuning menu"), JOB_GATED)

    def test_unknown_idea_falls_back_to_utility(self):
        self.assertEqual(classify_resource_type("something cool for my server"), UTILITY)
        self.assertEqual(classify_resource_type(""), UTILITY)


class TemplateTest(unittest.TestCase):
    def _sys(self, rtype, framework="QBCore"):
        return build_system_prompt(rtype, framework)

    def test_only_the_winning_template_is_injected(self):
        display = self._sys(DISPLAY_ONLY)
        self.assertIn("RESOURCE TYPE: DISPLAY-ONLY", display)
        for other in ("RESOURCE TYPE: ECONOMIC", "RESOURCE TYPE: JOB-GATED",
                      "RESOURCE TYPE: UTILITY"):
            self.assertNotIn(other, display)

    def test_display_only_forbids_server_and_items(self):
        display = self._sys(DISPLAY_ONLY)
        self.assertIn("MUST NOT include", display)
        self.assertIn("no server.lua", display.replace("a server.lua", "no server.lua"))
        self.assertIn("server-side validation", display)
        self.assertIn("NOT inventory", display)
        self.assertIn("GetVehicleFuelLevel", display)

    def test_display_only_requires_a_screen_layout_and_a_focus_contract(self):
        # The ESX HUD that shipped stats over the minimap, toasts over the info
        # card, a '--' stamina ring and a /hudsettings that showed only a cursor.
        display = self._sys(DISPLAY_ONLY)
        self.assertIn("A screen layout", display)
        self.assertIn("minimap (bottom-left)", display)
        self.assertIn("the corner notifications use", display)
        self.assertIn("native HUD components it hides", display)
        self.assertIn("the exact NUI message type that shows it", display)
        self.assertIn("posts on Escape/close to release focus", display)
        self.assertIn('never shown as "--"', display)
        self.assertIn("100 - GetPlayerSprintStaminaRemaining(PlayerId())", display)
        for other in (ECONOMIC, JOB_GATED, UTILITY):
            self.assertNotIn("A screen layout", self._sys(other), other)

    def test_small_displays_are_not_asked_for_notifications_or_hidden_hud(self):
        # A speedometer, crosshair, watermark or nameplate is DISPLAY_ONLY too.
        # Under "MUST state" plus "never write TBD", an unconditional
        # notification corner reads as a feature request to the build.
        for idea in ("simple speedometer showing km/h when in a vehicle",
                     "a crosshair dot in the middle of the screen",
                     "a watermark with the server logo",
                     "nameplates above players heads showing their server id"):
            rtype = classify_resource_type(idea)
            self.assertEqual(rtype, DISPLAY_ONLY, idea)
            display = self._sys(rtype, "ESX")
            self.assertIn("if it shows notifications,", display, idea)
            self.assertIn('("none" is a valid answer)', display, idea)
            self.assertIn("Never add notifications or hide native parts the idea does not need.",
                          display, idea)
            self.assertIn("World-space displays (nameplates, 3D text)", display, idea)
            self.assertNotIn("of each other, the corner notifications use", display, idea)

    def test_display_only_server_ban_names_its_one_exception(self):
        display = self._sys(DISPLAY_ONLY)
        self.assertIn("a server.lua, any server event, or any server-side validation", display)
        self.assertIn("a Disconnect button needs a server event that calls", display)

    def test_economic_requires_the_result_gate(self):
        econ = self._sys(ECONOMIC)
        self.assertIn("result is checked", econ)
        self.assertIn("BEFORE anything is granted", econ)
        self.assertIn("ESX returns nothing", econ)
        # An alert is not a gate.
        self.assertIn("An alert is not a permission check", econ)

    def test_economic_plans_a_paid_job_on_the_server(self):
        # qb-gopostal required a `gopostal` job the server did not have, and
        # a paid job's payouts are only safe when the server owns the route.
        econ = " ".join(self._sys(ECONOMIC).split())
        self.assertIn("RESOURCE TYPE: ECONOMIC (shop, paid job or route,", econ)
        self.assertIn("the server spawns any work vehicle and owns the route (stops, progress, earnings)", econ)
        self.assertIn("only when the player is at the server's current stop", econ)
        self.assertIn("the client never sends an amount", econ)
        self.assertIn("A required framework job is a config value (false lets anyone work)", econ)
        for other in (DISPLAY_ONLY, JOB_GATED, UTILITY):
            self.assertNotIn("owns the route", self._sys(other), other)

    def test_job_gated_requires_a_server_side_check(self):
        job = self._sys(JOB_GATED)
        self.assertIn("SERVER-SIDE on every action", job)
        self.assertIn("must never trust it", job)
        self.assertIn("grade as a NUMBER", job)

    def test_utility_is_minimal(self):
        util = self._sys(UTILITY)
        self.assertIn("ONLY if the request genuinely needs values to survive", util)
        self.assertIn("Do not add an \"Items involved\" section", util)

    def test_universal_rules_present_for_every_type(self):
        for rtype in (DISPLAY_ONLY, ECONOMIC, JOB_GATED, UTILITY):
            sys_prompt = self._sys(rtype)
            self.assertIn("Only list \"Items involved\" when real inventory items", sys_prompt)
            self.assertIn("NO built-in mission", sys_prompt)
            self.assertIn("VERBATIM", sys_prompt)
            self.assertIn("defaulting to QBCore", sys_prompt)

    def test_output_format_rules_end_every_system_prompt(self):
        for rtype in (DISPLAY_ONLY, ECONOMIC, JOB_GATED, UTILITY):
            self.assertTrue(self._sys(rtype).rstrip().endswith(OUTPUT_FORMAT_RULES))

    def test_universal_rules_are_shared_text(self):
        self.assertIn(UNIVERSAL_RULES, self._sys(ECONOMIC))

    def test_no_type_plans_a_less_common_interaction_resource(self):
        # qb-gopostal hard-depended on darktrovx's `interact`, which the test
        # server did not have, so FiveM never started the resource.
        rules = " ".join(UNIVERSAL_RULES.split())
        self.assertIn("A target zone uses whichever of ox_target / qb-target the server runs, "
                      "with a key-prompt fallback", rules)
        self.assertIn("Never require an interaction resource (such as interact) the user did not name",
                      rules)
        for rtype in (DISPLAY_ONLY, ECONOMIC, JOB_GATED, UTILITY):
            self.assertIn(UNIVERSAL_RULES, self._sys(rtype), rtype)


class LookAndFeelTest(unittest.TestCase):
    """A plan for a resource with an on-screen UI fixes its look — direction,
    palette, fonts, placement, motion — so the build gets a deliberate design
    and the user can change it before paying. Plans without a UI never see it."""

    def test_only_resources_with_a_ui_get_the_look_rules(self):
        for rtype in (DISPLAY_ONLY, ECONOMIC, JOB_GATED, UTILITY):
            self.assertNotIn("Look & feel", build_system_prompt(rtype, "QBCore"))
            with_ui = build_system_prompt(rtype, "QBCore", nui=True)
            self.assertIn(LOOK_RULES, with_ui)
            self.assertIn("NEON ESPORTS", with_ui)

    def test_format_rules_still_end_the_prompt(self):
        prompt = build_system_prompt(DISPLAY_ONLY, "ESX", nui=True)
        self.assertTrue(prompt.rstrip().endswith(OUTPUT_FORMAT_RULES))
        self.assertLess(prompt.index('"Look & feel:"'), prompt.index("END THE PROMPT WITH"))

    def test_job_trackers_get_their_place_and_their_company_colors(self):
        # qb-gopostal: the build implements the plan's placement exactly, and
        # its tracker sat top-centre over the road, hidden until E was pressed,
        # in an orange that has nothing to do with GoPostal.
        rules = " ".join(LOOK_RULES.split())
        self.assertIn("A job or route tracker sits at the right edge, vertically centred", rules)
        self.assertIn("stays up from the start of the route to its summary, with no key to show it", rules)
        self.assertIn("A job for an in-game company takes that company's colors", rules)
        self.assertIn("GoPostal: blue and white with a red stripe", rules)

    def test_directions_come_from_the_build_catalog(self):
        directions = nui_directions()
        module_path = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir,
                                   "ai", "prompts", "nui_design.md")
        with open(module_path, encoding="utf-8") as fh:
            module = fh.read()
        self.assertIn(directions, module)
        self.assertTrue(directions.startswith("- NEON ESPORTS"))
        for name in ("CLEAN MINIMAL", "TACTICAL", "LUXURY", "SYNTHWAVE", "GTA NATIVE"):
            self.assertIn(name, directions)
        # Only the catalog: the build-only rendering and craft rules stay out.
        self.assertNotIn("###", directions)
        self.assertNotIn("backdrop-filter", directions)


class FrameworkApiTest(unittest.TestCase):
    def test_qbcore_slice_carries_verified_signatures(self):
        api = framework_api_reference("QBCore")
        self.assertIn("QBCore.Functions.GetPlayer(src)", api)
        self.assertIn("Player.Functions.RemoveMoney", api)
        # Other frameworks' sections are not dragged along.
        self.assertNotIn("### ESX", api)
        self.assertNotIn("### Qbox", api)

    def test_each_framework_gets_its_own(self):
        self.assertIn("exports.qbx_core:GetPlayer(src)", framework_api_reference("Qbox"))
        self.assertIn("getSharedObject", framework_api_reference("ESX"))
        self.assertIn("GetPlayerIdentifiers", framework_api_reference("Standalone"))

    def test_cross_framework_rule_always_included(self):
        for fw in ("QBCore", "Qbox", "ESX", "Standalone"):
            self.assertIn("CROSS-FRAMEWORK RULE", framework_api_reference(fw), fw)

    def test_esx_slice_names_the_status_source_and_callable_tables(self):
        # ESX hunger/thirst only exist through esx_status; a type() check on an
        # ESX function is always false across resources (funcref tables).
        esx = framework_api_reference("ESX")
        self.assertIn("esx_status:onTick", esx)
        self.assertIn("never check `type(ESX.X) == 'function'`", esx)
        self.assertNotIn("esx_status:onTick", framework_api_reference("QBCore"))

    def test_unknown_framework_defaults_to_qbcore(self):
        self.assertIn("QBCore.Functions.GetPlayer(src)", framework_api_reference("nonsense"))
        self.assertIn("QBCore.Functions.GetPlayer(src)", framework_api_reference(None))

    def test_system_prompt_embeds_the_right_framework(self):
        self.assertIn("exports.qbx_core:GetPlayer(src)",
                      build_system_prompt(ECONOMIC, "Qbox"))


class OutputFormatTest(unittest.TestCase):
    def test_appended_when_missing(self):
        out = ensure_output_format("A QBCore shop that charges $150.")
        self.assertTrue(out.endswith(OUTPUT_FORMAT_RULES))
        self.assertIn("game 'gta5'", out)

    def test_not_duplicated_when_the_model_already_wrote_it(self):
        out = ensure_output_format("A shop.\n\n" + OUTPUT_FORMAT_RULES)
        self.assertEqual(out.count("game 'gta5'"), 1)

    def test_empty_stays_empty(self):
        self.assertEqual(ensure_output_format(""), "")
        self.assertEqual(ensure_output_format(None), "")


class UserMessageTest(unittest.TestCase):
    def test_carries_framework_type_and_idea(self):
        msg = build_user_message("a drug script", "ESX", ECONOMIC)
        self.assertIn("Framework: ESX.", msg)
        self.assertIn(TYPE_LABELS[ECONOMIC], msg)
        self.assertIn("a drug script", msg)

    def test_missing_framework_says_defaulting(self):
        msg = build_user_message("custom hud", "", DISPLAY_ONLY)
        self.assertIn("default to QBCore", msg)


class EndpointTest(unittest.TestCase):
    """The /generate/expand-prompt endpoint on the AI server: classify, inject
    only that template, and enforce the output-format tail on the way out.

    The model itself is stubbed — what is under test is the routing around it,
    which is exactly the part that used to be the model's job."""

    @classmethod
    def setUpClass(cls):
        import sys as _sys
        argv = _sys.argv
        _sys.argv = ["serve.py"]          # serve.py parses args at import time
        try:
            import serve
        finally:
            _sys.argv = argv
        cls.serve = serve

        class FakeBackend:
            calls: "list[dict]" = []

            def generate(self, system, user_prompt, task="lore", max_new_tokens=None):
                FakeBackend.calls.append({"system": system, "user": user_prompt})
                return "Framework: QBCore. A HUD showing speed and fuel, updated every 250ms."

        cls.fake = FakeBackend()
        serve.backend = cls.fake

        from fastapi.testclient import TestClient
        cls.client = TestClient(serve.app)

    def _post(self, idea, framework="QBCore"):
        type(self).fake.calls.clear()
        res = self.client.post("/generate/expand-prompt",
                               json={"idea": idea, "framework": framework})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json(), type(self).fake.calls[-1]["system"]

    def test_drug_script_is_economic(self):
        body, system = self._post("drug script")
        self.assertEqual(body["resource_type"], "ECONOMIC")
        self.assertIn("RESOURCE TYPE: ECONOMIC", system)
        self.assertNotIn("RESOURCE TYPE: DISPLAY-ONLY", system)

    def test_custom_hud_is_display_only_with_no_server_lua(self):
        body, system = self._post("custom hud")
        self.assertEqual(body["resource_type"], "DISPLAY-ONLY")
        self.assertIn("RESOURCE TYPE: DISPLAY-ONLY", system)
        # The template forbids exactly the four observed failures.
        self.assertIn("a server.lua, any server event, or any server-side validation",
                      system)
        self.assertIn("NOT inventory", system)
        self.assertNotIn("RESOURCE TYPE: ECONOMIC", system)

    def test_output_format_rules_are_appended_to_the_prompt(self):
        body, _ = self._post("custom hud")
        self.assertIn("=== filename.ext ===", body["prompt"])
        self.assertIn("game 'gta5'", body["prompt"])

    def test_empty_idea_rejected(self):
        res = self.client.post("/generate/expand-prompt",
                               json={"idea": "   ", "framework": "QBCore"})
        self.assertEqual(res.status_code, 400)


class BulgarianEndToEndTest(unittest.TestCase):
    """Task 2 + Task 3 together: a Bulgarian HUD request must come out as an
    English display-only spec — no items, no server validation."""

    def test_bulgarian_hud_request_classifies_display_only(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
        from bg_translate import to_english

        english = to_english("искам хъд със скорост и гориво")["text"]
        self.assertNotRegex(english, r"[Ѐ-ӿ]")

        rtype = classify_resource_type(english)
        self.assertEqual(rtype, DISPLAY_ONLY)

        system = build_system_prompt(rtype, "QBCore")
        self.assertIn("RESOURCE TYPE: DISPLAY-ONLY", system)
        # No items, no server validation — the two things the Bulgarian HUD
        # request must not acquire on its way through the pipeline.
        self.assertIn('an "Items involved" section — HUD elements', system)
        self.assertIn("any server-side validation", system)

    def test_bulgarian_paid_jobs_classify_economic(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
        from bg_translate import to_english

        for idea in ("QBCore работа за куриер с таблет", "работа за боклук с хъд",
                     "работа като пощальон с таблет", "такси работа с хъд",
                     # An unknown profession is transliterated; "job for X" still counts.
                     "работа за електротехник с хъд"):
            english = to_english(idea)["text"]
            self.assertEqual(classify_resource_type(english), ECONOMIC, f"{idea} -> {english}")
        english = to_english("хъд който показва работата ми")["text"]
        self.assertEqual(classify_resource_type(english), DISPLAY_ONLY, english)


if __name__ == "__main__":
    unittest.main(verbosity=2)
