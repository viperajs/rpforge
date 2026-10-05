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
    LOOK_RULES, OUTPUT_FORMAT_RULES, SHIFT_JOB_RULES, TYPE_LABELS, UNIVERSAL_RULES,
    build_system_prompt, build_user_message, classify_resource_type,
    ensure_output_format, framework_api_reference, is_shift_job, nui_directions,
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

    def test_word_boundaries(self):
        # "workshop" must not fire the shop signal, "copy" must not fire "cop".
        self.assertNotEqual(classify_resource_type("a copy of the tuning menu"), JOB_GATED)

    def test_unknown_idea_falls_back_to_utility(self):
        self.assertEqual(classify_resource_type("something cool for my server"), UTILITY)
        self.assertEqual(classify_resource_type(""), UTILITY)


class PaidJobClassificationTest(unittest.TestCase):
    """The 2026-10-05 plan review: 10 of 17 paid-job ideas planned as UTILITY
    (no server-side payout rules), DISPLAY-ONLY (server.lua forbidden) or
    JOB-GATED (no money rules). A paid job is ECONOMIC, HUD or not."""

    PAID_JOBS = (
        "QBCore gopostal job with nui tablet", "gopostal job", "postop job with a tablet",
        "courier job: deliver parcels to houses, get paid per parcel",
        "garbage collector job", "garbage job with a HUD tracker",
        "taxi job with NPC customers", "bus driver job with a route tracker UI",
        "lumberjack job", "mechanic job billing customers",
        "GoPostal delivery job with levels", "pizza delivery job",
        "electrician job fixing boxes for money",
        # No job noun the classifier knows: the route, the shift or the pay
        # per stop makes it paid work, HUD or not.
        "window cleaner job with a route HUD", "newspaper job, paid per stop",
        "newspaper job with a route HUD",
    )

    def test_paid_jobs_are_economic(self):
        for idea in self.PAID_JOBS:
            with self.subTest(idea=idea):
                self.assertEqual(classify_resource_type(idea), ECONOMIC)

    def test_review_ideas_that_were_already_right_stay_right(self):
        for idea, rtype in (("tow truck job", JOB_GATED), ("police HUD", DISPLAY_ONLY),
                            ("speedometer HUD", DISPLAY_ONLY), ("job center menu", UTILITY)):
            with self.subTest(idea=idea):
                self.assertEqual(classify_resource_type(idea), rtype)

    def test_route_and_shift_words_alone_do_not_make_paid_work(self):
        # Emergency jobs' routes and shifts are not payouts; the job a HUD
        # shows is not one the player works; Shift the key is not a shift.
        for idea, rtype in (("police patrol route HUD", DISPLAY_ONLY),
                            ("ems shift tracker HUD", DISPLAY_ONLY),
                            ("HUD showing your job and shift time", DISPLAY_ONLY),
                            ("HUD that stops showing your job when paused", DISPLAY_ONLY),
                            ("press shift to open the job menu", UTILITY),
                            # nearest-postal HUDs and Discord logging
                            ("nearest postal HUD", DISPLAY_ONLY),
                            ("HUD showing street name and postal code", DISPLAY_ONLY),
                            ("discord logging for admin commands", UTILITY),
                            ("GPS route HUD that works with any framework", DISPLAY_ONLY),
                            ("a /setjob command that runs server-side", UTILITY),
                            ("admin command to set a player's job", UTILITY)):
            with self.subTest(idea=idea):
                self.assertEqual(classify_resource_type(idea), rtype)

    def test_shift_jobs(self):
        for idea in ("gopostal job", "courier job: deliver parcels to houses",
                     "garbage job with a HUD tracker", "taxi driver with NPC customers",
                     "bus driver job with a route tracker UI", "lumberjack job",
                     "pizza delivery job", "window cleaner job with a route HUD"):
            with self.subTest(idea=idea):
                self.assertTrue(is_shift_job(idea))
        for idea in ("weapon shop", "fishing job with payouts", "drug delivery to NPCs",
                     "mechanic job billing customers", "police HUD", "custom hud"):
            with self.subTest(idea=idea):
                self.assertFalse(is_shift_job(idea))

    def test_shift_job_rules_join_only_the_economic_template(self):
        prompt = build_system_prompt(ECONOMIC, "QBCore", shift_job=True)
        self.assertIn(SHIFT_JOB_RULES, prompt)
        self.assertLess(prompt.index("RESOURCE TYPE: ECONOMIC"), prompt.index(SHIFT_JOB_RULES))
        self.assertLess(prompt.index(SHIFT_JOB_RULES), prompt.index(UNIVERSAL_RULES))
        for rtype in (DISPLAY_ONLY, JOB_GATED, UTILITY):
            self.assertNotIn(SHIFT_JOB_RULES, build_system_prompt(rtype, "QBCore", shift_job=True))
        # Every other plan's prompt is unchanged.
        self.assertNotIn(SHIFT_JOB_RULES, build_system_prompt(ECONOMIC, "QBCore"))

    def test_shift_job_rules_cover_what_broke_the_gopostal_build(self):
        text = " ".join(SHIFT_JOB_RULES.split())
        for needle in ("how it ends", "keys", "qb-vehiclekeys", "GPS waypoint to every stop",
                       "never a client total", "what a shift that fails pays",
                       "CREATE TABLE IF NOT EXISTS", "ox_target, qb-target or interact",
                       "never a hard dependency", "add up to 100 words"):
            self.assertIn(needle, text)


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

    def test_job_tracker_keys_and_company_colors(self):
        text = " ".join(LOOK_RULES.split())
        self.assertIn("route tracker (current stop, stops done, pay so far) sits on the "
                      "right edge, vertically centered, and stays visible for the whole shift",
                      text)
        self.assertIn("Never E, the world interaction key", text)
        self.assertIn("GoPostal: blue and white with red; PostOP: beige and brown", text)

    def test_format_rules_still_end_the_prompt(self):
        prompt = build_system_prompt(DISPLAY_ONLY, "ESX", nui=True)
        self.assertTrue(prompt.rstrip().endswith(OUTPUT_FORMAT_RULES))
        self.assertLess(prompt.index('"Look & feel:"'), prompt.index("END THE PROMPT WITH"))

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

    def test_shift_job_gets_the_shift_rules(self):
        body, system = self._post("garbage job with a HUD tracker")
        self.assertEqual(body["resource_type"], "ECONOMIC")
        self.assertIn(SHIFT_JOB_RULES, system)
        _, system = self._post("weapon shop")
        self.assertNotIn(SHIFT_JOB_RULES, system)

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


class BulgarianPaidJobTest(unittest.TestCase):
    """Bulgarian paid-job ideas reached the classifier as transliterations
    ("kurierska job, dostavyash koleti") and planned as UTILITY or DISPLAY-ONLY."""

    def test_bulgarian_paid_jobs_are_economic_shift_jobs(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
        from bg_translate import to_english

        for idea in ("куриерска работа, доставяш колети до къщи",
                     "работа доставчик с таблет", "работа за боклукчия с худ",
                     "гопостал работа", "таксиметров шофьор с NPC клиенти",
                     "шофьор на автобус с маршрут", "дървар работа"):
            with self.subTest(idea=idea):
                english = to_english(idea)["text"]
                self.assertEqual(classify_resource_type(english), ECONOMIC, english)
                self.assertTrue(is_shift_job(english), english)


if __name__ == "__main__":
    unittest.main(verbosity=2)
