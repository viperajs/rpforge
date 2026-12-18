"""Stripe integration — prepaid credit packs (one-time payments) and the monthly
credit subscription (2026-10-18).

Pack prices (regular + launch) and the subscription's price grid live in
pricing.py; the caller passes the amount to charge, which it has already
recorded (Purchase row / Subscription row). Prices are set inline via
price_data. A subscription's price needs a Product: SUBSCRIPTION_PRODUCT_ID,
created on first use with that fixed id, so nothing has to exist in the
dashboard beforehand.
Charged in EUR (base + settlement — matches a EUR payout account); Stripe Adaptive
Pricing (a dashboard toggle, no code) presents the customer's local-currency
equivalent at checkout.
"""

import functools
import os
from typing import Optional

import anyio
import stripe

from dotenv import load_dotenv

load_dotenv()

stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")

import pricing
from pricing import CREDIT_PACKS, CURRENCY  # noqa: F401  (re-exported)

SUBSCRIPTION_PRODUCT_ID = os.getenv("STRIPE_SUBSCRIPTION_PRODUCT_ID", "rpforge_monthly_credits")
# How long /credits/purchase waits for Stripe to create its Checkout Session
# (stripe-python's own client waits up to 80 s).
STRIPE_CHECKOUT_TIMEOUT_SECONDS = 30
_product_ready = False


async def create_credit_checkout(
    pack: str,
    amount_cents: int,
    user_email: str,
    user_id: int,
    success_url: str,
    cancel_url: str,
    purchase_id: str,
    bonus_credits: int = 0,
    promo: Optional[str] = None,
    credit_unit: int = 1,
    extra_metadata: Optional[dict] = None,
) -> dict:
    """`bonus_credits` / `promo`: the pack promo the server decided for this
    checkout (pricing.pack_bonus_credits, Black Friday), written into the
    session's metadata so the webhook grants base + bonus from what the buyer
    was shown — also when the promo has ended by the time the payment lands.
    `credits` stays the pack's own count (older webhooks' field).
    `credit_unit`: the unit those figures are in (1 = old credits, 2 =
    credits v2), a record beside them; the Purchase row's is what counts."""
    p = pricing.packs_on_sale().get(pack)
    if not p:
        raise ValueError(f"Unknown credit pack: '{pack}'")

    metadata = {
        "user_id": str(user_id), "pack": pack, "credits": str(p["credits"]),
        "purchase_id": purchase_id,
        "base_credits": str(p["credits"]), "bonus_credits": str(int(bonus_credits or 0)),
        "promo": promo or "", "credit_unit": str(int(credit_unit or 1)),
        # The buyer's Meta tracking consent (meta_tracking.stripe_metadata), a record.
        **(extra_metadata or {}),
    }
    name = f"RPForge {p['label']}"
    if bonus_credits:
        name += f" + {int(bonus_credits)} bonus credits"
    create = functools.partial(
        stripe.checkout.Session.create,
        payment_method_types=["card"],
        line_items=[{
            "price_data": {
                "currency": CURRENCY,
                "unit_amount": amount_cents,
                "product_data": {
                    "name": name,
                    "description": "Prepaid virtual credits for AI generation within RPForge only. "
                                   "No expiry or cash value; cannot be withdrawn or exchanged for money.",
                },
            },
            "quantity": 1,
        }],
        mode="payment",
        success_url=success_url,
        cancel_url=cancel_url,
        customer_email=user_email,
        client_reference_id=str(user_id),
        metadata=metadata,
        payment_intent_data={"metadata": metadata},
        idempotency_key=f"rpforge-purchase-{purchase_id}",
    )
    # stripe-python is synchronous: in a worker thread (the pool
    # run_in_threadpool uses), so the one process serves everything else
    # meanwhile — until 2026-12-09 this `async def` called it on the loop.
    # Waited for STRIPE_CHECKOUT_TIMEOUT_SECONDS at most (TimeoutError: the
    # caller's 500); the abandoned call ends at its client's own timeout.
    with anyio.fail_after(STRIPE_CHECKOUT_TIMEOUT_SECONDS):
        session = await anyio.to_thread.run_sync(create, abandon_on_cancel=True)
    return {"id": session.id, "url": session.url}


