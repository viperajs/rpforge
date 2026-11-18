"""Admin two-factor authentication and admin sessions (2026-10-06).

Every /admin route needs, on top of the user's login token, an admin session
opened with an authenticator code (main._require_admin). The pieces here are
pure helpers — no DB, no FastAPI — so they stay unit-testable:

- TOTP (RFC 6238: HMAC-SHA1, 6 digits, 30-second steps) on the standard
  library. A code is accepted one step either side of now (clock drift) and
  never twice: the caller stores the last accepted step and passes it back.
- The TOTP secret is stored encrypted (Fernet). The key is ADMIN_MFA_KEY, or
  one derived from JWT_SECRET when that is unset — rotating JWT_SECRET then
  makes enrolled authenticators unreadable, and tools/admin_2fa_reset.py is the
  way back in. A database leak alone never reveals a secret.
- Backup codes (10, one use each) are stored as HMACs keyed from the same key,
  so a leaked table can't be brute-forced offline.
- Admin session tokens are random; only their SHA-256 is stored.
- Sessions end after IDLE_MINUTES without an admin request and MAX_HOURS after
  they started, whatever happens. Money and access actions also need a code
  entered in the last REAUTH_MINUTES (main._require_admin_reauth).

`unix_now()` is the one clock everything here reads, so tests can move time.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import os
import secrets
import struct
import time
from datetime import datetime, timedelta
from typing import List, Optional, Tuple
from urllib.parse import quote

DIGITS = 6
PERIOD = 30
WINDOW = 1          # steps accepted either side of now
ISSUER = "RP Forge"
BACKUP_CODE_COUNT = 10


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, default)))
    except (TypeError, ValueError):
        return default


IDLE_MINUTES = _int_env("ADMIN_SESSION_IDLE_MINUTES", 15)
MAX_HOURS = _int_env("ADMIN_SESSION_MAX_HOURS", 8)
REAUTH_MINUTES = _int_env("ADMIN_REAUTH_MINUTES", 5)
# Wrong codes (or passwords) per admin before a temporary lock, and its length.
MAX_FAILURES = 5
LOCK_MINUTES = 15
# A second, slower ceiling so a patient attacker can't keep trying at the edge
# of the short lock: this many failures in a day locks until the day rolls on.
DAILY_MAX_FAILURES = 20


def unix_now() -> float:
    return time.time()


def utcnow() -> datetime:
    return datetime.utcfromtimestamp(unix_now())


# ─── TOTP ────────────────────────────────────────────────────────────────────

def new_totp_secret() -> str:
    """160 random bits, base32 — what authenticator apps expect."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _key_bytes(secret_b32: str) -> bytes:
    s = secret_b32.strip().replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def totp_at(secret_b32: str, step: int) -> str:
    """The code for one 30-second step (RFC 4226 dynamic truncation)."""
    digest = hmac.new(_key_bytes(secret_b32), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** DIGITS).zfill(DIGITS)


def verify_totp(secret_b32: str, code: Optional[str], now: float, last_step: Optional[int]) -> Optional[int]:
    """The step `code` matches within ±WINDOW of `now`, or None. A step at or
    before `last_step` (already used) never matches, so a code can't be replayed."""
    typed = "".join((code or "").split())
    # ASCII digits only: '²'.isdigit() is true, and compare_digest refuses a
    # string with a non-ASCII character (a 500 where a wrong code belongs).
    if len(typed) != DIGITS or not (typed.isascii() and typed.isdecimal()):
        return None
    current = int(now // PERIOD)
    matched = None
    for step in range(current - WINDOW, current + WINDOW + 1):
        if hmac.compare_digest(totp_at(secret_b32, step), typed):
            matched = step
    if matched is None or (last_step is not None and matched <= last_step):
        return None
    return matched


def otpauth_uri(secret_b32: str, account: str) -> str:
    label = f"{quote(ISSUER, safe='')}:{quote(account, safe='')}"
    return (f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(ISSUER, safe='')}"
            f"&algorithm=SHA1&digits={DIGITS}&period={PERIOD}")


