"""Meta Pixel + Conversions API (meta_tracking.py, 2026-12-18): off unless
configured, nothing without the buyer's consent, the Purchase payload's shape
(hashed email, event_id = the Stripe Checkout Session id, the EUR value paid),
sent once per purchase after the webhook has answered, and a Meta that times
out or fails never touches the webhook or the credit grant."""
import asyncio
import hashlib
import hmac
import json
import os
import sys
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import main
import meta_tracking
import pricing
import rate_limit
from legal import REFUND_POLICY_VERSION, TERMS_VERSION
from models import MetaEvent, Purchase, Subscription, User, get_db
from admin_session import trust_admin_session
from test_credits import checkout_event, make_session, make_user
from test_subscriptions import invoice_event, make_row, ts
from first_price_table import setUpModule, tearDownModule  # noqa: F401  (today's price table only)

TOKEN = "test-capi-token-not-real"
PIXEL = "1234567890123456"
ON = {"META_TRACKING_ENABLED": "1", "META_PIXEL_ID": PIXEL, "META_CAPI_TOKEN": TOKEN,
      "META_TEST_EVENT_CODE": "", "APP_FRONTEND_URL": "https://example.com"}
OFF = {"META_TRACKING_ENABLED": "", "META_PIXEL_ID": "", "META_CAPI_TOKEN": "", "META_TEST_EVENT_CODE": "",
       "APP_FRONTEND_URL": "https://example.com"}
SECRET = "whsec_meta_test"
FBP = "fb.1.1734500000000.1234567890"
FBC = "fb.1.1734500000000.IwAR2abc_DEF-ghi"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Test"


class FakeMeta:
    """Stands in for graph.facebook.com: records every request and answers
    with the next of `answers` (a status code, or an exception to raise)."""

    def __init__(self, *answers):
        self.answers = list(answers) or [200]
        self.requests = []

    def handler(self, request: httpx.Request):
        self.requests.append(request)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        body = {"events_received": 1} if answer < 300 else {"error": {"message": f"bad {TOKEN}", "code": 100}}
        return httpx.Response(answer, json=body)

    def client(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler), timeout=1)

    def bodies(self):
        return [json.loads(r.content) for r in self.requests]


def waiting_row(db, user, session_id, kind="pack", **context):
    values = dict(fbp=FBP, fbc=FBC, client_ip="203.0.113.7", user_agent=UA,
                  source_url="https://example.com/pricing")
    values.update(context)
    row = MetaEvent(event_name="Purchase", event_id=session_id, user_id=user.id, kind=kind, status="waiting",
                    created_at=datetime.utcnow(), **values)
    db.add(row)
    db.commit()
    return row


