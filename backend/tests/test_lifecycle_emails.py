"""Automatic account emails (2026-10-25, lifecycle_emails.py): who is due
which email and when, once per key, the 72 h gap (lead emails included), a
failed send given back, what the emails say, unsubscribing (link, one-click,
the Account switch, both ways with the lead emails, the Resend contact), the
preview tool and the Privacy Policy. No test sends an email: the sender is
faked.

Run directly:  python3 tests/test_lifecycle_emails.py
"""
import asyncio
import importlib.util
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

import feedback_store
import leads
import lifecycle_emails as le
from lifecycle_emails import Due
import main
import model_tiers
import models
import pricing
import rate_limit
import resend_contacts
import subscriptions
from models import (Generation, Lead, ProductSurvey, Purchase, SiteSession, Subscription, User, UserEmail,
                    get_db)
from test_credits import make_session, make_user
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

T0 = datetime(2026, 11, 2, 9, 0, 0)
D, H, M = timedelta(days=1), timedelta(hours=1), timedelta(minutes=1)
FRONT, BACK = "https://www.rpforge.co", "https://api.rpforge.co"


class EmailBase(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        self.sent = []
        self.deliver = True
        self._visits = 0

        async def fake_send(to, subject, text, unsubscribe_url, one_click_url):
            self.sent.append({"to": to, "subject": subject, "text": text,
                              "unsubscribe": unsubscribe_url, "one_click": one_click_url})
            return self.deliver

        self.send = fake_send
        env = patch.dict(os.environ, {"APP_FRONTEND_URL": FRONT, "APP_BASE_URL": BACK,
                                      "LEGAL_OPERATOR": "", "LEGAL_ADDRESS": ""})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    # ─── the world a test sets up ───
    def user(self, email="u@test.io", credits=0, created=T0 - 30 * D, **kw):
        kw.setdefault("email_verified", True)
        return make_user(self.db, credits=credits, email=email, created_at=created, **kw).id

    def set(self, uid, **values):
        self.db.query(User).filter(User.id == uid).update(
            {getattr(User, k): v for k, v in values.items()}, synchronize_session=False)
        self.db.commit()

    def script(self, uid, at, charged=1, output="{}", type_="script"):
        self.db.add(Generation(user_id=uid, type=type_, input_params="{}", output=output,
                               credits_charged=charged, created_at=at))
        self.db.commit()

    def purchase(self, uid, at):
        self.db.add(Purchase(id=f"p{uid}-{int(at.timestamp())}", user_id=uid, pack="starter",
                             credits_purchased=10, amount=499, currency="eur", payment_status="paid",
                             purchased_at=at, created_at=at, credits_granted=10))
        self.db.commit()

    def plan(self, uid, status="active", cancelling=False):
        self.db.add(Subscription(id=f"sub{uid}", user_id=uid, status=status, credits_per_month=20,
                                 amount_cents=700, currency="eur", allowed_plans="[[20, 700]]",
                                 cancel_at_period_end=cancelling, created_at=T0, updated_at=T0))
        self.db.commit()

    def visit(self, uid, at):
        self._visits += 1
        self.db.add(SiteSession(id=f"visit-{uid}-{self._visits:08d}", user_id=uid, started_at=at, last_seen_at=at))
        self.db.commit()

    def mailed(self, uid, kind, at, key="k"):
        self.db.add(UserEmail(user_id=uid, kind=kind, key=key, sent_at=at))
        self.db.commit()

    def surveyed(self, uid):
        self.db.add(ProductSurvey(user_id=uid, token_hash=f"h{uid}", sent_by=1, sent_at=T0 - 90 * D))
        self.db.commit()

    def lead(self, email, status):
        c = leads.capture(self.db, email, status != "no_consent", "/", T0)
        self.db.query(Lead).filter(Lead.id == c.lead.id).update({Lead.status: status}, synchronize_session=False)
        self.db.commit()
        return c.lead.id

    def get(self, model, ident):
        self.db.expire_all()
        return self.db.get(model, ident)

    # ─── the job ───
    def due(self, now):
        self.db.expire_all()
        return [(d.user_id, d.kind) for d in le.due(self.db, now)]

    def run_job(self, now):
        return asyncio.run(le.run_due(self.db, now, main._lead_facts(), FRONT, BACK, self.send, spacing=0))


# ─── Storage, tokens, opting out ──────────────────────────────────────────────

class MigrationTest(unittest.TestCase):
    def test_adds_the_opt_out_column_once(self):
        engine = create_engine("sqlite://", poolclass=StaticPool)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
        models._migrate_lifecycle_emails(engine)
        models._migrate_lifecycle_emails(engine)
        self.assertIn("email_opt_out_at", [c["name"] for c in inspect(engine).get_columns("users")])

    def test_carries_earlier_lead_unsubscribes_into_the_opt_out(self):
        """An address that unsubscribed from the lead emails before the column
        existed starts opted out; nobody else does. Plain SQL both databases run."""
        engine = create_engine("sqlite://", poolclass=StaticPool)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
            conn.execute(text("CREATE TABLE leads (id INTEGER PRIMARY KEY, email VARCHAR UNIQUE, status VARCHAR, "
                              "unsubscribed_at TIMESTAMP, updated_at TIMESTAMP)"))
            conn.execute(text("INSERT INTO users (id, email) VALUES (1, 'Gone@Test.io'), (2, 'sub@test.io'), "
                              "(3, 'nolead@test.io'), (4, 'old@test.io')"))
            conn.execute(text(
                "INSERT INTO leads (email, status, unsubscribed_at, updated_at) VALUES "
                "('gone@test.io', 'unsubscribed', '2026-10-20 08:00:00', '2026-10-21 09:00:00'), "
                "('sub@test.io', 'subscribed', NULL, '2026-10-20 08:00:00'), "
                "('old@test.io', 'unsubscribed', NULL, '2026-10-19 07:00:00')"))

        def opted_out():
            with engine.connect() as conn:
                return dict(conn.execute(text("SELECT id, email_opt_out_at FROM users ORDER BY id")).all())
        models._migrate_lifecycle_emails(engine)
        expected = {1: "2026-10-20 08:00:00", 2: None, 3: None, 4: "2026-10-19 07:00:00"}
        self.assertEqual(opted_out(), expected)
        models._migrate_lifecycle_emails(engine)
        self.assertEqual(opted_out(), expected, "a second run changes nothing")

    def test_no_leads_table_yet(self):
        engine = create_engine("sqlite://", poolclass=StaticPool)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
            conn.execute(text("INSERT INTO users (id, email) VALUES (1, 'a@test.io')"))
        models._migrate_lifecycle_emails(engine)
        with engine.connect() as conn:
            self.assertIsNone(conn.execute(text("SELECT email_opt_out_at FROM users")).scalar())


class TokenTest(EmailBase):
    def test_the_link_names_its_user_and_nothing_else(self):
        uid = self.user()
        token = le.make_token(self.get(User, uid))
        self.assertEqual(le.user_for_token(self.db, token).id, uid)
        head, mac = token.split(".")
        for bad in (f"{uid}.{'A' * 32}", f"{uid + 1}.{mac}", mac, "", f"{uid}.", f"x.{mac}", f"{'9' * 13}.{mac}"):
            self.assertIsNone(le.user_for_token(self.db, bad), bad)

    def test_a_lead_link_is_not_an_account_link(self):
        uid = self.user()
        lead = leads.capture(self.db, "u@test.io", True, "/", T0).lead
        self.assertEqual(lead.id, uid, "same id, different purpose")
        self.assertIsNone(le.user_for_token(self.db, leads.make_token("unsubscribe", lead)))

    def test_off_unless_enabled(self):
        for value, on in (("", False), ("0", False), ("1", True), ("yes", True)):
            with patch.dict(os.environ, {"LIFECYCLE_EMAILS_ENABLED": value}):
                self.assertEqual(le.enabled(), on, value)


class OptOutTest(EmailBase):
    def test_stops_the_account_emails_and_the_lead_emails(self):
        uid = self.user()
        lead_id = self.lead("u@test.io", "subscribed")
        self.assertEqual(le.opt_out(self.db, uid, T0), "u@test.io")
        self.assertEqual(self.get(User, uid).email_opt_out_at, T0)
        self.assertEqual(self.get(Lead, lead_id).status, "unsubscribed")
        le.opt_out(self.db, uid, T0 + H)
        self.assertEqual(self.get(User, uid).email_opt_out_at, T0, "the first date stays")

    def test_a_lead_that_never_consented_is_left_to_its_retention(self):
        uid = self.user()
        lead_id = self.lead("u@test.io", "no_consent")
        le.opt_out(self.db, uid, T0)
        self.assertEqual(self.get(Lead, lead_id).status, "no_consent")

    def test_a_lead_unsubscribe_stops_the_account_emails_too(self):
        uid = self.user()
        lead = leads.capture(self.db, "u@test.io", True, "/", T0).lead
        self.assertTrue(leads.unsubscribe(self.db, leads.make_token("unsubscribe", lead), T0 + H))
        self.assertEqual(self.get(User, uid).email_opt_out_at, T0 + H)

    def test_an_old_lead_unsubscribe_link_opened_again_opts_the_account_out(self):
        lead = leads.capture(self.db, "u@test.io", True, "/", T0 - 10 * D).lead
        token = leads.make_token("unsubscribe", lead)
        self.assertTrue(leads.unsubscribe(self.db, token, T0 - 5 * D))      # before the account existed
        uid = self.user()
        self.assertIsNone(self.get(User, uid).email_opt_out_at)
        self.assertTrue(leads.unsubscribe(self.db, token, T0))
        self.assertEqual(self.get(User, uid).email_opt_out_at, T0)
        self.assertEqual(self.get(Lead, lead.id).unsubscribed_at, T0 - 5 * D, "the lead keeps its first date")

    def test_opt_in_clears_it(self):
        uid = self.user(email_opt_out_at=T0)
        le.opt_in(self.db, uid)
        self.assertIsNone(self.get(User, uid).email_opt_out_at)

    def test_unknown_user(self):
        self.assertIsNone(le.opt_out(self.db, 999, T0))


class SignupAfterLeadUnsubscribeTest(EmailBase):
    """An address that unsubscribed as a lead and then creates an account starts opted out."""

    def setUp(self):
        super().setUp()
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        self.addCleanup(main.app.dependency_overrides.clear)
        for limiter in (rate_limit.register_limiter, rate_limit.login_limiter, rate_limit.api_limiter):
            limiter.reset()
        lead = leads.capture(self.db, "fan@test.io", True, "/", T0 - 10 * D).lead
        self.assertTrue(leads.unsubscribe(self.db, leads.make_token("unsubscribe", lead), T0 - 5 * D))

    def assert_opted_out_and_never_due(self, uid):
        self.assertIsNotNone(self.get(User, uid).email_opt_out_at)
        self.set(uid, email_verified=True, credits=1, created_at=T0 - 30 * D)     # would be inactive
        self.assertEqual(self.due(T0), [])
        self.set(uid, email_opt_out_at=None)
        self.assertEqual(self.due(T0), [(uid, "inactive")], "only the opt-out kept it out")

    def test_signup_by_password(self):
        with patch("main.send_verification_email", new=AsyncMock(return_value=False)):
            r = self.client.post("/auth/register", json={"email": "fan@test.io", "password": "Str0ng!Passw0rd#2026"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assert_opted_out_and_never_due(r.json()["user"]["id"])

    def test_signup_with_google(self):
        claims = {"sub": "g-123", "email": "fan@test.io", "email_verified": True}
        with patch("main.verify_google_id_token", return_value=claims):
            r = self.client.post("/auth/google", json={"credential": "x" * 40})
        self.assertEqual(r.status_code, 200, r.text)
        self.assert_opted_out_and_never_due(r.json()["user"]["id"])

    def test_a_subscribed_lead_does_not_opt_out(self):
        lead = leads.capture(self.db, "keen@test.io", True, "/", T0 - 10 * D).lead
        self.db.query(Lead).filter(Lead.id == lead.id).update({Lead.status: "subscribed"})
        self.db.commit()
        with patch("main.send_verification_email", new=AsyncMock(return_value=False)):
            r = self.client.post("/auth/register", json={"email": "keen@test.io", "password": "Str0ng!Passw0rd#2026"})
        self.assertIsNone(self.get(User, r.json()["user"]["id"]).email_opt_out_at)


# ─── Who is due what ──────────────────────────────────────────────────────────

class FirstScriptDueTest(EmailBase):
    def test_two_to_fourteen_days_after_the_first_script(self):
        uid = self.user()
        self.script(uid, T0)
        self.assertEqual(self.due(T0 + 2 * D - M), [])
        self.assertEqual(self.due(T0 + 2 * D), [(uid, "first_script")])
        self.assertEqual(self.due(T0 + 14 * D - M), [(uid, "first_script")])
        self.assertEqual(self.due(T0 + 14 * D), [])
        self.assertEqual(le.due(self.db, T0 + 3 * D)[0].key, "once")

    def test_counts_only_scripts_the_user_received(self):
        uid = self.user()
        self.script(uid, T0, output=None)              # a failed build
        self.script(uid, T0, type_="chat_plan")        # a free plan
        self.assertEqual(self.due(T0 + 3 * D), [])
        self.script(uid, T0 + D)
        self.assertEqual(self.due(T0 + 3 * D), [(uid, "first_script")])

    def test_never_once_the_survey_was_sent(self):
        uid = self.user()
        self.script(uid, T0)
        self.surveyed(uid)
        self.assertEqual(self.due(T0 + 3 * D), [])

    def test_only_verified_non_admin_users_who_kept_the_emails(self):
        for kw in ({"email_verified": False}, {"is_admin": True}, {"email_opt_out_at": T0}):
            uid = self.user(f"{len(kw)}{list(kw)[0]}@test.io", **kw)
            self.script(uid, T0)
        self.assertEqual(self.due(T0 + 3 * D), [])


class CreditsOutDueTest(EmailBase):
    def setUp(self):
        super().setUp()
        self.uid = self.user()
        self.surveyed(self.uid)              # keeps first_script out of these tests
        self.purchase(self.uid, T0 - 5 * D)
        self.script(self.uid, T0)            # the charge that took the balance to 0

    def test_a_day_after_the_last_charge_within_two_weeks(self):
        self.assertEqual(self.due(T0 + D - M), [])
        self.assertEqual(self.due(T0 + D), [(self.uid, "credits_out")])
        self.assertEqual(self.due(T0 + 14 * D - M), [(self.uid, "credits_out")])
        self.assertEqual(self.due(T0 + 14 * D), [])
        self.assertEqual(le.due(self.db, T0 + D)[0].key, le._stamp(T0 - 5 * D))

    def test_not_while_any_credit_is_left(self):
        for left in ({"credits": 1}, {"trial_credits": 1, "trial_expires_at": T0 + 30 * D},
                     {"sub_credits": 1, "sub_expires_at": T0 + 30 * D},
                     {"sub_carry_credits": 1, "sub_expires_at": T0 + 30 * D}):
            self.set(self.uid, **left)
            self.assertEqual(self.due(T0 + 2 * D), [], left)
            self.set(self.uid, credits=0, trial_credits=0, sub_credits=0, sub_carry_credits=0)

    def test_expired_trial_and_plan_credits_count_as_none(self):
        self.set(self.uid, trial_credits=3, trial_expires_at=T0, sub_credits=5, sub_expires_at=T0)
        self.assertEqual(self.due(T0 + 2 * D), [(self.uid, "credits_out")])

    def test_not_for_a_plan_that_renews(self):
        self.plan(self.uid)
        self.assertEqual(self.due(T0 + 2 * D), [])
        self.db.query(Subscription).update({Subscription.cancel_at_period_end: True})
        self.db.commit()
        self.assertEqual(self.due(T0 + 2 * D), [(self.uid, "credits_out")])

    def test_only_customers_who_paid(self):
        other = self.user("free@test.io")
        self.surveyed(other)
        self.script(other, T0)
        self.assertEqual(self.due(T0 + 2 * D), [(self.uid, "credits_out")])

    def test_a_purchase_after_the_last_charge_is_not_running_out(self):
        self.purchase(self.uid, T0 + H)
        self.assertEqual(self.due(T0 + 2 * D), [])

    def test_once_per_purchase(self):
        self.mailed(self.uid, "credits_out", T0 + 2 * D, key=le._stamp(T0 - 5 * D))
        self.assertEqual(self.due(T0 + 6 * D), [], "the same purchase, after the 72 h gap")
        self.purchase(self.uid, T0 + 7 * D)
        self.script(self.uid, T0 + 8 * D)
        self.assertEqual(self.due(T0 + 9 * D), [(self.uid, "credits_out")])
        self.assertEqual(le.due(self.db, T0 + 9 * D)[0].key, le._stamp(T0 + 7 * D))


class PlanExpiringDueTest(EmailBase):
    def setUp(self):
        super().setUp()
        self.uid = self.user()
        self.end = T0 + 3 * D
        self.visit(self.uid, T0 - D)         # active, so inactive stays out of these tests
        self.set(self.uid, sub_credits=5, sub_plan_credits=20, sub_expires_at=self.end)
        self.plan(self.uid)

    def test_from_three_days_to_twelve_hours_before_the_end(self):
        self.assertEqual(self.due(self.end - 3 * D - M), [])
        self.assertEqual(self.due(self.end - 3 * D), [(self.uid, "plan_expiring")])
        self.assertEqual(self.due(self.end - 12 * H - M), [(self.uid, "plan_expiring")])
        self.assertEqual(self.due(self.end - 12 * H), [])
        self.assertEqual(le.due(self.db, T0)[0].key, le._stamp(self.end))

    def test_carried_credits_alone_count(self):
        self.set(self.uid, sub_credits=0, sub_carry_credits=2)
        self.assertEqual(self.due(T0 + D), [(self.uid, "plan_expiring")])

    def test_nothing_left_nothing_sent(self):
        self.set(self.uid, sub_credits=0)
        self.assertEqual(self.due(T0 + D), [])

    def test_not_while_a_payment_has_failed(self):
        for status in ("past_due", "unpaid"):
            self.db.query(Subscription).update({Subscription.status: status})
            self.db.commit()
            self.assertEqual(self.due(T0 + D), [], status)


class InactiveDueTest(EmailBase):
    def setUp(self):
        super().setUp()
        self.uid = self.user(credits=2, created=T0 - 60 * D)
        self.visit(self.uid, T0 - 21 * D)

    def test_after_21_days_without_activity_while_credits_are_left(self):
        self.assertEqual(self.due(T0 - M), [])
        self.assertEqual(self.due(T0), [(self.uid, "inactive")])
        self.assertEqual(le.due(self.db, T0)[0].key, le._stamp(T0 - 21 * D))

    def test_a_plan_counts_as_activity(self):
        self.script(self.uid, T0 - 10 * D, charged=0, type_="chat_plan")
        self.assertEqual(self.due(T0), [])
        self.assertEqual(self.due(T0 + 11 * D), [(self.uid, "inactive")])

    def test_a_new_account_waits_21_days_too(self):
        self.user("new@test.io", credits=1, created=T0 - 20 * D)
        self.assertEqual(self.due(T0), [(self.uid, "inactive")])

    def test_not_at_balance_zero(self):
        self.set(self.uid, credits=0)
        self.assertEqual(self.due(T0), [])

    def test_once_per_stretch_and_60_days_apart(self):
        self.mailed(self.uid, "inactive", T0, key=le._stamp(T0 - 21 * D))
        self.assertEqual(self.due(T0 + 70 * D), [], "no activity since the last one")
        self.visit(self.uid, T0 + D)
        self.assertEqual(self.due(T0 + 22 * D), [], "inactive again, but within 60 days of the last one")
        self.assertEqual(self.due(T0 + 60 * D), [(self.uid, "inactive")])
        self.assertEqual(le.due(self.db, T0 + 60 * D)[0].key, le._stamp(T0 + D))


class GapAndOrderTest(EmailBase):
    def test_72_hours_between_any_two_emails_lead_emails_included(self):
        uid = self.user(credits=1)                                  # inactive since signup
        self.mailed(uid, "first_script", T0 - 71 * H, key="once")
        self.assertEqual(self.due(T0), [])
        self.assertEqual(self.due(T0 + H), [(uid, "inactive")])
        self.db.add(Lead(email="u@test.io", status="subscribed", emails_sent=1, last_email_at=T0 + H,
                         created_at=T0, updated_at=T0))
        self.db.commit()
        self.assertEqual(self.due(T0 + 2 * H), [])
        self.assertEqual(self.due(T0 + 73 * H), [(uid, "inactive")])

    def test_a_lead_email_waits_72_hours_after_an_account_email_too(self):
        self.assertEqual(leads.ACCOUNT_EMAIL_GAP, le.GAP)
        uid = self.user(credits=1)                                  # inactive
        self.user("other@test.io")                                  # no credits: no account email
        for email in ("u@test.io", "other@test.io"):                # a pricing email due to each
            self.db.add(Lead(email=email, status="subscribed", emails_sent=1, last_email_at=T0 - 10 * D,
                             viewed_pricing_at=T0 - 5 * D, created_at=T0 - 20 * D, updated_at=T0 - 5 * D))
        self.db.commit()
        self.assertEqual(self.run_job(T0), 1)
        self.assertEqual(self.sent[-1]["to"], "u@test.io")

        def lead_job(now):
            self.db.expire_all()
            return asyncio.run(leads.run_due(self.db, now, main._lead_facts(), FRONT, BACK, self.send))
        self.assertEqual(lead_job(T0 + H), 1)
        self.assertEqual(self.sent[-1]["to"], "other@test.io", "only the address with the account email waits")
        self.assertEqual(lead_job(T0 + 71 * H), 0)
        self.assertEqual(lead_job(T0 + 73 * H), 1)
        self.assertEqual((self.sent[-1]["to"], self.sent[-1]["subject"]), ("u@test.io", "RPForge pricing"))
        self.assertEqual(self.db.query(UserEmail).filter(UserEmail.user_id == uid).count(), 1)

    def test_one_email_per_user_per_pass_time_bound_first(self):
        uid = self.user()
        self.set(uid, sub_credits=5, sub_plan_credits=20, sub_expires_at=T0 + 2 * D)   # also inactive
        self.assertEqual(self.due(T0), [(uid, "plan_expiring")])

    def test_at_most_limit_per_pass(self):
        ids = [self.user(f"u{i}@test.io", credits=1) for i in range(5)]
        self.assertEqual([d.user_id for d in le.due(self.db, T0, limit=3)], ids[:3])


# ─── Sending ──────────────────────────────────────────────────────────────────

class SendTest(EmailBase):
    def test_first_script_sends_the_survey_once(self):
        uid = self.user()
        self.script(uid, T0)
        self.assertEqual(self.run_job(T0 + 2 * D), 1)
        mail = self.sent[0]
        self.assertEqual((mail["to"], mail["subject"]), ("u@test.io", "How is RPForge working for you?"))
        token = mail["text"].split(f"{FRONT}/feedback?t=", 1)[1].split()[0]
        survey = feedback_store.survey_by_token(self.db, token)
        self.assertEqual((survey.user_id, survey.sent_by), (uid, None))
        self.assertEqual(self.run_job(T0 + 10 * D), 0)
        self.assertNotIn(uid, [u["user_id"] for u in feedback_store.eligible_survey_users(self.db)])

    def test_a_failed_send_is_given_back_and_tried_again(self):
        uid = self.user()
        self.script(uid, T0)
        self.deliver = False
        self.assertEqual(self.run_job(T0 + 2 * D), 0)
        self.assertEqual((self.db.query(UserEmail).count(), self.db.query(ProductSurvey).count()), (0, 0))
        self.deliver = True
        self.assertEqual(self.run_job(T0 + 2 * D + 10 * M), 1)
        self.assertEqual(self.db.query(UserEmail).filter(UserEmail.user_id == uid).count(), 1)

    def test_a_send_that_raises_is_given_back(self):
        self.user(credits=1)

        async def broken(*_):
            raise RuntimeError("provider down")
        self.send = broken
        with self.assertLogs("rpforge", level="ERROR"):
            self.assertEqual(self.run_job(T0), 0)
        self.assertEqual(self.db.query(UserEmail).count(), 0)

    def test_three_failed_sends_in_a_row_end_the_pass(self):
        """A provider outage or a hit rate limit: stop after three, give every claim back."""
        for i in range(6):
            self.user(f"u{i}@test.io", credits=1)                   # six inactive users
        self.deliver = False
        with self.assertLogs("rpforge", level="WARNING") as logs:
            self.assertEqual(self.run_job(T0), 0)
        self.assertEqual([m["to"] for m in self.sent], ["u0@test.io", "u1@test.io", "u2@test.io"])
        self.assertEqual(self.db.query(UserEmail).count(), 0)
        warnings = [r for r in logs.records if r.levelname == "WARNING"]
        self.assertEqual(len(warnings), 1, logs.output)
        self.assertIn("3 failed sends in a row", warnings[0].getMessage())

    def test_one_bad_address_does_not_stop_the_others(self):
        for i in range(6):
            self.user(f"u{i}@test.io", credits=1)
        bad = {"u0@test.io", "u1@test.io", "u3@test.io", "u4@test.io"}    # never three in a row

        async def picky(to, subject, text, unsubscribe_url, one_click_url):
            self.sent.append({"to": to})
            return to not in bad
        self.send = picky
        self.assertEqual(self.run_job(T0), 2)
        self.assertEqual(len(self.sent), 6, "every address was tried")
        self.assertEqual(self.db.query(UserEmail).count(), 2)

    def test_a_claim_is_refused_when_no_longer_due(self):
        uid = self.user(credits=1)                         # inactive
        d = le.due(self.db, T0)[0]
        self.assertIsNone(le.claim(self.db, Due(uid, "inactive", "another key"), T0))
        self.assertIsNotNone(le.claim(self.db, d, T0))
        self.assertIsNone(le.claim(self.db, d, T0), "taken")


    def test_a_compose_that_raises_is_given_back_and_the_pass_goes_on(self):
        a = self.user("a@test.io")
        self.script(a, T0)
        b = self.user("b@test.io", credits=1)
        real = le.compose

        def flaky(kind, f, acct, links):
            if kind == "first_script":
                raise RuntimeError("bad copy")
            return real(kind, f, acct, links)
        with patch.object(le, "compose", flaky), self.assertLogs("rpforge", level="ERROR"):
            self.assertEqual(self.run_job(T0 + 2 * D), 1)
        self.assertEqual([m["to"] for m in self.sent], ["b@test.io"])
        self.assertEqual(self.db.query(UserEmail).filter(UserEmail.user_id == a).count(), 0)
        self.assertEqual(self.db.query(ProductSurvey).count(), 0)


class ClaimRaceTest(unittest.TestCase):
    def test_four_passes_at_once_send_one(self):
        from test_payment_races import FileDb, run_together
        with FileDb() as fdb:
            uid = fdb.user(email="race@gmail.com", credits=1, created_at=T0 - 30 * D)
            d = Due(uid, "inactive", le._stamp(T0 - 30 * D))

            def go(_):
                with fdb.Session() as db:
                    return le.claim(db, d, T0) is not None
            self.assertEqual(sorted(run_together(4, go)), [False, False, False, True])
            with fdb.Session() as db:
                self.assertEqual(db.query(UserEmail).count(), 1)


class ContentTest(EmailBase):
    def mail(self, now):
        self.sent.clear()
        self.assertEqual(self.run_job(now), 1)
        return self.sent[0]

    def with_promo_end(self, end):
        old = pricing.LAUNCH_PROMO_ENDS_AT
        pricing.LAUNCH_PROMO_ENDS_AT = end
        self.addCleanup(setattr, pricing, "LAUNCH_PROMO_ENDS_AT", old)

    def ran_out(self):
        uid = self.user()
        self.surveyed(uid)
        self.purchase(uid, T0 - 5 * D)
        self.script(uid, T0)
        return uid

    def test_credits_out_quotes_pricing_py(self):
        self.ran_out()
        self.with_promo_end(datetime.now(timezone.utc) - D)
        mail = self.mail(T0 + 2 * D)
        self.assertEqual(mail["subject"], "You've used all your RPForge credits")
        self.assertIn("- Credit packs: 10 credits for €4.99, 50 credits for €19.99. Pack credits never expire.",
                      mail["text"])
        self.assertIn("from 20 credits for €7.00 a month", mail["text"])
        self.assertIn("A script costs 1 credit on Standard, 2 on Pro and 8 on RPForge 2.0.", mail["text"])
        self.assertIn(f"Buy credits: {FRONT}/pricing", mail["text"])

    def test_credits_out_says_when_launch_prices_end(self):
        self.ran_out()
        self.with_promo_end(datetime(2099, 1, 1, tzinfo=timezone.utc))
        self.assertIn("10 credits for €3.49, 50 credits for €15.99 until 31 December 2098.",
                      self.mail(T0 + 2 * D)["text"])

    def plan_user(self, fresh, carry, renews=True):
        uid = self.user()
        self.visit(uid, T0 - D)
        self.set(uid, sub_credits=fresh, sub_carry_credits=carry, sub_plan_credits=20, sub_expires_at=T0 + 2 * D)
        self.plan(uid, cancelling=not renews)
        return uid

    def test_plan_expiring_says_what_the_renewal_carries_over(self):
        self.plan_user(fresh=15, carry=3)
        mail = self.mail(T0)
        self.assertEqual(mail["subject"], "Your monthly credits expire on 4 November 2026")
        carry = subscriptions.carry_over(15, 20, T0 + 2 * D, T0 + 2 * D)
        self.assertEqual(carry, 10)
        self.assertIn("You have 18 unused credits from your RPForge monthly plan. "
                      "Your plan renews on 4 November 2026.", mail["text"])
        self.assertIn(f"If you don't use them by then, {carry} carry over into the next month "
                      "(at most half of your 20-credit plan) and 8 expire.", mail["text"])
        self.assertIn(f"Use them in ScriptForge: {FRONT}/scriptforge\n", mail["text"])
        self.assertIn(f"Your plan: {FRONT}/dashboard#subscription", mail["text"])

    def test_plan_expiring_when_all_of_them_carry_over(self):
        self.plan_user(fresh=4, carry=0)
        self.assertIn("If you don't use them by then, all 4 carry over into the next month.",
                      self.mail(T0)["text"])

    def test_plan_expiring_with_only_carried_credits_left(self):
        self.plan_user(fresh=0, carry=1)
        text = self.mail(T0)["text"]
        self.assertIn("You have 1 unused credit from your RPForge monthly plan. Your plan renews on "
                      "4 November 2026.\n\nIt was carried over from last month and expires then.", text)
        self.assertIn(f"Use it in ScriptForge: {FRONT}/scriptforge\n", text)

    def test_plan_expiring_for_a_plan_that_ends(self):
        self.plan_user(fresh=5, carry=0, renews=False)
        self.assertIn("Your RPForge monthly plan ends on 4 November 2026, and your 5 unused plan credits "
                      "expire then. Pack credits never expire.", self.mail(T0)["text"])

    def test_first_script_points_at_the_survey_fix_and_convert(self):
        uid = self.user()
        self.script(uid, T0)
        mail = self.mail(T0 + 2 * D)
        text = mail["text"]
        # The first usable generation may be a conversion or a fix, so the copy never says "script".
        self.assertEqual(mail["subject"], "How is RPForge working for you?")
        self.assertIn("Hi,\n\nYou first used RPForge a few days ago. How did it go? "
                      "Two quick questions, about a minute:\n\n", text)
        self.assertNotIn("first script", text)
        self.assertIn("We ask this only once.", text)
        self.assertIn(f"{FRONT}/scriptforge?mode=fix", text)
        self.assertIn(f"{FRONT}/scriptforge?mode=convert", text)

    def test_inactive_names_each_part_that_expires(self):
        uid = self.user(credits=2)
        self.set(uid, trial_credits=1, trial_expires_at=T0 + 5 * D)
        mail = self.mail(T0)
        self.assertEqual(mail["subject"], "You still have 3 RPForge credits")
        self.assertIn("You still have 3 credits in your RPForge account. 1 trial credit for the Standard model "
                      "expires on 7 November 2026. The other 2 credits never expire.", mail["text"])
        self.assertIn("\n\nWith them you can ", mail["text"])
        uid2 = self.user("plan@test.io")
        self.set(uid2, sub_credits=2, sub_plan_credits=20, sub_expires_at=T0 + 10 * D)
        text = self.mail(T0)["text"]
        self.assertIn("2 credits are from your monthly plan and expire on 12 November 2026.\n\n", text)
        self.assertNotIn("never expire", text, "no pack credits, nothing that never expires")

    def test_inactive_with_one_credit_never_promises_a_whole_resource(self):
        """Most recipients hold only the signup credit: one Standard build, one
        single-file conversion or one small fix. Prices come from model_tiers."""
        self.user(credits=1)
        text = self.mail(T0)["text"]
        self.assertIn("You still have 1 credit in your RPForge account. It never expires.\n\n", text)
        self.assertIn("With it you can describe a FiveM resource in ScriptForge and get its files "
                      "(1 credit on Standard), fix a script that shows an error on your server, or convert "
                      "a script between ESX, QBCore and Qbox (from 1 credit for a single file on Standard, "
                      "from 4 for a whole resource). Planning a script is free.", text)
        self.assertNotIn("Pack credits", text, "the signup credit is not a pack credit")
        with patch.object(model_tiers, "CONVERT_RESOURCE_CREDITS", 5), \
                patch.dict(main.TIERS["standard"], {"credits": 2}):
            self.user("two@test.io", credits=1)
            text = self.mail(T0)["text"]
        self.assertIn("get its files (2 credits on Standard)", text)
        self.assertIn("(from 2 credits for a single file on Standard, from 5 for a whole resource)", text)

    def test_inactive_with_only_pack_credits_says_they_never_expire(self):
        self.user(credits=4)
        self.assertIn("You still have 4 credits in your RPForge account. They never expire.\n\nWith them you can ",
                      self.mail(T0)["text"])

    def test_inactive_for_a_renewing_plan_does_not_claim_an_expiry(self):
        uid = self.user()
        self.set(uid, sub_credits=2, sub_plan_credits=20, sub_expires_at=T0 + 10 * D)
        self.plan(uid)
        text = self.mail(T0)["text"]
        self.assertIn("2 credits are from your monthly plan, which renews on 12 November 2026.", text)
        self.assertNotIn("expire", text)

    def test_plan_expiring_when_the_plan_is_too_small_to_carry(self):
        self.plan_user(fresh=3, carry=0)
        self.set(1, sub_plan_credits=1)
        text = self.mail(T0)["text"]
        self.assertIn("They expire then.", text)
        self.assertNotIn("carried over", text)

    def test_plan_expiring_says_one_carries(self):
        self.plan_user(fresh=11, carry=0)
        self.set(1, sub_plan_credits=2)
        self.assertIn("If you don't use them by then, 1 carries over into the next month "
                      "(at most half of your 2-credit plan) and 10 expire.", self.mail(T0)["text"])

    def all_four(self):
        a = self.user("a@test.io")
        self.script(a, T0 - 3 * D)                                       # first_script
        b = self.user("b@test.io")
        self.purchase(b, T0 - 5 * D)
        self.script(b, T0 - 2 * D)                                       # credits_out
        c = self.user("c@test.io")
        self.visit(c, T0 - D)
        self.set(c, sub_credits=5, sub_plan_credits=20, sub_expires_at=T0 + 2 * D)
        self.plan(c)                                                     # plan_expiring
        self.user("d@test.io", credits=1)                                # inactive
        self.assertEqual(self.run_job(T0), 4)
        return self.sent

    def test_calm_true_and_every_one_can_be_unsubscribed(self):
        mails = self.all_four()
        self.assertEqual([m["to"] for m in mails], ["c@test.io", "b@test.io", "a@test.io", "d@test.io"])
        for m in mails:
            self.assertNotIn("!", m["text"] + m["subject"])
            for word in ("guarantee", "best", "amazing", "limited time", "hurry", "act now", "tested",
                         "one-click", "every check"):
                self.assertNotIn(word, m["text"].lower(), (m["subject"], word))
            self.assertIn(f"Unsubscribe: {m['unsubscribe']}", m["text"])
            token = m["unsubscribe"].split("/email-updates?stop=", 1)[1]
            self.assertEqual(m["one_click"], f"{BACK}/emails/unsubscribe/one-click?t={token}")
            self.assertEqual(le.user_for_token(self.db, token).email, m["to"])


# ─── The job and the endpoints ────────────────────────────────────────────────

class EndpointTest(EmailBase):
    def setUp(self):
        super().setUp()
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        self.addCleanup(main.app.dependency_overrides.clear)
        for limiter in (rate_limit.lead_link_limiter, rate_limit.api_limiter):
            limiter.reset()
        self.resend = AsyncMock(return_value=True)
        p = patch.object(resend_contacts, "unsubscribe_contact", new=self.resend)
        p.start()
        self.addCleanup(p.stop)

    def test_the_link_stops_everything(self):
        uid = self.user()
        lead_id = self.lead("u@test.io", "subscribed")
        token = le.make_token(self.get(User, uid))
        r = self.client.post("/emails/unsubscribe", json={"token": token})
        self.assertEqual((r.status_code, r.json()), (200, {"ok": True}))
        self.assertIsNotNone(self.get(User, uid).email_opt_out_at)
        self.assertEqual(self.get(Lead, lead_id).status, "unsubscribed")
        self.resend.assert_awaited_once_with("u@test.io")
        self.assertEqual(self.client.post("/emails/unsubscribe", json={"token": token}).status_code, 200)

    def test_one_click_as_a_mail_client_sends_it(self):
        uid = self.user()
        token = le.make_token(self.get(User, uid))
        r = self.client.post(f"/emails/unsubscribe/one-click?t={token}", content=b"List-Unsubscribe=One-Click",
                             headers={"content-type": "application/x-www-form-urlencoded"})
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(self.get(User, uid).email_opt_out_at)

    def test_forged_links(self):
        uid = self.user()
        for path, kw in (("/emails/unsubscribe", {"json": {"token": f"{uid}.{'B' * 32}"}}),
                         (f"/emails/unsubscribe/one-click?t={uid}.{'B' * 32}", {})):
            self.assertEqual(self.client.post(path, **kw).status_code, 400)
        self.assertIsNone(self.get(User, uid).email_opt_out_at)
        self.resend.assert_not_awaited()

    def test_the_account_switch(self):
        uid = self.user()
        user = self.get(User, uid)
        main.app.dependency_overrides[main.get_current_user] = lambda: user
        self.assertEqual(self.client.get("/user/email-preferences").json(), {"account_emails": True})
        r = self.client.patch("/user/email-preferences", json={"account_emails": False})
        self.assertEqual((r.status_code, r.json()), (200, {"account_emails": False}))
        self.db.expire_all()
        self.assertEqual(self.client.get("/user/email-preferences").json(), {"account_emails": False})
        self.resend.assert_awaited_once_with("u@test.io")
        self.client.patch("/user/email-preferences", json={"account_emails": True})
        self.assertIsNone(self.get(User, uid).email_opt_out_at)
        self.assertEqual(self.resend.await_count, 1, "turning them on never resubscribes the Resend contact")

    def test_the_switch_takes_only_true_or_false(self):
        uid = self.user()
        user = self.get(User, uid)
        main.app.dependency_overrides[main.get_current_user] = lambda: user
        for value in ("yes", "false", 0, 1, None):
            r = self.client.patch("/user/email-preferences", json={"account_emails": value})
            self.assertEqual(r.status_code, 422, value)
        self.assertIsNone(self.get(User, uid).email_opt_out_at)
        self.resend.assert_not_awaited()

    def test_a_failed_resend_unsubscribe_is_logged_by_user_id_when_the_sync_is_on(self):
        self.resend.return_value = False
        uid = self.user()
        token = le.make_token(self.get(User, uid))
        with patch.object(resend_contacts, "enabled", return_value=True), \
                self.assertLogs("rpforge", level="WARNING") as logs:
            self.assertEqual(self.client.post("/emails/unsubscribe", json={"token": token}).status_code, 200)
        self.assertIn(f"resend unsubscribe failed user={uid}", logs.output[-1])
        self.assertNotIn("u@test.io", "\n".join(logs.output))
        self.assertIsNotNone(self.get(User, uid).email_opt_out_at, "the opt-out itself stands")
        other = self.user("off@test.io")
        token = le.make_token(self.get(User, other))
        with patch.object(resend_contacts, "enabled", return_value=False), self.assertNoLogs("rpforge", "WARNING"):
            self.assertEqual(self.client.post("/emails/unsubscribe", json={"token": token}).status_code, 200)

    def test_the_job_is_off_unless_enabled(self):
        self.user(credits=1)                                            # inactive
        self.db.close = lambda: None      # the job closes its session; keep the test's
        with patch("main.SessionLocal", return_value=self.db), \
                patch("email_sender.send_lead_email", side_effect=self.send):
            with patch.dict(os.environ, {"LIFECYCLE_EMAILS_ENABLED": ""}):
                self.assertEqual(asyncio.run(main._lifecycle_emails_once(T0)), 0)
            with patch.dict(os.environ, {"LIFECYCLE_EMAILS_ENABLED": "1"}):
                self.assertEqual(asyncio.run(main._lifecycle_emails_once(T0)), 1)
        self.assertEqual(self.sent[0]["subject"], "You still have 1 RPForge credit")

    def test_deleting_a_user_deletes_their_email_record(self):
        from admin_session import trust_admin_session
        admin = make_user(self.db, email="admin@test.io", is_admin=True)
        main.app.dependency_overrides[main.get_current_user] = lambda: admin
        trust_admin_session(main)
        uid = self.user()
        self.mailed(uid, "inactive", T0)
        r = self.client.delete(f"/admin/users/{uid}?reason=test")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.db.query(UserEmail).filter(UserEmail.user_id == uid).count(), 0)


class ResendUnsubscribeTest(unittest.TestCase):
    ON = {"RESEND_SYNC_CONTACTS": "1", "RESEND_API_KEY": "re_test"}

    def call(self, handler, env=ON):
        transport = httpx.MockTransport(handler)
        with patch.dict(os.environ, env), \
                patch.object(resend_contacts, "_client", lambda: httpx.AsyncClient(transport=transport)):
            return asyncio.run(resend_contacts.unsubscribe_contact("fan@test.io"))

    def test_marks_the_contact_unsubscribed(self):
        seen = []

        def handler(request):
            seen.append((request.method, request.url.path, json.loads(request.content)))
            return httpx.Response(200, json={"object": "contact", "id": "c1"})
        self.assertTrue(self.call(handler))
        self.assertEqual(seen, [("PATCH", "/contacts/fan@test.io", {"unsubscribed": True})])

    def test_no_such_contact_is_done_and_an_outage_is_not(self):
        self.assertTrue(self.call(lambda r: httpx.Response(404, json={"name": "not_found"})))
        self.assertFalse(self.call(lambda r: httpx.Response(503, json={"name": "down"})))

    def test_off_unless_the_sync_is_on(self):
        def handler(request):
            raise AssertionError("no request when the sync is off")
        self.assertFalse(self.call(handler, env={"RESEND_SYNC_CONTACTS": "", "RESEND_API_KEY": ""}))

    def test_the_sync_skips_opted_out_users(self):
        from sqlalchemy.orm import sessionmaker
        db, engine = make_session()
        try:
            make_user(db, email="keep@test.io", email_verified=True)
            make_user(db, email="stop@test.io", email_verified=True, email_opt_out_at=T0)
            pending = resend_contacts._pending(sessionmaker(bind=engine), 10)
            self.assertEqual([email for _, email in pending], ["keep@test.io"])
        finally:
            db.close()
            engine.dispose()


class PreviewToolTest(EmailBase):
    def tool(self):
        path = Path(__file__).resolve().parents[1] / "tools" / "preview_lifecycle_emails.py"
        spec = importlib.util.spec_from_file_location("preview_lifecycle_emails", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_prints_the_due_emails_and_writes_nothing(self):
        a = self.user("a@test.io")
        self.script(a, T0 - 3 * D)                       # first_script
        self.user("d@test.io", credits=1)                # inactive
        out = self.tool().preview(self.db, T0, main._lead_facts())
        self.assertEqual(len(out), 2)
        self.assertIn("first_script", out[0])
        self.assertIn("Subject: How is RPForge working for you?", out[0])
        self.assertIn(f"{FRONT}/feedback?t=…", out[0])
        self.assertIn("Subject: You still have 1 RPForge credit", out[1])
        self.assertEqual((self.db.query(UserEmail).count(), self.db.query(ProductSurvey).count()), (0, 0))
        self.assertEqual(self.sent, [])

    def test_says_how_many_are_due_in_all(self):
        for i in range(3):
            self.user(f"u{i}@test.io", credits=1)                   # three inactive users
        tool = self.tool()
        out = tool.report(self.db, T0, main._lead_facts(), limit=2)
        self.assertIn("3 emails due in all, showing the first 2. Nothing was sent or written.", out)
        self.assertEqual(out.count("=== user "), 2)
        self.assertIn("3 emails due in all. Nothing was sent or written.", tool.report(self.db, T0, main._lead_facts()))
        self.assertIn("Nobody is due an email", tool.report(self.db, T0 - 300 * D, main._lead_facts()))
        self.assertEqual((self.db.query(UserEmail).count(), self.db.query(ProductSurvey).count()), (0, 0))


# ─── The Privacy Policy ───────────────────────────────────────────────────────

class PolicyCopyTest(unittest.TestCase):
    def test_privacy_policy_describes_the_account_emails_as_coded(self):
        from test_leads import legal_section
        text = legal_section("Emails about your account")
        self.assertTrue(text, "the Privacy Policy has an Emails about your account section")
        self.assertEqual(le.FIRST_SCRIPT_AFTER, timedelta(days=2))
        self.assertIn("two days after your first script", text)
        self.assertEqual(le.CREDITS_OUT_AFTER, timedelta(days=1))
        self.assertIn("a day after you have used all the credits you bought", text)
        self.assertEqual(le.PLAN_WARN_BEFORE, timedelta(days=3))
        self.assertIn("three days before the credits from your monthly plan expire", text)
        self.assertEqual((le.INACTIVE_AFTER, le.INACTIVE_REPEAT), (timedelta(days=21), timedelta(days=60)))
        self.assertIn("after 21 days without using RPForge", text)
        self.assertIn("at most once every 60 days", text)
        self.assertEqual(le.GAP, timedelta(hours=72))
        self.assertIn("more than one of these every 72 hours", text)
        for phrase in ("unsubscribe link", "turn them off and on again in your account",
                       "also stops our email updates", "Closing your account deletes"):
            self.assertIn(phrase, text)
        self.assertIn("Emails about your own account", legal_section("Purposes and legal bases"))
        for phrase in ("if your address is a contact with our email provider",
                       "Unsubscribing from our email updates stops these emails too",
                       "turning them on does not restart our email updates"):
            self.assertIn(phrase, text)
        self.assertIn("asks Resend to mark the contact unsubscribed", legal_section("Providers and sharing"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
