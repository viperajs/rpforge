"""Size quotes and per-generation margin, through the app (2026-12-07): a fix
and a build sent with screenshots priced by their size before any hold, the
quote's budget on the run, what each generation's row says it brought in and
cost — by the payment its credits came from, and for a failed run — and the
admin views of it. The pure half is tests/test_size_quote.py; a conversion's
quote is in tests/test_convert_parts.py.

Every model call is a fake and count_tokens is not reached (no API key): the
quotes here are the byte estimate the server falls back to.

Run: cd backend && python3 tests/test_quote_margin.py
"""
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-unit-tests-only-0123456789abcdef")
os.environ.setdefault("RPFORGE_ENV", "development")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, inspect, text  # noqa: E402

import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import credits_v2  # noqa: E402
import main  # noqa: E402
import model_tiers  # noqa: E402
import pricing  # noqa: E402
import rate_limit  # noqa: E402
import size_quote  # noqa: E402
import test_fix_chat as tf  # noqa: E402  (its endpoint base and fakes; importing it runs none of its tests here)
import test_image_upload as ti  # noqa: E402
from test_image_upload import parse_events  # noqa: E402
from admin_session import trust_admin_session  # noqa: E402
from auth import get_current_user  # noqa: E402
from models import Generation, Purchase, User, _migrate_generation_margin, get_db  # noqa: E402
from subscriptions import SubHold  # noqa: E402
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

RATE = admin_metrics.USD_TO_EUR
FLOOR = pricing.CREDIT_FLOOR_EUR
SONNET = model_tiers.tier_model("standard")
PLUS = model_tiers.tier_model("plus")


def kit(base):
    """`base`'s set-up and helpers without its tests (a subclass would run them again)."""
    return type(f"{base.__name__}Kit", (base,), {name: None for name in dir(base) if name.startswith("test")})


def v1(test):
    """Size quotes are the pricing until credits v2 is live."""
    patcher = mock.patch.object(credits_v2, "live", return_value=False)
    patcher.start()
    test.addCleanup(patcher.stop)