class SwitchTest(unittest.TestCase):
    """Every part needs the flag and a Pixel id; the server events the token too."""

    def test_off_by_default_and_with_anything_missing(self):
        with patch.dict(os.environ, OFF):
            self.assertFalse(meta_tracking.tracking_on())
            self.assertFalse(meta_tracking.server_events_on())
            self.assertEqual(meta_tracking.stripe_metadata(True), {})
        for missing in ("META_TRACKING_ENABLED", "META_PIXEL_ID", "META_CAPI_TOKEN"):
            with self.subTest(missing=missing), patch.dict(os.environ, {**ON, missing: ""}):
                self.assertFalse(meta_tracking.server_events_on())
        with patch.dict(os.environ, {**ON, "META_CAPI_TOKEN": ""}):
            self.assertTrue(meta_tracking.tracking_on())     # the browser may run without the token
        for flag in ("0", "false", "no", "off"):
            with patch.dict(os.environ, {**ON, "META_TRACKING_ENABLED": flag}):
                self.assertFalse(meta_tracking.tracking_on(), flag)

    def test_a_pixel_id_is_digits_only(self):
        for bad in ("123/../me", "12 34", "abc", "1" * 40):
            with patch.dict(os.environ, {**ON, "META_PIXEL_ID": bad}):
                self.assertEqual(meta_tracking.pixel_id(), "", bad)
                self.assertFalse(meta_tracking.tracking_on())

    def test_on(self):
        with patch.dict(os.environ, ON):
            self.assertTrue(meta_tracking.server_events_on())
            self.assertEqual(meta_tracking.stripe_metadata(True), {"meta_consent": "1"})
            self.assertEqual(meta_tracking.stripe_metadata(False), {"meta_consent": "0"})

    def test_graph_version_default_and_override(self):
        with patch.dict(os.environ, {"META_GRAPH_VERSION": ""}):
            self.assertEqual(meta_tracking.graph_version(), meta_tracking.DEFAULT_GRAPH_VERSION)
        with patch.dict(os.environ, {"META_GRAPH_VERSION": "v27.0"}):
            self.assertEqual(meta_tracking.graph_version(), "v27.0")
        with patch.dict(os.environ, {"META_GRAPH_VERSION": "v1/../x"}):
            self.assertEqual(meta_tracking.graph_version(), meta_tracking.DEFAULT_GRAPH_VERSION)

    def test_config_endpoint(self):
        client = TestClient(main.app)
        rate_limit.api_limiter.reset()
        with patch.dict(os.environ, OFF):
            self.assertEqual(client.get("/meta/config").json(), {"enabled": False})
        with patch.dict(os.environ, ON):
            r = client.get("/meta/config")
        self.assertEqual(r.json(), {"enabled": True})
        self.assertNotIn(TOKEN, r.text)


class CleaningTest(unittest.TestCase):
    allowed = staticmethod(lambda url: url.startswith("https://example.com/"))

    def test_cookies(self):
        self.assertEqual(meta_tracking.clean_fbp(FBP), FBP)
        self.assertEqual(meta_tracking.clean_fbc(FBC), FBC)
        for bad in ("", "fb.1.x.y", "fb.1.1734500000000.1234<script>", "x" * 50, None, 12):
            self.assertIsNone(meta_tracking.clean_fbp(bad), bad)
            self.assertIsNone(meta_tracking.clean_fbc(bad), bad)

    def test_page_url_loses_its_query_and_must_be_ours(self):
        self.assertEqual(meta_tracking.clean_page_url("https://example.com/pricing?token=abc#x", self.allowed),
                         "https://example.com/pricing")
        self.assertIsNone(meta_tracking.clean_page_url("https://evil.example/pricing", self.allowed))
        self.assertIsNone(meta_tracking.clean_page_url(None, self.allowed))

    def test_ip_and_user_agent(self):
        self.assertEqual(meta_tracking.clean_ip("203.0.113.7"), "203.0.113.7")
        self.assertEqual(meta_tracking.clean_ip("2001:db8::1"), "2001:db8::1")
        self.assertIsNone(meta_tracking.clean_ip("unknown"))
        self.assertEqual(meta_tracking.clean_user_agent("a\x00b\nc"), "abc")
        self.assertEqual(len(meta_tracking.clean_user_agent("x" * 2000)), 512)

    def test_no_consent_no_context(self):
        args = dict(fbp=FBP, fbc=FBC, page_url="https://example.com/pricing", ip="203.0.113.7",
                    user_agent=UA, allowed_url=self.allowed)
        with patch.dict(os.environ, ON):
            self.assertIsNone(meta_tracking.checkout_context(False, **args))
            self.assertEqual(meta_tracking.checkout_context(True, **args)["fbc"], FBC)
        with patch.dict(os.environ, OFF):
            self.assertIsNone(meta_tracking.checkout_context(True, **args))


