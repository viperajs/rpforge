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

Credits v2 (2026-12-06) adds two things. A hold carries the UNIT it was taken
in (1 = old credits, 2 = v2 credits): one taken before the switch and given
back after it goes back converted (credits_v2.to_live), so a refund is worth
what was held. And a kept hold may charge LESS than it held (`keep(...,
charged=)`, a run charged by its real usage): the rest goes back in the same
UPDATE's transaction, to the columns spent last first, and the row records
what was charged. Never more than the hold: the quote is the ceiling.

An `offer` (2026-12-25) is a price an account gets once: the hold that takes
it carries its name, and a unique index lets one account have one such hold
that is held or kept. Whoever inserts it first has the offer; a hold that is
released or swept gives it back with its credits.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

import credits_v2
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
# The offers, as CreditHold.offer names them. FIRST_PRO: the account's free
# first build, made on Pro at a Standard build's price (main._first_pro_credits).
FIRST_PRO = "first_pro"


@dataclass(frozen=True)
class Hold:
    """What main._reserve_credits took and the row that records it: `trial`
    credits from the tester trial, `carry` and `fresh` from the monthly plan's
    carried and current credits, `paid` from the pack credits. Every release
    path hands it back as `trial=`. True exactly when the trial paid — what
    the bool it replaces said — so `if trial:` code reads it as before; test a
    hold's presence with `is not None`, never by its truth. `unit` is the
    unit its figures are in (1 = old credits, 2 = credits v2)."""
    id: Optional[int]
    cost: int
    trial: int = 0
    carry: int = 0
    fresh: int = 0
    paid: int = 0
    unit: int = 1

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
              paid: int = 0, offer: Optional[str] = None) -> Hold:
    """Record a hold whose conditional debit just matched, in the same
    transaction — the caller commits both together. Stamped with the unit the
    server is on. With an `offer` the account already has, the insert raises
    IntegrityError and the caller rolls the debit back with it."""
    unit = credits_v2.unit()
    row = CreditHold(user_id=user_id, cost=trial + carry + fresh + paid, trial=trial, carry=carry,
                     fresh=fresh, paid=paid, status=HELD, unit=unit, offer=offer)
    db.add(row)
    db.flush()
    return Hold(row.id, row.cost, trial, carry, fresh, paid, unit)


def offer_open(db: Session, user_id: int, offer: str = FIRST_PRO) -> bool:
    """Whether the account has not taken `offer`: no hold with it is running
    or was kept."""
    return db.query(CreditHold.id).filter(CreditHold.user_id == user_id, CreditHold.offer == offer,
                                          CreditHold.status != RELEASED).first() is None


def _from_row(r: CreditHold) -> Hold:
    return Hold(r.id, r.cost, r.trial, r.carry, r.fresh, r.paid, r.unit or 1)


def remainder(hold: Hold, charged: int) -> Hold:
    """The part of `hold` a run charged only `charged` gives back: taken from
    the columns spent last first (pack credits, then this month's, then the
    carried ones — the reverse of the spend order), a trial hold from the
    trial. Its `cost` is what goes back; 0 when the run charged all of it."""
    back = max(0, hold.cost - max(0, charged))
    parts = {}
    for name in ("paid", "fresh", "carry", "trial"):
        parts[name] = min(getattr(hold, name), back)
        back -= parts[name]
    return Hold(None, sum(parts.values()), unit=hold.unit, **parts)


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
    hold that spanned a renewal lands in the new period (as before). A hold
    taken in old credits and given back after the switch to credits v2 goes
    back in v2 credits (credits_v2.to_live)."""
    parts = ((User.trial_credits, hold.trial), (User.sub_carry_credits, hold.carry),
             (User.sub_credits, hold.fresh), (User.credits, hold.paid))
    changes = {column: column + credits_v2.to_live(amount, hold.unit) for column, amount in parts if amount}
    if changes:
        db.query(User).filter(User.id == user_id).update(changes, synchronize_session=False)


def keep(db: Session, hold: Hold, generation_id: int, now: Optional[datetime] = None,
         charged: Optional[int] = None, user_id: Optional[int] = None) -> bool:
    """The run was delivered: close the hold as kept. False when it was
    settled already (swept — the credits went back). `charged` less than the
    hold's cost (a run charged by its real usage — `user_id` is then needed):
    the rest goes back to its columns in the same transaction and the row
    records what was charged. A `charged` above the cost is the cost: a hold
    is the most a run can take."""
    partial = charged is not None and 0 <= charged < hold.cost
    if hold.id is not None:
        values = {"generation_id": generation_id, **({"charged": charged} if partial else {})}
        if not _settle(db, hold.id, KEPT, now, **values):
            return False
    if partial:
        if user_id is None:
            raise ValueError("keep(charged=) needs the user the rest goes back to")
        _give_back(db, user_id, remainder(hold, charged))
    return True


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
        rows = [(r.id, r.user_id, _from_row(r))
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
