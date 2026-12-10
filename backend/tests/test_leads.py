"""Email leads (2026-10-18): the form with and without consent, the double
opt-in, unsubscribe (link and RFC 8058 one-click), the funnel (pricing views,
signup, payment), the scheduled emails and their caps (one per 48 h, three in
total, the confirmation included), what the emails say, retention and the
admin view. No test sends an email: the provider is faked, and any HTTP call
from email_sender fails the test.

Run directly:  python3 tests/test_leads.py
"""
import asyncio
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi.testclient import TestClient

import email_sender
import leads
import main
import pricing
import rate_limit
from models import Lead, Purchase, User, get_db
from test_credits import checkout_event, make_session, make_user
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

T0 = datetime(2026, 11, 2, 9, 0, 0)
H = timedelta(hours=1)
FRONT, BACK = "https://www.rpforge.co", "https://api.rpforge.co"


class _NoNetwork:
    def __init__(self, *a, **k):
        raise AssertionError("a test tried to send a real email")


class LeadBase(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        for limiter in (rate_limit.lead_limiter, rate_limit.lead_link_limiter, rate_limit.heartbeat_limiter,
                        rate_limit.api_limiter):
            limiter.reset()
        self.sent = []

        async def fake_send(to, subject, text, unsubscribe_url, one_click_url):
            self.sent.append({"to": to, "subject": subject, "text": text,
                              "unsubscribe": unsubscribe_url, "one_click": one_click_url})
            return self.deliver

        self.deliver = True
        self.send = fake_send
        self._patches = [
            patch("email_sender.httpx.AsyncClient", _NoNetwork),
            patch("email_sender.send_lead_email", side_effect=fake_send),
            patch.dict(os.environ, {"APP_FRONTEND_URL": FRONT, "APP_BASE_URL": BACK,
                                    "LEAD_EMAILS_ENABLED": "1"}),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        main.app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def post_lead(self, email="fan@test.io", consent=True, source="/pricing", text=leads.CONSENT_TEXT):
        return self.client.post("/leads", json={"email": email, "consent": consent, "consent_text": text,
                                                "source": source})

    def lead(self, email="fan@test.io"):
        self.db.expire_all()
        return self.db.query(Lead).filter(Lead.email == email).one()

    def captured(self, email="fan@test.io", consent=True, at=T0, confirm=True):
        """A lead captured at `at`, its confirmation sent then and clicked an hour later."""
        c = leads.capture(self.db, email, consent, "/", at)
        if consent and confirm:
            self.assertTrue(asyncio.run(self.run_one(c.lead.id, "confirm", at)))
            token = leads.make_token("confirm", self.lead(email))
            self.assertEqual(leads.confirm(self.db, token, at + H), "subscribed")
        return self.lead(email)

    async def run_one(self, lead_id, kind, now):
        return await leads.send_one(self.db, lead_id, kind, now, main._lead_facts(), FRONT, BACK, self.send)

    def run_job(self, now):
        return asyncio.run(leads.run_due(self.db, now, main._lead_facts(), FRONT, BACK, self.send))

    def kinds(self):
        return [m["subject"] for m in self.sent]


# ─── The form ─────────────────────────────────────────────────────────────────

class CaptureTest(LeadBase):
    def test_no_consent_is_kept_for_the_funnel_and_never_emailed(self):
        r = self.post_lead(consent=False)
        self.assertEqual(r.status_code, 200, r.text)
        lead = self.lead()
        self.assertEqual((lead.status, lead.consent_at, lead.consent_text), ("no_consent", None, None))
        self.assertEqual(lead.source_page, "/pricing")
        leads.mark_pricing_viewed(self.db, T0, key=r.json()["key"])
        for days in (1, 3, 10, 40):
            self.run_job(datetime.utcnow() + timedelta(days=days))
        self.assertEqual(self.sent, [])

    def test_consent_stores_the_exact_text_and_sends_one_confirmation(self):
        r = self.post_lead(email="  Fan@Test.IO ", source="/qbcore-script-generator?utm=x#top")
        self.assertEqual(r.status_code, 200, r.text)
        lead = self.lead()
        self.assertEqual((lead.status, lead.consent_text, lead.consent_source),
                         ("pending", "Send me RPForge updates. Unsubscribe anytime.", "/qbcore-script-generator"))
        self.assertIsNotNone(lead.consent_at)
        self.assertEqual(len(self.sent), 1)
        mail = self.sent[0]
        self.assertEqual((mail["to"], mail["subject"]), ("fan@test.io", "Confirm RPForge updates"))
        self.assertIn(f"{FRONT}/email-updates?confirm={leads.make_token('confirm', lead)}", mail["text"])
        self.assertEqual((lead.emails_sent, lead.confirm_sent_at is not None), (1, True))

    def test_a_ticked_box_with_other_words_is_refused(self):
        self.assertEqual(self.post_lead(text="Send me everything").status_code, 409)
        self.assertEqual(self.db.query(Lead).count(), 0)

    def test_a_bad_address_is_refused(self):
        self.assertEqual(self.post_lead(email="not-an-email").status_code, 400)

    def test_the_answer_never_tells_whether_the_address_has_an_account(self):
        make_user(self.db, email="member@test.io")
        a = self.post_lead(email="member@test.io").json()
        b = self.post_lead(email="stranger@test.io").json()
        self.assertEqual(set(a), set(b))
        self.assertEqual((a["ok"], b["ok"]), (True, True))
        self.assertIsNotNone(self.lead("member@test.io").signed_up_at)
        self.assertIsNone(self.lead("stranger@test.io").signed_up_at)

    def test_sending_the_form_again_sends_no_second_confirmation(self):
        self.post_lead()
        self.post_lead()
        self.post_lead(consent=False)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.lead().status, "pending")

    def test_an_unticked_form_never_downgrades_a_subscribed_lead(self):
        lead = self.captured()
        self.post_lead(consent=False)
        self.assertEqual(self.lead().status, "subscribed")
        self.assertEqual(lead.consent_text, leads.CONSENT_TEXT)

    def test_rate_limited_per_network(self):
        codes = [self.post_lead(email=f"x{i}@test.io", consent=False).status_code for i in range(12)]
        self.assertEqual(codes.count(429), 2)


# ─── Double opt-in and unsubscribe ────────────────────────────────────────────

class ConfirmTest(LeadBase):
    def setUp(self):
        super().setUp()
        self.post_lead()
        self.token = leads.make_token("confirm", self.lead())

    def test_the_link_confirms_once_and_again(self):
        r = self.client.post("/leads/confirm", json={"token": self.token})
        self.assertEqual(r.json(), {"status": "subscribed"})
        self.assertIsNotNone(self.lead().confirmed_at)
        self.assertEqual(self.client.post("/leads/confirm", json={"token": self.token}).json(),
                         {"status": "subscribed"})

    def test_forged_foreign_and_wrong_purpose_tokens_are_refused(self):
        other = leads.capture(self.db, "other@test.io", True, "/", datetime.utcnow()).lead
        lead_id, mac = self.token.split(".")
        for bad in (f"{lead_id}.{'A' * 32}", f"{other.id}.{mac}", leads.make_token("unsubscribe", self.lead()),
                    leads.make_token("key", self.lead()), "", "abc", f"{lead_id}.{mac}x"):
            r = self.client.post("/leads/confirm", json={"token": bad or "zzz"})
            self.assertEqual(r.status_code, 400 if bad else 400, bad)
        self.assertEqual(self.lead().status, "pending")

    def test_a_link_older_than_a_week_has_expired(self):
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = self.lead().confirm_sent_at + timedelta(days=7, minutes=1)
            self.assertEqual(self.client.post("/leads/confirm", json={"token": self.token}).status_code, 400)

    def test_an_old_link_stops_working_after_a_fresh_opt_in(self):
        self.client.post("/leads/unsubscribe", json={"token": leads.make_token("unsubscribe", self.lead())})
        self.assertEqual(self.client.post("/leads/confirm", json={"token": self.token}).status_code, 400)
        with patch("main.datetime", wraps=datetime) as clock:
            clock.utcnow.return_value = datetime.utcnow() + timedelta(days=3)
            self.post_lead()  # a new consent: a new confirmation, once the 48 h gap allows
        self.assertEqual(self.lead().status, "pending")
        self.assertEqual(self.client.post("/leads/confirm", json={"token": self.token}).status_code, 400)
        fresh = leads.make_token("confirm", self.lead())
        self.assertEqual(self.client.post("/leads/confirm", json={"token": fresh}).json(), {"status": "subscribed"})


class ExpiredConfirmationTest(LeadBase):
    def test_the_form_sent_again_after_the_link_expired_sends_a_new_one(self):
        lead = leads.capture(self.db, "late@test.io", True, "/", T0).lead
        asyncio.run(self.run_one(lead.id, "confirm", T0))
        old = leads.make_token("confirm", self.lead("late@test.io"))
        self.assertIsNone(leads.confirm(self.db, old, T0 + timedelta(days=8)), "expired")
        # Sent again within the week: no second confirmation.
        self.assertFalse(leads.capture(self.db, "late@test.io", True, "/", T0 + timedelta(days=6)).confirm_due)
        again = leads.capture(self.db, "late@test.io", True, "/", T0 + timedelta(days=8))
        self.assertTrue(again.confirm_due)
        self.assertTrue(asyncio.run(self.run_one(again.lead.id, "confirm", T0 + timedelta(days=8))))
        fresh = leads.make_token("confirm", self.lead("late@test.io"))
        self.assertNotEqual(fresh, old)
        self.assertIsNone(leads.confirm(self.db, old, T0 + timedelta(days=8, hours=1)))
        self.assertEqual(leads.confirm(self.db, fresh, T0 + timedelta(days=8, hours=1)), "subscribed")
        self.assertEqual(self.lead("late@test.io").emails_sent, 2)


class UnsubscribeTest(LeadBase):
    def test_link_and_one_click_both_stop_every_email(self):
        lead = self.captured()
        token = leads.make_token("unsubscribe", lead)
        self.assertEqual(self.client.post("/leads/unsubscribe", json={"token": token}).json(), {"ok": True})
        self.assertEqual(self.lead().status, "unsubscribed")
        # One-click, as a mail client sends it: no Origin, the token in the URL.
        r = self.client.post(f"/leads/unsubscribe/one-click?t={token}", content=b"List-Unsubscribe=One-Click",
                             headers={"content-type": "application/x-www-form-urlencoded"})
        self.assertEqual(r.status_code, 200)
        leads.mark_pricing_viewed(self.db, T0 + 2 * H, key=leads.make_token("key", lead))
        for days in (2, 5, 9):
            self.run_job(T0 + timedelta(days=days))
        self.assertEqual(self.kinds(), ["Confirm RPForge updates"])

    def test_one_click_is_never_rate_limited_per_network(self):
        lead = self.captured()
        token = leads.make_token("unsubscribe", lead)
        codes = {self.client.post(f"/leads/unsubscribe/one-click?t={token}").status_code for _ in range(40)}
        self.assertEqual(codes, {200}, "mail providers send these from a few shared addresses")

    def test_one_click_alone(self):
        lead = self.captured()
        r = self.client.post(f"/leads/unsubscribe/one-click?t={leads.make_token('unsubscribe', lead)}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.lead().status, "unsubscribed")

    def test_forged_tokens(self):
        lead = self.captured()
        for path, kw in (("/leads/unsubscribe", {"json": {"token": f"{lead.id}.{'B' * 32}"}}),
                         (f"/leads/unsubscribe/one-click?t={lead.id}.{'B' * 32}", {})):
            self.assertEqual(self.client.post(path, **kw).status_code, 400)
        self.assertEqual(self.lead().status, "subscribed")

    def test_every_email_carries_a_working_unsubscribe_link(self):
        lead = self.captured()
        leads.mark_pricing_viewed(self.db, T0 + 50 * H, key=leads.make_token("key", lead))
        self.run_job(T0 + 49 * H)     # reminder
        self.run_job(T0 + 98 * H)     # pricing
        self.assertEqual(len(self.sent), 3)
        for mail in self.sent:
            self.assertIn(f"Unsubscribe: {mail['unsubscribe']}", mail["text"])
            token = mail["unsubscribe"].split("unsubscribe=", 1)[1]
            self.assertEqual(mail["one_click"], f"{BACK}/leads/unsubscribe/one-click?t={token}")
            self.assertIsNotNone(leads.lead_for_token(self.db, "unsubscribe", token))


class MangledTokenTest(LeadBase):
    """A token that is not one — cut by a mail client, typed, sent by a
    scanner — is refused like a forged one. Three shapes ended as a 500
    (2026-11-18): digits `str.isdigit` accepts and `int` does not ('²'),
    digits both accept in another script ('١' read as lead 1), and a
    signature with a non-ASCII character, which hmac.compare_digest refuses
    to compare."""

    def setUp(self):
        super().setUp()
        import lifecycle_emails
        self.lifecycle = lifecycle_emails
        self.lead_row = self.captured()                     # lead 1
        self.user = make_user(self.db, email="fan@test.io")  # user 1
        mac, user_mac = leads.make_token("unsubscribe", self.lead_row).split(".")[1], \
            lifecycle_emails.make_token(self.user).split(".")[1]
        self.tokens = [
            "²." + "a" * 32,                 # isdigit, not an int
            "²³." + mac,
            "١." + mac,                      # an Arabic-Indic 1: int() reads it as lead 1, with its real signature
            "１." + user_mac,                # a full-width 1, with user 1's real signature
            "1." + "é" * 32,                 # the right record, a signature that is not ASCII
            "1." + mac[:31] + "ü",
            "1." + "\u0131" * 32,
            "-1." + mac, "+1." + mac, "1_0." + mac, " 1." + mac, "1." + mac + "é", "1.", ".", "1", "∞.∞",
        ]

    def test_the_parsers_refuse_them(self):
        for token in self.tokens:
            with self.subTest(token=token):
                for purpose in ("confirm", "unsubscribe", "key"):
                    self.assertIsNone(leads.lead_for_token(self.db, purpose, token))
                self.assertIsNone(self.lifecycle.user_for_token(self.db, token))

    def test_every_lead_and_unsubscribe_route_answers_them_with_a_4xx(self):
        from urllib.parse import quote
        for token in self.tokens:
            with self.subTest(token=token):
                for limiter in (rate_limit.lead_link_limiter, rate_limit.api_limiter, rate_limit.heartbeat_limiter):
                    limiter.reset()
                answers = {
                    "/leads/confirm": self.client.post("/leads/confirm", json={"token": token}),
                    "/leads/unsubscribe": self.client.post("/leads/unsubscribe", json={"token": token}),
                    "/leads/unsubscribe/one-click": self.client.post(f"/leads/unsubscribe/one-click?t={quote(token)}"),
                    "/emails/unsubscribe": self.client.post("/emails/unsubscribe", json={"token": token}),
                    "/emails/unsubscribe/one-click": self.client.post(f"/emails/unsubscribe/one-click?t={quote(token)}"),
                }
                for path, r in answers.items():
                    self.assertIn(r.status_code, (400, 422), f"{path}: {r.status_code} {r.text[:120]}")
                # The pricing ping never says whether its key was one.
                seen = self.client.post("/leads/seen-pricing", json={"key": token})
                self.assertEqual(seen.status_code, 204, seen.text)
        self.assertEqual(self.lead().status, "subscribed")
        self.assertIsNone(self.lead().viewed_pricing_at)
        self.db.refresh(self.user)
        self.assertIsNone(self.user.email_opt_out_at)

    def test_real_tokens_still_work(self):
        self.assertEqual(leads.lead_for_token(self.db, "unsubscribe", leads.make_token("unsubscribe", self.lead_row)).id,
                         self.lead_row.id)
        self.assertEqual(self.lifecycle.user_for_token(self.db, self.lifecycle.make_token(self.user)).id, self.user.id)


# ─── The funnel ───────────────────────────────────────────────────────────────

class FunnelTest(LeadBase):
    def test_pricing_view_by_the_browsers_key_counts_once(self):
        key = self.post_lead(consent=False).json()["key"]
        self.assertEqual(self.client.post("/leads/seen-pricing", json={"key": key}).status_code, 204)
        first = self.lead().viewed_pricing_at
        self.assertIsNotNone(first)
        self.client.post("/leads/seen-pricing", json={"key": key})
        self.assertEqual(self.lead().viewed_pricing_at, first)
        self.assertEqual(self.client.post("/leads/seen-pricing", json={"key": "1.bogus"}).status_code, 204)

    def test_pricing_view_of_a_signed_in_accounts_own_lead(self):
        user = make_user(self.db, email="fan@test.io")
        self.post_lead(consent=False)
        token = main.create_access_token({"sub": user.id})
        self.client.post("/leads/seen-pricing", json={}, headers={"Authorization": f"Bearer {token}"})
        self.assertIsNotNone(self.lead().viewed_pricing_at)

    def test_signup_links_the_lead(self):
        self.post_lead(consent=False)
        with patch("main.send_verification_email", new=AsyncMock(return_value=False)):
            r = self.client.post("/auth/register", json={"email": "fan@test.io", "password": "Str0ng!Passw0rd#2026"})
        self.assertEqual(r.status_code, 200, r.text)
        lead = self.lead()
        self.assertEqual(lead.user_id, r.json()["user"]["id"])
        self.assertIsNotNone(lead.signed_up_at)

    def test_google_signup_links_the_lead(self):
        self.post_lead(consent=False)
        claims = {"sub": "g-123", "email": "fan@test.io", "email_verified": True}
        with patch("main.verify_google_id_token", return_value=claims):
            r = self.client.post("/auth/google", json={"credential": "x" * 40})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.lead().user_id, r.json()["user"]["id"])

    def test_a_paid_pack_marks_the_lead_paid(self):
        user = make_user(self.db, email="fan@test.io")
        self.post_lead(consent=False)
        old = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0
        try:
            self.assertTrue(main._apply_credit_purchase(self.db, checkout_event(user.id, 10)))
        finally:
            main.LAUNCH_BONUS_LIMIT = old
        self.assertIsNotNone(self.lead().paid_at)


# ─── The scheduled emails ─────────────────────────────────────────────────────

class ScheduleTest(LeadBase):
    def test_reminder_after_24h_but_never_within_48h_of_the_confirmation(self):
        self.captured()
        self.run_job(T0 + 23 * H)
        self.run_job(T0 + 25 * H)
        self.assertEqual(self.kinds(), ["Confirm RPForge updates"])
        self.run_job(T0 + 48 * H + timedelta(minutes=1))
        self.assertEqual(self.kinds(), ["Confirm RPForge updates", "Your RPForge account"])
        self.run_job(T0 + 200 * H)
        self.assertEqual(len(self.sent), 2, "one reminder, ever")

    def test_signup_stops_the_reminder(self):
        lead = self.captured()
        leads.link_signup(self.db, make_user(self.db, email="fan@test.io"), T0 + 2 * H)
        self.db.commit()
        self.run_job(T0 + 60 * H)
        self.assertEqual(len(self.sent), 1)
        self.assertIsNone(self.lead().reminder_sent_at)

    def test_an_account_found_by_email_also_stops_it(self):
        self.captured()
        make_user(self.db, email="fan@test.io")  # signed up without the link being made
        self.run_job(T0 + 60 * H)
        self.assertEqual(len(self.sent), 1)

    def test_pricing_email_24h_after_a_view_also_when_signed_up(self):
        lead = self.captured()
        leads.link_signup(self.db, make_user(self.db, email="fan@test.io"), T0 + 2 * H)
        self.db.commit()
        leads.mark_pricing_viewed(self.db, T0 + 30 * H, key=leads.make_token("key", lead))
        self.run_job(T0 + 50 * H)            # 20 h after the view: not yet
        self.assertEqual(len(self.sent), 1)
        self.run_job(T0 + 55 * H)
        self.assertEqual(self.kinds()[-1], "RPForge pricing")
        self.run_job(T0 + 300 * H)
        self.assertEqual(len(self.sent), 2, "one pricing email, ever")

    def test_three_emails_at_most_and_48h_between_any_two(self):
        lead = self.captured()
        leads.mark_pricing_viewed(self.db, T0 + 2 * H, key=leads.make_token("key", lead))
        times = [T0 + i * 6 * H for i in range(1, 60)]
        for t in times:
            self.run_job(t)
        self.assertEqual(self.kinds(), ["Confirm RPForge updates", "Your RPForge account", "RPForge pricing"])
        lead = self.lead()
        self.assertEqual(lead.emails_sent, 3)
        gaps = [lead.reminder_sent_at - lead.confirm_sent_at, lead.pricing_email_sent_at - lead.reminder_sent_at]
        self.assertTrue(all(g >= leads.MIN_GAP for g in gaps), gaps)

    def test_a_purchase_stops_every_email(self):
        lead = self.captured()
        leads.mark_pricing_viewed(self.db, T0 + 2 * H, key=leads.make_token("key", lead))
        user = make_user(self.db, email="fan@test.io")
        self.db.add(Purchase(id="p1", user_id=user.id, pack="starter", credits_purchased=10, amount=349,
                             currency="eur", payment_status="paid"))
        self.db.query(Lead).update({Lead.user_id: user.id})
        self.db.commit()
        for h in (50, 100, 150):
            self.run_job(T0 + h * H)
        self.assertEqual(len(self.sent), 1)

    def test_unconfirmed_leads_get_nothing_after_the_confirmation(self):
        lead = self.captured(confirm=False)
        leads.mark_pricing_viewed(self.db, T0 + 2 * H, key=leads.make_token("key", lead))
        for h in (50, 100, 150):
            self.run_job(T0 + h * H)
        self.assertEqual(self.kinds(), ["Confirm RPForge updates"])

    def test_a_failed_send_is_given_back_and_tried_again(self):
        self.captured()
        self.deliver = False
        self.run_job(T0 + 50 * H)
        lead = self.lead()
        self.assertEqual((lead.emails_sent, lead.reminder_sent_at), (1, None))
        self.assertEqual(lead.last_email_at, lead.confirm_sent_at)
        self.deliver = True
        self.run_job(T0 + 51 * H)
        self.assertEqual(self.lead().emails_sent, 2)

    def test_a_claim_is_taken_once(self):
        lead = self.captured()
        self.assertIsNotNone(leads.claim(self.db, lead.id, "reminder", T0 + 50 * H))
        self.assertIsNone(leads.claim(self.db, lead.id, "reminder", T0 + 50 * H))
        self.assertIsNone(leads.claim(self.db, lead.id, "pricing", T0 + 50 * H))

    def test_the_job_is_off_unless_enabled_but_retention_runs(self):
        self.captured()
        old_id = leads.capture(self.db, "old@test.io", False, "/", T0 - timedelta(days=200)).lead.id
        with patch.dict(os.environ, {"LEAD_EMAILS_ENABLED": ""}), \
                patch("main.SessionLocal", return_value=self.db) as _s:
            self.db.close = lambda: None  # the job closes its session; keep the test's
            self.assertEqual(asyncio.run(main._lead_emails_once(T0 + 60 * H)), 0)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.db.query(Lead).filter(Lead.id == old_id).count(), 0)