async def handle_webhook(payload: bytes, sig_header: str) -> dict:
    webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    if not webhook_secret:
        raise ValueError("STRIPE_WEBHOOK_SECRET is not configured")

    try:
        event = stripe.Webhook.construct_event(payload, sig_header, webhook_secret)
    except stripe.error.SignatureVerificationError as e:
        raise ValueError(f"Invalid Stripe signature: {e}")
    except ValueError as e:
        raise ValueError(f"Invalid payload: {e}")

    # id lets the webhook endpoint deduplicate Stripe's delivery retries.
    return {"id": event["id"], "type": event["type"], "created": event.get("created"), "data": event["data"]}


# ─── Monthly subscription ─────────────────────────────────────────────────────
# Synchronous stripe-python calls: main.py runs them in a worker thread. Every
# object they read back is in the library's pinned API version (2024-04-10).

def ensure_product() -> str:
    """The Product every subscription price belongs to, created once with a
    fixed id (a retrieve first, so a restart doesn't make a second one)."""
    global _product_ready
    if not _product_ready:
        try:
            stripe.Product.retrieve(SUBSCRIPTION_PRODUCT_ID)
        except stripe.error.InvalidRequestError:
            stripe.Product.create(
                id=SUBSCRIPTION_PRODUCT_ID,
                name="RPForge monthly credits",
                description="Monthly RPForge Credits for AI generation within RPForge only. "
                            "No cash value; cannot be withdrawn or exchanged for money.",
            )
        _product_ready = True
    return SUBSCRIPTION_PRODUCT_ID


def ensure_customer(user_email: str, user_id: int, existing_id: Optional[str]) -> str:
    """The user's Stripe Customer: the one on file when Stripe still has it,
    else a new one. A subscription needs a Customer (renewals, the hosted
    invoice page); one per user keeps them together."""
    if existing_id:
        try:
            found = stripe.Customer.retrieve(existing_id)
            if not found.get("deleted"):
                return existing_id
        except stripe.error.InvalidRequestError:
            pass
    return stripe.Customer.create(email=user_email, metadata={"user_id": str(user_id)}).id


def _recurring_price(amount_cents: int) -> dict:
    return {"currency": CURRENCY, "unit_amount": amount_cents, "recurring": {"interval": "month"},
            "product": ensure_product()}


def create_subscription_checkout(customer_id: str, credits: int, amount_cents: int, user_id: int,
                                 sub_ref: str, success_url: str, cancel_url: str,
                                 promo: Optional[str] = None, full_rollover_months: int = 0,
                                 description: Optional[str] = None,
                                 extra_metadata: Optional[dict] = None) -> dict:
    """A Checkout Session in subscription mode at the server's price. The
    subscription's metadata (user_id, sub_ref, credits) is copied onto every
    invoice it makes, which is how the webhook knows whose credits an invoice
    pays for and how many. `promo` / `full_rollover_months`: the Black Friday
    rollover perk the server decided for this plan (pricing.subscription_perk_months),
    written into the subscription's metadata as a record; our row applies it.
    `description`: the plan in words when it is not the default's (a credits
    v2 plan: its name and its roll-over rule)."""
    metadata = {"user_id": str(user_id), "sub_ref": sub_ref, "credits": str(credits)}
    if promo:
        metadata.update({"promo": promo, "full_rollover_months": str(int(full_rollover_months or 0))})
    session = stripe.checkout.Session.create(
        mode="subscription",
        payment_method_types=["card"],
        customer=customer_id,
        line_items=[{"price_data": _recurring_price(amount_cents), "quantity": 1}],
        subscription_data={
            "metadata": metadata,
            "description": description or (
                f"RPForge monthly plan — {credits} credits a month. Unused credits expire at the "
                "end of each month, except the carry-over in the Terms."),
        },
        # The session's own metadata also records the buyer's Meta tracking
        # consent (meta_tracking.stripe_metadata) — never the subscription's,
        # which every invoice copies.
        metadata={**metadata, **(extra_metadata or {})},
        client_reference_id=str(user_id),
        success_url=success_url,
        cancel_url=cancel_url,
        idempotency_key=f"rpforge-subscription-{sub_ref}",
    )
    return {"id": session.id, "url": session.url}


