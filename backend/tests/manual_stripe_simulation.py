"""Stripe TEST-MODE walkthrough of packs, subscriptions, the new-buyer bonus
and the lead emails, against a running local backend. Not part of the
automated suite (the test_*.py loop skips manual_* files); it moves real test
money in the Stripe sandbox, never live money (a live key is refused).

Needs, running:
  - the backend on SIM_API (default http://localhost:8010), e.g. the fake-AI
    server (tests/manual_run_fake_chat_server.py) with DATABASE_URL = SIM_DB
    and STRIPE_WEBHOOK_SECRET = `stripe listen --print-secret`;
  - `stripe listen --forward-to localhost:8010/stripe/webhook` (the events:
    checkout.session.*, invoice.paid, invoice.payment_failed,
    customer.subscription.*);
  - a Python with Playwright for SIM_PAY_PYTHON (pays Checkout with 4242).

    SIM_DB=/path/demo.db JWT_SECRET=… STRIPE_SECRET_KEY=sk_test_… \\
    STRIPE_WEBHOOK_SECRET=whsec_… .venv/bin/python tests/manual_stripe_simulation.py

Renewals and cancellations at the period end use Stripe test clocks: each
subscribing customer is created on a clock, and advancing it makes Stripe
bill the next month (or end the plan) and send the real webhooks.
Lead emails are never sent: the scheduler runs here, in-process, with a
recording sender and simulated time, against the same database.
"""
import asyncio
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
os.environ["DATABASE_URL"] = f"sqlite:///{os.environ['SIM_DB']}"
os.environ.setdefault("EMAIL_PROVIDER", "none")

import httpx  # noqa: E402
import stripe  # noqa: E402

import leads  # noqa: E402
import main  # noqa: E402
from auth import create_access_token, hash_password  # noqa: E402
from models import LaunchBonus, Lead, Purchase, SessionLocal, Subscription, User  # noqa: E402

API = os.getenv("SIM_API", "http://localhost:8010")
FRONT = os.getenv("SIM_FRONT", "http://localhost:5173")
PAY_PYTHON = os.getenv("SIM_PAY_PYTHON", "python3")
stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
if not stripe.api_key.startswith("sk_test_"):
    sys.exit("refusing: STRIPE_SECRET_KEY is not a test-mode key")
RUN = datetime.utcnow().strftime("%H%M%S")
results: "list[tuple[str, bool, str]]" = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, bool(ok), detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  — ' + detail) if detail else ''}", flush=True)
    return ok


def db():
    return SessionLocal()


def make_user(tag: str, credits: int = 0) -> "tuple[int, str, str]":
    email = f"sim-{tag}-{RUN}@rpforge.local"
    s = db()
    try:
        u = User(email=email, password_hash=hash_password("SimBuyer!2026"), credits=credits,
                 generations_used=0, email_verified=True)
        s.add(u)
        s.commit()
        return u.id, email, create_access_token({"sub": u.id})
    finally:
        s.close()


def api(token: str, method: str, path: str, **kw) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}", "Origin": FRONT}
    return httpx.request(method, API + path, headers=headers, timeout=60, **kw)


def pay(url: str) -> bool:
    r = subprocess.run([PAY_PYTHON, os.path.join(os.path.dirname(__file__), "manual_pay_checkout.py"), url,
                        FRONT], capture_output=True, text=True, timeout=240)
    if r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-2000:])
    return r.returncode == 0


def wait_for(fn, timeout=90, every=2.0):
    end = time.time() + timeout
    while time.time() < end:
        value = fn()
        if value:
            return value
        time.sleep(every)
    return fn()


def balance(token: str) -> dict:
    return api(token, "GET", "/user/credits").json()


def user_row(uid: int):
    s = db()
    try:
        return s.query(User).filter(User.id == uid).one()
    finally:
        s.close()


def buy_pack(token: str, pack: str) -> bool:
    packs = httpx.get(API + "/credits/packs").json()
    body = {"pack": pack, "amount": packs[pack]["amount_cents"], "credits": packs[pack]["credits"],
            "currency": "eur", "terms_accepted": True, "terms_version": main.TERMS_VERSION,
            "refund_policy_version": main.REFUND_POLICY_VERSION,
            "success_url": f"{FRONT}/pricing?success=1&session_id={{CHECKOUT_SESSION_ID}}",
            "cancel_url": f"{FRONT}/pricing"}
    r = api(token, "POST", "/credits/purchase", json=body)
    if r.status_code != 200:
        print(r.text)
        return False
    return pay(r.json()["checkout_url"])


