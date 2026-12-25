"""Email leads (2026-10-18): visitors who leave an email on the site.

A lead is one email address, normalised. With the consent box ticked
(CONSENT_TEXT, unticked by default) it is `pending` until the address confirms
— double opt-in: a link only that inbox receives — and then `subscribed`.
Without it the lead is `no_consent`: kept to see whether the visitor signs up
or pays, and never emailed. `unsubscribed` stops every email for good (a new
consent from the form starts a new double opt-in).

The funnel, per lead: captured (`created_at`), `viewed_pricing_at` (the page
reports a view with the key the capture returned, or for a signed-in
account's own lead), `signed_up_at` (signup links the lead by email) and
`paid_at` (a paid Stripe grant marks it).

Emails — plain text, from facts the server checks at send time:
  confirm   the double opt-in link, sent when the form is sent
  reminder  24 h after capture: a confirmed lead that hasn't signed up
  pricing   24 h after a pricing view: a confirmed lead that hasn't paid,
            signed up or not
A purchase or an unsubscribe stops every email; signing up stops the
reminder. At most one email per MIN_GAP (48 h) and MAX_EMAILS (3) in total,
the confirmation included, and none within ACCOUNT_EMAIL_GAP (72 h) of an
account email to the same address (lifecycle_emails). Each send is claimed by one conditional UPDATE
committed before the email goes out and undone if it fails (`claim` /
`release`), so two workers or a retried run never send the same email twice
and a failed send can be tried again.

Tokens are HMACs, never stored: every unsubscribe link keeps working, and a
confirm link only works for the confirmation it came with, for CONFIRM_TTL.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Lead, Purchase, User, UserEmail

logger = logging.getLogger("rpforge")

CONSENT_TEXT = "Send me RPForge updates. Unsubscribe anytime."

NO_CONSENT, PENDING, SUBSCRIBED, UNSUBSCRIBED = "no_consent", "pending", "subscribed", "unsubscribed"

MAX_EMAILS = 3
MIN_GAP = timedelta(hours=48)
# No lead email within this long after an account email to the same address
# (lifecycle_emails.GAP; a test keeps them equal — lifecycle_emails imports this module).
ACCOUNT_EMAIL_GAP = timedelta(hours=72)
REMINDER_AFTER = timedelta(hours=24)
PRICING_AFTER = timedelta(hours=24)
CONFIRM_TTL = timedelta(days=7)
SOURCE_MAX = 200
# no_consent and never-confirmed leads are deleted after this long.
RETENTION = timedelta(days=int(os.getenv("LEAD_RETENTION_DAYS", "180") or 180))
JOB_INTERVAL_SECONDS = 600

KINDS = ("confirm", "reminder", "pricing")
_SENT_COLUMN = {"confirm": Lead.confirm_sent_at, "reminder": Lead.reminder_sent_at,
                "pricing": Lead.pricing_email_sent_at}


def enabled() -> bool:
    """The scheduled reminder/pricing emails run only when the owner turns them
    on (LEAD_EMAILS_ENABLED=1). The confirmation email doesn't wait for it: the
    visitor just asked for it."""
    return (os.getenv("LEAD_EMAILS_ENABLED") or "").strip().lower() in ("1", "true", "yes")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def clean_source(source: Optional[str]) -> str:
    """The page the form was on: a path only, no query string (tokens live
    there), bounded."""
    path = (source or "").split("?", 1)[0].split("#", 1)[0].strip()
    if not path.startswith("/"):
        path = "/"
    return path[:SOURCE_MAX]


# ─── Tokens ──────────────────────────────────────────────────────────────────

def _secret() -> bytes:
    own = os.getenv("LEAD_TOKEN_SECRET")
    if own:
        return own.encode()
    # Derived, so the links don't double as anything JWT_SECRET signs.
    return hashlib.sha256(b"rpforge-lead-tokens:" + os.environ.get("JWT_SECRET", "").encode()).digest()


def _mac(purpose: str, lead_id: int, email: str, extra: str = "") -> str:
    digest = hmac.new(_secret(), f"{purpose}:{lead_id}:{email}:{extra}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")[:32]


def _stamp(dt: Optional[datetime]) -> str:
    return dt.replace(microsecond=0).isoformat() if dt else ""


def make_token(purpose: str, lead: Lead) -> str:
    extra = _stamp(lead.confirm_sent_at) if purpose == "confirm" else ""
    return f"{lead.id}.{_mac(purpose, lead.id, lead.email, extra)}"


def token_parts(token: Optional[str]) -> "Optional[tuple[int, str]]":
    """(record id, signature) of an "<id>.<32-character signature>" token, or
    None for anything else. ASCII only, both halves: `str.isdigit` is true for
    digits `int` cannot read ('²') and for other scripts' digits ('١' is 1),
    and hmac.compare_digest refuses to compare a string with a non-ASCII
    character — until 2026-11-18 each of those was a 500 on the routes these
    links open."""
    head, _, mac = (token or "").partition(".")
    if not (head.isascii() and head.isdecimal()) or len(head) > 12 or len(mac) != 32 or not mac.isascii():
        return None
    return int(head), mac


def lead_for_token(db: Session, purpose: str, token: str) -> Optional[Lead]:
    """The lead a token was made for, or None for a forged, mangled or stale one."""
    parts = token_parts(token)
    if parts is None:
        return None
    lead_id, mac = parts
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if lead is None:
        return None
    extra = _stamp(lead.confirm_sent_at) if purpose == "confirm" else ""
    if not hmac.compare_digest(mac, _mac(purpose, lead.id, lead.email, extra)):
        return None
    return lead


def sign(purpose: str, record_id: int, email: str) -> str:
    """An HMAC with the lead tokens' secret, for the other email links that must
    keep working without being stored (lifecycle_emails' unsubscribe link)."""
    return _mac(purpose, record_id, email)


# ─── Capture, confirm, unsubscribe ───────────────────────────────────────────

@dataclass
class Captured:
    lead: Lead
    confirm_due: bool       # a confirmation email should go out now


def capture(db: Session, email: str, consent: bool, source: Optional[str], now: datetime) -> Captured:
    """Record a form submission. A new consent never downgrades: a ticked box
    makes a no_consent or unsubscribed lead pending (a fresh double opt-in),
    an unticked one changes nothing on an existing lead. Commits."""
    email = normalize_email(email)
    source = clean_source(source)
    lead = db.query(Lead).filter(Lead.email == email).first()
    if lead is None:
        lead = Lead(email=email, status=NO_CONSENT, source_page=source, created_at=now, updated_at=now,
                    emails_sent=0)
        db.add(lead)
        try:
            db.flush()
        except IntegrityError:  # the same address sent twice at once
            db.rollback()
            lead = db.query(Lead).filter(Lead.email == email).one()
    if (consent and lead.status == PENDING and lead.confirm_sent_at is not None
            and now - lead.confirm_sent_at > CONFIRM_TTL):
        # Its link has expired: the form sent again gets a new one (the caps
        # still decide when it can go out).
        lead.confirm_sent_at = None
        lead.updated_at = now
    if consent and lead.status in (NO_CONSENT, UNSUBSCRIBED):
        lead.status = PENDING
        lead.consent_at = now
        lead.consent_text = CONSENT_TEXT
        lead.consent_source = source
        lead.confirm_sent_at = None
        lead.confirmed_at = None
        lead.unsubscribed_at = None
        lead.updated_at = now
    if lead.user_id is None:
        user = db.query(User).filter(User.email == email).first()
        if user is not None:
            lead.user_id = user.id
            lead.signed_up_at = lead.signed_up_at or user.created_at or now
    db.commit()
    db.refresh(lead)
    return Captured(lead, lead.status == PENDING and lead.confirm_sent_at is None)


def confirm(db: Session, token: str, now: datetime) -> Optional[str]:
    """Double opt-in. "subscribed" after the click (also for a second click),
    None for a token that is forged, expired, from an earlier confirmation, or
    for a lead that unsubscribed since."""
    lead = lead_for_token(db, "confirm", token)
    if lead is None or lead.confirm_sent_at is None:
        return None
    if lead.status == SUBSCRIBED:
        return SUBSCRIBED
    if lead.status != PENDING or now - lead.confirm_sent_at > CONFIRM_TTL:
        return None
    flipped = (db.query(Lead).filter(Lead.id == lead.id, Lead.status == PENDING)
               .update({Lead.status: SUBSCRIBED, Lead.confirmed_at: now, Lead.updated_at: now},
                       synchronize_session=False))
    db.commit()
    if flipped:
        return SUBSCRIBED
    return SUBSCRIBED if db.query(Lead.status).filter(Lead.id == lead.id).scalar() == SUBSCRIBED else None


def unsubscribe(db: Session, token: str, now: datetime) -> bool:
    """Stops every email to the lead. True for a valid token (also when it was
    already unsubscribed), False for a forged one."""
    lead = lead_for_token(db, "unsubscribe", token)
    if lead is None:
        return False
    if lead.status != UNSUBSCRIBED:
        db.query(Lead).filter(Lead.id == lead.id).update(
            {Lead.status: UNSUBSCRIBED, Lead.unsubscribed_at: now, Lead.updated_at: now},
            synchronize_session=False)
    # An objection to our emails covers the account emails to this address too,
    # also when the link is opened again after the account was made.
    db.query(User).filter(User.email == lead.email, User.email_opt_out_at.is_(None)).update(
        {User.email_opt_out_at: now}, synchronize_session=False)
    db.commit()
    return True


def unsubscribe_address(db: Session, email: str, now: datetime) -> None:
    """The address asked to stop our emails somewhere else (an account email's
    link or the Account switch, lifecycle_emails.opt_out): its lead gets nothing
    more either. A lead that never consented is left to its retention. The
    caller commits."""
    db.query(Lead).filter(Lead.email == normalize_email(email), Lead.status.in_((PENDING, SUBSCRIBED))).update(
        {Lead.status: UNSUBSCRIBED, Lead.unsubscribed_at: now, Lead.updated_at: now}, synchronize_session=False)


# ─── Funnel ──────────────────────────────────────────────────────────────────

def link_signup(db: Session, user: User, now: datetime) -> None:
    """A new account: its lead (same email) is signed up. An address that has
    unsubscribed from the lead emails starts with the account emails off too.
    The caller commits."""
    email = normalize_email(user.email)
    db.query(Lead).filter(Lead.email == email, Lead.user_id.is_(None)).update(
        {Lead.user_id: user.id, Lead.signed_up_at: now, Lead.updated_at: now}, synchronize_session=False)
    if db.query(Lead.id).filter(Lead.email == email, Lead.status == UNSUBSCRIBED).first() is not None:
        db.query(User).filter(User.id == user.id, User.email_opt_out_at.is_(None)).update(
            {User.email_opt_out_at: now}, synchronize_session=False)


def mark_paid(db: Session, user_id: int, email: Optional[str], now: datetime) -> None:
    """A paid grant: the account's lead stops getting emails. The caller commits."""
    cond = Lead.user_id == user_id
    if email:
        cond = or_(cond, Lead.email == normalize_email(email))
    db.query(Lead).filter(cond, Lead.paid_at.is_(None)).update(
        {Lead.paid_at: now, Lead.updated_at: now}, synchronize_session=False)


def mark_pricing_viewed(db: Session, now: datetime, key: Optional[str] = None,
                        user_id: Optional[int] = None) -> int:
    """The visitor opened the pricing page: the lead the browser's key names,
    and a signed-in account's own lead. Only the first view counts. Commits."""
    ids = []
    if key:
        lead = lead_for_token(db, "key", key)
        if lead is not None:
            ids.append(lead.id)
    cond = Lead.id.in_(ids) if ids else None
    if user_id is not None:
        cond = Lead.user_id == user_id if cond is None else or_(cond, Lead.user_id == user_id)
    if cond is None:
        return 0
    n = db.query(Lead).filter(cond, Lead.viewed_pricing_at.is_(None)).update(
        {Lead.viewed_pricing_at: now, Lead.updated_at: now}, synchronize_session=False)
    db.commit()
    return n


# ─── Sending ─────────────────────────────────────────────────────────────────

def _kind_conditions(kind: str, now: datetime) -> list:
    if kind == "confirm":
        return [Lead.status == PENDING, Lead.confirm_sent_at.is_(None)]
    signed_up = or_(Lead.user_id.isnot(None), Lead.signed_up_at.isnot(None),
                    exists().where(User.email == Lead.email))
    paid = or_(Lead.paid_at.isnot(None),
               and_(Lead.user_id.isnot(None),
                    exists().where(and_(Purchase.user_id == Lead.user_id, Purchase.payment_status == "paid"))))
    base = [Lead.status == SUBSCRIBED, ~paid]
    if kind == "reminder":
        return base + [Lead.reminder_sent_at.is_(None), ~signed_up, Lead.created_at <= now - REMINDER_AFTER]
    if kind == "pricing":
        return base + [Lead.pricing_email_sent_at.is_(None), Lead.viewed_pricing_at.isnot(None),
                       Lead.viewed_pricing_at <= now - PRICING_AFTER]
    raise ValueError(kind)


def _cap_conditions(now: datetime) -> list:
    # The account emails wait for the lead emails to the same address, and the
    # lead emails for the account emails: nobody gets two in a day.
    account_email = exists().where(and_(UserEmail.user_id == User.id, User.email == Lead.email,
                                        UserEmail.sent_at > now - ACCOUNT_EMAIL_GAP))
    return [Lead.emails_sent < MAX_EMAILS,
            or_(Lead.last_email_at.is_(None), Lead.last_email_at <= now - MIN_GAP),
            ~account_email]


@dataclass
class Claim:
    lead_id: int
    kind: str
    at: datetime
    prev_last_email_at: Optional[datetime]


def claim(db: Session, lead_id: int, kind: str, now: datetime) -> Optional[Claim]:
    """Take the right to send `kind` to the lead now, or None when it isn't due
    or a cap says no. One conditional UPDATE, committed before the send."""
    prev = db.query(Lead.last_email_at).filter(Lead.id == lead_id).scalar()
    taken = (db.query(Lead)
             .filter(Lead.id == lead_id, *_kind_conditions(kind, now), *_cap_conditions(now))
             .update({Lead.emails_sent: Lead.emails_sent + 1, Lead.last_email_at: now,
                      _SENT_COLUMN[kind]: now, Lead.updated_at: now}, synchronize_session=False))
    db.commit()
    return Claim(lead_id, kind, now, prev) if taken else None


def release(db: Session, c: Claim) -> None:
    """The send failed: give the claim back so a later run can try again."""
    db.query(Lead).filter(Lead.id == c.lead_id, _SENT_COLUMN[c.kind] == c.at).update(
        {Lead.emails_sent: Lead.emails_sent - 1, Lead.last_email_at: c.prev_last_email_at,
         _SENT_COLUMN[c.kind]: None}, synchronize_session=False)
    db.commit()


def due(db: Session, now: datetime, limit: int = 50, kinds=KINDS) -> "list[tuple[int, str]]":
    """(lead id, kind) pairs that may get an email now, the reminder before the
    pricing email for a lead due both (the 48 h gap then holds the second)."""
    out: "list[tuple[int, str]]" = []
    seen: set = set()
    for kind in kinds:
        rows = (db.query(Lead.id).filter(*_kind_conditions(kind, now), *_cap_conditions(now))
                .order_by(Lead.id).limit(limit).all())
        for (lead_id,) in rows:
            if lead_id not in seen:
                seen.add(lead_id)
                out.append((lead_id, kind))
    return out[:limit]


@dataclass
class Facts:
    """What an email may say, read from the server's own config when it is sent."""
    site: str                        # the frontend origin
    packs: "list[tuple[int, str]]"   # (credits, "€3.49")
    monthly_from: str                # "€7.00"
    monthly_min_credits: int
    standard_credits: int
    plus_credits: int                # the tier sold as Pro
    plus_label: str
    pro_credits: int                 # RPForge 2.0
    pro_label: str
    resource_credits: int            # the least a whole-resource conversion costs
    operator: str = ""               # LEGAL_OPERATOR / LEGAL_ADDRESS, when set
    promo_last_day: str = ""         # the launch prices' last day while they run ("31 October 2026")
    # The monthly plan's carry-over rule in words (credits v2: one month's
    # amount, once) and what a conversion costs (credits v2 quotes it by size).
    rollover: str = "Unused credits carry over for one month, up to half the plan."
    convert_text: str = ""


def _footer(f: Facts, unsubscribe_url: str, why: str) -> str:
    who = f"\n{f.operator}" if f.operator else ""
    return (f"\n\n--\n{why}\nUnsubscribe: {unsubscribe_url}\n"
            f"RPForge · {f.site}{who}\n")


def compose(kind: str, f: Facts, links: dict) -> "tuple[str, str]":
    """(subject, plain-text body). Calm, short, nothing the server can't check."""
    if kind == "confirm":
        body = (
            "Hi,\n\n"
            "Someone, hopefully you, asked for RPForge updates at this address.\n"
            "To confirm, open this link and press \"Confirm subscription\" (it works for 7 days):\n\n"
            f"{links['confirm']}\n\n"
            "If you didn't ask for this, ignore this email. We won't send you updates unless you confirm."
            + _footer(f, links["unsubscribe"], "You're getting this because this address was entered on rpforge.co.")
        )
        return "Confirm RPForge updates", body
    packs = ", ".join(f"{c} credits for {p}" for c, p in f.packs)
    if kind == "reminder":
        body = (
            "Hi,\n\n"
            "You asked for RPForge updates but haven't created an account yet.\n\n"
            "With an account you describe a FiveM resource in ScriptForge and get its files. "
            "Planning a script is free, and a build that fails costs nothing.\n\n"
            f"Create an account: {f.site}/scriptforge\n\n"
            "If you'd rather not, no need to reply. This is the only reminder we send."
            + _footer(f, links["unsubscribe"], "You're getting this because you asked for RPForge updates.")
        )
        return "Your RPForge account", body
    if kind == "pricing":
        body = (
            "Hi,\n\n"
            "You looked at RPForge pricing recently. In case it helps:\n\n"
            f"- Credit packs: {packs}. Pack credits never expire.\n"
            f"- Monthly plan: from {f.monthly_min_credits} credits for {f.monthly_from} a month. "
            f"{f.rollover} Cancel any time in your account.\n"
            f"- A script costs {f.standard_credits} credit{'' if f.standard_credits == 1 else 's'} on Standard "
            f"(smaller scripts), {f.plus_credits} on {f.plus_label} (multi-file resources with a UI) "
            f"and {f.pro_credits} on {f.pro_label} (big systems). "
            "Planning a script is free and failed builds are not charged.\n\n"
            f"Pricing: {f.site}/pricing"
            + _footer(f, links["unsubscribe"], "You're getting this because you asked for RPForge updates.")
        )
        return "RPForge pricing", body
    raise ValueError(kind)


def links_for(lead: Lead, frontend: str, backend: str) -> dict:
    unsub = make_token("unsubscribe", lead)
    out = {"unsubscribe": f"{frontend}/email-updates?unsubscribe={unsub}",
           "one_click": f"{backend}/leads/unsubscribe/one-click?t={unsub}"}
    if lead.status == PENDING and lead.confirm_sent_at is not None:
        out["confirm"] = f"{frontend}/email-updates?confirm={make_token('confirm', lead)}"
    return out


# send(to, subject, text, unsubscribe_url, one_click_url) -> delivered?
Sender = Callable[[str, str, str, str, str], Awaitable[bool]]


async def send_one(db: Session, lead_id: int, kind: str, now: datetime, facts: Facts,
                   frontend: str, backend: str, send: Sender) -> bool:
    """Claim, compose, send; release the claim if the send fails."""
    c = claim(db, lead_id, kind, now)
    if c is None:
        return False
    lead = db.query(Lead).filter(Lead.id == lead_id).one()
    links = links_for(lead, frontend, backend)
    subject, text = compose(kind, facts, links)
    try:
        ok = await send(lead.email, subject, text, links["unsubscribe"], links["one_click"])
    except Exception:
        logger.exception("lead email failed lead=%s kind=%s", lead_id, kind)
        ok = False
    if not ok:
        release(db, c)
        return False
    logger.info("lead email sent lead=%s kind=%s", lead_id, kind)
    return True


async def run_due(db: Session, now: datetime, facts: Facts, frontend: str, backend: str,
                  send: Sender, kinds=KINDS) -> int:
    """One pass of the scheduled job: every due email, each claimed on its own."""
    sent = 0
    for lead_id, kind in due(db, now, kinds=kinds):
        if await send_one(db, lead_id, kind, now, facts, frontend, backend, send):
            sent += 1
    return sent


def purge(db: Session, now: datetime) -> int:
    """Deletes leads that never consented (RETENTION after they were left) or
    never confirmed (RETENTION after the consent)."""
    cutoff = now - RETENTION
    # A pending lead's clock starts at its consent: an address that comes back
    # and ticks the box again isn't deleted the next pass for its old age.
    n = (db.query(Lead)
         .filter(or_(and_(Lead.status == NO_CONSENT, Lead.created_at < cutoff),
                     and_(Lead.status == PENDING, func.coalesce(Lead.consent_at, Lead.created_at) < cutoff)))
         .delete(synchronize_session=False))
    db.commit()
    return n


def delete_for_user(db: Session, user_id: int, email: Optional[str]) -> None:
    """Account deletion: its leads go too. The caller commits."""
    cond = Lead.user_id == user_id
    if email:
        cond = or_(cond, Lead.email == normalize_email(email))
    db.query(Lead).filter(cond).delete(synchronize_session=False)


def funnel(db: Session) -> dict:
    """Counts for the admin view."""
    rows = db.query(Lead.status, Lead.viewed_pricing_at, Lead.signed_up_at, Lead.paid_at).all()
    out = {"total": len(rows), "by_status": {s: 0 for s in (NO_CONSENT, PENDING, SUBSCRIBED, UNSUBSCRIBED)},
           "viewed_pricing": 0, "signed_up": 0, "paid": 0}
    for status, viewed, signed, paid in rows:
        out["by_status"][status] = out["by_status"].get(status, 0) + 1
        out["viewed_pricing"] += viewed is not None
        out["signed_up"] += signed is not None
        out["paid"] += paid is not None
    return out

