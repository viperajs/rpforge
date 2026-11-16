"""Security helpers for signup abuse prevention and request introspection.

Pure, dependency-light functions so they stay unit-testable:
- email format validation (no external email-validator dependency)
- the canonical form of an address (one inbox, one account)
- disposable / throwaway email-domain blocklist (vendored, backend/data/)
- the network an IP belongs to, and the page's device id
- client-IP extraction that is proxy-aware but not spoofable past a trusted hop
"""
from __future__ import annotations

import functools
import ipaddress
import re
from pathlib import Path
from typing import Optional

# Deliberately conservative RFC-5322-ish check: one @, a dotted domain, no
# spaces. Full RFC compliance is not the goal — rejecting obvious junk is.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MAX_EMAIL_LEN = 254  # RFC 5321 upper bound

_DATA_DIR = Path(__file__).resolve().parent / "data"
# domains.txt of github.com/disposable/disposable-email-domains (MIT), vendored
# unchanged — the licence, commit and how to update it are in
# data/DISPOSABLE_DOMAINS_LICENSE.txt. The two small files are ours: domains
# never blocked, and the alias services the old hardcoded list blocked that the
# vendored one does not name.
DISPOSABLE_LIST = _DATA_DIR / "disposable_domains.txt"
DISPOSABLE_EXTRA = _DATA_DIR / "disposable_extra.txt"
DISPOSABLE_ALLOWLIST = _DATA_DIR / "disposable_allowlist.txt"

# Gmail delivers john.doe@, johndoe@ and johndoe+anything@ to one inbox, at
# both of its domains.
_GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def canonical_email(email: str) -> str:
    """The address an inbox is known by, for "one account per person": lower
    case, a `+tag` cut off for every domain, and for Gmail the dots dropped and
    googlemail.com read as gmail.com. Only for comparing — mail still goes to
    the address as typed. A local part that is nothing but a tag keeps its
    text; something that is not an address is only normalised."""
    email = normalize_email(email)
    if "@" not in email:
        return email
    local, domain = email.rsplit("@", 1)
    cut = local.split("+", 1)[0]
    if cut:
        local = cut
    if domain in _GMAIL_DOMAINS:
        local = local.replace(".", "") or local
        domain = "gmail.com"
    return f"{local}@{domain}"


def is_valid_email(email: str) -> bool:
    email = normalize_email(email)
    return 0 < len(email) <= MAX_EMAIL_LEN and bool(_EMAIL_RE.match(email))


def email_domain(email: str) -> str:
    email = normalize_email(email)
    return email.rsplit("@", 1)[-1] if "@" in email else ""


def _domain_file(path: Path) -> "frozenset[str]":
    """One domain a line; blank lines and `#` comments skipped."""
    with open(path, encoding="utf-8") as f:
        return frozenset(d for d in (line.strip().lower() for line in f) if d and not d.startswith("#"))


@functools.lru_cache(maxsize=1)
def disposable_domains() -> "frozenset[str]":
    """The vendored list plus our extra entries, read once (~108k domains,
    a few MB of memory)."""
    return _domain_file(DISPOSABLE_LIST) | _domain_file(DISPOSABLE_EXTRA)


@functools.lru_cache(maxsize=1)
def disposable_allowlist() -> "frozenset[str]":
    return _domain_file(DISPOSABLE_ALLOWLIST)


def domain_is_disposable(domain: str, blocked: "frozenset[str]", allowed: "frozenset[str]") -> bool:
    """Checks the domain itself, then each parent down to its second level —
    `a.b.mailinator.com` is `mailinator.com`'s — and the most specific name
    found in either set decides, the allowlist winning a tie."""
    labels = [p for p in (domain or "").strip().lower().rstrip(".").split(".") if p]
    for i in range(max(len(labels) - 1, 0)):
        name = ".".join(labels[i:])
        if name in allowed:
            return False
        if name in blocked:
            return True
    return False


def is_disposable_email(email: str) -> bool:
    """True when the email's domain, or a domain it is a subdomain of, is a
    known disposable/throwaway provider."""
    return domain_is_disposable(email_domain(email), disposable_domains(), disposable_allowlist())


def network_key(ip: Optional[str]) -> Optional[str]:
    """What "the same network" means for the signup rules: an IPv4 address
    itself; an IPv6 address's /64 (one home or phone gets a whole /64 and can
    walk through it); an IPv4-mapped IPv6 address its IPv4. None for no address
    ('unknown', empty) — never a network. A peer that is not an IP at all (the
    test client's 'testclient') is its own key."""
    value = (ip or "").strip()
    if not value or value.lower() == "unknown":
        return None
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return value.lower()[:64]
    if addr.version == 6:
        if addr.ipv4_mapped is not None:
            return str(addr.ipv4_mapped)
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return str(addr)


_DEVICE_ID_RE = re.compile(r"[A-Za-z0-9_-]{16,64}")
DEVICE_HEADER = "x-device-id"


def clean_device_id(value: Optional[str]) -> Optional[str]:
    """The page's device id (lib/device.ts: a random UUID it keeps in local
    storage and a cookie) when it looks like one, else None. It is whatever
    the client says — a signal for the free credit, never proof."""
    value = (value or "").strip()
    return value if _DEVICE_ID_RE.fullmatch(value) else None


def device_id(request) -> Optional[str]:
    return clean_device_id(request.headers.get(DEVICE_HEADER))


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
