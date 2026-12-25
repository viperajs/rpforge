"""Credits v2 — the switch from "1 credit = 1 Standard build" to usage-based
credits (pricing.py's last section has the unit, the formula and the flag).

Three things live here:

1. The switch itself (ensure → migrate). At the first moment the window is
   open (CREDITS_V2_ENABLED and the start has passed) and the cost basis is
   the measured one, every balance is converted in ONE transaction — each old
   credit becomes `factor` v2 credits, the credits of one Standard build at
   the new rate, so nobody loses value — and only then is pricing's latch set
   (credits_v2_live), which is what every price reads. Prices and balances
   therefore change together. The transaction's first statement inserts the
   credits_v2_state row (id 1): a second conversion cannot insert it, so the
   switch happens once whatever calls it — the request gate, the loop in
   main.lifespan, tools/migrate_credits_v2.py --apply, two of them at once.
   After it the server stays on v2 even with the flag off (balances cannot be
   converted back); that is logged as an error.

2. Old figures after the switch (to_live). Rows written before it are in old
   credits and stay as they were — every money table carries the unit its
   figures are in (credit_holds.unit, purchases.credit_unit,
   generations.credit_unit, credit_ledger.unit: 1 old, 2 v2) — and whatever
   still acts on one converts it with the factor stored at the switch: a hold
   taken before and released after, a checkout opened before and paid after,
   a refund of an old purchase, a signup bonus revoked.

3. Live prices (build_price, fix_price, …): what main holds and charges. They
   are model_tiers' prices until the switch and the cost basis's after it.
   model_tiers itself is untouched: its credits also size the run-time cost
   guards (a fix's retry, a build in parts' budget), which are amounts of
   real spend and do not change with the unit.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import cost_basis_v2
import model_tiers
import pricing
from admin_metrics import USD_TO_EUR
from model_tiers import (
    FIX_TIERS, HANDLING_CREDITS, STAGED_MARGIN, TIERS, fix_credits as _v1_fix_credits, resolve_tier,
    staged_cost_usd, tier_credits as _v1_tier_credits, ui_job_credits as _v1_ui_credits, usage_cost_usd,
)
from models import CreditHold, CreditLedger, CreditsV2State, Purchase, Subscription, User

logger = logging.getLogger("rpforge")

MIGRATION_REASON = "credits_v2_migration"
# How often a server whose window is open but which cannot switch yet (a
# provisional cost basis) looks again.
_RECHECK_SECONDS = 30.0

_factor: Optional[int] = None      # what one old credit became, once switched
_checked = False                   # this process has looked for the state row
_next_check = 0.0
_warned: set = set()


def reset() -> None:
    """Forget what this process knows about the switch (tests)."""
    global _factor, _checked, _next_check
    _factor, _checked, _next_check = None, False, 0.0
    _warned.clear()
    pricing.set_credits_v2_live(False)


def _warn_once(key: str, message: str, *args, level=logging.WARNING) -> None:
    if key not in _warned:
        _warned.add(key)
        logger.log(level, message, *args)


# ─── The switch ───────────────────────────────────────────────────────────────

def ready() -> "tuple[bool, str]":
    """pricing.credits_v2_ready, plus a figure for every size bracket."""
    ok, why = pricing.credits_v2_ready()
    if not ok:
        return ok, why
    missing = [k for k in cost_basis_v2.action_keys() if k not in pricing.CREDITS_V2_BASIS["actions"]]
    return (False, f"the cost basis has no figure for: {', '.join(missing)}") if missing else (True, "")


def _latch(row: CreditsV2State) -> None:
    global _factor
    _factor = int(row.factor)
    pricing.set_credits_v2_live(True)


def due(now: Optional[datetime] = None) -> bool:
    """Whether ensure has anything to do — no database touched: not once
    switched, not while a failed or not-ready look is being waited out, and
    with the window closed only for this process's one look at the database
    (a server restarted with the flag off after the switch must still find
    it)."""
    if pricing.credits_v2_live() or time.monotonic() < _next_check:
        return False
    return pricing.credits_v2_window_open(now) or not _checked


def ensure(db: Session, now: Optional[datetime] = None) -> bool:
    """Put this server on credits v2 if it should be, and say whether it is.
    Cheap once decided (due). With the window open but the basis not ready it
    looks again every _RECHECK_SECONDS. Never raises — a database it cannot
    read leaves the server where it was."""
    global _checked, _next_check
    if pricing.credits_v2_live():
        return True
    if not due(now):
        return False
    window = pricing.credits_v2_window_open(now)
    try:
        row = db.query(CreditsV2State).filter(CreditsV2State.id == 1).first()
        _checked = True
        if row is None:
            if not window:
                return False
            ok, why = ready()
            if not ok:
                _next_check = time.monotonic() + _RECHECK_SECONDS
                _warn_once("not_ready", "credits v2: the window is open but the server stays on the old credits — %s", why)
                return False
            migrate(db, now)
            row = db.query(CreditsV2State).filter(CreditsV2State.id == 1).first()
            if row is None:
                return False
        _latch(row)
        if not pricing.credits_v2_enabled():
            _warn_once("flag_off", "credits v2: CREDITS_V2_ENABLED is off, but balances were converted on %s — "
                       "the server stays on credits v2 (they cannot be converted back)", row.migrated_at,
                       level=logging.ERROR)
        return True
    except Exception as e:
        db.rollback()
        _next_check = time.monotonic() + _RECHECK_SECONDS
        if window:
            logger.exception("credits v2: could not make the switch — trying again in %ss", int(_RECHECK_SECONDS))
        else:
            logger.warning("credits v2: could not read the switch's state (%s: %s)", type(e).__name__, e)
        return False


def factor(db: Optional[Session] = None) -> int:
    """What one old credit became at the switch (1 before it)."""
    return _factor if (pricing.credits_v2_live() and _factor) else 1


def unit() -> int:
    """The unit a row written now is in: 2 once switched, else 1."""
    return 2 if pricing.credits_v2_live() else 1


def to_live(amount: Optional[int], row_unit: Optional[int]) -> int:
    """A stored credit figure in the server's current unit: an old-credit
    figure (unit 1 or none) times the factor once switched, else as it is."""
    amount = amount or 0
    return amount * factor() if (row_unit or 1) == 1 and pricing.credits_v2_live() else amount


_BUCKETS = ("credits", "trial_credits", "sub_credits", "sub_carry_credits")


def plan(db: Session, by: Optional[int] = None, accounts: int = 0) -> dict:
    """What the switch would do, read-only: every account holding anything,
    each bucket before and after, the plans and open holds and checkouts it
    touches. `accounts` is how many accounts to list (largest first)."""
    by = by or pricing.v2_standard_build_credits()
    rows = (db.query(User.id, User.email, User.credits, User.trial_credits, User.sub_credits,
                     User.sub_carry_credits, User.sub_plan_credits)
            .filter(or_(*[getattr(User, b) != 0 for b in _BUCKETS])).order_by(User.id).all())
    totals = {b: sum((getattr(r, b) or 0) for r in rows) for b in _BUCKETS}
    held = db.query(CreditHold.cost).filter(CreditHold.status == "held").all()
    subs = db.query(Subscription.id).filter(Subscription.plan_key.is_(None)).count()
    live_subs = (db.query(Subscription.id)
                 .filter(Subscription.plan_key.is_(None), Subscription.status.notin_(("pending", "expired", "canceled")))
                 .count())
    checkouts = db.query(Purchase.id).filter(Purchase.granted_at.is_(None), Purchase.payment_status == "pending",
                                             Purchase.credit_unit == 1).count()
    out = {
        "factor": by,
        "accounts": len(rows),
        "buckets": {b: {"before": totals[b], "after": totals[b] * by} for b in _BUCKETS},
        "credits_before": sum(totals.values()),
        "credits_after": sum(totals.values()) * by,
        "legacy_plans": subs,
        "legacy_plans_live": live_subs,
        "open_holds": {"count": len(held), "credits": sum(h.cost for h in held)},
        "open_checkouts": checkouts,
    }
    if accounts:
        biggest = sorted(rows, key=lambda r: -sum((getattr(r, b) or 0) for b in _BUCKETS))[:accounts]
        out["largest"] = [{"user_id": r.id, **{b: [(getattr(r, b) or 0), (getattr(r, b) or 0) * by] for b in _BUCKETS}}
                          for r in biggest]
    return out


def migrate(db: Session, now: Optional[datetime] = None, by: Optional[int] = None) -> dict:
    """THE conversion: every balance times `by` (the credits of one Standard
    build at the new rate), one credit_ledger row per account that held
    anything, the plans from before rescaled to match — all in one
    transaction whose first statement is its idempotency guard. Returns the
    report it stored; {"already": True, ...} when the switch was made before.
    Does not latch (ensure does)."""
    by = by or pricing.v2_standard_build_credits()
    if by < 1:
        raise ValueError("the conversion factor must be at least 1")
    now = now or datetime.utcnow()
    if now.tzinfo is not None:
        now = now.replace(tzinfo=None)
    state = CreditsV2State(id=1, migrated_at=now, factor=by, credit_value_eur=repr(pricing.CREDIT_VALUE_EUR),
                           target_margin=repr(pricing.TARGET_MARGIN))
    try:
        db.add(state)
        db.flush()      # the guard: a conversion already made (or being made) stops here
    except IntegrityError:
        db.rollback()
        done = db.query(CreditsV2State).filter(CreditsV2State.id == 1).first()
        return {"already": True, "factor": done.factor if done else None,
                "migrated_at": done.migrated_at.isoformat() if done else None}
    if db.get_bind().dialect.name == "postgresql":
        # No hold or grant between the read below and the UPDATE (SQLite's
        # write lock, taken by the insert above, already says so).
        db.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
    report = plan(db, by)
    rows = (db.query(User.id, User.credits, User.trial_credits, User.sub_credits, User.sub_carry_credits)
            .filter(or_(*[getattr(User, b) != 0 for b in _BUCKETS])).all())
    for r in rows:
        before = {b: (getattr(r, b) or 0) for b in _BUCKETS}
        db.add(CreditLedger(
            user_id=r.id, delta=sum(before.values()) * (by - 1), reason=MIGRATION_REASON, unit=2, created_at=now,
            note=json.dumps({"factor": by, **{b: [v, v * by] for b, v in before.items() if v}})))
    db.query(User).update(
        {User.credits: User.credits * by, User.trial_credits: User.trial_credits * by,
         User.sub_credits: User.sub_credits * by, User.sub_carry_credits: User.sub_carry_credits * by,
         User.sub_plan_credits: User.sub_plan_credits * by}, synchronize_session=False)
    for sub in db.query(Subscription).filter(Subscription.plan_key.is_(None)).all():
        plans = json.loads(sub.allowed_plans or "[]")
        sub.allowed_plans = json.dumps([[p[0] * by, *p[1:]] for p in plans])
        sub.credits_per_month = (sub.credits_per_month or 0) * by
    report["migrated_at"] = now.isoformat()
    state.report = json.dumps(report)
    db.commit()
    logger.warning("credits v2: switched — factor %s, %s accounts, %s → %s credits, %s plans rescaled",
                   by, report["accounts"], report["credits_before"], report["credits_after"], report["legacy_plans"])
    return report


def status(db: Session) -> dict:
    """The switch as the admin panel shows it."""
    row = db.query(CreditsV2State).filter(CreditsV2State.id == 1).first()
    ok, why = ready()
    return {
        **pricing.credits_v2_block(),
        "enabled": pricing.credits_v2_enabled(),
        "ready": ok,
        "not_ready_reason": why or None,
        "basis_measured": bool(pricing.CREDITS_V2_BASIS.get("measured")),
        "basis_source": pricing.CREDITS_V2_BASIS.get("source"),
        "migrated_at": row.migrated_at.isoformat() if row else None,
        "factor": row.factor if row else None,
        "report": json.loads(row.report) if row and row.report else None,
        "credit_value_eur": pricing.CREDIT_VALUE_EUR,
        "target_margin": pricing.TARGET_MARGIN,
        "vat_rate": pricing.VAT_RATE,
    }


# ─── Live prices ──────────────────────────────────────────────────────────────

def live() -> bool:
    return pricing.credits_v2_live()


def old_credit() -> int:
    """What a price still defined as "one Standard build" is now: 1 old
    credit, or — switched — the credits of a Standard build at today's rate."""
    return pricing.v2_standard_build_credits() if live() else 1