def qr_svg_data_uri(text: str) -> str:
    """`text` as a QR code: an SVG data URI for an <img> (no markup is ever
    injected into the page)."""
    import segno

    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", scale=5, border=2, dark="#0d0d13", light="#ffffff",
                                     xmldecl=False)
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()


# ─── Keys: the secret at rest, backup-code HMACs ─────────────────────────────

def _master_key() -> bytes:
    """ADMIN_MFA_KEY — any random string of 32+ characters (Render's
    generateValue, or `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`)
    — else JWT_SECRET. Either way it is hashed into the key material."""
    explicit = os.getenv("ADMIN_MFA_KEY")
    if explicit:
        if len(explicit) < 32:
            raise RuntimeError("ADMIN_MFA_KEY must be a random string of at least 32 characters")
        return hashlib.sha256(b"rpforge-admin-mfa-key:" + explicit.encode()).digest()
    from auth import JWT_SECRET
    return hashlib.sha256(b"rpforge-admin-mfa-v1:" + JWT_SECRET.encode()).digest()


def _derived(purpose: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=purpose).derive(_master_key())


def _fernet():
    from cryptography.fernet import Fernet

    return Fernet(base64.urlsafe_b64encode(_derived(b"rpforge totp secret")))


def encrypt_secret(secret_b32: str) -> str:
    return _fernet().encrypt(secret_b32.encode()).decode()


def decrypt_secret(stored: str) -> Optional[str]:
    """The secret, or None when it can't be read (wrong or rotated key)."""
    from cryptography.fernet import InvalidToken

    try:
        return _fernet().decrypt((stored or "").encode()).decode()
    except (InvalidToken, ValueError, TypeError):
        return None


def _backup_mac(code: str) -> str:
    norm = "".join(code.split()).replace("-", "").lower()
    return hmac.new(_derived(b"rpforge backup codes"), norm.encode(), hashlib.sha256).hexdigest()


def new_backup_codes(count: int = BACKUP_CODE_COUNT) -> Tuple[List[str], List[str]]:
    """(codes to show once, their HMACs to store). 40 random bits each."""
    codes: List[str] = []
    while len(codes) < count:
        raw = secrets.token_hex(5)
        code = f"{raw[:5]}-{raw[5:]}"
        if code not in codes:
            codes.append(code)
    return codes, [_backup_mac(c) for c in codes]


def use_backup_code(stored: List[str], code: Optional[str]) -> Optional[List[str]]:
    """The stored HMACs without the one `code` matches, or None when it matches none."""
    if not code or not code.strip():
        return None
    mac = _backup_mac(code)
    for i, h in enumerate(stored):
        if hmac.compare_digest(h, mac):
            return stored[:i] + stored[i + 1:]
    return None


# ─── Sessions ─────────────────────────────────────────────────────────────────

def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def session_state(created_at: datetime, last_seen_at: datetime, now: datetime) -> str:
    """'ok', 'idle' (no admin request for IDLE_MINUTES) or 'expired' (older than MAX_HOURS)."""
    if now - created_at > timedelta(hours=MAX_HOURS):
        return "expired"
    if now - last_seen_at > timedelta(minutes=IDLE_MINUTES):
        return "idle"
    return "ok"


def session_deadlines(created_at: datetime, last_seen_at: datetime) -> Tuple[datetime, datetime]:
    """(absolute end, idle end) — whichever comes first ends the session."""
    return created_at + timedelta(hours=MAX_HOURS), last_seen_at + timedelta(minutes=IDLE_MINUTES)


def reauth_fresh(reauth_at: Optional[datetime], now: datetime) -> bool:
    return reauth_at is not None and now - reauth_at <= timedelta(minutes=REAUTH_MINUTES)