class FixQuoteTest(kit(tf.FixEndpointBase)):
    """A fix is priced by its size: never under its bracket, above it only
    after the price was shown."""

    def setUp(self):
        super().setUp()
        v1(self)
        user = self.user()
        user.credits = 20
        self.db.commit()
        rate_limit.quote_user_limiter.reset()

    def big(self, **over):
        """A fix whose request count_tokens puts at 30,000 tokens — dense code
        near the top of Standard's first bracket."""
        async def counted(model, system, messages):
            return 4_000, 30_000, True
        patcher = mock.patch.object(main, "quote_tokens", counted)
        patcher.start()
        self.addCleanup(patcher.stop)
        return self.body(**over)

    def quote(self, body):
        r = self.client.post("/chat/quote", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def post(self, body, client=None):
        with mock.patch.object(ai_generator, "_get_anthropic_client",
                               return_value=client or tf.FakeClient(tf.response(tf.GOOD_ANSWER))):
            return self.client.post(f"/chat/conversations/{self.cid}/message", json=body)

    def test_a_small_fix_is_its_bracket_price_with_no_extra_step(self):
        answer = self.quote(self.body())
        quote = answer["quote"]
        self.assertEqual((quote["flow"], quote["tier"], quote["credits"], quote["min_credits"], quote["needs_confirm"]),
                         ("fix", "standard", 1, 1, False))
        self.assertEqual(quote["files"], len(self.body()["files"]))
        self.assertGreater(quote["lines"], 0)
        self.assertIsNone(answer["parts"])
        r = self.post(self.body(expected_credits=1))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.user().credits, 19)
        gen = self.db.query(Generation).filter(Generation.type == "fix").one()
        self.assertEqual((gen.flow, gen.tier, gen.credits_charged), ("fix", "standard", 1))
        self.assertGreater(gen.est_cost_eur, 0)
        self.assertLessEqual(gen.est_cost_eur, FLOOR * (1 - pricing.QUOTE_TARGET_MARGIN))

    def test_a_big_fix_is_quoted_above_its_bracket_and_shown_first(self):
        body = self.big()
        code = sum(len(f["content"].encode()) for f in body["files"])
        self.assertEqual(model_tiers.fix_credits("standard", code), 1)        # today's price: its bracket
        quote = self.quote(body)["quote"]
        self.assertGreater(quote["credits"], 1)
        self.assertEqual((quote["min_credits"], quote["needs_confirm"]), (1, True))
        r = self.post(self.big(expected_credits=1))
        detail = r.json()["detail"]
        self.assertEqual((r.status_code, detail["error"], detail["credits"]), (409, "quote_confirm", quote["credits"]))
        self.assertEqual(detail["quote"], quote)
        self.assertIn(f"{quote['files']} files", detail["message"])
        self.assertIn(f"{quote['credits']} credits", detail["message"])
        self.assertEqual(self.user().credits, 20)
        self.assertEqual(self.db.query(Generation).count(), 0)
        self.assertEqual(self.messages(), [])                 # a refused turn leaves the thread untouched
        self.assertTrue(quote["exact"])

    def test_confirmed_it_runs_at_the_quote_under_the_quotes_budget(self):
        price = self.quote(self.big())["quote"]["credits"]
        seen = {}
        real = main.stream_fix_script

        def spy(*args, **kwargs):
            seen.update(kwargs)
            return real(*args, **kwargs)

        with mock.patch.object(main, "stream_fix_script", spy):
            r = self.post(self.big(expected_credits=price, confirm_quote=True))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(tf.parse_sse(r.text)[-1]["type"], "done")
        self.assertEqual(self.user().credits, 20 - price)
        gen = self.db.query(Generation).filter(Generation.type == "fix").one()
        self.assertEqual(gen.credits_charged, price)
        self.assertEqual(price, pricing.quote_credits(gen.est_cost_eur, 1))
        cap = seen["cap_usd"] * RATE
        self.assertAlmostEqual(cap, min(price * FLOOR, max(gen.est_cost_eur * pricing.QUOTE_BUDGET_FACTOR, FLOOR)),
                               places=4)
        self.assertLessEqual(cap, price * FLOOR + 1e-9)

    def test_another_price_than_the_quote_is_refused(self):
        price = self.quote(self.big())["quote"]["credits"]
        r = self.post(self.big(expected_credits=price + 1, confirm_quote=True))
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "price_changed"))
        self.assertEqual(self.user().credits, 20)

    def test_a_failed_fix_is_free_and_its_cost_is_the_loss(self):
        price = self.quote(self.big())["quote"]["credits"]
        nothing = tf.FakeClient(tf.response("WHAT WAS WRONG\nNothing.\n\nWHAT I CHANGED\nNothing.\n",
                                            input_tokens=20_000, output_tokens=1_000))
        r = self.post(self.big(expected_credits=price, confirm_quote=True), client=nothing)
        self.assertEqual(tf.parse_sse(r.text)[-1]["type"], "error")
        self.assertEqual(self.user().credits, 20)                          # refunded, as before
        gen = self.db.query(Generation).filter(Generation.type == "fix").one()
        self.assertEqual((gen.credits_charged, gen.revenue_eur), (0, 0.0))
        self.assertGreater(gen.actual_cost_eur, 0)
        self.assertAlmostEqual(gen.margin_eur, -gen.actual_cost_eur, places=6)
        self.assertIsNone(gen.margin_pct)
        self.assertGreater(gen.est_cost_eur, 0)

    def test_the_quote_endpoint_charges_nothing_and_calls_no_model(self):
        client = mock.Mock()
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=client):
            self.quote(self.big())
        self.assertEqual([c[0] for c in client.method_calls if "count_tokens" not in c[0]], [])
        self.assertEqual(self.user().credits, 20)
        self.assertEqual(self.db.query(Generation).count(), 0)
        self.assertEqual(self.db.query(main.credit_holds.CreditHold).count(), 0)

    def test_a_quote_is_for_a_conversion_or_a_fix(self):
        for action in ("build", "plan"):
            r = self.client.post("/chat/quote", json={"action": action, "framework": "QBCore", "model": "standard",
                                                      "text": "a shop"})
            self.assertEqual(r.status_code, 400, action)
        r = self.client.post("/chat/quote", json=self.body(model="advanced"))
        self.assertEqual(r.status_code, 400)                               # retired: nothing new runs on it
        self.assertEqual(r.json()["detail"]["error"], "tier_retired")

    def test_what_the_turn_refuses_the_quote_refuses(self):
        escrow = self.body(files=[{"name": "a/fxmanifest.lua", "content": "fx_version 'cerulean'"},
                                  {"name": "a/server.lua", "content": "FXAP\x00\x01"}])
        r = self.client.post("/chat/quote", json=escrow)
        self.assertIn(r.status_code, (400, 422))
        self.assertIn("Asset Escrow", json.dumps(r.json()))

    def test_the_quote_has_its_own_rate_limit(self):
        with mock.patch.object(rate_limit.quote_user_limiter, "limit", 2):
            self.assertEqual(self.client.post("/chat/quote", json=self.body()).status_code, 200)
            self.assertEqual(self.client.post("/chat/quote", json=self.body()).status_code, 200)
            self.assertEqual(self.client.post("/chat/quote", json=self.body()).status_code, 429)
        self.assertEqual(self.user().credits, 20)

    def test_on_credits_v2_there_is_no_size_quote(self):
        with mock.patch.object(main, "_size_quotes_on", return_value=False):
            self.assertEqual(self.client.post("/chat/quote", json=self.body()).json(), {"quote": None, "parts": None})
            r = self.post(self.body(expected_credits=1))          # the bracket price, as before
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIsNone(self.db.query(Generation).filter(Generation.type == "fix").one().est_cost_eur)

    def test_an_estimated_quote_says_so(self):
        # No API key here: the request is estimated from its bytes.
        self.assertFalse(self.quote(self.body())["quote"]["exact"])


