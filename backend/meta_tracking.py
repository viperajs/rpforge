"""Meta Pixel + Conversions API (2026-12-18): Meta sees real purchases, for a
Sales campaign.

Off unless META_TRACKING_ENABLED is 1/true/yes/on and META_PIXEL_ID is set
(digits only); the server events also need META_CAPI_TOKEN. Missing any of
them, every function here is a silent no-op: no rows, no Stripe metadata, no
request to Meta. META_TEST_EVENT_CODE (optional) sends every server event as a
test event (Events Manager → Test events). The token is read here and sent in
the request body only — never in a URL, a log line or an error we store.

Consent is the rule (EU): the browser loads the Pixel only after the visitor
accepts marketing cookies in the banner (frontend lib/metaPixel.ts), and the
checkout request says whether they did. Only a checkout started with consent
gets a `meta_events` row (models.MetaEvent) holding what the server event
needs from the browser — the _fbp / _fbc cookies, the IP (CLIENT_IP_HEADER,
cf-connecting-ip in production), the user agent and the page — and Stripe's
session metadata records the choice (`meta_consent`). No row, no server event.

When the Stripe webhook has granted a purchase — a pack's paid checkout, or a
plan's first paid invoice (its checkout's first month; renewals are not
purchases here) — main.stripe_webhook schedules `send_purchase` as a
background task: it runs after Stripe has its 200, so Meta can never slow or
break the webhook or the credit grant. It claims the row (waiting → sending,
one conditional UPDATE: a replayed webhook sends nothing), posts one Purchase
with event_id = the Checkout Session id — the id the success page's Pixel
event carries, so Meta de-duplicates the two — value = the amount actually
paid, in EUR, and the SHA-256 of the lowercased email; nothing else about the
person, never a prompt or a script. A short timeout and one retry; the
outcome is stored for Admin → Overview, and the browser context is wiped.

Retention (`purge`, from main's daily retention pass): a row never sent goes
CONTEXT_RETENTION after the checkout (Meta takes website events up to 7 days
old); a finished row — no browser context left in it — after EVENT_RETENTION.
"""
from __future__ import annotations

import hashlib
import ipaddress
import logging
import os
import re
from datetime import datetime, timedelta
from typing import Callable, Optional
from urllib.parse import urlsplit

import httpx
from sqlalchemy.orm import Session

from models import MetaEvent, Subscription, User

logger = logging.getLogger("rpforge")

PURCHASE = "Purchase"
DEFAULT_GRAPH_VERSION = "v26.0"
TIMEOUT_SECONDS = 3.0
ATTEMPTS = 2                                   # one retry
CONTEXT_RETENTION = timedelta(days=8)
EVENT_RETENTION = timedelta(days=90)
CONTENT_NAMES = {"pack": "RPForge credit pack", "subscription": "RPForge monthly plan"}

_FBP_RE = re.compile(r"fb\.\d\.\d{10,16}\.\d{1,24}")
_FBC_RE = re.compile(r"fb\.\d\.\d{10,16}\.[A-Za-z0-9_\-.]{1,400}")
_VERSION_RE = re.compile(r"v\d{1,3}\.\d{1,3}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes", "on")


def pixel_id() -> str:
    """META_PIXEL_ID when it is a Pixel id (digits), else ''. It is put in a
    URL, so nothing else is accepted."""
    value = os.getenv("META_PIXEL_ID", "").strip()
    return value if value.isdigit() and len(value) <= 32 else ""


def _token() -> str:
    return os.getenv("META_CAPI_TOKEN", "").strip()


def test_event_code() -> Optional[str]:
    code = os.getenv("META_TEST_EVENT_CODE", "").strip()
    return code[:64] or None


def graph_version() -> str:
    value = os.getenv("META_GRAPH_VERSION", "").strip()
    return value if _VERSION_RE.fullmatch(value) else DEFAULT_GRAPH_VERSION


def tracking_on() -> bool:
    """The browser side may run: the flag and a Pixel id."""
    return _flag("META_TRACKING_ENABLED") and bool(pixel_id())


def server_events_on() -> bool:
    """The Conversions API may run: the browser side's two and the token."""
    return tracking_on() and bool(_token())


# ─── What the browser sends at checkout ───────────────────────────────────────

def clean_fbp(value: Optional[str]) -> Optional[str]:
    return value if isinstance(value, str) and _FBP_RE.fullmatch(value) else None


def clean_fbc(value: Optional[str]) -> Optional[str]:
    return value if isinstance(value, str) and _FBC_RE.fullmatch(value) else None


def clean_ip(value: Optional[str]) -> Optional[str]:
    try:
        return str(ipaddress.ip_address((value or "").strip()))
    except ValueError:
        return None


def clean_user_agent(value: Optional[str]) -> Optional[str]:
    text = _CONTROL_RE.sub("", value or "").strip()[:512]
    return text or None


