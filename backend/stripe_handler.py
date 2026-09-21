"""Stripe integration — prepaid credit packs (one-time payments).

Generation cost depends on the tool/tier; no expiry or subscription. Starter lists at €0.50/credit;
larger packs discount the per-credit price (Builder €0.36, Studio €0.32). Prices
are set inline via price_data, so no products need to exist in the Stripe dashboard.
Charged in EUR (base + settlement — matches a EUR payout account); Stripe Adaptive
Pricing (a dashboard toggle, no code) presents the customer's local-currency
equivalent at checkout.
"""

import stripe
import os
from dotenv import load_dotenv

load_dotenv()

stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")

CURRENCY = "eur"

CREDIT_PACKS: dict = {
    "starter": {"credits": 10,  "amount_cents": 499,  "label": "Starter — 10 credits"},
    "builder": {"credits": 50,  "amount_cents": 1799, "label": "Builder — 50 credits"},
    "studio":  {"credits": 150, "amount_cents": 4799, "label": "Studio — 150 credits"},
}


async def create_credit_checkout(
    pack: str,
    user_email: str,
    user_id: int,
    success_url: str,
    cancel_url: str,
    purchase_id: str,
) -> dict:
    p = CREDIT_PACKS.get(pack)
    if not p:
        raise ValueError(f"Unknown credit pack: '{pack}'")

    metadata = {
        "user_id": str(user_id), "pack": pack, "credits": str(p["credits"]),
        "purchase_id": purchase_id,
    }
    session = stripe.checkout.Session.create(
        payment_method_types=["card"],
        line_items=[{
            "price_data": {
                "currency": CURRENCY,
                "unit_amount": p["amount_cents"],
                "product_data": {
                    "name": f"RPForge {p['label']}",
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
