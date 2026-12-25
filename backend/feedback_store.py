"""Customer feedback persistence helpers (2026-10-03).

Two kinds of feedback, kept out of main.py so they are unit-testable on their
own (same idea as chat_store):

- Script ratings (`generation_feedback`): a user's thumbs up/down on one of
  their own built/converted resources, whether it ran on their server, and an
  optional comment. One row per (user, generation), replaced when they change
  their mind.
- The one-time product survey (`product_surveys`): an admin emails it and the
  user answers on the frontend's /feedback page without logging in. The link
  carries a random opaque token — not a JWT, so get_current_user can never
  accept it as a login — and only the token's SHA-256 hash is stored.

No FastAPI imports and no credit logic: nothing here reads or writes credits
or the trial bucket, and answering earns nothing.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import chat_store
import ui_versions
from model_tiers import RETIRED_TIERS, TIERS, tier_for_model, with_tier
from models import Generation, GenerationFeedback, ProductSurvey, Purchase, User

RATINGS = ("up", "down")
RAN_ON_SERVER = ("yes", "no", "not_tried")
PURCHASE_STATUSES = ("bought", "plan_to", "no")
BLOCKERS = ("price", "script_quality", "not_needed", "missing_feature", "other")
TEXT_MAX_LEN = 1000                    # comment and survey "improve" text
SURVEY_TOKEN_TTL = timedelta(days=30)
SURVEY_SEND_MAX = 50                   # user ids per /admin/survey/send call

_SURVEY_TOKEN_BYTES = 32


def _iso(dt: Optional[datetime]) -> Optional[str]:
    # Stored as naive UTC; the trailing Z (as in chat_store) lets the browser
    # place it in local time.
    return dt.isoformat() + "Z" if dt else None


def clean_text(text: Optional[str]) -> Optional[str]:
    """Free text fit to store: stripped, with NUL characters dropped (Postgres
    text can't hold them), and None when nothing is left."""
    text = (text or "").replace("\x00", "").strip()
    return text or None


# ─── survey tokens ──────────────────────────────────────────────────────────

def hash_survey_token(token: str) -> str:
    # SHA-256, not bcrypt: the token is already 256 random bits and the row is
    # looked up by this hash — the same reasoning as deploy.py's tokens.
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def new_survey_token() -> "tuple[str, str]":
    """A fresh link token and its hash. The plaintext only ever goes into the
    email; the database keeps the hash."""
    token = secrets.token_urlsafe(_SURVEY_TOKEN_BYTES)
    return token, hash_survey_token(token)


# ─── script ratings ─────────────────────────────────────────────────────────

def _usable(query):
    """Narrow a Generation query to results the user actually received: a
    failed generation never stores its output, and free chat plans and the
    UI Preview's edit records (ui_versions) are not scripts."""
    return query.filter(Generation.output.isnot(None),
                        Generation.type != chat_store.PLAN_GENERATION_TYPE,
                        Generation.type.notin_(ui_versions.UI_GENERATION_TYPES))


def rateable_generation(db: Session, user_id: int, generation_id: int) -> Optional[Generation]:
    """The generation if `user_id` may rate it: their own, with a usable result,
    and not a free chat plan. None otherwise — the endpoint gives the same 404
    for all of those, so it can't be used to probe other users' ids."""
    return (
        _usable(db.query(Generation))
        .filter(Generation.id == generation_id, Generation.user_id == user_id)
        .first()
    )


def _feedback_row(db: Session, user_id: int, generation_id: int) -> Optional[GenerationFeedback]:
    return (
        db.query(GenerationFeedback)
        .filter(GenerationFeedback.user_id == user_id, GenerationFeedback.generation_id == generation_id)
        .first()
    )


def save_feedback(db: Session, user_id: int, generation_id: int, rating: str,
                  ran_on_server: Optional[str], comment: Optional[str]) -> GenerationFeedback:
    """Insert or replace the user's feedback on a generation. A full
    replacement: a field sent as None is cleared, not kept. `updated_at` moves
    on every save. The caller checks rateable_generation first, and commits.

    Two first saves racing (a double click) both find no row, so the second
    insert hits the unique index. It rolls back and updates the row the first
    one wrote instead of failing — the later save wins, as it would have if the
    two had run one after the other."""
    now = datetime.utcnow()
    values = {"rating": rating, "ran_on_server": ran_on_server,
              "comment": clean_text(comment), "updated_at": now}
    row = _feedback_row(db, user_id, generation_id)
    if row is None:
        row = GenerationFeedback(user_id=user_id, generation_id=generation_id, created_at=now, **values)
        db.add(row)
        try:
            db.flush()
            return row
        except IntegrityError:
            db.rollback()
            row = _feedback_row(db, user_id, generation_id)
            if row is None:
                raise
    for field, value in values.items():
        setattr(row, field, value)
    return row


def serialize_feedback(fb: GenerationFeedback) -> dict:
    return {"rating": fb.rating, "ran_on_server": fb.ran_on_server, "comment": fb.comment,
            "updated_at": _iso(fb.updated_at)}


def feedback_for(db: Session, user_id: int, generation_ids: Iterable[int]) -> "dict[int, dict]":
    """`user_id`'s feedback on those of `generation_ids` they rated, keyed by
    generation id, in one query. Only that user's rows: another user's rating
    of the same id never shows."""
    ids = {i for i in generation_ids if i}
    if not ids:
        return {}
    rows = (
        db.query(GenerationFeedback)
        .filter(GenerationFeedback.user_id == user_id, GenerationFeedback.generation_id.in_(ids))
        .all()
    )
    return {fb.generation_id: serialize_feedback(fb) for fb in rows}


def generation_title(gen: Optional[Generation]) -> Optional[str]:
    """The `title` in a generation's output; None when there is none or the
    JSON can't be read."""
    if gen is None or not gen.output:
        return None
    try:
        out = json.loads(gen.output)
    except ValueError:
        return None
    title = out.get("title") if isinstance(out, dict) else None
    return title if isinstance(title, str) and title else None


def feedback_summary(db: Session) -> dict:
    """Totals over every rating for the admin panel, from one grouped query. A
    rating counts toward its generation's tier (tier_for_model), or "other" for
    a generation no Claude tier made (the local-model generators). Every tier,
    the retired ones included, and "other" is always present, at zero until
    rated."""
    summary = {"total": 0, "up": 0, "down": 0, "ran_yes": 0, "ran_no": 0, "ran_not_tried": 0,
               "by_tier": {key: {"up": 0, "down": 0} for key in (*TIERS, *RETIRED_TIERS, "other")}}
    rows = (
        db.query(GenerationFeedback.rating, GenerationFeedback.ran_on_server, Generation.model, Generation.tier,
                 func.count(GenerationFeedback.id))
        .outerjoin(Generation, Generation.id == GenerationFeedback.generation_id)
        .group_by(GenerationFeedback.rating, GenerationFeedback.ran_on_server, Generation.model, Generation.tier)
        .all()
    )
    for rating, ran, model, stored, count in rows:
        summary["total"] += count
        if ran in RAN_ON_SERVER:
            summary[f"ran_{ran}"] += count
        if rating in RATINGS:
            summary[rating] += count
            tier = summary["by_tier"].setdefault(tier_for_model(with_tier(model, stored)) or "other", {"up": 0, "down": 0})
            tier[rating] += count
    return summary


def serialize_admin_feedback(fb: GenerationFeedback, gen: Optional[Generation],
                             email: Optional[str]) -> dict:
    """One rating for the admin panel, with what was rated and by whom."""
    return {
        "id": fb.id,
        "generation_id": fb.generation_id,
        "user_id": fb.user_id,
        "user_email": email,
        "type": gen.type if gen else None,
        "title": generation_title(gen),
        "tier": tier_for_model(with_tier(gen.model, gen.tier)) if gen else None,
        "model": gen.model if gen else None,
        "rating": fb.rating,
        "ran_on_server": fb.ran_on_server,
        "comment": fb.comment,
        "created_at": _iso(fb.created_at),
        "updated_at": _iso(fb.updated_at),
    }


# ─── product survey ─────────────────────────────────────────────────────────

def survey_by_token(db: Session, token: str) -> Optional[ProductSurvey]:
    """The survey a link's token belongs to, found by the token's hash."""
    return db.query(ProductSurvey).filter(ProductSurvey.token_hash == hash_survey_token(token)).first()


def survey_status(row: ProductSurvey, now: Optional[datetime] = None) -> str:
    """"answered" once answered — even after the link would have expired —
    else "expired" SURVEY_TOKEN_TTL after it was sent, else "open"."""
    if row.answered_at is not None:
        return "answered"
    if (now or datetime.utcnow()) > row.sent_at + SURVEY_TOKEN_TTL:
        return "expired"
    return "open"


def record_survey_answer(db: Session, survey_id: int, usefulness: int, purchase_status: str,
                         blocker: Optional[str], improve: Optional[str]) -> bool:
    """Write the answers, once: a conditional UPDATE on `answered_at IS NULL`,
    so when two submits race only one matches the row. Returns whether this
    call saved them. `blocker` (what holds them back from buying) is dropped for
    someone who bought. The caller commits."""
    saved = (
        db.query(ProductSurvey)
        .filter(ProductSurvey.id == survey_id, ProductSurvey.answered_at.is_(None))
        .update({
            ProductSurvey.answered_at: datetime.utcnow(),
            ProductSurvey.usefulness: usefulness,
            ProductSurvey.purchase_status: purchase_status,
            ProductSurvey.blocker: None if purchase_status == "bought" else blocker,
            ProductSurvey.improve: clean_text(improve),
        }, synchronize_session=False)
    )
    return bool(saved)


def survey_ineligibility(db: Session, user: User) -> Optional[str]:
    """Why `user` can't be sent the product survey, or None if they can: it goes
    once to a verified, non-admin, non-banned user with at least one usable
    generation who hasn't stopped the account emails (it is one of them)."""
    if user.is_admin:
        return "admin"
    if user.banned_at is not None:
        return "banned"
    if not user.email_verified:
        return "unverified"
    if _usable(db.query(Generation.id)).filter(Generation.user_id == user.id).first() is None:
        return "no_generation"
    if user.email_opt_out_at is not None:
        return "opted_out"
    if db.query(ProductSurvey.id).filter(ProductSurvey.user_id == user.id).first() is not None:
        return "already_asked"
    return None


def eligible_survey_users(db: Session) -> "list[dict]":
    """Everyone survey_ineligibility() would let through, newest activity
    first, with what the admin panel shows to choose from. Grouped queries, not
    one per user."""
    activity = (
        _usable(db.query(Generation.user_id.label("user_id"),
                         func.count(Generation.id).label("generations"),
                         func.max(Generation.created_at).label("last_generation_at")))
        .group_by(Generation.user_id)
        .subquery()
    )
    rows = (
        db.query(User.id, User.email, User.trial_granted_at, User.created_at,
                 activity.c.generations, activity.c.last_generation_at)
        .join(activity, activity.c.user_id == User.id)
        .filter(User.email_verified.is_(True),
                User.is_admin.isnot(True),   # a NULL is_admin is not an admin, as above
                User.email_opt_out_at.is_(None),
                User.banned_at.is_(None),
                User.id.notin_(select(ProductSurvey.user_id)))
        .order_by(activity.c.last_generation_at.desc(), User.id.desc())
        .all()
    )
    buyers = {uid for (uid,) in db.query(Purchase.user_id).filter(Purchase.payment_status == "paid").distinct()}
    return [
        {
            "user_id": r.id,
            "email": r.email,
            "generations": r.generations,
            "last_generation_at": _iso(r.last_generation_at),
            "purchased": r.id in buyers,
            "trial_granted_at": _iso(r.trial_granted_at),
            "created_at": _iso(r.created_at),
        }
        for r in rows
    ]


def serialize_survey(row: ProductSurvey, email: Optional[str], now: Optional[datetime] = None) -> dict:
    """A sent survey for the admin panel. Never the token hash."""
    return {
        "user_id": row.user_id,
        "email": email,
        "sent_at": _iso(row.sent_at),
        "answered_at": _iso(row.answered_at),
        "status": survey_status(row, now),
        "usefulness": row.usefulness,
        "purchase_status": row.purchase_status,
        "blocker": row.blocker,
        "improve": row.improve,
    }