class ScreenshotQuoteTest(kit(ti.ChatTurnTest)):
    """A build sent with screenshots: its tier's price for what a small
    request asks for, a quote to confirm for a big one."""

    BIG = ("A shop UI like this one with: a category sidebar, a search box, item cards, a cart, quantity steppers, "
           "a cash and bank switch, a stock badge on every card, a discount code field, and a receipt screen.")

    def setUp(self):
        super().setUp()
        v1(self)
        user = self.db.get(User, self.user_id)
        user.credits = 20
        self.db.commit()
        self.caps = []

        async def build(description, framework, features="", model=None, images=None, own_words="", plan_edits=(),
                        cap_usd=None):
            self.caps.append(cap_usd)
            yield "done", {"title": "Shop", "framework": framework, "model": model,
                           "usage": {"input_tokens": 9_000, "output_tokens": 12_000},
                           "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
                                     {"name": "client.lua", "language": "lua", "content": "print(1)"}]}

        self.turns.build = build

    def credits(self):
        return self.db.get(User, self.user_id).credits

    def test_a_small_one_is_the_tiers_price_with_no_extra_step(self):
        image_id = self.upload().json()["id"]
        r = self.send(action="build", text="A shop UI: browse items and buy them with cash", image_ids=[image_id],
                      expected_credits=1)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.credits(), 19)
        gen = self.db.query(Generation).one()
        self.assertEqual((gen.flow, gen.tier, gen.credits_charged, gen.image_count), ("screenshot", "standard", 1, 1))
        self.assertGreater(gen.est_cost_eur, 0)
        self.assertAlmostEqual(self.caps[0] * RATE, FLOOR, places=4)        # the tier's own budget

    def test_a_big_one_is_quoted_first_and_runs_confirmed(self):
        image_id = self.upload().json()["id"]
        r = self.send(action="build", text=self.BIG, image_ids=[image_id], expected_credits=1)
        self.assertEqual(r.status_code, 409, r.text)
        detail = r.json()["detail"]
        self.assertEqual(detail["error"], "quote_confirm")
        quote = detail["quote"]
        self.assertEqual((quote["flow"], quote["files"], quote["lines"], quote["min_credits"]), ("screenshot", 1, 0, 1))
        self.assertGreater(quote["credits"], 1)
        self.assertIn(f"1 screenshot · {quote['credits']} credits", detail["message"])
        self.assertEqual(self.credits(), 20)
        self.assertEqual(self.caps, [])
        # The refused turn left the screenshot free for the confirmed one.
        r = self.send(action="build", text=self.BIG, image_ids=[image_id], expected_credits=quote["credits"],
                      confirm_quote=True)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.credits(), 20 - quote["credits"])
        gen = self.db.query(Generation).one()
        self.assertEqual(gen.credits_charged, quote["credits"])
        self.assertLessEqual(self.caps[0] * RATE, quote["credits"] * FLOOR + 1e-9)
        self.assertGreater(self.caps[0] * RATE, FLOOR)

    def quoted(self, image_id, text=None):
        r = self.send(action="build", text=text or self.BIG, image_ids=[image_id], expected_credits=1)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "quote_confirm"), r.text)
        return r.json()["detail"]["quote"]["credits"]

    def test_a_parts_or_core_flag_on_a_build_that_fits_is_still_quoted(self):
        """Audit 2026-12-09 (M1): `confirm_large` and `core` are what the page
        sends for a build too big for one generation. On one that fits they
        had skipped the quote: the build ran at the tier's flat price and budget."""
        for flag in ({"confirm_large": True}, {"core": True}, {"confirm_large": True, "core": True}):
            with self.subTest(**flag):
                self.cid = self.client.post("/chat/conversations", json={}).json()["id"]
                image_id = self.upload().json()["id"]
                quote = self.quoted(image_id)
                r = self.send(action="build", text=self.BIG, image_ids=[image_id], expected_credits=1, **flag)
                self.assertEqual(r.status_code, 409, r.text)
                detail = r.json()["detail"]
                self.assertEqual((detail["error"], detail["credits"]), ("quote_confirm", quote))
                self.assertEqual(self.credits(), 20)
                self.assertEqual(self.caps, [])
                self.assertEqual(self.db.query(main.CreditHold).count(), 0)        # nothing held

    def test_a_confirmed_quote_runs_at_its_price_whatever_flags_ride_along(self):
        """confirm_large's own price check is for a build without a quote: an
        honest client confirming the quote is never told the price changed."""
        for flag in ({}, {"confirm_large": True}, {"core": True}):
            with self.subTest(**flag):
                self.cid = self.client.post("/chat/conversations", json={}).json()["id"]
                before = self.credits()
                image_id = self.upload().json()["id"]
                quote = self.quoted(image_id)
                self.caps.clear()
                r = self.send(action="build", text=self.BIG, image_ids=[image_id], expected_credits=quote,
                              confirm_quote=True, **flag)
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(parse_events(r.text)[-1]["type"], "done", r.text[-400:])
                self.assertEqual(self.credits(), before - quote)
                gen = self.db.query(Generation).order_by(Generation.id.desc()).first()
                self.assertEqual((gen.flow, gen.credits_charged), ("screenshot", quote))
                self.assertLessEqual(self.caps[0] * RATE, quote * FLOOR + 1e-9)    # the quote's budget
                self.assertGreater(self.caps[0] * RATE, FLOOR)

    def test_a_screenshot_build_too_big_for_one_generation_keeps_its_parts_price(self):
        text = "A shop UI like this one with: " + ", ".join(f"panel {i}" for i in range(1, 41)) + "."
        image_id = self.upload().json()["id"]
        r = self.send(action="build", text=text, image_ids=[image_id], expected_credits=1)
        detail = r.json()["detail"]
        self.assertEqual((r.status_code, detail["error"]), (409, "too_large_to_build"), r.text)
        price = detail["offer"]["parts"]["credits"]
        self.assertGreater(price, 1)
        calls = []

        async def parts(description, framework, *, model=None, credits=None, files=None, **kwargs):
            calls.append(credits)
            yield "committed", None
            yield "done", {"title": "Shop", "framework": framework, "model": model, "parts": 2, "left_out": "",
                           "usage": {"input_tokens": 9_000, "output_tokens": 12_000},
                           "files": [{"name": "fxmanifest.lua", "language": "lua", "content": "game 'gta5'"},
                                     {"name": "client.lua", "language": "lua", "content": "print(1)"}]}

        with mock.patch.object(main, "stream_build_in_parts", parts):
            r = self.send(action="build", text=text, image_ids=[image_id], expected_credits=price, confirm_large=True)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(parse_events(r.text)[-1]["type"], "done", r.text[-400:])
        self.assertEqual((calls, self.credits()), ([price], 20 - price))
        self.assertEqual(self.caps, [])                                            # never as one generation

    def test_the_same_words_without_a_screenshot_keep_the_generate_price(self):
        # Generate from a prompt is not priced by size.
        r = self.send(action="build", text=self.BIG, expected_credits=1)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.credits(), 19)
        gen = self.db.query(Generation).one()
        self.assertEqual((gen.flow, gen.est_cost_eur), ("generate", None))
        self.assertIsNone(self.caps[0])


