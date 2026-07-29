"""Security helpers for signup abuse prevention and request introspection.

Pure, dependency-light functions so they stay unit-testable:
- email format validation (no external email-validator dependency)
- disposable / throwaway email-domain blocklist
- client-IP extraction that is proxy-aware but not spoofable past a trusted hop
"""
from __future__ import annotations

import re
from typing import Optional

# Deliberately conservative RFC-5322-ish check: one @, a dotted domain, no
# spaces. Full RFC compliance is not the goal — rejecting obvious junk is.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Known disposable / throwaway email domains. Not exhaustive — a pragmatic
# starter list covering the highest-volume providers. Extendable without code
# changes elsewhere.
_DISPOSABLE_DOMAINS = frozenset({
    "mailinator.com", "guerrillamail.com", "guerrillamail.info", "10minutemail.com",
    "tempmail.com", "temp-mail.org", "throwawaymail.com", "yopmail.com",
    "getnada.com", "trashmail.com", "sharklasers.com", "grr.la", "spam4.me",
    "dispostable.com", "maildrop.cc", "fakeinbox.com", "mailnesia.com",
    "mvrht.net", "tempinbox.com", "emailondeck.com", "moakt.com", "mohmal.com",
    "tmpmail.org", "tmpmail.net", "burnermail.io", "mailcatch.com",
    "inboxbear.com", "tempr.email", "discard.email", "33mail.com", "einrot.com",
    "0815.ru", "anonbox.net", "fakemailgenerator.com", "mytemp.email",
})

MAX_EMAIL_LEN = 254  # RFC 5321 upper bound


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def is_valid_email(email: str) -> bool:
    email = normalize_email(email)
    return 0 < len(email) <= MAX_EMAIL_LEN and bool(_EMAIL_RE.match(email))


def email_domain(email: str) -> str:
    email = normalize_email(email)
    return email.rsplit("@", 1)[-1] if "@" in email else ""


def is_disposable_email(email: str) -> bool:
    """True when the email's domain is a known disposable/throwaway provider."""
    return email_domain(email) in _DISPOSABLE_DOMAINS


def client_ip(request) -> str:
    """Best-effort client IP.

    Trusts the FIRST hop in X-Forwarded-For only when the app sits behind a
    known reverse proxy (set TRUST_PROXY=1). Otherwise uses the socket peer so a
    client cannot spoof its IP by sending a header. Returns 'unknown' if
    unavailable.
    """
    import os

    if os.getenv("TRUST_PROXY") == "1":
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    client = getattr(request, "client", None)
    return getattr(client, "host", None) or "unknown"