class PayloadTest(unittest.TestCase):
    """The Purchase body: what Meta needs, the hashed email, and nothing else
    about the person."""

    def row(self, **over):
        values = dict(event_name="Purchase", event_id="cs_test_abc", user_id=1, kind="pack", status="sending",
                      fbp=FBP, fbc=FBC, client_ip="203.0.113.7", user_agent=UA,
                      source_url="https://example.com/pricing", value_cents=499, currency="eur")
        values.update(over)
        return MetaEvent(**values)

    def test_shape(self):
        now = datetime(2026, 12, 18, 12, 0, 0)
        with patch.dict(os.environ, ON):
            body = meta_tracking.purchase_payload(self.row(), "  Buyer@Example.COM ", ts(now) - 60, now)
        self.assertNotIn("test_event_code", body)
        self.assertNotIn("access_token", body)       # added only on the wire
        [event] = body["data"]
        self.assertEqual(event["event_name"], "Purchase")
        self.assertEqual(event["event_id"], "cs_test_abc")
        self.assertEqual(event["event_time"], ts(now) - 60)
        self.assertEqual(event["action_source"], "website")
        self.assertEqual(event["event_source_url"], "https://example.com/pricing")
        self.assertEqual(event["custom_data"]["currency"], "EUR")
        self.assertEqual(event["custom_data"]["value"], 4.99)
        expected = hashlib.sha256(b"buyer@example.com").hexdigest()
        self.assertEqual(event["user_data"], {"em": [expected], "client_ip_address": "203.0.113.7",
                                              "client_user_agent": UA, "fbp": FBP, "fbc": FBC})
        self.assertNotIn("buyer", json.dumps(body).lower())   # the address itself never goes out

    def test_missing_context_is_left_out_and_the_time_is_never_ahead(self):
        now = datetime(2026, 12, 18, 12, 0, 0)
        row = self.row(fbp=None, fbc=None, client_ip=None, source_url=None, value_cents=1999)
        with patch.dict(os.environ, ON):
            body = meta_tracking.purchase_payload(row, "b@x.io", ts(now) + 3600, now, test_code="TEST123")
        [event] = body["data"]
        self.assertEqual(set(event["user_data"]), {"em", "client_user_agent"})
        self.assertEqual(event["event_source_url"], "https://example.com/pricing")
        self.assertEqual(event["event_time"], ts(now))
        self.assertEqual(event["custom_data"]["value"], 19.99)
        self.assertEqual(body["test_event_code"], "TEST123")