def make_user(db, **kw):
    user = User(email=kw.pop("email", "buyer@test.io"), password_hash="x", credits=kw.pop("credits", 100),
                email_verified=True, **kw)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def bought(db, user, pack, amount, granted, at=None, status="paid"):
    db.add(Purchase(id=f"p{db.query(Purchase).count() + 1}", user_id=user.id, pack=pack, credits_purchased=granted,
                    amount=amount, currency="eur", payment_status=status, credits_granted=granted,
                    created_at=at or datetime.utcnow()))
    db.commit()


USAGE = {"input_tokens": 20_000, "output_tokens": 30_000}      # Pro: $0.34 → €0.292


class RevenueTest(unittest.TestCase):
    """revenue = credits charged × what a credit of the buyer's own pack or
    plan nets; margin = revenue − the run's real cost."""

    def setUp(self):
        self.db = tf.make_session()
        self.user = make_user(self.db)
        self.cost = round(model_tiers.usage_cost_usd(PLUS, USAGE) * RATE, 6)

    def save(self, trial=False, credits=4, output={"files": []}, usage=USAGE, gen_type="convert", **kw):
        return main._save_generation(self.db, self.user, gen_type, {}, output, credits_cost=credits, model=PLUS,
                                     usage=usage, trial=trial, **kw)

    def test_pack_credits_at_what_the_buyers_packs_netted(self):
        bought(self.db, self.user, "starter", 499, 10)
        bought(self.db, self.user, "builder", 1999, 53)             # with the new-buyer bonus
        gen = self.save()
        rate = (pricing.net_cents(499) + pricing.net_cents(1999)) / 100 / 63
        self.assertEqual(gen.revenue_source, "pack")
        self.assertAlmostEqual(gen.net_per_credit_eur, rate, places=5)
        self.assertAlmostEqual(gen.revenue_eur, 4 * rate, places=4)
        self.assertAlmostEqual(gen.actual_cost_eur, self.cost, places=6)
        self.assertAlmostEqual(gen.margin_eur, 4 * rate - self.cost, places=4)
        self.assertAlmostEqual(gen.margin_pct, (4 * rate - self.cost) / (4 * rate) * 100, places=1)
        self.assertEqual((gen.flow, gen.tier, gen.input_tokens), ("convert", "plus", 20_000))

    def test_plan_credits_at_what_the_last_paid_month_netted(self):
        bought(self.db, self.user, "builder", 1999, 50)
        bought(self.db, self.user, "subscription", 3200, 100, at=datetime.utcnow() - timedelta(days=31))
        bought(self.db, self.user, "subscription", 6400, 200)
        gen = self.save(trial=SubHold(carry=1, fresh=3, paid=0))
        self.assertEqual(gen.revenue_source, "subscription")
        self.assertAlmostEqual(gen.net_per_credit_eur, pricing.net_cents(6400) / 100 / 200, places=5)

    def test_a_hold_across_plan_and_pack_credits_is_weighted(self):
        bought(self.db, self.user, "builder", 1999, 50)
        bought(self.db, self.user, "subscription", 6400, 200)
        gen = self.save(trial=SubHold(carry=0, fresh=1, paid=3))
        pack, plan = pricing.net_cents(1999) / 100 / 50, pricing.net_cents(6400) / 100 / 200
        self.assertEqual(gen.revenue_source, "mixed")
        self.assertAlmostEqual(gen.net_per_credit_eur, (plan + 3 * pack) / 4, places=5)

    def test_credits_nobody_is_known_to_have_paid_for_count_at_the_floor(self):
        gen = self.save()                                    # no purchase: the signup credit, an admin grant
        self.assertEqual((gen.revenue_source, gen.net_per_credit_eur), ("floor", FLOOR))
        self.assertAlmostEqual(gen.revenue_eur, 4 * FLOOR, places=6)
        bought(self.db, self.user, "builder", 1999, 50)
        trial = self.save(trial=True, credits=1)             # the tester trial, whatever was bought
        self.assertEqual((trial.revenue_source, trial.net_per_credit_eur), ("floor", FLOOR))
        unpaid = make_user(self.db, email="pending@test.io")
        bought(self.db, unpaid, "builder", 1999, 50, status="pending")
        self.user = unpaid
        self.assertEqual(self.save().revenue_source, "floor")

    def test_a_failed_run_brings_in_nothing_and_its_cost_is_the_loss(self):
        bought(self.db, self.user, "builder", 1999, 50)
        before = self.db.get(User, self.user.id).credits
        gen = self.save(output=None, failure="truncated: cut off")
        self.assertEqual(self.db.get(User, self.user.id).credits, before + 4)      # refunded, as before
        self.assertEqual((gen.credits_charged, gen.revenue_eur), (0, 0.0))
        self.assertAlmostEqual(gen.actual_cost_eur, self.cost, places=6)
        self.assertAlmostEqual(gen.margin_eur, -self.cost, places=6)
        self.assertIsNone(gen.margin_pct)

    def test_the_estimate_is_kept_beside_the_real_figures(self):
        quote = size_quote.make("convert", "advanced", 35_000, 20_000, RATE, files=12, lines=900)
        gen = self.save(estimate=quote.record())
        self.assertEqual((gen.est_input_tokens, gen.est_content_tokens, gen.est_output_tokens),
                         (quote.input_tokens, quote.content_tokens, quote.output_tokens))
        self.assertEqual(gen.est_cost_eur, quote.est_cost_eur)

    def test_a_run_with_no_usage_still_has_a_row(self):
        gen = self.save(usage=None)
        self.assertEqual(gen.actual_cost_eur, 0.0)
        self.assertAlmostEqual(gen.margin_eur, 4 * FLOOR, places=6)

    def test_stamping_never_breaks_the_save(self):
        with mock.patch.object(main, "_net_per_credit", side_effect=RuntimeError("boom")):
            gen = self.save()
        self.assertEqual(gen.credits_charged, 4)             # the generation is recorded all the same
        self.assertIsNone(gen.margin_eur)