def build_price(tier: Optional[str], images: bool = False) -> int:
    """A build or update written as one generation. Until the switch a
    screenshot build costs what any build of its tier does."""
    key = resolve_tier(tier)
    if not live():
        return _v1_tier_credits(key)
    return pricing.v2_action_credits(f"{'screenshot' if images else 'build'}:{key}")


def parts_price(tier: Optional[str], v1_credits: int, code_tokens: int, images: bool = False) -> int:
    """A build in parts of about `code_tokens` of code: until the switch the
    price model_tiers.staged_credits set (`v1_credits`); after it the credits
    its expected cost needs (the same estimate, STAGED_MARGIN on top) — a
    QUOTE, charged by real usage — and never less than one generation."""
    if not live():
        return v1_credits
    eur = staged_cost_usd(tier, code_tokens) * STAGED_MARGIN * USD_TO_EUR
    return max(build_price(tier, images), pricing.credits_for_cost(eur))


def fix_price(tier: Optional[str], code_bytes: int) -> int:
    """A fix of `code_bytes` of code: its size bracket's price. After the
    switch a quote, charged by real usage. ValueError as model_tiers.fix_credits."""
    v1 = _v1_fix_credits(tier, code_bytes)   # also refuses a tier without fixes and code over the limit
    if not live():
        return v1
    key = (tier or "").strip().lower()
    for limit in cost_basis_v2.fix_brackets_bytes(key):
        if code_bytes <= limit:
            return pricing.v2_action_credits(f"fix:{key}@{limit}")
    raise ValueError(f"{code_bytes} bytes of code is over the limit")


