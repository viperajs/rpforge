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


if __name__ == "__main__":
    unittest.main(verbosity=2)