class HeldConfirmationTest(LeadBase):
    def test_a_confirmation_the_gap_held_back_goes_out_later_even_with_follow_ups_off(self):
        lead = self.captured()                                    # confirmed, emailed at T0
        token = leads.make_token("unsubscribe", lead)
        leads.unsubscribe(self.db, token, T0 + H)
        again = leads.capture(self.db, "fan@test.io", True, "/", T0 + 2 * H)   # ticks the box again
        self.assertTrue(again.confirm_due)
        self.assertFalse(asyncio.run(self.run_one(again.lead.id, "confirm", T0 + 2 * H)), "inside 48 h")
        sent = []

        async def record(to, subject, text, unsub, one_click):
            sent.append(subject)
            return True

        with patch.dict(os.environ, {"LEAD_EMAILS_ENABLED": ""}), \
                patch("main.SessionLocal", return_value=self.db), patch("email_sender.send_lead_email", side_effect=record):
            self.db.close = lambda: None
            asyncio.run(main._lead_emails_once(T0 + 50 * H))
        self.assertEqual(sent, ["Confirm RPForge updates"])


class RetentionTest(LeadBase):
    def test_an_old_address_that_ticks_the_box_again_is_kept(self):
        old = T0 - timedelta(days=400)
        lead = leads.capture(self.db, "back@test.io", True, "/", old).lead
        self.db.query(Lead).filter(Lead.id == lead.id).update({Lead.status: "unsubscribed"})
        self.db.commit()
        leads.capture(self.db, "back@test.io", True, "/", T0)
        self.assertEqual(leads.purge(self.db, T0 + H), 0)
        self.assertEqual(self.lead("back@test.io").status, "pending")
        self.assertEqual(leads.purge(self.db, T0 + leads.RETENTION + H), 1, "still deleted if never confirmed")


    def test_only_never_consented_or_never_confirmed_leads_expire(self):
        old = T0 - timedelta(days=181)
        for email, consent in (("nc@test.io", False), ("pending@test.io", True)):
            leads.capture(self.db, email, consent, "/", old)
        sub = leads.capture(self.db, "sub@test.io", True, "/", old).lead
        self.db.query(Lead).filter(Lead.id == sub.id).update({Lead.status: "subscribed"})
        unsub = leads.capture(self.db, "unsub@test.io", True, "/", old).lead
        self.db.query(Lead).filter(Lead.id == unsub.id).update({Lead.status: "unsubscribed"})
        leads.capture(self.db, "recent@test.io", False, "/", T0 - timedelta(days=10))
        self.db.commit()
        self.assertEqual(leads.purge(self.db, T0), 2)
        self.assertEqual(sorted(l.email for l in self.db.query(Lead).all()),
                         ["recent@test.io", "sub@test.io", "unsub@test.io"])


