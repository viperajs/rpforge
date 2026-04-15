import stripe
import os
from dotenv import load_dotenv

load_dotenv()

stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")

# Map plan names to Stripe Price IDs (set these in .env after creating products in Stripe dashboard)
PLAN_PRICES: dict[str, str] = {
    "starter": os.getenv("STRIPE_STARTER_PRICE_ID", ""),
    "pro":     os.getenv("STRIPE_PRO_PRICE_ID", ""),
    "studio":  os.getenv("STRIPE_STUDIO_PRICE_ID", ""),
}

PLAN_LIMITS: dict[str, int] = {
    "free":    3,
    "starter": 20,
    "pro":     200,
    "studio":  9_999_999,
}


async def create_checkout_session(
    plan: str,
    user_email: str,
    user_id: int,
    success_url: str,
    cancel_url: str,
) -> str:
    price_id = PLAN_PRICES.get(plan)
    if not price_id:
        raise ValueError(f"Unknown plan or missing Stripe Price ID for plan: '{plan}'")

    session = stripe.checkout.Session.create(
        payment_method_types=["card"],
        line_items=[{"price": price_id, "quantity": 1}],
        mode="subscription",
        success_url=success_url,
        cancel_url=cancel_url,
        customer_email=user_email,
        metadata={"user_id": str(user_id), "plan": plan},
    )
    return session.url  # type: ignore[return-value]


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

    return {"type": event["type"], "data": event["data"]}