def clean_page_url(value: Optional[str], allowed: Callable[[str], bool]) -> Optional[str]:
    """The page the checkout started on, on our own frontend (`allowed`: the
    checkout return-address check), without its query string or fragment —
    nothing a link carries there goes to Meta."""
    if not value or not allowed(value):
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    return f"{parts.scheme}://{parts.netloc}{parts.path or '/'}"[:500]


def checkout_context(consent: bool, *, fbp: Optional[str], fbc: Optional[str], page_url: Optional[str],
                     ip: Optional[str], user_agent: Optional[str],
                     allowed_url: Callable[[str], bool]) -> Optional[dict]:
    """What a consenting checkout keeps for its server event, cleaned — None
    without consent or while the server events are off. Values that don't
    look like what they claim to be are left out, never refused: tracking
    must not stop a checkout."""
    if consent is not True or not server_events_on():
        return None
    return {
        "fbp": clean_fbp(fbp),
        "fbc": clean_fbc(fbc),
        "client_ip": clean_ip(ip),
        "user_agent": clean_user_agent(user_agent),
        "source_url": clean_page_url(page_url, allowed_url),
    }


def stripe_metadata(consent: bool) -> dict:
    """The consent choice on the Stripe Checkout Session, as a record — only
    while the server events are on (off: Stripe's metadata is as before)."""
    return {"meta_consent": "1" if consent is True else "0"} if server_events_on() else {}


def record_checkout(db: Session, *, session_id: Optional[str], user_id: int, kind: str,
                    context: Optional[dict]) -> bool:
    """The waiting row for a consenting checkout, committed. Never raises:
    the checkout is already open and must go on whatever happens here."""
    if not context or not session_id:
        return False
    try:
        db.add(MetaEvent(event_name=PURCHASE, event_id=session_id, user_id=user_id, kind=kind,
                         status="waiting", created_at=datetime.utcnow(), **context))
        db.commit()
        return True
    except Exception:
        db.rollback()
        logger.exception("meta.capi could not record checkout %s", session_id)
        return False


# ─── The Conversions API call ─────────────────────────────────────────────────

def hash_email(email: str) -> str:
    """Meta's normalisation for `em`: trimmed, lowercased, SHA-256 hex."""
    return hashlib.sha256((email or "").strip().lower().encode("utf-8")).hexdigest()


def purchase_payload(row: MetaEvent, email: str, event_time: int, now: datetime,
                     test_code: Optional[str] = None) -> dict:
    """The request body (without the token) for one Purchase. Pure."""
    user_data = {"em": [hash_email(email)]}
    if row.client_ip:
        user_data["client_ip_address"] = row.client_ip
    if row.user_agent:
        user_data["client_user_agent"] = row.user_agent
    if row.fbp:
        user_data["fbp"] = row.fbp
    if row.fbc:
        user_data["fbc"] = row.fbc
    frontend = (os.getenv("APP_FRONTEND_URL") or "https://www.rpforge.co").rstrip("/")
    # Meta refuses a time in the future or more than 7 days back.
    newest = int(now.timestamp()) if now.tzinfo else int((now - datetime(1970, 1, 1)).total_seconds())
    body = {
        "data": [{
            "event_name": PURCHASE,
            "event_time": min(int(event_time or newest), newest),
            "event_id": row.event_id,
            "action_source": "website",
            "event_source_url": row.source_url or f"{frontend}/pricing",
            "user_data": user_data,
            "custom_data": {
                "currency": (row.currency or "eur").upper(),
                "value": round((row.value_cents or 0) / 100, 2),
                "content_name": CONTENT_NAMES.get(row.kind, CONTENT_NAMES["pack"]),
            },
        }],
    }
    if test_code:
        body["test_event_code"] = test_code
    return body


def _client() -> httpx.AsyncClient:
    """The HTTP client for one send; tests replace it with a MockTransport one."""
    return httpx.AsyncClient(timeout=TIMEOUT_SECONDS)


def _meta_error(response: httpx.Response) -> str:
    try:
        err = (response.json() or {}).get("error") or {}
        text = str(err.get("message") or err.get("type") or "")
    except ValueError:
        text = ""
    token = _token()
    if token:
        text = text.replace(token, "[token]")
    return (text or f"HTTP {response.status_code}")[:200]


async def post_event(body: dict) -> tuple[bool, Optional[int], Optional[str], int]:
    """POST `body` to the Pixel's /events with the token added: at most
    ATTEMPTS tries of TIMEOUT_SECONDS each, the second only after a timeout,
    a network error, a 429 or a 5xx. (sent, HTTP status, error, attempts)."""
    url = f"https://graph.facebook.com/{graph_version()}/{pixel_id()}/events"
    status: Optional[int] = None
    error: Optional[str] = None
    attempts = 0
    async with _client() as client:
        for attempts in range(1, ATTEMPTS + 1):
            try:
                response = await client.post(url, json={**body, "access_token": _token()})
            except httpx.TimeoutException:
                status, error = None, "timeout"
                continue
            except httpx.HTTPError as e:
                status, error = None, type(e).__name__
                continue
            status = response.status_code
            if 200 <= status < 300:
                return True, status, None, attempts
            error = _meta_error(response)
            if status != 429 and status < 500:
                break
    return False, status, error, attempts