# ─── What the emails say ──────────────────────────────────────────────────────

class EmailContentTest(LeadBase):
    def bodies(self):
        lead = self.captured()
        leads.mark_pricing_viewed(self.db, T0 + 2 * H, key=leads.make_token("key", lead))
        self.run_job(T0 + 49 * H)
        self.run_job(T0 + 98 * H)
        return {m["subject"]: m["text"] for m in self.sent}

    def test_calm_and_true(self):
        for subject, text in self.bodies().items():
            self.assertNotIn("!", text + subject, subject)
            for word in ("guarantee", "best", "amazing", "free credits", "limited time", "hurry", "act now"):
                self.assertNotIn(word, text.lower(), (subject, word))

    def test_prices_come_from_pricing_py_when_sent(self):
        old = pricing.LAUNCH_PROMO_ENDS_AT
        try:
            from datetime import timezone
            pricing.LAUNCH_PROMO_ENDS_AT = datetime.now(timezone.utc) - timedelta(days=1)
            text = self.bodies()["RPForge pricing"]
        finally:
            pricing.LAUNCH_PROMO_ENDS_AT = old
        self.assertIn("10 credits for €4.99, 50 credits for €19.99", text)
        self.assertIn("from 20 credits for €7.00 a month", text)
        self.assertIn("A script costs 1 credit on Standard (smaller scripts), 4 on Advanced "
                      "(multi-file resources with a UI) and 8 on RPForge 2.0 (big systems)", text)
        self.assertNotIn("150", text)

    def test_the_provider_gets_plain_text_and_one_click_headers(self):
        provider = AsyncMock(return_value=True)
        with patch.dict(os.environ, {"EMAIL_PROVIDER": "resend", "EMAIL_DRY_RUN": "", "RESEND_API_KEY": "re_x"}), \
                patch.object(email_sender, "_send_resend", new=provider):
            ok = asyncio.run(REAL_SEND(
                "fan@test.io", "Subject", "Body", f"{FRONT}/email-updates?unsubscribe=1.x",
                f"{BACK}/leads/unsubscribe/one-click?t=1.x"))
        self.assertTrue(ok)
        args, kwargs = provider.await_args
        self.assertEqual(args[1:4], ("fan@test.io", "Subject", None), "no HTML part")
        self.assertEqual(kwargs["text"], "Body")
        self.assertEqual(kwargs["headers"], {
            "List-Unsubscribe": f"<{BACK}/leads/unsubscribe/one-click?t=1.x>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})

    def test_dry_run_without_a_provider_logs_and_counts_as_sent(self):
        with patch.dict(os.environ, {"EMAIL_PROVIDER": "none", "EMAIL_DRY_RUN": "", "RPFORGE_ENV": "development"}), \
                self.assertLogs("rpforge", level="WARNING") as logs:
            self.assertTrue(asyncio.run(REAL_SEND("fan@test.io", "S", "Body text", "u", "o")))
        self.assertIn("NOT sent", "\n".join(logs.output))

    def test_no_dry_run_by_default_in_production(self):
        with patch.dict(os.environ, {"EMAIL_PROVIDER": "none", "EMAIL_DRY_RUN": "", "RPFORGE_ENV": "production"}), \
                self.assertLogs("rpforge", level="ERROR") as logs:
            self.assertFalse(asyncio.run(REAL_SEND("fan@test.io", "S", "Body", "u", "o")))
        self.assertIn("NOT sent", "\n".join(logs.output))
        self.assertNotIn("Body", "\n".join(logs.output), "the body (its links) is never logged in production")

    def test_dry_run_can_be_forced_with_a_provider(self):
        provider = AsyncMock(return_value=True)
        with patch.dict(os.environ, {"EMAIL_PROVIDER": "resend", "EMAIL_DRY_RUN": "1"}), \
                patch.object(email_sender, "_send_resend", new=provider):
            self.assertTrue(asyncio.run(REAL_SEND("fan@test.io", "S", "B", "u", "o")))
        provider.assert_not_awaited()


REAL_SEND = email_sender.send_lead_email


class AdminLeadsTest(LeadBase):
    def test_funnel_counts(self):
        from admin_session import trust_admin_session
        admin = make_user(self.db, email="admin@test.io", is_admin=True)
        main.app.dependency_overrides[main.get_current_user] = lambda: admin
        trust_admin_session(main)
        a = self.captured("a@test.io")
        leads.capture(self.db, "b@test.io", False, "/", T0)
        leads.mark_pricing_viewed(self.db, T0, key=leads.make_token("key", a))
        r = self.client.get("/admin/leads")
        self.assertEqual(r.status_code, 200, r.text)
        f = r.json()["funnel"]
        self.assertEqual((f["total"], f["by_status"]["subscribed"], f["by_status"]["no_consent"],
                          f["viewed_pricing"]), (2, 1, 1, 1))
        self.assertEqual(len(r.json()["items"]), 2)


LEGAL_PAGE = Path(__file__).resolve().parents[2] / "frontend-react/src/pages/Legal.tsx"


def legal_section(heading: str) -> str:
    """One section's text from pages/Legal.tsx (escaped apostrophes undone), or ''."""
    import re
    src = LEGAL_PAGE.read_text(encoding="utf-8")
    m = re.search(r"\['" + re.escape(heading) + r"', [`'](.*?)[`']\],?\n", src)
    return m.group(1).replace("\\'", "'") if m else ""


class PolicyCopyTest(unittest.TestCase):
    """The Privacy Policy and the Terms say what the code does."""

    def test_privacy_policy_describes_the_lead_emails_as_coded(self):
        text = legal_section("Email updates")
        self.assertTrue(text, "the Privacy Policy has an Email updates section")
        self.assertIn(leads.CONSENT_TEXT, text)
        self.assertEqual(leads.MIN_GAP, timedelta(hours=48))
        self.assertIn("one email every 48 hours", text)
        self.assertEqual(leads.MAX_EMAILS, 3)
        self.assertIn("three in total, the confirmation included", text)
        self.assertEqual((leads.REMINDER_AFTER, leads.PRICING_AFTER), (timedelta(hours=24), timedelta(hours=24)))
        self.assertIn("24 hours after leaving your email", text)
        self.assertIn(f"deleted {leads.RETENTION.days} days after", text)
        self.assertIn("unsubscribe link", text)
        self.assertIn("we never email you", text)

    def test_terms_state_the_carry_over_and_the_cancellation(self):
        credits = legal_section("RPForge Credits")
        self.assertEqual(pricing.SUBSCRIPTION_PLAN["carry_over_pct"], 50)
        self.assertIn("up to half of that month's plan size", credits)
        self.assertIn("never carry over again", credits)
        self.assertIn("Credits from a one-time credit pack do not expire", credits)
        plans = legal_section("Monthly plans")
        self.assertIn("renews automatically every month", plans)
        self.assertIn("cancel at any time in your account with one click", plans)
        self.assertIn("takes effect from the next renewal", plans)

    def test_the_subscription_checkout_box_matches_the_server(self):
        from legal import SUBSCRIPTION_CONSENT_TEXT
        src = (Path(__file__).resolve().parents[2] / "frontend-react/src/lib/legal.ts").read_text()
        end = src.split('SUBSCRIPTION_CONSENT_END = "', 1)[1].split('";', 1)[0]
        self.assertEqual("I agree to the Terms of Service and Refund Policy" + end, SUBSCRIPTION_CONSENT_TEXT)


if __name__ == "__main__":
    unittest.main(verbosity=2)