def fix_brackets(tier: Optional[str]) -> "list[dict]":
    """[{max_bytes, credits}] for a tier's fixes at the live price; [] for a
    tier without fixes."""
    key = (tier or "").strip().lower()
    if key not in FIX_TIERS:
        return []
    return [{"max_bytes": b, "credits": fix_price(key, b)} for b in cost_basis_v2.fix_brackets_bytes(key)]


def convert_price(tier: Optional[str], chars: int, lines: Optional[int] = None) -> int:
    """A conversion of `chars` characters of code on `tier` (Standard: a
    single file, Pro: a whole resource). Until the switch its kind's price
    (model_tiers.convert_min_credits) for up to CONVERT_INCLUDED_LINES lines
    of Lua and JavaScript and CONVERT_STEP_CREDITS more for every further
    CONVERT_STEP_LINES (`lines`; the kind's price when it is not given); after
    it its size bracket's quote, charged by real usage."""
    key = resolve_tier(tier)
    if not live():
        return model_tiers.convert_credits(key, lines or 0)
    family = key if key in cost_basis_v2.CONVERT_BRACKETS else model_tiers.CONVERT_TIER_RESOURCE
    brackets = cost_basis_v2.CONVERT_BRACKETS[family]
    limit = next((b for b in brackets if chars <= b), brackets[-1])
    return pricing.v2_action_credits(f"convert:{family}@{limit}")