class AdminViewsTest(unittest.TestCase):
    def setUp(self):
        self.db = tf.make_session()
        self.admin = make_user(self.db, email="admin@test.io", is_admin=True)
        self.buyer = make_user(self.db, email="buyer@test.io")
        bought(self.db, self.buyer, "builder", 1999, 50)
        self.rate = pricing.net_cents(1999) / 100 / 50

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.admin
        trust_admin_session(main)
        rate_limit.api_limiter.reset()
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def run_(self, flow="convert", credits=4, out=30_000, failed=False, est=True, content=20_000, days_ago=0,
             model=PLUS):
        tier = model_tiers.tier_for_model(model)
        estimate = size_quote.make(flow, tier, 35_000, content, RATE).record() if est else None
        gen = main._save_generation(
            self.db, self.buyer, "convert" if flow == "convert" else "fix", {}, None if failed else {"files": []},
            credits_cost=credits, model=model, usage={"input_tokens": 55_000, "output_tokens": out},
            estimate=estimate, failure="truncated: cut off" if failed else None)
        if days_ago:
            gen.created_at = datetime.utcnow() - timedelta(days=days_ago)
            self.db.commit()
        return gen

    def test_generations_carry_credits_cost_and_margin(self):
        ok = self.run_()
        bad = self.run_(failed=True)
        rows = {r["id"]: r for r in self.client.get("/admin/generations").json()["items"]}
        row = rows[ok.id]
        self.assertEqual(row["credits_charged"], 4)
        self.assertAlmostEqual(row["api_cost_eur"], ok.actual_cost_eur, places=3)
        self.assertAlmostEqual(row["margin_eur"], 4 * self.rate - ok.actual_cost_eur, places=3)
        self.assertEqual(row["revenue_source"], "pack")
        self.assertAlmostEqual(row["net_per_credit_eur"], self.rate, places=4)
        self.assertGreater(row["est_cost_eur"], 0)
        self.assertEqual(row["flow"], "convert")
        failed = rows[bad.id]
        self.assertEqual((failed["credits_charged"], failed["revenue_eur"], failed["margin_pct"]), (0, 0.0, None))
        self.assertLess(failed["margin_eur"], 0)

    def test_a_row_from_before_has_no_margin(self):
        old = Generation(user_id=self.buyer.id, type="convert", input_params="{}", output='{"files": []}',
                         model=PLUS, token_usage='{"output_tokens": 100}', credits_charged=4)
        self.db.add(old)
        self.db.commit()
        row = next(r for r in self.client.get("/admin/generations").json()["items"] if r["id"] == old.id)
        self.assertEqual((row["margin_eur"], row["margin_pct"], row["est_cost_eur"]), (None, None, None))
        self.assertEqual(self.client.get("/admin/costs").json()["margins"]["rows"], [])

    def test_costs_per_flow_and_tier(self):
        self.run_(out=20_000)
        self.run_(out=40_000)
        worst = self.run_(failed=True, out=60_000)
        self.run_(flow="fix", credits=1, out=2_000, model=SONNET)
        self.run_(days_ago=10)
        answer = self.client.get("/admin/costs", params={"days": 7}).json()
        margins = answer["margins"]
        self.assertEqual((margins["days"], margins["credit_floor_eur"], margins["target_margin"]), (7, FLOOR, 0.4))
        rows = {(r["flow"], r["tier"]): r for r in margins["rows"]}
        self.assertEqual(set(rows), {("convert", "plus"), ("fix", "standard")})
        convert = rows[("convert", "plus")]
        self.assertEqual((convert["runs"], convert["delivered"], convert["failed"], convert["credits_charged"]),
                         (3, 2, 1, 8))
        self.assertAlmostEqual(convert["revenue_eur"], 8 * self.rate, places=3)
        self.assertEqual(convert["worst_id"], worst.id)
        self.assertLess(convert["worst_margin_eur"], 0)
        self.assertGreater(convert["failed_cost_eur"], 0)
        self.assertEqual(convert["quoted_runs"], 2)
        self.assertGreater(convert["accuracy_p90"], convert["accuracy_avg"] - 1e-9)
        self.assertEqual(convert["tier_label"], model_tiers.TIERS["plus"]["label"])
        # Thirty days take the older run in.
        month = self.client.get("/admin/costs", params={"days": 30}).json()["margins"]
        self.assertEqual({(r["flow"], r["tier"]): r["runs"] for r in month["rows"]}[("convert", "plus")], 4)
        self.assertEqual(self.client.get("/admin/costs").json()["margins"]["days"], 30)
        self.assertEqual(self.client.get("/admin/costs", params={"days": 0}).status_code, 422)

    def test_a_suggested_output_ratio_is_shown_and_never_applied(self):
        before = dict(pricing.OUTPUT_RATIO)
        for _ in range(9):
            self.run_(out=30_000)
        ratios = {r["flow"]: r for r in self.client.get("/admin/costs").json()["output_ratios"]}
        self.assertEqual(set(ratios), set(pricing.OUTPUT_RATIO))
        self.assertEqual((ratios["convert"]["configured"], ratios["convert"]["runs"], ratios["convert"]["suggested"]),
                         (1.15, 9, None))                                   # under ten runs: no suggestion
        self.run_(out=30_000)
        self.run_(failed=True, out=90_000)                                  # failed runs are not counted
        convert = {r["flow"]: r for r in self.client.get("/admin/costs").json()["output_ratios"]}["convert"]
        self.assertEqual((convert["runs"], convert["suggested"], convert["min_runs"], convert["last_runs"]),
                         (10, 1.5, 10, 30))                                 # 30,000 written for 20,000 read
        self.assertEqual(ratios["fix"]["suggested"], None)
        self.assertEqual(pricing.OUTPUT_RATIO, before)

    def test_the_views_are_the_admins(self):
        main.app.dependency_overrides[get_current_user] = lambda: self.buyer
        self.assertEqual(self.client.get("/admin/costs").status_code, 403)


