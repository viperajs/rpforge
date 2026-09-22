"""Stripe integration — prepaid credit packs (one-time payments).

Generation cost depends on the tool/tier; no expiry or subscription. Pack prices
(regular + launch) live in pricing.py; the caller passes the amount to charge, which
it has already recorded on the Purchase row. Prices are set inline via price_data,
so no products need to exist in the Stripe dashboard.
Charged in EUR (base + settlement — matches a EUR payout account); Stripe Adaptive
Pricing (a dashboard toggle, no code) presents the customer's local-currency
equivalent at checkout.
"""

import stripe
import os
from dotenv import load_dotenv

load_dotenv()

stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")

from pricing import CREDIT_PACKS, CURRENCY  # noqa: F401  (re-exported)


async def create_credit_checkout(
    pack: str,
    amount_cents: int,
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
                "unit_amount": amount_cents,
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