def convert_brackets(tier: Optional[str]) -> "list[dict]":
    key = resolve_tier(tier)
    if key not in cost_basis_v2.CONVERT_BRACKETS:
        return []
    return [{"max_chars": b, "credits": convert_price(key, b)} for b in cost_basis_v2.CONVERT_BRACKETS[key]]


def ui_price(job: str) -> int:
    """A Design mode job: 'edit', or a new design ('redesign' / 'restyle')."""
    if not live():
        return _v1_ui_credits(job)
    return pricing.v2_action_credits("ui_edit" if job == "edit" else "ui_redesign")


def handling_price(v1: int = HANDLING_CREDITS) -> int:
    """One Handling Tuner run: `v1` (the caller's HANDLING_CREDITS) until the
    switch, the cost basis's price after it."""
    return pricing.v2_action_credits("handling") if live() else v1


def metered(action: str) -> bool:
    """Whether a delivered run of `action` ('fix', 'convert', 'parts', …) is
    charged by its real usage, capped at its quote. Never before the switch."""
    return live() and action in pricing.CREDITS_V2_METERED


def charge_for(quote: int, model: Optional[str], usage: Optional[dict], minimum: int = 1) -> int:
    """What a delivered metered run is charged: the credits its real cost
    needs (every call's recorded tokens at the model's prices, in EUR, plus
    the failed runs' share — pricing.metered_charge), at least `minimum`,
    never more than `quote`. A run whose usage was not recorded is charged
    its quote."""
    if not usage:
        return quote
    return pricing.metered_charge(quote, usage_cost_usd(model, usage) * USD_TO_EUR, minimum)


