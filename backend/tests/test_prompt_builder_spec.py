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
    LOOK_RULES, OUTPUT_FORMAT_RULES, RESOURCE_TYPES, SUMMARY_RULES, TYPE_LABELS, UNIVERSAL_RULES,
    at_least, build_choice_system_prompt, build_system_prompt, build_user_message, classify_requests,
    classify_resource_type, ensure_output_format, framework_api_reference, nui_directions,
    plan_resource_type, with_type_line, WORKPLACE_HEADING, WORKPLACE_RULES,
    PLAYER_ACTION_HEADING, PLAYER_ACTION_RULES,
)


class ClassificationTest(unittest.TestCase):
    def test_verification_cases(self):
        # The two cases named in the task.
        self.assertEqual(classify_resource_type("drug script"), ECONOMIC)
        self.assertEqual(classify_resource_type("custom hud"), DISPLAY_ONLY)

    def test_the_script_pack_ideas_land_on_a_template_with_their_rules(self):
        # The seven kinds of resource in the pack docs/script-pack-study.md reads.
        for idea, expected in (
            ("notification system with success, info, error and warning toasts and a sound", DISPLAY_ONLY),
            ("notify resource other scripts call through an export", DISPLAY_ONLY),
            ("notify script with four types", DISPLAY_ONLY),
            ("admin report system: players open a report with /report, admins see the list, chat with the "
             "player, teleport to them, bring, freeze and revive", UTILITY),
            ("identity registration form: first name, last name, date of birth, sex and height when a new "
             "character is created", UTILITY),
            ("multicharacter: character selection screen with 5 slots, create and delete characters", UTILITY),
            ("spawn selector with camera preview of each location and last position", UTILITY),
            ("death screen with a respawn timer", UTILITY),
            ("death screen with respawn timer and a call for medics button", JOB_GATED),
            ("police job with handcuffs, drag, jail, fines, MDT, armory and garage", JOB_GATED),
            ("handcuff and escort script for police", JOB_GATED),
            ("ambulance job with death screen, bleedout timer, revive with medkit, hospital beds and invoices",
             ECONOMIC),
        ):
            self.assertEqual(classify_resource_type(idea), expected, idea)
        # a notify *resource* is a display; notifying somebody is not one by itself
        self.assertEqual(classify_resource_type("notify the admins on discord when a player is banned"), UTILITY)
        self.assertEqual(classify_resource_type("notify system that pays a reward"), ECONOMIC)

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

    def test_chat_replacement_and_qbcore_commands(self):
        # A chat plan "replaced qb-chat" (QBCore has none; the chat is cfx's
        # `chat`), re-registered qb-core's /ooc and /me, and gated /report
        # on IsPlayerAceAllowed('group.admin'), a principal, not an ace.
        prompt = " ".join(build_system_prompt(UTILITY, "QBCore").split())
        for needle in ("`provide 'chat'`", "`chat_theme`", "who sees plain text typed without a /",
                       "never test `'group.admin'`", "qb-core registers `/ooc`",
                       "cancel `chatMessage` with CancelEvent()", "replace `ensure chat`",
                       "only to plain text and the resource's own commands",
                       "never bottom-left (the minimap)"):
            self.assertIn(needle, prompt)

    def test_tablet_ui_holding_animation(self):
        # A generated MDT opened with no animation: the officer stood still.
        prompt = " ".join(build_system_prompt(JOB_GATED, "QBCore", nui=True).split())
        self.assertIn("holding animation and prop while it is open", prompt)
        self.assertIn("prop_cs_tablet", prompt)

    def test_job_gated_records_rules(self):
        # An MDT plan seeded its own citizens table on spawn (missing everyone
        # who had not logged in since) and deduplicated warrants by a
        # check-then-insert, which two concurrent inserts both pass.
        prompt = " ".join(build_system_prompt(JOB_GATED, "QBCore").split())
        for needle in ("never a copy seeded on spawn", "`players` charinfo/metadata and `player_vehicles`",
                       "`users` and `owned_vehicles`", "a unique key",
                       "never an UPDATE on its table (an online player's next save overwrites it",
                       "GetPlayerByCitizenId or GetOfflinePlayerByCitizenId, then Save()",
                       "cleared by DELETE so the key frees", "like stolen, gets its own",
                       "a plain upsert (INSERT ... ON DUPLICATE KEY UPDATE, never with IGNORE",
                       "render every stored value as text in the NUI, never as HTML"):
            self.assertIn(needle, prompt)

    def test_utility(self):
        for idea in ("/teleport admin command", "chat prefix for admins",
                     "a staff spectate tool", "whitelist checker"):
            self.assertEqual(classify_resource_type(idea), UTILITY, idea)

    def test_paid_civilian_jobs_are_economic(self):
        # Ten of these were UTILITY, JOB-GATED or DISPLAY-ONLY (docs/gopostal-audit/
        # PLANNER_CHECK.md): the plan then dropped the server-side pay rules, and
        # for "garbage job with a HUD tracker" banned a server.lua outright.
        for idea in ("QBCore gopostal job with nui tablet", "gopostal job",
                     "postop job with a tablet",
                     "courier job: deliver parcels to houses, get paid per parcel",
                     "garbage collector job", "garbage job with a HUD tracker",
                     "taxi job with NPC customers", "bus driver job with a route tracker UI",
                     "lumberjack job", "mechanic job billing customers"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)
        # A job word alone still leaves these where they were.
        self.assertEqual(classify_resource_type("tow truck job"), JOB_GATED)
        self.assertEqual(classify_resource_type("package tracker HUD"), DISPLAY_ONLY)
        self.assertEqual(classify_resource_type("job center menu where players pick a job"), UTILITY)

    def test_a_plural_in_ies_is_the_signal_too(self):
        """A trailing "s" was the only plural: "pizza deliveries with a HUD
        tracker" matched no economic word, so its HUD made it DISPLAY-ONLY,
        whose template bans a server.lua — the paid-job case the gopostal
        audit fixed for the singular (2026-10-10)."""
        for idea in ("pizza deliveries with a HUD tracker", "food deliveries with a route overlay",
                     "make deliveries around the city for cash, with a HUD", "burgershot deliveries",
                     "bank robberies with a timer HUD", "bounties on wanted players with a HUD",
                     "lotteries with a winner notification", "quarries with a progress HUD"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_postal_and_logging_alone_are_not_paid_work(self):
        # "postal" alone is the map postcode a HUD shows, "logging" alone is
        # Discord logs: both were ECONOMIC signals.
        self.assertEqual(classify_resource_type("nearest postal hud"), DISPLAY_ONLY)
        self.assertEqual(classify_resource_type("discord logging for kills"), UTILITY)
        # A webhook URL must never reach a client, so a kill feed that logs to
        # Discord is no DISPLAY-ONLY (whose template bans a server.lua).
        self.assertEqual(classify_resource_type("kill feed HUD with discord logging"), UTILITY)
        for idea in ("postal route job", "postal job", "postman job with a HUD",
                     "logging job with a truck", "lumberjack job"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_any_noun_job_is_paid_civilian_work(self):
        # A "<noun> job" is work that pays per task, whatever UI it mentions.
        for idea in ("pilot job", "fisherman job", "vineyard job", "electrician job with a tablet",
                     "hot dog stand job with HUD", "paper boy route with hud tracker",
                     "ESX electrician job", "side job HUD", "nightclub job with tracker hud",
                     "mechanic job billing"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_job_words_that_are_not_a_paid_job(self):
        for idea, rtype in (
                # The player's job as a displayed value.
                ("HUD showing your job", DISPLAY_ONLY), ("player's job HUD", DISPLAY_ONLY),
                ("HUD with cash bank job and gang", DISPLAY_ONLY), ("job HUD", DISPLAY_ONLY),
                ("HUD showing the job name", DISPLAY_ONLY), ("second job HUD", DISPLAY_ONLY),
                ("HUD showing job for each player", DISPLAY_ONLY),
                ("a HUD that shows job and grade", DISPLAY_ONLY),
                ("HUD listing players with the same job", DISPLAY_ONLY),
                # Service jobs stay job tools; job administration is a utility.
                ("police job", JOB_GATED), ("mechanic job with repair kits", JOB_GATED),
                ("boss menu for the mechanic job", JOB_GATED), ("whitelisted job menu", JOB_GATED),
                ("tow truck job", JOB_GATED), ("prison guard job", JOB_GATED),
                ("QBCore job center", UTILITY), ("multi job system", UTILITY),
                ("a job for everyone", UTILITY), ("admin job menu", UTILITY)):
            self.assertEqual(classify_resource_type(idea), rtype, idea)

    def test_a_service_job_keeps_its_gate_with_a_word_before_job(self):
        """Only a service word right before "job" kept it a job tool ("tow truck
        job"): "police cadet job" read "cadet" as paid civilian work, and the
        ECONOMIC template has no server-side job check — it even says not to
        gate on the police job unless asked."""
        for idea in ("police cadet job", "sheriff deputy job", "police armory job menu", "ems duty toggle job",
                     "police training job", "ems revive job", "lspd armory job", "police evidence locker job",
                     "police department job with armory", "mechanic repair job"):
            self.assertEqual(classify_resource_type(idea), JOB_GATED, idea)
        # A service word elsewhere in the idea doesn't make a paid job a job tool.
        for idea in ("pilot job with a police escort", "vineyard job, police get an alert on theft",
                     "fine dining restaurant job"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_every_police_and_rescue_department_is_a_service(self):
        """Only the departments in the service list kept their gate: "sasp job
        with cuffs and an mdt" was JOB-GATED before 67b5607 and became ECONOMIC
        (paid civilian work), losing the job and grade check and the MDT's
        records rules; "bcso armory job menu" lost the check that only that
        department takes its weapons (2026-10-10). A revision never lowers the
        type, so "restricted to sasp" couldn't bring it back."""
        for idea in ("sasp job with cuffs and an mdt", "bcso armory job menu", "swat job with a tactical armory",
                     "fib job", "fbi job", "dea job", "state trooper job with a speed radar", "dispatcher job",
                     "firefighter job", "fire fighter job", "fire department job", "coroner job", "detective job",
                     "bcso job", "lssd job", "sahp job", "lsfd job", "park ranger job", "prison warden job",
                     "detective job with mdt and case files", "bcso job with duty toggle and armory",
                     "firefighter job with a station and duty toggle", "HUD only for bcso", "sasp-only overlay"):
            self.assertEqual(classify_resource_type(idea), JOB_GATED, idea)
        for requests in (["bcso armory job menu", "only bcso members may use it, restricted to bcso"],
                         ["sasp job with cuffs and an mdt", "restricted to sasp job, grade 2"]):
            self.assertEqual(classify_requests(requests), JOB_GATED, requests)
        # A department named next to a paid job is who gets an alert, not a gate.
        for idea in ("pilot job, bcso gets an alert on a crash", "drug selling with a swat raid alert"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_a_style_word_or_someones_job_is_not_a_paid_job(self):
        """Any word before "job" counted as a kind of paid work: "minimal job
        hud" got the ECONOMIC template (items, charges, distance checks) for a
        HUD, and "admin command to change someone's job" lost the UTILITY
        template's "who may run it" check."""
        for idea in ("minimal job hud", "modern job hud", "clean job hud", "small job hud", "custom job hud",
                     "simple job hud", "fancy job hud", "sleek job hud", "a nice compact job hud",
                     "hud that shows the user's job", "hud that shows the citizen's job and grade",
                     "scoreboard showing each person's job"):
            self.assertEqual(classify_resource_type(idea), DISPLAY_ONLY, idea)
        for idea in ("admin command to change someone's job", "admin command to set the target's job and grade",
                     "a command to check an employee's job", "command to set a job for the user",
                     "command to set someone's job"):
            self.assertEqual(classify_resource_type(idea), UTILITY, idea)
        self.assertEqual(classify_requests(["minimal job hud", "just show cash"]), DISPLAY_ONLY)

    def test_owned_assets_are_stakes(self):
        # An inventory, garage or vehicle keys planned as DISPLAY-ONLY got no
        # server.lua and no database; "recreate this inventory" was a UTILITY
        # ("in memory by default, no server validation").
        for idea in ("inventory system with a hotbar overlay", "garage menu with notifications",
                     "vehicle keys with a notification ui", "recreate this inventory",
                     "custom inventory system with stashes", "trunk and glovebox storage",
                     "housing script with a property menu", "apartment system",
                     "warehouse storage with a UI"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)
        # A job's own tool keeps its gate: the police decide who uses them.
        for idea in ("police impound lot", "impound lot with notifications",
                     "police garage with a vehicle menu", "ems stash"):
            self.assertEqual(classify_resource_type(idea), JOB_GATED, idea)
        # Browser or KVP storage keeps a HUD's settings, not an owned asset.
        for idea in ("HUD with settings saved in local storage", "speedometer with its position in KVP storage"):
            self.assertEqual(classify_resource_type(idea), DISPLAY_ONLY, idea)

    def test_everyday_words_are_not_owned_things(self):
        # "Vehicle properties" are a car's mods and colours (GetVehicleProperties),
        # a setting kept "in storage" is no stash, and a HUD's trunk and hood
        # status shows a car door: each made a command or a HUD ECONOMIC, with
        # an inventory's ownership and persistence rules.
        for idea in ("admin command that prints the current vehicle properties",
                     "/fix command that keeps vehicle properties", "command to copy the car properties"):
            self.assertEqual(classify_resource_type(idea), UTILITY, idea)
        for idea in ("hud that remembers its position in storage",
                     "speedometer with settings saved to resource storage",
                     "a hud showing trunk and hood status", "hud with door and trunk indicators"):
            self.assertEqual(classify_resource_type(idea), DISPLAY_ONLY, idea)
        # The owned things those words also name stay stakes.
        for idea in ("player property system with a stash", "real estate properties with a menu",
                     "storage units players can rent", "personal storage locker", "trunk storage for vehicles",
                     "vehicle trunk inventory with a hud", "items kept in storage with a ui",
                     "storage menu with notifications"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_server_records_without_a_stake_are_a_utility(self):
        # A phone or a character screen keeps records on the server but moves
        # no money: never DISPLAY-ONLY, which bans a server.lua and a database.
        for idea in ("phone with messages and notifications", "phone",
                     "multicharacter selection screen with a character preview overlay",
                     "character selection with a spawn overlay"):
            self.assertEqual(classify_resource_type(idea), UTILITY, idea)
        self.assertEqual(classify_resource_type("police phone app"), JOB_GATED)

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

    def test_a_display_word_never_hides_money_items_records_or_a_broadcast(self):
        """The display branch only gave way to an economic activity, a stake,
        an owned thing or a server record, and each of these named none, so a
        "notification" or a "HUD" made them DISPLAY-ONLY: no server.lua, no
        server validation, no database (2026-10-10)."""
        for idea in ("money wash with a progress bar HUD", "salary system for police with a notification",
                     "taxes taken from bank every hour with a notification",
                     "send cash to another player with a notification",
                     "use a bandage item to heal with a notification", "usable items with a progress bar overlay",
                     "speed camera that fines speeding drivers $250 and shows a notification"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)
        for idea in ("admin announcement system that shows a notification banner to every player",
                     "broadcast a server-wide alert as a toast", "XP and leveling system with a level-up notification",
                     "street racing with a leaderboard saved to the database and a HUD",
                     "racing scoreboard saved to the database", "kill counter HUD saved in the database"):
            self.assertEqual(classify_resource_type(idea), UTILITY, idea)
        # A revision that asks for the database lifts a HUD-worded idea too.
        self.assertEqual(classify_requests(["XP and leveling system with a level-up notification",
                                            "save it in the database"]), UTILITY)
        # Still only a display.
        for idea in ("XP bar on the HUD", "speedometer HUD, no database", "HUD with a /hud command to toggle it",
                     "a HUD visible to all players", "HUD showing the item in your hand", "player level indicator",
                     "notification UI for my server"):
            self.assertEqual(classify_resource_type(idea), DISPLAY_ONLY, idea)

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
        # 2026-12-03: a plan hid "the native vehicle speedometer" with
        # DisplayHud(false) — GTA has none, and that call hides everything.
        self.assertIn("It has NO native speedometer,\n  fuel, hunger or thirst display", display)
        self.assertIn("Name the parts in words, never by\n  number.", display)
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
        # Bank goes negative in QBCore (-5000) and Qbox (no floor); ESX never
        # checks: the plan asks for a balance read, not just the boolean.
        self.assertIn("go negative instead of failing", econ)
        self.assertIn("balance is read and checked first", econ)
        # An alert is not a gate.
        self.assertIn("An alert is not a permission check", econ)
        # Plans asked for no animation or vehicle handling and builds came out bare.
        # ... and plans that named a dictionary invented one
        # ("anim@mp_fm_intro_cut" for storing a car): the plan says what the
        # player is seen doing, the build picks an animation that exists.
        self.assertIn("its animation — what the player is seen\n  doing, in plain words", econ)
        self.assertIn("Write\n  a scenario name or an animation dictionary only when the user gave one", econ)
        self.assertIn("keys\n  through the key resource the server runs", econ)

    def test_economic_rewards_check_where_the_player_stands(self):
        # A mining plan checked only a cooldown: a modified client could farm
        # ore from anywhere on the map.
        econ = self._sys(ECONOMIC)
        self.assertIn("within a set distance (config.lua) of where that action", econ)
        self.assertIn("A cooldown alone does not stop", econ)
        self.assertIn("keyed by citizenid", econ)

    def test_economic_checks_capacity_before_taking_items(self):
        # Smelting 3 ore into 1 metal lost the ore when the inventory was full.
        econ = self._sys(ECONOMIC)
        self.assertIn("can carry the result\n  (CanAddItem", econ)
        self.assertIn("BEFORE it charges or removes anything", econ)
        # A plan that offered a give-back got one built: the validator refuses
        # a rollback, and the Standard shop build failed after its retry.
        self.assertNotIn("gives the removed items back", econ)
        self.assertIn("Never plan a refund or rollback step.", econ)
        self.assertIn('say "nothing is\n  removed"', econ)

    def test_economic_spells_out_shift_jobs(self):
        # The GoPostal plan had no vehicle keys, no table creation, no GPS back
        # and a tracker with no next stop: the build left all of them out.
        econ = self._sys(ECONOMIC)
        for needle in ("JOBS WITH A SHIFT OR ROUTE", "keys given through the server's vehicle-key\n  resource",
                       "CREATE TABLE IF NOT EXISTS", "collect\n  it at the depot",
                       "next stop and its distance", "end-of-shift summary"):
            self.assertIn(needle, econ)

    def test_economic_and_job_gated_spell_out_workplace_jobs(self):
        # A mechanic company, a police job or a taxi company is a workplace:
        # duty terminal, boss menu, society account, storage, garage, outfits,
        # shop. Until 2026-11-09 the planner invented which parts one has and
        # how each is guarded; the block came out of a commercial job base
        # (docs/sky-systems-study.md). Both templates carry the same text.
        for rtype in (ECONOMIC, JOB_GATED):
            text = self._sys(rtype)
            self.assertIn(WORKPLACE_HEADING, text, rtype)
            self.assertTrue(text.count(WORKPLACE_RULES.strip()) == 1, rtype)
            for needle in ("ONE server-side check every handler reuses",
                           "a duty the server does not know\n  is off",
                           "Config.Permissions[job][grade]",
                           "never the caller, holding a grade below the\n  caller's, to a grade not above the caller's",
                           "ledger table (who, what, amount, reason, time)",
                           "ox_inventory groups = {[job] =\n  minGrade}",
                           "UPDATE ... WHERE state = 'stored'",
                           "the client sends names and counts"):
                self.assertIn(needle, text, (rtype, needle))
        for other in (DISPLAY_ONLY, UTILITY):
            self.assertNotIn(WORKPLACE_HEADING, self._sys(other), other)
        self.assertLessEqual(len(WORKPLACE_RULES.split()), 270)

    def test_workplace_ideas_land_on_a_template_with_the_block(self):
        for idea in ("mechanic job with a boss menu, society account and a job garage",
                     "police job with a duty terminal, an armory storage and a job garage",
                     "ambulance job: duty, outfits and a locker"):
            self.assertEqual(classify_resource_type(idea), JOB_GATED, idea)
        for idea in ("taxi company where the boss can hire and fire drivers",
                     "mechanic company: employees get paid from the society account"):
            self.assertEqual(classify_resource_type(idea), ECONOMIC, idea)

    def test_economic_guards_owned_things_on_the_server(self):
        # An inventory, garage or keys plan now gets this template: it must
        # name the ownership check and the persistence, and must not put a
        # cooldown on moving what the player already owns.
        econ = " ".join(self._sys(ECONOMIC).split())
        self.assertIn("RESOURCE TYPE: ECONOMIC (shop, job payout, heist, selling, crafting for profit, "
                      "an owned inventory, stash, garage, property or keys).", econ)
        self.assertIn("Money, items or owned things change hands", econ)
        for needle in ("on every open, take, store or spawn that the player owns it or was given access",
                       "never an owner, plate or id the client sends",
                       "ownership and stored contents persist in the database",
                       "using what the player already owns needs only the anti-spam guard, no cooldown"):
            self.assertIn(needle, econ)
        for other in (DISPLAY_ONLY, JOB_GATED, UTILITY):
            self.assertNotIn("owns it or was given access", self._sys(other), other)

    def test_utility_keeps_player_records_on_the_server(self):
        # A phone or character screen is a UTILITY: its records persist and
        # belong to one player (deleting another license's character is the
        # classic multicharacter exploit).
        util = " ".join(self._sys(UTILITY).split())
        self.assertIn("RESOURCE TYPE: UTILITY (command, chat tweak, admin or staff tool, phone, "
                      "character selection).", util)
        self.assertIn("For a phone or character selection: the records it keeps (messages, contacts, "
                      "characters) persist in the database", util)
        self.assertIn("never an id the client sends) before showing, changing or deleting it", util)

    def test_economic_and_job_gated_spell_out_actions_on_another_player(self):
        # Cuff, jail, bill, revive, a staff bring: in a pack of commercial
        # police, ambulance and report resources every one of them was a
        # server event that relayed whatever id the client sent, asking
        # nothing of the sender (docs/script-pack-study.md) — any player could
        # jail, bill, strip or revive anyone. Both templates carry the block.
        for rtype in (ECONOMIC, JOB_GATED):
            text = self._sys(rtype)
            self.assertIn(PLAYER_ACTION_HEADING, text, rtype)
            self.assertTrue(text.count(PLAYER_ACTION_RULES.strip()) == 1, rtype)
            flat = " ".join(text.split())
            for needle in ("the client sends the other player's server id and nothing else",
                           "ONE server-side check every such handler reuses",
                           "by the server's own coordinates",
                           "a table the server alone writes",
                           "never reports its own release",
                           "never an amount, society or identifier the client sends",
                           "survives a reconnect",
                           "the death screen, the respawn and the distress call are every player's",
                           "paid once per death"):
                self.assertIn(needle, flat, (rtype, needle))
            # after the workplace block, before the universal rules
            self.assertLess(text.index(WORKPLACE_HEADING), text.index(PLAYER_ACTION_HEADING))
            self.assertLess(text.index(PLAYER_ACTION_HEADING), text.index("RULES FOR EVERY TYPE"))
        for other in (DISPLAY_ONLY, UTILITY):
            self.assertNotIn(PLAYER_ACTION_HEADING, self._sys(other), other)
        self.assertLessEqual(len(PLAYER_ACTION_RULES.split()), 260)

    def test_utility_guards_staff_tools_characters_and_respawn(self):
        # The same pack: a report tool whose bring, freeze and revive were
        # open to every player and whose whole list went to every client; an
        # identity form whose height check could never fail and whose names
        # were longer than their column; a character picker that never
        # compared the slot with the slot count.
        util = " ".join(self._sys(UTILITY).split())
        for needle in ("For a staff tool (reports, an admin menu): every action re-checks the caller's permission on the server",
                       "never the menu being hidden",
                       "sent to staff only, and each player gets their own",
                       "a length limit and a per-player rate limit",
                       "For character creation, selection or a spawn selector:",
                       "the limits the database columns have",
                       "checked against the player's slot count on every pick",
                       "a starter pack is given once per character, recorded in the database",
                       "never because the client asks",
                       "For a death or respawn system:",
                       "the server records who is down and since when"):
            self.assertIn(needle, util, needle)

    def test_display_only_describes_a_notification_resource(self):
        display = " ".join(self._sys(DISPLAY_ONLY).split())
        for needle in ("For a notification resource other scripts call:",
                       "one client export and one client event with the same arguments",
                       "no server.lua is needed",
                       "each one gets its own id from a counter",
                       "rendered as text, never HTML"):
            self.assertIn(needle, display, needle)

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

    def test_universal_rules_pick_one_interaction_and_register_items(self):
        # A mining plan named four prompt systems ("ox_lib DrawTextUI or qb-target
        # ... ox_target or drawTextUI") and called a QBCore resource standalone;
        # the GoPostal job hard-required a resource the server did not have.
        rules = " ".join(UNIVERSAL_RULES.split())
        self.assertIn("Name ONE way to interact, never a list of alternatives", rules)
        self.assertIn("ox_target when it is started, else qb-target, else ox_lib's lib.showTextUI", rules)
        self.assertIn('never "standalone"', rules)
        self.assertIn("qb-core/shared/items.lua", rules)
        self.assertIn("qb-core/shared/jobs.lua", rules)
        # The no-extra-scope rule must not read as "no distance checks".
        self.assertIn("never drops the server-side distance check", rules)

    def test_universal_rules_forbid_what_cannot_be_verified(self):
        # 2026-12-03: plans named native ids, exports of resources nobody
        # asked for, animation dictionaries and a table beside the
        # framework's own, said every fact two or three times (612-971 words
        # under a 250-word rule) and corrected themselves mid-sentence.
        rules = " ".join(UNIVERSAL_RULES.split())
        self.assertIn("Never name what you cannot verify.", rules)
        self.assertIn("a native's numeric id", rules)
        self.assertIn("leave the API to the build", rules)
        self.assertIn("QBCore and Qbox: `players`, `player_vehicles`; ESX: `users`, `owned_vehicles`", rules)
        self.assertIn("A new table only for data no framework table holds.", rules)
        self.assertIn("Say each fact once.", rules)
        self.assertIn("never give one config key a bullet of its own", rules)
        self.assertIn("No pixel sizes or screen coordinates.", rules)
        self.assertIn("Write decisions only", rules)
        self.assertIn("Never ALTER a framework's table or add a column to it", rules)
        self.assertIn("never as a second copy", rules)
        # A garage plan: "values are read client-side from the owned_vehicles
        # table row already in memory; no server event is needed".
        self.assertIn("A database row is never client-side", rules)
        self.assertIn("A rule of the type that does not apply to this resource is left out.", rules)

    def test_universal_rules_are_shared_text(self):
        self.assertIn(UNIVERSAL_RULES, self._sys(ECONOMIC))


class LookAndFeelTest(unittest.TestCase):
    """A plan for a resource with an on-screen UI picks its look from the UI
    kit — a base, a style, where things go, the user's own wishes — and the
    user can change the pick before paying. It never writes a design out: the
    plans that did (hex palette, fonts, shapes, pixel positions) were followed
    literally into three unrelated boxes. Plans without a UI never see it."""

    def test_only_resources_with_a_ui_get_the_look_rules(self):
        for rtype in (DISPLAY_ONLY, ECONOMIC, JOB_GATED, UTILITY):
            self.assertNotIn("Look & feel", build_system_prompt(rtype, "QBCore"))
            with_ui = build_system_prompt(rtype, "QBCore", nui=True)
            self.assertIn(LOOK_RULES, with_ui)
            self.assertIn("NEON ESPORTS", with_ui)

    def test_job_trackers_sit_right_and_never_use_e(self):
        # The GoPostal tracker sat top-centre over the road, hidden behind E.
        look = " ".join(LOOK_RULES.split())
        self.assertIn("docks on the right edge, vertically centred", look)
        self.assertIn("stays up for the whole shift", look)
        self.assertIn("never E (the interact key and the vehicle horn)", look)
        self.assertIn("GoPostal: blue and white with red trim", look)

    def test_format_rules_still_end_the_prompt(self):
        prompt = build_system_prompt(DISPLAY_ONLY, "ESX", nui=True)
        self.assertTrue(prompt.rstrip().endswith(OUTPUT_FORMAT_RULES))
        self.assertLess(prompt.index('"Look & feel:"'), prompt.index("END THE PROMPT WITH"))

    def test_the_catalog_is_the_ui_kits(self):
        # The names the build maps onto the kit (tests/test_ui_kit.py ties
        # every line to backend/ui_kit.py): a plan can only name what exists.
        import json
        catalog_path = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, "ai", "ui_kit", "themes.json")
        with open(catalog_path, encoding="utf-8") as fh:
            catalog = json.load(fh)
        directions = nui_directions()
        self.assertTrue(directions.startswith("BASES:\n- HUD: "))
        self.assertIn("\n\nSTYLES:\n- NEON ESPORTS (HUD): ", directions)
        self.assertIn("\n\nVARIANTS:\n- HUD: ", directions)
        self.assertIn("\n\nSPEEDOMETERS: ", directions)
        # kit 1's six styles first, the twelve of kit 2 (2026-12-11) after them
        self.assertEqual([t["name"] for t in catalog["themes"]][:6],
                         ["NEON ESPORTS", "CLEAN MINIMAL", "TACTICAL", "LUXURY", "SYNTHWAVE", "GTA NATIVE"])
        self.assertGreaterEqual(len(catalog["themes"]), 16)
        for entry in catalog["themes"]:
            self.assertIn(f"- {entry['name']}{' (HUD)' if entry['hud'] else ''}: ", directions)
        for entry in catalog["bases"]:
            self.assertIn(f"- {entry['name']}: ", directions)
        for variants in catalog["variants"].values():
            for v in variants:
                self.assertIn(f"{v['name']} — ", directions)
        # Names and one phrase each: nothing a plan could copy as a design.
        self.assertNotIn("###", directions)
        self.assertNotRegex(directions, r"#[0-9a-fA-F]{3,8}\b")
        self.assertNotIn("px", directions)

    def test_the_block_is_five_choices_not_a_design(self):
        look = " ".join(LOOK_RULES.split())
        for line in ("- Base:", "- Style:", "- Variant:", "- Layout:", "- Custom:"):
            self.assertIn(line, LOOK_RULES)
        self.assertIn("exactly these five dashed lines", look)
        self.assertIn("never write hex codes, pixel or rem values, font names", look)
        self.assertIn("This line is the ONLY place a position is written", look)
        self.assertIn("status values beside the minimap", look)
        self.assertIn("A menu is the kit's panel", look)
        self.assertIn("the Variant arranges them", look)
        self.assertIn("unless the user used that word or it is a Variant's name", look)
        self.assertIn("html/index.html, html/style.css and html/script.js", look)
        self.assertIn("This block may add up to 90 words", look)
        # every layout is a choice now (design variety, 2026-12-11)
        for gone in ("never arrange them another way", "A tablet app is a sidebar of pages",
                     "default to NEON ESPORTS"):
            self.assertNotIn(gone, look)
        for old in ("Direction:", "Palette:", "Signature", "Motion:"):
            self.assertNotIn(old, LOOK_RULES)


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

    def test_bulgarian_records_and_broadcasts_are_not_a_display(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
        from bg_translate import to_english
        for idea in ("система за опит и нива с HUD", "съобщение от администратор до всички играчи с известие"):
            english = to_english(idea)["text"]
            self.assertEqual(classify_resource_type(english), UTILITY, f"{idea} -> {english}")

    def test_bulgarian_deliveries_are_paid_work(self):
        # "доставки" reaches the classifier as "deliveries" (the glossary's word).
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
        from bg_translate import to_english
        for idea in ("доставки на пици с HUD", "доставка на пици с HUD"):
            english = to_english(idea)["text"]
            self.assertEqual(classify_resource_type(english), ECONOMIC, f"{idea} -> {english}")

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
                     "шофьор на автобус с маршрут", "такса за паркиране",
                     # An unknown profession is transliterated; "job for X" still counts.
                     "работа за електротехник с хъд", "работа за водопроводчик"):
            english = to_english(idea)["text"]
            self.assertEqual(classify_resource_type(english), ECONOMIC, f"{idea} -> {english}")
        english = to_english("хъд който показва работата ми")["text"]
        self.assertEqual(classify_resource_type(english), DISPLAY_ONLY, english)



class RevisionFloorTest(unittest.TestCase):
    """classify_requests: the idea plus every revision, read together, but a
    revision never moves the type below the idea's or the plan's stated type."""

    def test_a_revision_never_lowers_the_idea(self):
        for requests, rtype in ((["police MDT", "add a clock in the corner"], JOB_GATED),
                                (["custom inventory system with stashes", "add a weight indicator"], ECONOMIC),
                                (["/report command", "add a toast notification"], UTILITY)):
            self.assertEqual(classify_requests(requests), rtype, requests)

    def test_a_revision_still_moves_it_up(self):
        self.assertEqual(classify_requests(["custom hud", "add a button to buy upgrades for $500"]), ECONOMIC)
        self.assertEqual(classify_requests(["police HUD", "make it police-only"]), JOB_GATED)
        # An idea that matches nothing sets no floor.
        self.assertEqual(classify_requests(["something cool for my server", "make it a speedometer HUD"]),
                         DISPLAY_ONLY)

    def test_the_floor_a_plan_states(self):
        self.assertEqual(classify_requests(["make this for my server", "add a clock"], floor=ECONOMIC), ECONOMIC)
        self.assertEqual(classify_requests(["make this for my server", "make it blue"], floor=DISPLAY_ONLY),
                         DISPLAY_ONLY)
        self.assertEqual(classify_requests(["make this", "add a buy button"], floor=DISPLAY_ONLY), ECONOMIC)

    def test_nothing_matched_is_none(self):
        self.assertIsNone(classify_requests(["make this for my server"]))
        self.assertIsNone(classify_requests([]))
        # classify_resource_type keeps its UTILITY fallback.
        self.assertEqual(classify_resource_type("make this for my server"), UTILITY)


class ClassificationCostTest(unittest.TestCase):
    """Classification runs on the event loop of the one backend process,
    over every request of a thread (main._chat_plan), and a thread has no
    size cap. Each "<noun> job" rescanned the whole text, a hyphen chain
    before "job" and a chain of car parts backtracked over the rest of it: a
    day's free plans (20 requests of 6000 characters, the request limit) of
    "police cadet job" took 62 s, during which no other request was served
    (2026-10-10). Classification is linear in the text now."""

    PHRASES = ("police cadet job ", "tow truck job ", "police aaaa job ", "a-a-a-a-", "x-", "hood/",
               "door and ", "police-cadet-job-", "police-x-x-x-x-x-x-x-x-x-x-x-x-x-x-x-x-x-x-x-job ",
               "job for police ", "police police police ", "the user's job ", "x job ")

    def test_a_days_plans_of_any_text_classify_quickly(self):
        import time
        for phrase in self.PHRASES:
            text = (phrase * (6000 // len(phrase) + 1))[:6000]
            started = time.perf_counter()
            classify_requests([text] * 20)
            took = time.perf_counter() - started
            self.assertLess(took, 1.0, f"{phrase!r}: {took:.1f} s")


class PlannerChoosesTest(unittest.TestCase):
    """A screenshot whose words name no type: the planner, which sees it,
    picks one with the classifier's criteria and states it on the first line."""

    def test_the_choice_prompt_carries_every_template_and_the_type_line(self):
        for nui in (False, True):
            prompt = build_choice_system_prompt("QBCore", nui=nui)
            flat = " ".join(prompt.split())
            for rtype in RESOURCE_TYPES:
                self.assertIn(f"RESOURCE TYPE: {TYPE_LABELS[rtype]}", prompt)
            self.assertIn('"Resource type: <TYPE>"', flat)
            self.assertIn("the first in this list wins: a HUD with a buy button is ECONOMIC", flat)
            self.assertIn("A job named on a display (a police HUD) or an alert to the police does not make "
                          "it JOB-GATED", flat)
            self.assertNotIn("has already been decided for you", prompt)
            self.assertIn(UNIVERSAL_RULES, prompt)
            self.assertIn(SUMMARY_RULES, prompt)
            self.assertIn("QBCore.Functions.GetPlayer(src)", prompt)
            self.assertTrue(prompt.rstrip().endswith(OUTPUT_FORMAT_RULES))
            self.assertEqual(LOOK_RULES in prompt, nui)
        # Precedence order: the templates follow it.
        prompt = build_choice_system_prompt("QBCore")
        order = [prompt.index(f"RESOURCE TYPE: {TYPE_LABELS[t]}") for t in (ECONOMIC, JOB_GATED, UTILITY, DISPLAY_ONLY)]
        self.assertEqual(order, sorted(order))

    def test_the_choice_never_goes_below_what_the_words_say(self):
        # A screenshot turn whose words name a type below ECONOMIC: the planner
        # picks that type or one above it, from the templates of those alone.
        for floor in (DISPLAY_ONLY, UTILITY, JOB_GATED):
            prompt = build_choice_system_prompt("QBCore", floor=floor)
            flat = " ".join(prompt.split())
            self.assertIn(f"at least {TYPE_LABELS[floor]}", flat)
            self.assertIn('"Resource type: <TYPE>"', flat)
            for rtype in RESOURCE_TYPES:
                offered = f"RESOURCE TYPE: {TYPE_LABELS[rtype]}" in prompt
                self.assertEqual(offered, at_least(rtype, floor) == rtype, (floor, rtype))
        self.assertNotIn("words call for at least", " ".join(build_choice_system_prompt("QBCore").split()))
        self.assertEqual((at_least(DISPLAY_ONLY, UTILITY), at_least(ECONOMIC, UTILITY), at_least(None, JOB_GATED),
                          at_least(UTILITY, None)), (UTILITY, ECONOMIC, JOB_GATED, UTILITY))

    def test_classified_prompts_never_ask_for_the_type_line(self):
        for rtype in RESOURCE_TYPES:
            for nui in (False, True):
                prompt = build_system_prompt(rtype, "QBCore", nui=nui)
                self.assertNotIn("Resource type: <TYPE>", prompt)
                self.assertIn("has already been decided for you", prompt)

    def test_the_type_line_is_read_back(self):
        self.assertEqual(plan_resource_type("Resource type: ECONOMIC\nFramework: QBCore. A shop."), ECONOMIC)
        self.assertEqual(plan_resource_type("**Resource type:** job-gated\nFramework: ESX."), JOB_GATED)
        self.assertEqual(plan_resource_type("\nFramework: QBCore.\nResource type: DISPLAY-ONLY\nA HUD."),
                         DISPLAY_ONLY)
        self.assertEqual(plan_resource_type("Resource type: Display only"), DISPLAY_ONLY)
        self.assertIsNone(plan_resource_type("Framework: QBCore. A shop.\nResource type is up to you."))
        self.assertIsNone(plan_resource_type("Resource type: SHOP\nFramework: QBCore."))
        self.assertIsNone(plan_resource_type(""))
        self.assertIsNone(plan_resource_type(None))
        # Only the head of the plan: a line deep in the body is not the type.
        self.assertIsNone(plan_resource_type("Framework: QBCore.\nA shop.\n- a\n- b\nResource type: UTILITY"))

    def test_the_type_line_is_set_once_at_the_top(self):
        self.assertEqual(with_type_line("Framework: QBCore. A shop.", ECONOMIC),
                         "Resource type: ECONOMIC\nFramework: QBCore. A shop.")
        self.assertEqual(with_type_line("**Resource type:** display only\n\nFramework: QBCore. A shop.", ECONOMIC),
                         "Resource type: ECONOMIC\nFramework: QBCore. A shop.")
        self.assertEqual(with_type_line("Framework: QBCore.\nResource type: UTILITY\nA shop.", ECONOMIC),
                         "Resource type: ECONOMIC\nFramework: QBCore.\nA shop.")

    def test_a_framework_line_run_onto_the_type_line_is_kept(self):
        # The whole head line went, and with it the plan's main paragraph: the
        # paid build was made from the bullets alone.
        plan = ("Resource type: ECONOMIC. Framework: QBCore. Build a corner shop NUI with a cart, a pay button "
                "and 6 items.\n- Items: water, bread")
        self.assertEqual(with_type_line(plan, ECONOMIC),
                         "Resource type: ECONOMIC\nFramework: QBCore. Build a corner shop NUI with a cart, a pay "
                         "button and 6 items.\n- Items: water, bread")
        self.assertEqual(with_type_line("**Resource type:** utility \u2014 **Framework:** ESX. A shop.\n- a", ECONOMIC),
                         "Resource type: ECONOMIC\n**Framework:** ESX. A shop.\n- a")
        # What explains the type is still the type line's.
        self.assertEqual(with_type_line("Resource type: ECONOMIC (the screenshot has a cart)\nFramework: QBCore. A shop.",
                                        ECONOMIC),
                         "Resource type: ECONOMIC\nFramework: QBCore. A shop.")

    def test_the_user_turn_asks_the_planner_to_pick(self):
        msg = build_user_message("make this for my server", "QBCore", None)
        self.assertIn("Framework: QBCore.", msg)
        self.assertIn("not classified", msg)
        self.assertIn('"Resource type:" line', msg)
        self.assertNotIn("already classified", msg)
        self.assertIn("make this for my server", msg)


class PlanSummaryTest(unittest.TestCase):
    """The ScriptForge Plan step shows a short plan the user checks before
    paying: every plan ends with Files / Events / Config options /
    Dependencies lines, before the output-format tail."""

    def test_every_type_asks_for_the_four_summary_lines(self):
        for rtype in RESOURCE_TYPES:
            for nui in (False, True):
                with self.subTest(rtype=rtype, nui=nui):
                    prompt = build_system_prompt(rtype, "QBCore", nui=nui)
                    self.assertIn(SUMMARY_RULES, prompt)
                    for line in ("Files:", "Events:", "Config options:", "Dependencies:"):
                        self.assertIn(f"\n{line}", SUMMARY_RULES)
                    self.assertLess(prompt.index(SUMMARY_RULES), prompt.index("END THE PROMPT WITH"))
                    self.assertTrue(prompt.rstrip().endswith(OUTPUT_FORMAT_RULES))

    def test_summary_comes_after_the_look_and_feel_rules(self):
        prompt = build_system_prompt(DISPLAY_ONLY, "ESX", nui=True)
        self.assertLess(prompt.index('"Look & feel:"'), prompt.index(SUMMARY_RULES))


if __name__ == "__main__":
    unittest.main(verbosity=2)