class MigrationTest(unittest.TestCase):
    def test_the_columns_are_added_to_an_old_table_once(self):
        engine = create_engine("sqlite://")
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE generations (id INTEGER PRIMARY KEY, user_id INTEGER, type VARCHAR, "
                              "credits_charged INTEGER)"))
            conn.execute(text("INSERT INTO generations (id, user_id, type, credits_charged) VALUES (1, 1, 'convert', 4)"))
        _migrate_generation_margin(engine)
        _migrate_generation_margin(engine)                                   # safe to run again
        columns = {c["name"] for c in inspect(engine).get_columns("generations")}
        self.assertLessEqual({"flow", "tier", "input_tokens", "est_input_tokens", "est_content_tokens",
                              "est_output_tokens", "est_cost_eur", "actual_cost_eur", "net_per_credit_eur",
                              "revenue_source", "revenue_eur", "margin_eur", "margin_pct"}, columns)
        with engine.connect() as conn:
            row = conn.execute(text("SELECT credits_charged, margin_eur, est_cost_eur FROM generations")).one()
        self.assertEqual(tuple(row), (4, None, None))

    def test_no_table_no_migration(self):
        _migrate_generation_margin(create_engine("sqlite://"))

    def test_the_model_has_every_migrated_column(self):
        import models
        for name, _ in models._GENERATION_MARGIN_COLUMNS:
            self.assertTrue(hasattr(Generation, name), name)


if __name__ == "__main__":
    unittest.main()