def clock_customer(uid: int, email: str) -> "tuple[str, str]":
    """A Stripe customer on its own test clock, set as the user's customer."""
    clock = stripe.test_helpers.TestClock.create(frozen_time=int(time.time()), name=f"sim-{uid}-{RUN}")
    customer = stripe.Customer.create(email=email, test_clock=clock.id, metadata={"user_id": str(uid)})
    s = db()
    try:
        s.query(User).filter(User.id == uid).update({User.stripe_customer_id: customer.id})
        s.commit()
    finally:
        s.close()
    return clock.id, customer.id


def subscribe(token: str, credits: int) -> bool:
    plan = httpx.get(API + "/credits/packs").json()["subscription"]
    option = next(o for o in plan["options"] if o["credits"] == credits)
    body = {"credits": credits, "amount": option["amount_cents"], "currency": "eur", "terms_accepted": True,
            "terms_version": main.TERMS_VERSION, "refund_policy_version": main.REFUND_POLICY_VERSION,
            "success_url": f"{FRONT}/pricing?subscribed=1&session_id={{CHECKOUT_SESSION_ID}}",
            "cancel_url": f"{FRONT}/pricing"}
    r = api(token, "POST", "/subscription/checkout", json=body)
    if r.status_code != 200:
        print(r.text)
        return False
    return pay(r.json()["checkout_url"])


def advance(clock_id: str, to: int) -> None:
    stripe.test_helpers.TestClock.advance(clock_id, frozen_time=to)
    wait_for(lambda: stripe.test_helpers.TestClock.retrieve(clock_id).status == "ready", timeout=180, every=3)


def sub_row(uid: int):
    s = db()
    try:
        return (s.query(Subscription).filter(Subscription.user_id == uid, Subscription.stripe_subscription_id.isnot(None))
                .order_by(Subscription.created_at.desc()).first())
    finally:
        s.close()


def purchases(uid: int, pack: "str | None" = None) -> list:
    s = db()
    try:
        q = s.query(Purchase).filter(Purchase.user_id == uid, Purchase.payment_status == "paid")
        if pack:
            q = q.filter(Purchase.pack == pack)
        return q.order_by(Purchase.created_at).all()
    finally:
        s.close()


def spend_one_standard(token: str) -> bool:
    """One real Standard chat build on the fake-AI server: the real hold."""
    conv = api(token, "POST", "/chat/conversations", json={"framework": "QBCore", "model": "standard"}).json()
    with httpx.stream("POST", f"{API}/chat/conversations/{conv['id']}/message", timeout=120,
                      headers={"Authorization": f"Bearer {token}", "Origin": FRONT},
                      json={"action": "build", "text": "A /lab command that processes on the server",
                            "framework": "QBCore", "model": "standard", "expected_credits": 1}) as r:
        body = "".join(r.iter_text())
    return '"type": "done"' in body


def replay(event_id: str) -> int:
    """Deliver a real Stripe event to the webhook again, freshly signed — what
    a Stripe retry looks like."""
    event = stripe.Event.retrieve(event_id)
    payload = json.dumps(json.loads(str(event))).encode()
    t = int(time.time())
    secret = os.environ["STRIPE_WEBHOOK_SECRET"]
    sig = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    return httpx.post(API + "/stripe/webhook", content=payload,
                      headers={"stripe-signature": f"t={t},v1={sig}", "content-type": "application/json"}).status_code


# ─── Scenarios ────────────────────────────────────────────────────────────────

def scenario_pack():
    print("\n1. Buy a pack → credits granted (+ new-buyer bonus for buyer 1)")
    uid, _email, token = make_user("pack")
    if not check("Checkout paid with 4242", buy_pack(token, "builder")):
        return
    got = wait_for(lambda: balance(token)["credits"] >= 50)
    b = balance(token)
    check("Builder pack credits on the balance", got, f"credits={b['credits']}")
    p = purchases(uid, "builder")
    check("Purchase row paid, granted once", len(p) == 1 and p[0].granted_at is not None,
          f"credits_granted={p[0].credits_granted if p else None} bonus={p[0].bonus_credits if p else None}")


