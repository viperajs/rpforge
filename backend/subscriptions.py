"""Monthly-subscription credits: the expiring bucket on `users` and how one
generation's hold is split across it and the pack credits.

The bucket is two numbers with one expiry (models.User): `sub_credits`, what
is left of this period's grant, and `sub_carry_credits`, what was carried over
from the period before. Both stop counting at `sub_expires_at` (the period's
end), checked at read time like the tester trial — nothing sweeps them.

Spend order (main._reserve_credits): expiring credits first — the carried
ones, then this period's — then pack credits, which never expire. A hold that
the bucket paid for, all or in part, is a SubHold; every release path hands it
back to main._refund_credits, which returns each part to its own column.

At each paid renewal the unused part of this period's grant carries over once,
at most SUBSCRIPTION_PLAN["carry_over_pct"] of the plan that granted it; the
old carry and the rest expire (main._grant_subscription_credits).

Pure — no I/O — so the tests call it directly; main.py does the SQL.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from pricing import SUBSCRIPTION_PLAN

# A renewal carries credits over only when the previous grant's period ended
# where the new one starts. Stripe's periods are exact; the slack only absorbs
# clock rounding, never a gap of months between two subscriptions.
CONTIGUOUS_SLACK = timedelta(days=1)

# Statuses of a Stripe subscription that still bill or may bill again. A user
# with one of these can't open a second subscription.
LIVE_STATUSES = frozenset({"active", "past_due", "unpaid", "incomplete", "trialing", "paused"})


@dataclass(frozen=True)
class SubHold:
    """Where a hold came from when the subscription bucket paid for it, all or
    in part: `carry` from sub_carry_credits, `fresh` from sub_credits, `paid`
    from the pack credits. Falsy, so code that reads the hold as "the trial
    paid" (`if trial:`) stays right — the trial never takes part in a split."""
    carry: int = 0
    fresh: int = 0
    paid: int = 0

    @property
    def total(self) -> int:
        return self.carry + self.fresh + self.paid

    def __bool__(self) -> bool:
        return False


def bucket_live(expires_at: Optional[datetime], now: datetime) -> bool:
    return expires_at is not None and expires_at > now


def live_sub_credits(fresh: Optional[int], carry: Optional[int],
                     expires_at: Optional[datetime], now: datetime) -> int:
    """Spendable subscription credits: both parts while the period runs, 0 after."""
    return ((fresh or 0) + (carry or 0)) if bucket_live(expires_at, now) else 0


def split_hold(cost: int, carry: int, fresh: int, paid: int) -> Optional[SubHold]:
    """Expiring credits first: carried, then this period's, then pack credits.
    None when the three together can't pay `cost`."""
    carry, fresh, paid = max(carry or 0, 0), max(fresh or 0, 0), max(paid or 0, 0)
    take_carry = min(carry, cost)
    take_fresh = min(fresh, cost - take_carry)
    take_paid = cost - take_carry - take_fresh
    if take_paid > paid:
        return None
    return SubHold(take_carry, take_fresh, take_paid)


def carry_cap(plan_credits: Optional[int]) -> int:
    """The most a renewal carries over from a period whose plan was `plan_credits`."""
    return max(plan_credits or 0, 0) * SUBSCRIPTION_PLAN["carry_over_pct"] // 100


def contiguous(prev_expires_at: Optional[datetime], period_start: datetime) -> bool:
    """Whether the previous grant's period ended where this one starts."""
    return prev_expires_at is not None and abs(prev_expires_at - period_start) <= CONTIGUOUS_SLACK


def carry_over(unused_fresh: Optional[int], plan_credits: Optional[int],
               prev_expires_at: Optional[datetime], period_start: datetime) -> int:
    """What a renewal starting at `period_start` carries into the new period:
    the unused part of the previous period's own grant (never its carry — that
    carried once already), capped at carry_cap of the plan that granted it, and
    nothing at all when the previous grant isn't the period right before."""
    if not contiguous(prev_expires_at, period_start):
        return 0
    return max(0, min(unused_fresh or 0, carry_cap(plan_credits)))