def tier_prices() -> dict:
    """GET /models/tiers' prices: each tier's build price, its fix brackets,
    and after the switch its screenshot build price and its conversion
    brackets; before it `size_quote`, which says the flows that take the
    user's files are quoted by their size, and on the converter's two tiers
    `convert_credits`, the least a conversion costs."""
    out = {}
    for key in TIERS:
        out[key] = {"credits": build_price(key), "fix": fix_brackets(key) or None}
        if not live():
            # Until the switch a conversion, a fix and a build sent with
            # screenshots are priced by their size (size_quote.py): `credits`
            # and `fix` are then the least they cost, and the price itself
            # comes from POST /chat/quote (or the turn's 409 quote_confirm).
            out[key]["size_quote"] = True
            # The converter runs on two of the tiers, and a whole resource
            # costs more than its tier's build (convert_min_credits).
            if key in (model_tiers.CONVERT_TIER_SINGLE, model_tiers.CONVERT_TIER_RESOURCE):
                out[key]["convert_credits"] = model_tiers.convert_min_credits(key)
        if live():
            out[key]["screenshot_credits"] = build_price(key, images=True)
            out[key]["convert"] = convert_brackets(key) or None
    return out


def actions_table() -> "list[dict]":
    """What common actions cost, for the Pricing page's table (v2 only):
    {key, label, credits, up_to} — `up_to` is true for an action charged by
    real usage, whose `credits` is the most it can cost."""
    def row(key, label, credits, up_to=False, note=None):
        return {"key": key, "label": label, "credits": credits, "up_to": up_to, "note": note}
    small_fix, big_fix = fix_brackets("standard")[0], fix_brackets("standard")[-1]
    single = convert_brackets(model_tiers.CONVERT_TIER_SINGLE)
    resource = convert_brackets(model_tiers.CONVERT_TIER_RESOURCE)
    return [
        row("build:standard", "Standard build or update", build_price("standard")),
        row("build:plus", "Pro build or update", build_price("plus")),
        row("build:pro", "RPForge 2.0 build or update", build_price("pro")),
        row("screenshot:standard", "Screenshot → script, Standard", build_price("standard", True)),
        row("screenshot:plus", "Screenshot → script, Pro", build_price("plus", True)),
        row("screenshot:pro", "Screenshot → script, RPForge 2.0", build_price("pro", True)),
        row("fix:standard", "Fix my script, Standard", small_fix["credits"], True,
            f"up to {big_fix['credits']} for a resource over {small_fix['max_bytes'] // 1000} KB"),
        row("fix:plus", "Fix my script, Pro", fix_brackets("plus")[0]["credits"], True,
            f"up to {fix_brackets('plus')[-1]['credits']} for a resource over {small_fix['max_bytes'] // 1000} KB"),
        row("fix:pro", "Fix my script, RPForge 2.0", fix_brackets("pro")[0]["credits"], True,
            f"up to {fix_brackets('pro')[-1]['credits']} for a resource over {small_fix['max_bytes'] // 1000} KB"),
        row("convert:standard", "Convert a single file", single[0]["credits"], True,
            f"up to {single[-1]['credits']} for a very large file"),
        row("convert:plus", "Convert a whole resource", resource[0]["credits"], True,
            f"up to {resource[-1]['credits']} for a very large resource"),
        row("ui_edit", "Design mode: change one element", ui_price("edit")),
        row("ui_redesign", "Design mode: a new design", ui_price("redesign")),
        row("handling", "Handling Tuner: one vehicle", handling_price()),
        row("plan", "Plan (before you build)", 0),
    ]


# ─── Admin: credits charged against real cost, per action ─────────────────────

_RUN_PARAMS = ("conversation_id", "parts", "chars", "code_bytes")


