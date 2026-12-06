"""Move monthly plans from before credits v2 to Basic / Pro / Max — a dry run by default.

A plan started before the switch (a size of the old slider) keeps its price,
its credits (converted like every balance) and its 50% carry-over until
pricing.CREDITS_V2_LEGACY_PLANS_UNTIL — the end of 31 March 2027 in Sofia.
After that this tool moves each one, from its NEXT renewal (no proration: the
month already paid stays as it is):

  - to the biggest v2 plan that costs no more than the subscriber pays now —
    a price never goes up without the subscriber's own choice;
  - a plan cheaper than Basic has no such plan: by default it is set to end
    at its period end (its credits last until then, nothing more is charged)
    and the subscriber picks a plan again if they want one. --below-basic basic
    moves it up to Basic instead — only if they agreed to the new price.

The notice email (docs/pricing/credits-v2-subscriber-notice.md) tells every
subscriber this at least 30 days before.

Run from backend/ with the production DATABASE_URL for this one command only —
never put it in backend/.env:

    DATABASE_URL='<External Database URL>' .venv/bin/python tools/move_subscribers_v2.py

  (no flag)       DRY RUN: who would move where; no database write, no Stripe call
  --below-basic cancel|basic   what happens to plans cheaper than Basic (default:
                  pricing.CREDITS_V2_LEGACY_BELOW_BASIC, which the Account page states)
  --apply         do it: tells Stripe (STRIPE_SECRET_KEY of the live account in
                  the environment) and updates our rows. Refused before the
                  grace date and on a server that has not switched to credits
                  v2. A plan already moved (it has a plan_key) is skipped, so
                  running it again moves nothing twice.

It prints account ids, plans and prices — no emails.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

import pricing  # noqa: E402
from models import CreditsV2State, SessionLocal, Subscription, create_tables  # noqa: E402

LIVE = ("active", "trialing", "past_due")


def moves(db, below_basic: "str | None" = None) -> "list[dict]":
    """Every live plan from before the switch and what happens to it
    (pricing.v2_plan_for_legacy — the rule the Account page states)."""
    out = []
    rows = (db.query(Subscription)
            .filter(Subscription.plan_key.is_(None), Subscription.status.in_(LIVE),
                    Subscription.stripe_subscription_id.isnot(None))
            .order_by(Subscription.created_at).all())
    for row in rows:
        to = pricing.v2_plan_for_legacy(row.amount_cents or 0, below_basic)
        action = "move" if to else "cancel"
        if row.cancel_at_period_end:
            action, to = "ending", None            # already cancelling: left alone
        out.append({"row": row, "action": action, "to": to})
    return out


def describe(move: dict) -> str:
    row, to = move["row"], move["to"]
    now = f"{row.credits_per_month} credits for €{(row.amount_cents or 0) / 100:.2f}"
    renews = row.current_period_end.strftime("%Y-%m-%d") if row.current_period_end else "?"
    head = f"plan {row.id[:8]}… (account #{row.user_id}, renews {renews}): {now}"
    if move["action"] == "ending":
        return f"{head} → already ending at its period end; left alone"
    if move["action"] == "cancel":
        return f"{head} → cheaper than Basic: set to end at its period end"
    change = to["amount_cents"] - (row.amount_cents or 0)
    return (f"{head} → {to['label']}: {to['credits']} credits for €{to['amount_cents'] / 100:.2f} "
            f"({'+' if change > 0 else '−'}€{abs(change) / 100:.2f} a month)")


def apply_move(db, move: dict) -> None:
    import stripe_handler
    row, to = move["row"], move["to"]
    if move["action"] == "cancel":
        stripe_handler.set_cancel_at_period_end(row.stripe_subscription_id, True)
        row.cancel_at_period_end = True
        row.full_rollover_months_left = 0
    elif move["action"] == "move":
        # The new [credits, price] joins the price lock BEFORE Stripe is told,
        # so an invoice made a moment later is accepted (as /subscription/change).
        allowed = json.loads(row.allowed_plans or "[]")
        if [to["credits"], to["amount_cents"]] not in allowed:
            row.allowed_plans = json.dumps(allowed + [[to["credits"], to["amount_cents"]]])
            db.commit()
        stripe_handler.schedule_plan_change(row.stripe_subscription_id, to["credits"], to["amount_cents"])
        row.credits_per_month, row.amount_cents, row.plan_key = to["credits"], to["amount_cents"], to["key"]
    row.updated_at = datetime.utcnow()
    db.commit()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--below-basic", choices=("cancel", "basic"), default=pricing.CREDITS_V2_LEGACY_BELOW_BASIC)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    create_tables()
    db = SessionLocal()
    try:
        switched = db.query(CreditsV2State).filter(CreditsV2State.id == 1).first()
        until = pricing.CREDITS_V2_LEGACY_PLANS_UNTIL
        found = moves(db, args.below_basic)
        print(f"{len(found)} live plan(s) from before credits v2. Their terms last until "
              f"{until.astimezone(pricing.SOFIA):%d %B %Y %H:%M} (Sofia).")
        for move in found:
            print("  " + describe(move))
        if not args.apply:
            print("DRY RUN: nothing was changed and Stripe was not called.")
            return
        if switched is None:
            sys.exit("Refused: this database has not switched to credits v2. Nothing was changed.")
        if datetime.now(timezone.utc) < until:
            sys.exit("Refused: the old plans' terms are promised until the date above. Nothing was changed.")
        if not (os.getenv("STRIPE_SECRET_KEY") or "").strip():
            sys.exit("Refused: STRIPE_SECRET_KEY is not set. Nothing was changed.")
        done = 0
        for move in found:
            if move["action"] == "ending":
                continue
            try:
                apply_move(db, move)
                done += 1
                print(f"  done: {describe(move)}")
            except Exception as e:       # one plan Stripe refuses must not stop the rest
                db.rollback()
                print(f"  FAILED ({type(e).__name__}: {e}): {describe(move)}", file=sys.stderr)
        print(f"{done} plan(s) changed from their next renewal.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