class WebhookBase(unittest.TestCase):
    """The real /stripe/webhook with a signed event; Meta is FakeMeta."""

    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db, email="Buyer@Test.io")
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        self.fake = FakeMeta()
        self._patches = [
            patch.dict(os.environ, {**ON, "STRIPE_WEBHOOK_SECRET": SECRET}),
            patch.object(main, "SessionLocal", sessionmaker(bind=self.engine)),
            patch.object(meta_tracking, "_client", lambda: self.fake.client()),
        ]
        for p in self._patches:
            p.start()
        self.old_limit = main.LAUNCH_BONUS_LIMIT
        main.LAUNCH_BONUS_LIMIT = 0
        rate_limit.api_limiter.reset()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        main.LAUNCH_BONUS_LIMIT = self.old_limit
        main.app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def post(self, event):
        payload = json.dumps(event).encode()
        t = int(time.time())
        sig = hmac.new(SECRET.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
        return self.client.post("/stripe/webhook", content=payload,
                                headers={"stripe-signature": f"t={t},v1={sig}", "content-type": "application/json"})

    def credits(self):
        self.db.expire_all()
        return self.db.get(User, self.user.id).credits

    def meta_row(self, session_id):
        self.db.expire_all()
        return self.db.query(MetaEvent).filter(MetaEvent.event_id == session_id).one()


class PackPurchaseTest(WebhookBase):
    def setUp(self):
        super().setUp()
        self.event = checkout_event(self.user.id, 10, event_id="evt_meta_1")
        self.session_id = self.event["data"]["object"]["id"]
        self.amount = self.event["data"]["object"]["amount_total"]

    def test_sent_once_with_the_session_id_the_value_and_the_hashed_email(self):
        waiting_row(self.db, self.user, self.session_id)
        self.assertEqual(self.post(self.event).status_code, 200)
        self.assertEqual(self.credits(), 10)
        [request] = self.fake.requests
        self.assertEqual(str(request.url),
                         f"https://graph.facebook.com/{meta_tracking.DEFAULT_GRAPH_VERSION}/{PIXEL}/events")
        self.assertNotIn(TOKEN, str(request.url))        # the token only in the body
        body = self.fake.bodies()[0]
        self.assertEqual(body["access_token"], TOKEN)
        [event] = body["data"]
        self.assertEqual(event["event_id"], self.session_id)
        self.assertEqual(event["custom_data"], {"currency": "EUR", "value": self.amount / 100,
                                                "content_name": "RPForge credit pack"})
        self.assertEqual(event["user_data"]["em"], [hashlib.sha256(b"buyer@test.io").hexdigest()])
        self.assertEqual(event["user_data"]["fbc"], FBC)
        row = self.meta_row(self.session_id)
        self.assertEqual((row.status, row.http_status, row.attempts, row.value_cents), ("sent", 200, 1, self.amount))
        # The browser context is gone once the event is out.
        self.assertEqual((row.fbp, row.fbc, row.client_ip, row.user_agent, row.source_url), (None,) * 5)
        # Stripe delivers the event again, and another event names the same session: nothing more.
        self.assertEqual(self.post(self.event).status_code, 200)
        again = checkout_event(self.user.id, 10, event_id="evt_meta_2")
        again["data"]["object"]["id"] = self.session_id
        self.post(again)
        self.assertEqual(len(self.fake.requests), 1)

    def test_no_consent_no_row_no_call(self):
        self.assertEqual(self.post(self.event).status_code, 200)
        self.assertEqual(self.credits(), 10)
        self.assertEqual(self.fake.requests, [])

    def test_disabled_no_call_even_with_a_row(self):
        waiting_row(self.db, self.user, self.session_id)
        with patch.dict(os.environ, {"META_TRACKING_ENABLED": "0"}):
            self.assertEqual(self.post(self.event).status_code, 200)
        self.assertEqual(self.credits(), 10)
        self.assertEqual(self.fake.requests, [])
        self.assertEqual(self.meta_row(self.session_id).status, "waiting")

    def test_a_meta_timeout_never_touches_the_webhook_or_the_grant(self):
        waiting_row(self.db, self.user, self.session_id)
        self.fake.answers = [httpx.ReadTimeout("slow")]
        self.assertEqual(self.post(self.event).status_code, 200)
        self.assertEqual(self.credits(), 10)
        self.assertEqual(len(self.fake.requests), 2)       # one retry
        row = self.meta_row(self.session_id)
        self.assertEqual((row.status, row.attempts, row.error), ("failed", 2, "timeout"))
        self.assertEqual(self.db.query(Purchase).one().payment_status, "paid")

    def test_a_server_error_is_retried_once(self):
        waiting_row(self.db, self.user, self.session_id)
        self.fake.answers = [503, 200]
        self.post(self.event)
        row = self.meta_row(self.session_id)
        self.assertEqual((row.status, row.attempts, row.http_status), ("sent", 2, 200))

    def test_a_refusal_is_not_retried_and_the_token_is_never_stored(self):
        waiting_row(self.db, self.user, self.session_id)
        self.fake.answers = [400]
        self.assertEqual(self.post(self.event).status_code, 200)
        row = self.meta_row(self.session_id)
        self.assertEqual((row.status, row.attempts, row.http_status), ("failed", 1, 400))
        self.assertNotIn(TOKEN, row.error)
        self.assertIn("[token]", row.error)

    def test_a_raising_sender_still_answers_200(self):
        waiting_row(self.db, self.user, self.session_id)
        with patch.object(meta_tracking, "post_event", side_effect=RuntimeError("boom")):
            self.assertEqual(self.post(self.event).status_code, 200)
        self.assertEqual(self.credits(), 10)

    def test_test_event_code(self):
        waiting_row(self.db, self.user, self.session_id)
        with patch.dict(os.environ, {"META_TEST_EVENT_CODE": "TEST4242"}):
            self.post(self.event)
        self.assertEqual(self.fake.bodies()[0]["test_event_code"], "TEST4242")
        self.assertTrue(self.meta_row(self.session_id).test)

    def test_an_unpaid_or_refused_checkout_sends_nothing(self):
        waiting_row(self.db, self.user, self.session_id)
        unpaid = checkout_event(self.user.id, 10, event_id="evt_meta_3")
        unpaid["data"]["object"].update(id=self.session_id, payment_status="unpaid")
        self.post(unpaid)
        self.assertEqual(self.fake.requests, [])


class SubscriptionPurchaseTest(WebhookBase):
    def setUp(self):
        super().setUp()
        self.row = make_row(self.db, self.user, 20, id="ref_meta", stripe_checkout_session_id="cs_sub_meta")
        start = datetime.utcnow().replace(microsecond=0)
        self.first = invoice_event(self.user.id, "ref_meta", 20, self.row.amount_cents, start,
                                   start + timedelta(days=30))

    def test_the_first_invoice_is_the_purchase_under_the_checkout_session_id(self):
        waiting_row(self.db, self.user, "cs_sub_meta", kind="subscription")
        self.assertEqual(self.post(self.first).status_code, 200)
        [event] = self.fake.bodies()[0]["data"]
        self.assertEqual(event["event_id"], "cs_sub_meta")
        self.assertEqual(event["custom_data"]["value"], self.row.amount_cents / 100)
        self.assertEqual(event["custom_data"]["content_name"], "RPForge monthly plan")
        self.assertEqual(self.meta_row("cs_sub_meta").status, "sent")

    def test_a_renewal_is_not_a_purchase(self):
        waiting_row(self.db, self.user, "cs_sub_meta", kind="subscription")
        start = datetime.utcnow().replace(microsecond=0)
        renewal = invoice_event(self.user.id, "ref_meta", 20, self.row.amount_cents, start,
                                start + timedelta(days=30), event_id="evt_renew", invoice_id="in_2",
                                reason="subscription_cycle")
        self.assertEqual(self.post(renewal).status_code, 200)
        self.assertEqual(self.fake.requests, [])


class CheckoutCaptureTest(unittest.TestCase):
    """/credits/purchase and /subscription/checkout keep the browser context
    with consent only, and record the choice in Stripe's metadata."""

    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db, email="buyer@test.io")
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.user
        self.seen = {}
        rate_limit.api_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def buy(self, **extra):
        async def checkout(**kw):
            self.seen = kw
            return {"id": "cs_pack_1", "url": "https://checkout.stripe.com/c/pay/cs_pack_1"}
        pack = pricing.packs_on_sale()["starter"]
        body = {"pack": "starter", "terms_accepted": True, "terms_version": TERMS_VERSION,
                "refund_policy_version": REFUND_POLICY_VERSION, "amount": main.current_price_cents("starter"),
                "credits": pack["credits"], "bonus_credits": pricing.pack_bonus_credits("starter"),
                "currency": "eur", "success_url": "https://example.com/pricing?success=1",
                "cancel_url": "https://example.com/pricing", **extra}
        with patch.object(main, "create_credit_checkout", checkout):
            return self.client.post("/credits/purchase", json=body,
                                    headers={"user-agent": UA, "cf-connecting-ip": "203.0.113.9"})

    CONSENT = {"marketing_consent": True, "fbp": FBP, "fbc": FBC,
               "page_url": "https://example.com/pricing?session_id=x"}

    def test_with_consent(self):
        with patch.dict(os.environ, {**ON, "CLIENT_IP_HEADER": "cf-connecting-ip"}):
            r = self.buy(**self.CONSENT)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.seen["extra_metadata"], {"meta_consent": "1"})
        row = self.db.query(MetaEvent).one()
        self.assertEqual((row.event_id, row.kind, row.status, row.user_id), ("cs_pack_1", "pack", "waiting", self.user.id))
        self.assertEqual((row.fbp, row.fbc, row.client_ip, row.user_agent, row.source_url),
                         (FBP, FBC, "203.0.113.9", UA, "https://example.com/pricing"))

    def test_without_consent(self):
        with patch.dict(os.environ, ON):
            r = self.buy(marketing_consent=False, fbp=FBP, fbc=FBC)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.seen["extra_metadata"], {"meta_consent": "0"})
        self.assertEqual(self.db.query(MetaEvent).count(), 0)

    def test_off_changes_nothing(self):
        with patch.dict(os.environ, OFF):
            r = self.buy(**self.CONSENT)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.seen["extra_metadata"], {})
        self.assertEqual(self.db.query(MetaEvent).count(), 0)

    def test_bad_cookies_never_stop_a_checkout(self):
        with patch.dict(os.environ, ON):
            r = self.buy(marketing_consent=True, fbp="nonsense", fbc="<x>", page_url="https://evil.example/")
        self.assertEqual(r.status_code, 200, r.text)
        row = self.db.query(MetaEvent).one()
        self.assertEqual((row.fbp, row.fbc, row.source_url), (None, None, None))

    def test_a_subscription_checkout(self):
        seen = {}

        def create(customer, credits, amount, user_id, sub_ref, success, cancel, promo=None,
                   full_rollover_months=0, **kw):
            seen.update(kw, sub_ref=sub_ref)
            return {"id": "cs_sub_1", "url": "https://checkout.stripe.com/c/test"}
        body = dict(credits=100, amount=pricing.subscription_price_cents(100), currency="eur", terms_accepted=True,
                    terms_version=TERMS_VERSION, refund_policy_version=REFUND_POLICY_VERSION,
                    success_url="https://example.com/pricing?subscribed=1",
                    cancel_url="https://example.com/pricing", **self.CONSENT)
        with patch.dict(os.environ, ON), \
                patch("stripe_handler.ensure_customer", side_effect=lambda *a: "cus_1"), \
                patch("stripe_handler.create_subscription_checkout", side_effect=create):
            r = self.client.post("/subscription/checkout", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(seen["extra_metadata"], {"meta_consent": "1"})
        row = self.db.query(MetaEvent).one()
        self.assertEqual((row.event_id, row.kind), ("cs_sub_1", "subscription"))
        self.assertEqual(self.db.query(Subscription).one().stripe_checkout_session_id, "cs_sub_1")

    def test_purchase_status_carries_the_amount(self):
        self.db.add(Purchase(id="p1", user_id=self.user.id, pack="starter", credits_purchased=10, amount=499,
                             currency="eur", stripe_session_id="cs_done", amount_paid=499, paid_currency="eur"))
        self.db.commit()
        r = self.client.get("/credits/purchase-status?session_id=cs_done")
        self.assertEqual((r.json()["amount"], r.json()["currency"]), (499, "eur"))


class AdminAndRetentionTest(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        self.user = make_user(self.db)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def add(self, session_id, status, created, sent=None, **kw):
        self.db.add(MetaEvent(event_name="Purchase", event_id=session_id, user_id=self.user.id, kind="pack",
                              status=status, created_at=created, sent_at=sent, **kw))
        self.db.commit()

    def test_summary(self):
        now = datetime.utcnow()
        self.add("cs_a", "sent", now - timedelta(days=2), now - timedelta(days=2), http_status=200)
        self.add("cs_b", "sent", now - timedelta(days=9), now - timedelta(days=9), http_status=200)
        self.add("cs_c", "failed", now - timedelta(hours=1), now - timedelta(hours=1), http_status=400, error="bad")
        self.add("cs_d", "waiting", now)
        with patch.dict(os.environ, ON):
            out = meta_tracking.admin_summary(self.db, now)
        self.assertTrue(out["enabled"] and out["server_events"])
        self.assertEqual((out["purchases_sent_7d"], out["purchases_failed_7d"], out["waiting"]), (1, 1, 1))
        self.assertEqual((out["last_event"]["status"], out["last_event"]["http_status"]), ("failed", 400))
        self.assertNotIn(TOKEN, json.dumps(out))
        with patch.dict(os.environ, OFF):
            self.assertFalse(meta_tracking.admin_summary(self.db, now)["enabled"])

    def test_the_overview_has_the_panel(self):
        client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[main.get_current_user] = lambda: self.user
        self.user.is_admin = True
        self.db.commit()
        trust_admin_session(main)
        rate_limit.api_limiter.reset()
        try:
            with patch.dict(os.environ, OFF):
                r = client.get("/admin/overview")
        finally:
            main.app.dependency_overrides.clear()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["meta_tracking"]["enabled"], False)

    def test_purge(self):
        now = datetime.utcnow()
        self.add("cs_old_wait", "waiting", now - timedelta(days=9), fbp=FBP)
        self.add("cs_new_wait", "waiting", now - timedelta(days=1), fbp=FBP)
        self.add("cs_old_sent", "sent", now - timedelta(days=91), now - timedelta(days=91))
        self.add("cs_new_sent", "sent", now - timedelta(days=30), now - timedelta(days=30))
        self.assertEqual(meta_tracking.purge(self.db, now), {"meta_unsent": 1, "meta_finished": 1})
        left = {r.event_id for r in self.db.query(MetaEvent).all()}
        self.assertEqual(left, {"cs_new_wait", "cs_new_sent"})


class RegistrationFlagTest(unittest.TestCase):
    """/auth/verify says when it is what verified the account — the page's
    CompleteRegistration, once per account."""

    def test_newly_verified_once(self):
        db, engine = make_session()
        user = make_user(db, email="new@test.io", email_verified=False)
        client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: db
        rate_limit.api_limiter.reset()
        try:
            token = main.create_email_token(user.id)
            first = client.post("/auth/verify", json={"token": token})
            second = client.post("/auth/verify", json={"token": token})
        finally:
            main.app.dependency_overrides.clear()
            db.close()
            engine.dispose()
        self.assertEqual(first.status_code, 200, first.text)
        self.assertTrue(first.json()["newly_verified"])
        self.assertFalse(second.json()["newly_verified"])


class PolicyCopyTest(unittest.TestCase):
    """The Privacy Policy's Meta section says what the code does, with its numbers."""

    def text(self):
        from test_leads import legal_section
        return legal_section("Meta Pixel and Conversions API")

    def test_the_section_exists_and_names_consent(self):
        text = self.text()
        self.assertTrue(text, "the Privacy Policy has a Meta Pixel and Conversions API section")
        self.assertIn("only if you accept Marketing in the cookie banner", text)
        self.assertIn("nothing of Meta's loads on this site and we send Meta nothing about you", text)

    def test_what_is_sent_and_how_long_it_is_kept(self):
        text = self.text()
        for phrase in ("_fbp", "_fbc", "your IP address", "user agent", "hashed with SHA-256",
                       "the checkout's identifier", "never sent to Meta"):
            self.assertIn(phrase, text)
        self.assertIn(f"an unsent one is deleted after {meta_tracking.CONTEXT_RETENTION.days} days", text)
        self.assertIn(f"for {meta_tracking.EVENT_RETENTION.days} days", text)

    def test_the_payload_carries_no_other_personal_data(self):
        """What the policy lists is all the server event's user_data holds."""
        row = MetaEvent(event_name="Purchase", event_id="cs_1", user_id=1, kind="pack", fbp="fb.1.1734500000000.1",
                        fbc=None, client_ip="203.0.113.9", user_agent="UA", source_url=None, value_cents=499,
                        currency="eur")
        body = meta_tracking.purchase_payload(row, "Buyer@Example.com", 1_766_000_000, datetime(2026, 12, 18, 12, 0))
        self.assertEqual(set(body["data"][0]["user_data"]) - {"em", "client_ip_address", "client_user_agent", "fbp", "fbc"},
                         set())

    def test_providers_and_legal_bases_name_meta(self):
        from test_leads import legal_section
        self.assertIn("Meta Platforms Ireland Limited", legal_section("Providers and sharing"))
        self.assertIn("based on your consent", legal_section("Purposes and legal bases"))
        self.assertIn("described under Meta Pixel and Conversions API", legal_section("Browser storage and analytics"))


if __name__ == "__main__":
    unittest.main()