def _params(raw: Optional[str]) -> dict:
    try:
        value = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    if not isinstance(value, dict):
        return {}
    kept = {k: value[k] for k in _RUN_PARAMS if k in value}
    if "chars" not in kept and isinstance(value.get("code"), str):
        kept["chars"] = len(value["code"])      # the paste endpoint stores the request itself
    return kept


def actions_report(db: Session, days: int = 30, now: Optional[datetime] = None,
                   price_per_credit_eur: Optional[float] = None) -> dict:
    """GET /admin/credits-v2: per action over the last `days`, the credits its
    delivered runs were charged (in today's credits — a row from before the
    switch times the factor) against what its runs really cost, failed ones
    included, and the margin that leaves — at the credit's nominal value
    (CREDIT_VALUE_EUR) and, when given, at the realised price per credit.
    Beside each: what the action costs now and the p90 cost it is priced from."""
    from models import Generation
    now = now or datetime.utcnow()
    since = now - timedelta(days=days)
    rows = (db.query(Generation.id, Generation.user_id, Generation.type, Generation.model, Generation.token_usage,
                     Generation.credits_charged, Generation.credit_unit, Generation.credits_quoted,
                     Generation.output.is_(None).label("failed"), Generation.image_count,
                     Generation.input_params, Generation.created_at)
            .filter(Generation.model.isnot(None), Generation.created_at >= since).all())
    runs, quoted = [], {}
    for r in rows:
        try:
            usage = json.loads(r.token_usage) if r.token_usage else None
        except ValueError:
            usage = None
        run = cost_basis_v2.Run(
            id=r.id, type=r.type, model=r.model, usage=usage if isinstance(usage, dict) else None,
            credits_charged=to_live(r.credits_charged, r.credit_unit), failed=bool(r.failed),
            image_count=r.image_count or 0, params=_params(r.input_params), created_at=r.created_at,
            user_id=r.user_id)
        runs.append(run)
        if not r.failed and r.credits_quoted:
            key = cost_basis_v2.action_of(run)
            quoted[key] = quoted.get(key, 0) + r.credits_quoted
    measured = cost_basis_v2.measure(runs, USD_TO_EUR)
    basis = pricing.CREDITS_V2_BASIS["actions"]
    order = [k for k in cost_basis_v2.action_keys() if k in measured or k in basis]
    order += sorted(k for k in measured if k not in order)
    out = []
    for key in order:
        m = measured.get(key) or {}
        credits = m.get("credits_charged") or 0
        cost = (m.get("delivered_cost_eur") or 0.0) + (m.get("failed_cost_eur") or 0.0)
        value = credits * pricing.CREDIT_VALUE_EUR
        realised = credits * price_per_credit_eur if price_per_credit_eur is not None else None
        b = basis.get(key)
        out.append({
            "key": key,
            "label": cost_basis_v2.action_label(key),
            "metered": key.split(":")[0] in pricing.CREDITS_V2_METERED,
            "runs": m.get("runs") or 0,
            "delivered": m.get("delivered") or 0,
            "failed": m.get("failed") or 0,
            "credits_charged": credits,
            "credits_quoted": quoted.get(key),
            "cost_eur": round(cost, 4),
            "failed_cost_eur": round(m.get("failed_cost_eur") or 0.0, 4),
            "avg_cost_eur": round(m["avg_eur"], 4) if m.get("avg_eur") is not None else None,
            "p90_cost_eur": round(m["p90_eur"], 4) if m.get("p90_eur") is not None else None,
            "value_eur": round(value, 4),
            "margin": round(1 - cost / value, 4) if value else None,
            "realised_eur": round(realised, 4) if realised is not None else None,
            "realised_margin": round(1 - cost / realised, 4) if realised else None,
            "credits_now": pricing.credits_for_cost(b["cost_p90_eur"]) if b and key != "plan" else (0 if key == "plan" else None),
            "basis_p90_eur": b["cost_p90_eur"] if b else None,
            "basis_source": b.get("source") if b else None,
        })
    return {
        "days": days,
        "unit": unit(),
        "credit_value_eur": pricing.CREDIT_VALUE_EUR,
        "target_margin": pricing.TARGET_MARGIN,
        "price_per_credit_eur": price_per_credit_eur,
        "usd_to_eur": USD_TO_EUR,
        "actions": out,
    }