async def send_purchase(session_factory: Callable[[], Session], *, session_id: Optional[str] = None,
                        sub_ref: Optional[str] = None, value_cents: Optional[int], currency: Optional[str],
                        event_time: Optional[int]) -> Optional[str]:
    """Send the Purchase of one granted checkout, once. `session_id` for a
    pack; `sub_ref` (our subscription id) for a plan's first invoice, whose
    checkout session the row has. Returns the outcome ('sent' / 'failed'),
    or None when nothing was to be sent (off, no consent, already claimed).
    Never raises — it runs after the webhook's answer, with nobody to tell."""
    if not server_events_on():
        return None
    db = None
    try:
        db = session_factory()
        if session_id is None and sub_ref:
            session_id = db.query(Subscription.stripe_checkout_session_id).filter(
                Subscription.id == sub_ref).scalar()
        if not session_id:
            return None
        claimed = db.query(MetaEvent).filter(
            MetaEvent.event_name == PURCHASE, MetaEvent.event_id == session_id, MetaEvent.status == "waiting",
        ).update({MetaEvent.status: "sending", MetaEvent.value_cents: value_cents,
                  MetaEvent.currency: (currency or "").lower() or None}, synchronize_session=False)
        db.commit()
        if not claimed:
            return None
        row = db.query(MetaEvent).filter(MetaEvent.event_name == PURCHASE, MetaEvent.event_id == session_id).one()
        email = db.query(User.email).filter(User.id == row.user_id).scalar()
        code = test_event_code()
        if not email:
            sent, status, error, attempts = False, None, "account deleted", 0
        else:
            body = purchase_payload(row, email, event_time or 0, datetime.utcnow(), code)
            sent, status, error, attempts = await post_event(body)
        outcome = "sent" if sent else "failed"
        db.query(MetaEvent).filter(MetaEvent.id == row.id).update({
            MetaEvent.status: outcome, MetaEvent.http_status: status, MetaEvent.error: error,
            MetaEvent.attempts: attempts, MetaEvent.test: bool(code), MetaEvent.sent_at: datetime.utcnow(),
            MetaEvent.fbp: None, MetaEvent.fbc: None, MetaEvent.client_ip: None,
            MetaEvent.user_agent: None, MetaEvent.source_url: None,
        }, synchronize_session=False)
        db.commit()
        log = logger.info if sent else logger.warning
        log("meta.capi Purchase event_id=%s outcome=%s http=%s attempts=%s%s", session_id, outcome, status,
            attempts, f" error={error}" if error else "")
        return outcome
    except Exception:
        if db is not None:
            db.rollback()
        logger.exception("meta.capi send failed for %s", session_id or sub_ref)
        return None
    finally:
        if db is not None:
            db.close()


# ─── Admin and retention ──────────────────────────────────────────────────────

def admin_summary(db: Session, now: datetime) -> dict:
    """Admin → Overview's "Meta tracking" panel: whether it is on, the last
    Conversions API call and its outcome, and how many Purchase events went
    out in the last 7 days. Never the token, nothing about a buyer. `now` and
    the stored times are naive UTC; `at` goes out marked as UTC."""
    since = now - timedelta(days=7)
    last = (db.query(MetaEvent).filter(MetaEvent.sent_at.isnot(None))
            .order_by(MetaEvent.sent_at.desc(), MetaEvent.id.desc()).first())

    def count(status: str) -> int:
        return db.query(MetaEvent).filter(MetaEvent.event_name == PURCHASE, MetaEvent.status == status,
                                          MetaEvent.sent_at >= since).count()

    return {
        "enabled": tracking_on(),
        "server_events": server_events_on(),
        "flag": _flag("META_TRACKING_ENABLED"),
        "pixel_id_set": bool(pixel_id()),
        "token_set": bool(_token()),
        "test_mode": bool(test_event_code()),
        "graph_version": graph_version(),
        "last_event": None if last is None else {
            "at": last.sent_at.isoformat() + "Z", "event_name": last.event_name, "status": last.status,
            "http_status": last.http_status, "error": last.error, "test": bool(last.test),
        },
        "purchases_sent_7d": count("sent"),
        "purchases_failed_7d": count("failed"),
        "waiting": db.query(MetaEvent).filter(MetaEvent.status == "waiting").count(),
    }


def purge(db: Session, now: datetime) -> dict:
    """Delete rows never sent CONTEXT_RETENTION after their checkout (their
    browser context with them) and finished ones EVENT_RETENTION after it.
    One commit."""
    unsent = (db.query(MetaEvent)
              .filter(MetaEvent.status.in_(("waiting", "sending")), MetaEvent.created_at < now - CONTEXT_RETENTION)
              .delete(synchronize_session=False))
    finished = (db.query(MetaEvent)
                .filter(MetaEvent.status.in_(("sent", "failed")), MetaEvent.created_at < now - EVENT_RETENTION)
                .delete(synchronize_session=False))
    db.commit()
    return {"meta_unsent": unsent, "meta_finished": finished}
