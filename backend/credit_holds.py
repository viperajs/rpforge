"""Credit holds on record (2026-11-09).

main._reserve_credits debits the user in one conditional UPDATE. Until this
module nothing in the database said that hold existed while its run was still
going, so a process killed mid-run (a deploy's SIGKILL, out of memory) lost
the credits with no row to restore them from.

Now every hold is a `credit_holds` row (models.CreditHold) inserted in the
debit's own transaction, and it is settled exactly once, by one conditional
UPDATE … WHERE status = 'held' in the same transaction as the money it stands
for:

  keep     the run was delivered: main._save_generation, with the generation
  release  the run's own refund: main._refund_credits, each part back in the
           column it came from
  sweep    the process that took the hold is gone: a row still `held`
           STALE_AFTER after it was written is given back the same way

Whoever matches the row settles the hold; anyone later matches nothing and
moves no credits — a hold can't be refunded twice, and a run that finishes
after its hold was swept is delivered uncharged.

Why an age and not "every open hold at startup": on a deploy the new instance
starts while the old one is still finishing its open streams, and their holds
are open and alive. No run lives two hours (the longest, an RPForge 2.0 build
with its retry, takes about half an hour; the chat calls a placeholder dead
after chat_store.PENDING_STALE_AFTER, an hour), so the age alone says the
process is gone — on any instance, with nothing in memory to keep in step.

The functions here change rows inside the caller's transaction and leave the
commit to the caller (sweep commits each hold itself).
Spec: docs/superpowers/specs/2026-11-09-credit-holds-design.md.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from models import CreditHold, User
from subscriptions import SubHold

logger = logging.getLogger("rpforge")

# A hold still open this long after it was taken belongs to a process that
# died. Longer than any run, and than chat_store.PENDING_STALE_AFTER: the
# chat says a build never finished before its credits come back, never after.
STALE_AFTER = timedelta(hours=2)
SWEEP_INTERVAL_SECONDS = 600
_SWEEP_BATCH = 200

HELD, KEPT, RELEASED = "held", "kept", "released"
REFUND, SWEPT = "refund", "swept"


@dataclass(frozen=True)
class Hold:
    """What main._reserve_credits took and the row that records it: `trial`
    credits from the tester trial, `carry` and `fresh` from the monthly plan's
    carried and current credits, `paid` from the pack credits. Every release
    path hands it back as `trial=`. True exactly when the trial paid — what
    the bool it replaces said — so `if trial:` code reads it as before; test a
    hold's presence with `is not None`, never by its truth."""
    id: Optional[int]
    cost: int
    trial: int = 0
    carry: int = 0
    fresh: int = 0
    paid: int = 0

    def __bool__(self) -> bool:
        return self.trial > 0

    @property
    def bucket(self) -> str:
        """Who paid: "trial", "plan" (the monthly plan, all or in part) or "paid" (pack credits)."""
        if self.trial:
            return "trial"
        return "plan" if self.carry or self.fresh else "paid"

    @property
    def sub(self) -> Optional[SubHold]:
        """The split of a hold the monthly plan paid for, else None."""
        return SubHold(self.carry, self.fresh, self.paid) if self.bucket == "plan" else None


def open_hold(db: Session, user_id: int, *, trial: int = 0, carry: int = 0, fresh: int = 0,
              paid: int = 0) -> Hold:
    """Record a hold whose conditional debit just matched, in the same
    transaction — the caller commits both together."""
    row = CreditHold(user_id=user_id, cost=trial + carry + fresh + paid, trial=trial, carry=carry,
                     fresh=fresh, paid=paid, status=HELD)
    db.add(row)
    db.flush()
    return Hold(row.id, row.cost, trial, carry, fresh, paid)


def _settle(db: Session, hold_id: int, status: str, now: Optional[datetime], **values) -> bool:
    """The gate: one conditional UPDATE. True for the one caller that closes
    the hold."""
    changes = {CreditHold.status: status, CreditHold.settled_at: now or datetime.utcnow()}
    changes.update({getattr(CreditHold, name): value for name, value in values.items()})
    return bool(db.query(CreditHold).filter(CreditHold.id == hold_id, CreditHold.status == HELD)
                .update(changes, synchronize_session=False))


def _give_back(db: Session, user_id: int, hold: Hold) -> None:
    """Each part back to the column it came from. A trial that expired
    meanwhile stays expired, an ended plan period's parts stay ended, and a
    hold that spanned a renewal lands in the new period (as before)."""
    parts = ((User.trial_credits, hold.trial), (User.sub_carry_credits, hold.carry),
             (User.sub_credits, hold.fresh), (User.credits, hold.paid))
    changes = {column: column + amount for column, amount in parts if amount}
    if changes:
        db.query(User).filter(User.id == user_id).update(changes, synchronize_session=False)


def keep(db: Session, hold: Hold, generation_id: int, now: Optional[datetime] = None) -> bool:
    """The run was delivered: close the hold as kept. False when it was
    settled already (swept — the credits went back)."""
    if hold.id is None:
        return True
    return _settle(db, hold.id, KEPT, now, generation_id=generation_id)


def release(db: Session, hold: Hold, user_id: int, reason: str = REFUND, now: Optional[datetime] = None) -> bool:
    """Close the hold as released and give its credits back. False, and no
    credit moved, when it was settled already."""
    if hold.id is not None and not _settle(db, hold.id, RELEASED, now, reason=reason):
        return False
    _give_back(db, user_id, hold)
    return True


def sweep(db: Session, now: Optional[datetime] = None) -> int:
    """Give back every hold still open STALE_AFTER after it was taken. One
    commit per hold; a hold that fails is logged and left for the next pass.
    Returns how many were given back."""
    now = now or datetime.utcnow()
    cutoff = now - STALE_AFTER
    swept, after = 0, 0
    while True:
        rows = [(r.id, r.user_id, Hold(r.id, r.cost, r.trial, r.carry, r.fresh, r.paid))
                for r in db.query(CreditHold)
                .filter(CreditHold.status == HELD, CreditHold.created_at <= cutoff, CreditHold.id > after)
                .order_by(CreditHold.id).limit(_SWEEP_BATCH)]
        if not rows:
            return swept
        for hold_id, user_id, hold in rows:
            after = hold_id
            try:
                if not release(db, hold, user_id, reason=SWEPT, now=now):
                    db.rollback()   # its run settled it between the read and here
                    continue
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("credits.hold_sweep_failed hold=%s user=%s", hold_id, user_id)
                continue
            swept += 1
            logger.info("credits.hold_swept hold=%s user=%s cost=%s trial=%s carry=%s fresh=%s paid=%s",
                        hold_id, user_id, hold.cost, hold.trial, hold.carry, hold.fresh, hold.paid)