def expire_checkout(session_id: str) -> bool:
    """Close an open Checkout Session so it can no longer be paid. False when
    Stripe refuses (already complete or expired) — the caller goes on."""
    try:
        stripe.checkout.Session.expire(session_id)
        return True
    except stripe.error.StripeError:
        return False


def schedule_plan_change(subscription_id: str, credits: int, amount_cents: int):
    """The next invoice bills `amount_cents` for `credits`: the item gets the
    new price with no proration (this month stays as paid) and the metadata the
    new plan, both in one update, so an invoice made at any moment carries a
    matching pair."""
    sub = stripe.Subscription.retrieve(subscription_id)
    item_id = sub["items"]["data"][0]["id"]
    return stripe.Subscription.modify(
        subscription_id,
        items=[{"id": item_id, "price_data": _recurring_price(amount_cents)}],
        proration_behavior="none",
        metadata={"credits": str(credits)},
    )


def set_cancel_at_period_end(subscription_id: str, cancel: bool):
    return stripe.Subscription.modify(subscription_id, cancel_at_period_end=cancel)


def cancel_now(subscription_id: str):
    """End a subscription at once (account deletion, a duplicate)."""
    try:
        return stripe.Subscription.cancel(subscription_id)
    except stripe.error.InvalidRequestError as e:
        if "canceled" in str(e).lower() or getattr(e, "code", None) == "resource_missing":
            return None
        raise


def refund_invoice(invoice_id: str) -> Optional[str]:
    """Refund what an invoice charged (a duplicate subscription). Idempotent per
    invoice; the refund's id, or None when nothing was charged."""
    inv = stripe.Invoice.retrieve(invoice_id)
    pi, charge = inv.get("payment_intent"), inv.get("charge")
    if not pi and not charge:
        return None
    args = {"payment_intent": pi} if pi else {"charge": charge}
    return stripe.Refund.create(**args, idempotency_key=f"rpforge-refund-{invoice_id}").id


def payment_intent_invoice(payment_intent_id: str) -> Optional[str]:
    """The id of the invoice a payment intent paid — a plan's month — or None:
    a pack's checkout has none, and a payment intent Stripe doesn't know isn't
    ours. A refund or dispute names its payment intent; a plan's Purchase may
    have been stored without one (the invoice.paid payload carries it only in
    some API versions), and is then found by its invoice. Read in the
    library's API version, where a payment intent still names its invoice."""
    try:
        intent = stripe.PaymentIntent.retrieve(payment_intent_id)
    except stripe.error.InvalidRequestError as e:
        if getattr(e, "code", None) == "resource_missing":
            return None
        raise
    invoice = intent.get("invoice")
    return invoice.get("id") if isinstance(invoice, dict) else (invoice or None)


def delete_customer(customer_id: str) -> bool:
    """Delete a Customer whose account was deleted: Stripe forgets its email
    and saved cards and keeps the payments it made. False when Stripe no
    longer has it. Its subscriptions must be cancelled first (cancel_now) —
    deleting a customer ends them without a final say."""
    try:
        stripe.Customer.delete(customer_id)
        return True
    except stripe.error.InvalidRequestError as e:
        if getattr(e, "code", None) == "resource_missing":
            return False
        raise
