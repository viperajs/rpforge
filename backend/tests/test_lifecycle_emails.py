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
import main
import models
import pricing
import rate_limit
import resend_contacts
import subscriptions
from models import (Generation, Lead, ProductSurvey, Purchase, SiteSession, Subscription, User, UserEmail,
                    get_db)
from test_credits import make_session, make_user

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

    def test_opt_in_clears_it(self):
        uid = self.user(email_opt_out_at=T0)
        le.opt_in(self.db, uid)
        self.assertIsNone(self.get(User, uid).email_opt_out_at)

    def test_unknown_user(self):
        self.assertIsNone(le.opt_out(self.db, 999, T0))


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

    def test_one_email_per_user_per_pass_time_bound_first(self):
        uid = self.user()
        self.set(uid, sub_credits=5, sub_plan_credits=20, sub_expires_at=T0 + 2 * D)   # also inactive
        self.assertEqual(self.due(T0), [(uid, "plan_expiring")])

    def test_at_most_limit_per_pass(self):
        ids = [self.user(f"u{i}@test.io", credits=1) for i in range(5)]
        self.assertEqual([d.user_id for d in le.due(self.db, T0, limit=3)], ids[:3])


if __name__ == "__main__":
    unittest.main(verbosity=2)
