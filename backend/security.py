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


def _valid_ip(value: Optional[str]) -> Optional[str]:
    import ipaddress

    try:
        return str(ipaddress.ip_address((value or "").strip()))
    except ValueError:
        return None


def _trusted_hops() -> int:
    import os

    try:
        hops = int(os.getenv("TRUSTED_PROXY_HOPS", "0"))
    except ValueError:
        hops = 0
    if hops <= 0 and os.getenv("TRUST_PROXY") == "1":
        hops = 1  # the old switch, now read safely: one proxy, its own entry
    return max(0, hops)


def client_ip(request) -> str:
    """The client's IP, as far as the deployment lets us know it. Every per-IP
    limit, the signup-bonus-per-network rule and the admin audit log use it.

    - CLIENT_IP_HEADER (e.g. ``cf-connecting-ip``): a header the edge sets and
      overwrites itself — Cloudflare, which fronts Render, sends CF-Connecting-IP.
      Used when it holds a valid IP.
    - TRUSTED_PROXY_HOPS=N (TRUST_PROXY=1 means 1): X-Forwarded-For counted from
      the RIGHT — each proxy appends the address it saw, so the Nth entry from
      the end is the one our first trusted proxy wrote. Entries further left
      were written by the client and are never trusted. (Taking the first entry,
      as this did before, let anyone pick their IP.)
    - Otherwise the socket peer. Behind uvicorn with FORWARDED_ALLOW_IPS='*'
      that is X-Forwarded-For's first entry again, so production should set one
      of the two above — Admin → Security → Connection shows what arrives.

    Returns 'unknown' when nothing usable is there."""
    import os

    header = os.getenv("CLIENT_IP_HEADER", "").strip().lower()
    if header:
        found = _valid_ip(request.headers.get(header))
        if found:
            return found
    hops = _trusted_hops()
    if hops:
        chain = [p.strip() for p in (request.headers.get("x-forwarded-for") or "").split(",") if p.strip()]
        if len(chain) >= hops:
            found = _valid_ip(chain[-hops])
            if found:
                return found
    client = getattr(request, "client", None)
    return getattr(client, "host", None) or "unknown"


def connection_report(request) -> dict:
    """What the server sees of a request's origin, for Admin → Security."""
    import os

    names = ("x-forwarded-for", "cf-connecting-ip", "true-client-ip", "x-real-ip", "x-forwarded-proto")
    client = getattr(request, "client", None)
    return {
        "ip": client_ip(request),
        "peer": getattr(client, "host", None),
        "headers": {n: request.headers.get(n) for n in names},
        "config": {
            "client_ip_header": os.getenv("CLIENT_IP_HEADER", "").strip().lower() or None,
            "trusted_proxy_hops": _trusted_hops(),
        },
    }