def scenario_subscription():
    print("\n2. Subscribe 100/month → credits + expiry; spend; renewal with carry-over; replay; cancel")
    uid, email, token = make_user("sub")
    clock, _customer = clock_customer(uid, email)
    if not check("Subscription checkout paid with 4242", subscribe(token, 100)):
        return None
    granted = wait_for(lambda: balance(token).get("subscription_credits") == 100)
    b = balance(token)
    check("100 subscription credits granted", granted, json.dumps(b))
    row = wait_for(lambda: sub_row(uid))
    stripe_sub = stripe.Subscription.retrieve(row.stripe_subscription_id)
    period_end = stripe_sub["items"]["data"][0]["current_period_end"] if not stripe_sub.get("current_period_end") \
        else stripe_sub["current_period_end"]
    u = user_row(uid)
    check("Credits expire at Stripe's period end", u.sub_expires_at == datetime.utcfromtimestamp(period_end),
          f"sub_expires_at={u.sub_expires_at} stripe={datetime.utcfromtimestamp(period_end)}")
    view = api(token, "GET", "/subscription").json()
    check("Account shows the renewal date", view["subscription"]["renews_at"] == u.sub_expires_at.isoformat(),
          f"renews_at={view['subscription']['renews_at']} expires={view['credits']['expires_at']}")
    pack_before = u.credits
    check("Spend 1 Standard credit (a real chat build)", spend_one_standard(token))
    u = user_row(uid)
    check("Spend order: subscription credit first, pack credits untouched",
          (u.sub_carry_credits, u.sub_credits, u.credits) == (0, 99, pack_before),
          f"carry={u.sub_carry_credits} this_month={u.sub_credits} pack={u.credits}")

    print("   … advancing the test clock past the first month")
    advance(clock, period_end + 7200)
    renewed = wait_for(lambda: len(purchases(uid, "subscription")) >= 2, timeout=180, every=3)
    check("Renewal invoice paid and granted", renewed, f"subscription purchases={len(purchases(uid, 'subscription'))}")
    u = user_row(uid)
    check("Carry-over: 99 unused → 50 carried (half the plan), 100 new",
          (u.sub_carry_credits, u.sub_credits) == (50, 100),
          f"carry={u.sub_carry_credits} this_month={u.sub_credits} expires={u.sub_expires_at}")

    ev = [e for e in stripe.Event.list(type="invoice.paid", limit=20).data
          if ((e.data.object.get("parent") or {}).get("subscription_details") or {}).get("subscription") == row.stripe_subscription_id]
    if check("Found the renewal's invoice.paid event", bool(ev)):
        before = (len(purchases(uid, "subscription")), user_row(uid).sub_credits, user_row(uid).sub_carry_credits)
        status = replay(ev[0].id)
        after = (len(purchases(uid, "subscription")), user_row(uid).sub_credits, user_row(uid).sub_carry_credits)
        check("Replayed webhook accepted but grants nothing", status == 200 and before == after,
              f"http={status} before={before} after={after}")

    r = api(token, "POST", "/subscription/cancel")
    check("Cancel (one click)", r.status_code == 200 and r.json()["subscription"]["ends_at"] is not None,
          f"ends_at={r.json()['subscription'].get('ends_at') if r.status_code == 200 else r.text}")
    check("Stripe has cancel_at_period_end", stripe.Subscription.retrieve(row.stripe_subscription_id).cancel_at_period_end)
    u = user_row(uid)
    check("Credits stay until the period ends", balance(token)["subscription_credits"] == 150)
    print("   … advancing the test clock past the period end")
    end2 = int((u.sub_expires_at - datetime(1970, 1, 1)).total_seconds())
    advance(clock, end2 + 3600)
    ended = wait_for(lambda: sub_row(uid).status == "canceled", timeout=120, every=3)
    check("Subscription ended at the period end (customer.subscription.deleted)", ended,
          f"status={sub_row(uid).status}")
    check("No third invoice after cancel", len(purchases(uid, "subscription")) == 2)
    ended_at = stripe.Subscription.retrieve(row.stripe_subscription_id).get("ended_at")
    check("The bucket expires when Stripe ended the plan",
          ended_at is not None and user_row(uid).sub_expires_at == datetime.utcfromtimestamp(ended_at),
          f"sub_expires_at={user_row(uid).sub_expires_at} stripe ended_at={datetime.utcfromtimestamp(ended_at) if ended_at else None} "
          "(read-time expiry: the test clock runs ahead of the real one)")
    return uid


def scenario_failed_payment():
    print("\n3. Failed renewal payment → past_due with Stripe's invoice link")
    uid, email, token = make_user("fail")
    clock, customer = clock_customer(uid, email)
    if not check("Subscription checkout paid with 4242", subscribe(token, 20)):
        return
    wait_for(lambda: balance(token).get("subscription_credits") == 20)
    row = wait_for(lambda: sub_row(uid))
    pm = stripe.PaymentMethod.attach("pm_card_chargeCustomerFail", customer=customer)
    stripe.Customer.modify(customer, invoice_settings={"default_payment_method": pm.id})
    stripe.Subscription.modify(row.stripe_subscription_id, default_payment_method=pm.id)
    end = int((user_row(uid).sub_expires_at - datetime(1970, 1, 1)).total_seconds())
    advance(clock, end + 7200)
    failed = wait_for(lambda: api(token, "GET", "/subscription").json()["subscription"]["payment_failed"], timeout=180, every=3)
    view = api(token, "GET", "/subscription").json()["subscription"]
    check("Account says the payment failed, with the invoice link", failed and bool(view["invoice_url"]),
          f"status={view['status']}")
    check("No credits for the unpaid month", len(purchases(uid, "subscription")) == 1)


