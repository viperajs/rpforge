"""Move monthly plans that still bill a 2026 rate to the 2027 rate. DRY RUN unless --apply.

A plan that started before the 2027 prices keeps its 2026 rate until the grace
ends (pricing.PRICES_2027_GRACE_ENDS_AT, the end of 31 March 2027). Nothing in
the app ever changes what a running subscription is charged: this tool does,
when the owner runs it, after the notice email has gone out
(docs/pricing/2027-notice-drafts.md).

    python tools/move_subscribers_2027.py                      # who would move, from what to what
    python tools/move_subscribers_2027.py --apply --notice-sent 2027-02-26

--apply refuses unless the 2027 prices are live, the grace is over and
--notice-sent is at least pricing.PRICES_2027_NOTICE_DAYS days ago. Each plan
moves from its NEXT renewal, with no proration — the same Stripe call a size
change in the account makes (stripe_handler.schedule_plan_change): the new
price joins the subscription's price lock first, then Stripe is told, then the
row. A plan Stripe refuses is reported and left as it was.

Left alone, and listed: a plan that is ending, one with a failed payment, and
one whose price is not the 2026 price of its size (already moved, or set by
hand). Prints subscription ids, sizes and prices — no emails.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))

import pricing  # noqa: E402
from models import Subscription  # noqa: E402
from subscriptions import LIVE_STATUSES  # noqa: E402


def _naive_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def plan(db, now=None):
    """Every live subscription from before the 2027 prices: what it pays, what
    the 2027 grid asks for its size, and whether it moves."""
    start = _naive_utc(pricing.PRICES_2027_STARTS_AT)
    rows = (db.query(Subscription)
            .filter(Subscription.status.in_(tuple(LIVE_STATUSES)), Subscription.stripe_subscription_id.isnot(None),
                    Subscription.created_at < start)
            .order_by(Subscription.created_at, Subscription.id).all())
    rates_2026, rates_2027 = pricing.SUBSCRIPTION_PLAN["rates"], pricing.subscription_rates_2027()
    out = []
    for row in rows:
        credits = row.credits_per_month
        old = credits * pricing._rate_at(rates_2026, credits)
        new = credits * pricing._rate_at(rates_2027, credits)
        if row.cancel_at_period_end:
            why = "ending at the period end"
        elif row.payment_failed_at is not None:
            why = "a payment has failed"
        elif row.amount_cents == new:
            why = "already at the 2027 price"
        elif row.amount_cents != old:
            why = f"its price is not the 2026 price of its size (€{old / 100:.2f})"
        elif new == old:
            why = "the 2027 price is the same"
        else:
            why = None
        out.append({"row": row, "credits": credits, "old_cents": row.amount_cents, "new_cents": new,
                    "move": why is None, "why": why})
    return out


def refusal(now: datetime, notice_sent) -> "str | None":
    """Why --apply may not run at `now` (aware), or None."""
    if not pricing.prices_2027_active(now):
        return "the 2027 prices are not live (PRICES_2027_ENABLED, the cost basis and the start date)"
    if now < pricing.PRICES_2027_GRACE_ENDS_AT:
        return (f"existing subscribers keep their rate until {pricing.PRICES_2027_GRACE_ENDS_AT.isoformat()} "
                "— run this after that")
    if notice_sent is None:
        return "--notice-sent YYYY-MM-DD is required: the day the price notice was emailed to these subscribers"
    days = (now.date() - notice_sent).days
    if days < pricing.PRICES_2027_NOTICE_DAYS:
        return (f"the notice went out {days} days ago; a plan's price changes no sooner than "
                f"{pricing.PRICES_2027_NOTICE_DAYS} days after it")
    return None


def _allow(db, row_id: str, credits: int, amount: int) -> bool:
    """Add [credits, amount] to the price lock by compare-and-swap, as
    main._allow_plan does."""
    for _ in range(5):
        current = db.query(Subscription.allowed_plans).filter(Subscription.id == row_id).scalar()
        plans = json.loads(current or "[]")
        if [credits, amount] in plans:
            return True
        updated = (db.query(Subscription)
                   .filter(Subscription.id == row_id, Subscription.allowed_plans == current)
                   .update({Subscription.allowed_plans: json.dumps(plans + [[credits, amount]])},
                           synchronize_session=False))
        db.commit()
        if updated:
            return True
    return False


def move(db, item, schedule) -> "str | None":
    """Move one plan; the error text when it was left as it was."""
    row, credits, new = item["row"], item["credits"], item["new_cents"]
    if not _allow(db, row.id, credits, new):
        return "the plan is being changed elsewhere"
    try:
        schedule(row.stripe_subscription_id, credits, new)
    except Exception as e:  # Stripe said no: the lock holds one more allowed price, nothing else changed
        return f"Stripe refused: {str(e).splitlines()[0][:200]}"
    db.query(Subscription).filter(Subscription.id == row.id).update(
        {Subscription.amount_cents: new, Subscription.updated_at: datetime.utcnow()}, synchronize_session=False)
    db.commit()
    return None


def run(db, now, apply=False, notice_sent=None, schedule=None, out=print) -> int:
    if not pricing.prices_2027_ready():
        out("There are no 2027 prices yet: pricing.PRICES_2027 has no cost basis (docs/pricing/2027-rollout.md).")
        return 2
    items = plan(db, now)
    moving = [i for i in items if i["move"]]
    out(f"{len(items)} live plans started before {pricing.PRICES_2027_STARTS_AT.isoformat()}; "
        f"{len(moving)} would move to the 2027 rate, {len(items) - len(moving)} are left alone.")
    for i in items:
        row = i["row"]
        renews = f"  renews {row.current_period_end:%Y-%m-%d}" if row.current_period_end else ""
        out(f"  {row.id}  {i['credits']} credits  €{i['old_cents'] / 100:.2f} → €{i['new_cents'] / 100:.2f}{renews}"
            + ("" if i["move"] else f"  — left alone: {i['why']}"))
    if not apply:
        out("Dry run: nothing was changed. --apply --notice-sent YYYY-MM-DD moves them.")
        return 0
    why = refusal(now, notice_sent)
    if why:
        out(f"Refused: {why}.")
        return 2
    failed = 0
    for i in moving:
        error = move(db, i, schedule)
        failed += bool(error)
        out(f"  {i['row'].id}: " + (f"NOT moved — {error}" if error else "moved from its next renewal"))
    out(f"{len(moving) - failed} moved, {failed} failed.")
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="change the plans (default: only list them)")
    ap.add_argument("--notice-sent", type=lambda s: datetime.strptime(s, "%Y-%m-%d").date(),
                    help="the day the price notice was emailed (YYYY-MM-DD)")
    args = ap.parse_args()

    from models import SessionLocal
    schedule = None
    if args.apply:
        import stripe_handler
        schedule = stripe_handler.schedule_plan_change
    db = SessionLocal()
    try:
        sys.exit(run(db, datetime.now(timezone.utc), args.apply, args.notice_sent, schedule))
    finally:
        db.close()


if __name__ == "__main__":
    main()