def scenario_bonus():
    print("\n4. New-buyer bonus: buyer 10 gets +3, buyer 11 doesn't")
    s = db()
    try:
        used = s.query(LaunchBonus).count()
        top = max([b.slot or 0 for b in s.query(LaunchBonus).all()] or [0])
        for i in range(max(0, main.LAUNCH_BONUS_LIMIT - 1 - used)):
            s.add(LaunchBonus(user_id=900000 + i + int(RUN), credits=3, slot=top + i + 1))
        s.commit()
        print(f"   seeded slots: {s.query(LaunchBonus).count()} of {main.LAUNCH_BONUS_LIMIT} used")
    finally:
        s.close()
    for n, expect in ((10, 3), (11, 0)):
        uid, _e, token = make_user(f"bonus{n}")
        if not check(f"Buyer {n}: Starter paid", buy_pack(token, "starter")):
            continue
        wait_for(lambda: balance(token)["credits"] >= 10)
        time.sleep(2)
        b = balance(token)["credits"]
        check(f"Buyer {n}: {'+3 bonus' if expect else 'no bonus'}", b == 10 + expect, f"credits={b}")


def scenario_leads():
    print("\n5. Leads: consent + double opt-in, reminder, pricing email, caps, stops (simulated time)")
    sent = []

    async def recorder(to, subject, text, unsub, one_click):
        sent.append((to, subject, unsub in text))
        return True

    email = f"lead-{RUN}@rpforge.local"
    r = httpx.post(API + "/leads", headers={"Origin": FRONT},
                   json={"email": email, "consent": True, "consent_text": leads.CONSENT_TEXT, "source": "/pricing"})
    check("Form with consent accepted", r.status_code == 200, r.text[:120])
    key = r.json()["key"]
    s = db()
    try:
        lead = s.query(Lead).filter(Lead.email == email).one()
        check("Lead pending, consent text stored, confirmation counted",
              (lead.status, lead.consent_text, lead.emails_sent) == ("pending", leads.CONSENT_TEXT, 1))
        token = leads.make_token("confirm", lead)
        t0 = lead.created_at
    finally:
        s.close()
    r = httpx.post(API + "/leads/confirm", headers={"Origin": FRONT}, json={"token": token})
    check("Confirmation link subscribes", r.status_code == 200 and r.json()["status"] == "subscribed")
    httpx.post(API + "/leads/seen-pricing", headers={"Origin": FRONT}, json={"key": key})

    def run(at):
        s2 = db()
        try:
            return asyncio.run(leads.run_due(s2, at, main._lead_facts(), FRONT, API, recorder))
        finally:
            s2.close()

    run(t0 + timedelta(hours=25))
    check("Nothing within 48 h of the confirmation", sent == [])
    run(t0 + timedelta(hours=49))
    check("Signup reminder after 24 h, ≥ 48 h after the last email",
          [x[1] for x in sent] == ["Your RPForge account"])
    run(t0 + timedelta(hours=60))
    check("No second email inside 48 h", len(sent) == 1)
    run(t0 + timedelta(hours=98))
    check("Pricing email for a pricing view without a purchase", [x[1] for x in sent][-1:] == ["RPForge pricing"])
    run(t0 + timedelta(days=30))
    check("Three emails in total, then nothing", len(sent) == 2, "confirmation + reminder + pricing = 3")
    check("Every email has its unsubscribe link", all(x[2] for x in sent))

    email2 = f"lead2-{RUN}@rpforge.local"
    httpx.post(API + "/leads", headers={"Origin": FRONT}, json={"email": email2, "consent": False, "source": "/"})
    sent.clear()
    run(datetime.utcnow() + timedelta(days=5))
    check("A lead without consent is never emailed", not any(x[0] == email2 for x in sent))

    email3 = f"lead3-{RUN}@rpforge.local"
    r = httpx.post(API + "/leads", headers={"Origin": FRONT},
                   json={"email": email3, "consent": True, "consent_text": leads.CONSENT_TEXT, "source": "/"})
    s = db()
    try:
        lead3 = s.query(Lead).filter(Lead.email == email3).one()
        httpx.post(API + "/leads/confirm", headers={"Origin": FRONT}, json={"token": leads.make_token("confirm", lead3)})
        unsub = leads.make_token("unsubscribe", lead3)
        t3 = lead3.created_at
    finally:
        s.close()
    httpx.post(f"{API}/leads/unsubscribe/one-click?t={unsub}")
    sent.clear()
    run(t3 + timedelta(days=5))
    check("One-click unsubscribe stops every email", sent == [])


if __name__ == "__main__":
    print(f"API {API} · DB {os.environ['SIM_DB']} · Stripe test mode")
    scenario_pack()
    scenario_subscription()
    scenario_failed_payment()
    scenario_bonus()
    scenario_leads()
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    sys.exit(1 if failed else 0)
