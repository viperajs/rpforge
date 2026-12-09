"""In-memory fixed-window rate limiting.

No external dependency (keeps the stack minimal). The
counters live in-process, so they:
  - reset on restart (acceptable for launch — abuse windows are short), and
  - are per-worker (run a single worker, or move to Redis, for hard multi-worker
    guarantees).

Each limiter is a fixed window: at most `limit` hits per `window` seconds per
key. Exposed as FastAPI dependencies that raise HTTP 429 with a Retry-After
header when exceeded.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from typing import Dict, Tuple

from fastapi import Depends, HTTPException, Request, status

from security import client_ip, network_key


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int, name: str = ""):
        self.limit = limit
        self.window = window_seconds
        self.name = name
        self._hits: Dict[str, Tuple[float, int]] = {}
        self._lock = threading.Lock()
        self._swept_at = time.monotonic()

    # Past this many keys, windows that have ended are dropped (at most once a
    # window). Nothing removed them before: every IP and address ever seen
    # stayed in memory until the process restarted.
    SWEEP_ABOVE = 5000

    def _sweep(self, now: float) -> None:
        if len(self._hits) <= self.SWEEP_ABOVE or now - self._swept_at < self.window:
            return
        self._swept_at = now
        self._hits = {k: v for k, v in self._hits.items() if now - v[0] < self.window}

    def check(self, key: str) -> Tuple[bool, int]:
        """Register a hit for `key`. Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        with self._lock:
            self._sweep(now)
            window_start, count = self._hits.get(key, (now, 0))
            if now - window_start >= self.window:
                # window elapsed — start a fresh one
                self._hits[key] = (now, 1)
                return True, 0
            if count >= self.limit:
                retry_after = int(self.window - (now - window_start)) + 1
                return False, retry_after
            self._hits[key] = (window_start, count + 1)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# Tunable via env; defaults chosen to stop abuse without hurting real users.
login_limiter = RateLimiter(_int_env("RL_LOGIN_MAX", 10), _int_env("RL_LOGIN_WINDOW", 300), "login")
register_limiter = RateLimiter(_int_env("RL_REGISTER_MAX", 5), _int_env("RL_REGISTER_WINDOW", 3600), "register")
forgot_limiter = RateLimiter(_int_env("RL_FORGOT_MAX", 5), _int_env("RL_FORGOT_WINDOW", 3600), "forgot-password")
# Reset emails per ADDRESS, whatever the network — stops someone flooding a
# victim's inbox from many IPs. Over the limit the request still answers ok
# (no account enumeration); the email just isn't sent.
forgot_email_limiter = RateLimiter(_int_env("RL_FORGOT_EMAIL_MAX", 3), _int_env("RL_FORGOT_EMAIL_WINDOW", 3600), "forgot-password-email")
# Every request, per IP, as a ceiling under the specific limits — a flood of
# cheap endpoints (listing chats, /auth/me, the pack catalog) stops here. 600 a
# minute leaves room for CORS preflights, heartbeats and an office behind one
# NAT. /health, the Stripe webhook and preflights are not counted (main.py).
api_limiter = RateLimiter(_int_env("RL_API_MAX", 600), _int_env("RL_API_WINDOW", 60), "api")
generate_user_limiter = RateLimiter(_int_env("RL_GEN_USER_MAX", 30), _int_env("RL_GEN_USER_WINDOW", 60), "generate-user")
generate_ip_limiter = RateLimiter(_int_env("RL_GEN_IP_MAX", 60), _int_env("RL_GEN_IP_WINDOW", 60), "generate-ip")
# Deploy: companion polls ~every 30s, so the per-token budget is generous enough
# for manual /rpforge_deploy bursts. Pairing exchange is throttled per-IP so the
# short pairing code can't be brute-forced within its 10-minute life.
deploy_token_limiter = RateLimiter(_int_env("RL_DEPLOY_MAX", 120), _int_env("RL_DEPLOY_WINDOW", 60), "deploy")
deploy_exchange_limiter = RateLimiter(_int_env("RL_DEPLOY_EXCHANGE_MAX", 10), _int_env("RL_DEPLOY_EXCHANGE_WINDOW", 300), "deploy-pairing")
# Companion zip download: unauthenticated (no user/token to key on), so this is
# per-IP like the pairing exchange. 10/hour is plenty for a genuine user re-
# downloading a few times; the response is cache-backed so this is about
# capping request volume, not disk/CPU cost.
deploy_companion_limiter = RateLimiter(_int_env("RL_DEPLOY_COMPANION_MAX", 10), _int_env("RL_DEPLOY_COMPANION_WINDOW", 3600), "deploy-companion")
# Time-on-site heartbeats + journey events: unauthenticated; one beat every 30s
# per open tab plus one per page change and per action, so 60/min
# per IP covers a household or office with several tabs open. It also bounds how
# fast one IP can create site_sessions rows.
heartbeat_limiter = RateLimiter(_int_env("RL_HEARTBEAT_MAX", 60), _int_env("RL_HEARTBEAT_WINDOW", 60), "heartbeat")
# Product survey page (/survey/lookup + /survey/answer): unauthenticated — the
# link's token is the only credential — so per-IP. Answering takes two calls;
# 30/hour leaves room for retries and a shared network.
survey_limiter = RateLimiter(_int_env("RL_SURVEY_MAX", 30), _int_env("RL_SURVEY_WINDOW", 3600), "survey")
# Admin 2FA (setup, unlock, re-auth): per IP, on top of the per-admin lockout
# (lockout.py) that refuses codes after repeated wrong ones.
admin_2fa_limiter = RateLimiter(_int_env("RL_ADMIN_2FA_MAX", 30), _int_env("RL_ADMIN_2FA_WINDOW", 600), "admin-2fa")
# Screenshot uploads (Screenshot → script): two per message at most, so 20 in
# ten minutes per user (40 per network) leaves room for swapping a few.
image_upload_user_limiter = RateLimiter(_int_env("RL_IMAGE_USER_MAX", 20), _int_env("RL_IMAGE_USER_WINDOW", 600), "image-upload-user")
image_upload_ip_limiter = RateLimiter(_int_env("RL_IMAGE_IP_MAX", 40), _int_env("RL_IMAGE_IP_WINDOW", 600), "image-upload-ip")
# A size quote (POST /chat/quote): free and with no model run, asked again as
# the composer's input changes — its own limit, so quotes never use up the
# generation limit.
quote_user_limiter = RateLimiter(_int_env("RL_QUOTE_USER_MAX", 90), _int_env("RL_QUOTE_USER_WINDOW", 600), "quote-user")
# Crypto payments (crypto_pay.py), per account: orders (POST /crypto/orders —
# three can be open at once, each for 30 minutes) and transaction checks
# (POST /crypto/orders/{id}/tx — each one is up to three reads from the Base
# node).
crypto_order_limiter = RateLimiter(_int_env("RL_CRYPTO_ORDER_MAX", 12), _int_env("RL_CRYPTO_ORDER_WINDOW", 3600), "crypto-order")
crypto_check_limiter = RateLimiter(_int_env("RL_CRYPTO_CHECK_MAX", 20), _int_env("RL_CRYPTO_CHECK_WINDOW", 600), "crypto-check")
# The public email form (POST /leads) and the confirm/unsubscribe links, per IP.
# A confirmation email per address is held by leads.MIN_GAP on top of this.
lead_limiter = RateLimiter(_int_env("RL_LEAD_MAX", 10), _int_env("RL_LEAD_WINDOW", 3600), "leads")
lead_link_limiter = RateLimiter(_int_env("RL_LEAD_LINK_MAX", 30), _int_env("RL_LEAD_LINK_WINDOW", 3600), "lead-links")
# The free Script Checker (POST /checker/check, /checker/check/zip): no account
# to key on, so per IP. 30 an hour is many more than one person checking a
# resource a few times; the message says when the next one is free.
checker_limiter = RateLimiter(_int_env("RL_CHECKER_MAX", 30), _int_env("RL_CHECKER_WINDOW", 3600), "checker")
# The Handling Tuner's free checks (POST /handling/check): the Script Checker's
# rule, a bucket of its own. The page runs one check per file picked, so 30 an
# hour is a long session. The paid tune is behind the account's own limits
# (require_verified and the abuse guard).
handling_limiter = RateLimiter(_int_env("RL_HANDLING_MAX", 30), _int_env("RL_HANDLING_WINDOW", 3600), "handling")


def ip_key(request) -> str:
    """What a per-IP limit counts a request under: its network
    (security.network_key) — an IPv4 address itself, an IPv6 address's /64.
    A home line or a phone is handed a whole /64 and can send every request
    from another address in it; keyed on the address, each of those had a
    budget of its own (2026-11-18). Every limiter here, the API ceiling in
    main and the login lockout count by this; what is stored as a record of
    who did something (the audit log, signup_ip, a strike) keeps the address."""
    return f"ip:{network_key(client_ip(request)) or 'unknown'}"


def _deny(retry_after: int, scope: str):
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Too many requests ({scope}). Try again in {retry_after}s.",
        headers={"Retry-After": str(retry_after)},
    )


def limit_login(request: Request) -> None:
    ok, retry = login_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "login attempts")


def limit_register(request: Request) -> None:
    ok, retry = register_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "signups")


def limit_forgot_password(request: Request) -> None:
    ok, retry = forgot_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "password-reset requests")


def limit_deploy_exchange(request: Request) -> None:
    ok, retry = deploy_exchange_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "pairing attempts")


def limit_deploy_companion(request: Request) -> None:
    ok, retry = deploy_companion_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "companion downloads")


def limit_heartbeat(request: Request) -> None:
    ok, retry = heartbeat_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "heartbeats")


def limit_survey(request: Request) -> None:
    ok, retry = survey_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "survey requests")


def limit_leads(request: Request) -> None:
    ok, retry = lead_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "email sign-ups")


def limit_lead_links(request: Request) -> None:
    ok, retry = lead_link_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "email links")


def _limit_checks(limiter: RateLimiter, request: Request) -> None:
    ok, retry = limiter.check(ip_key(request))
    if not ok:
        minutes = max(1, -(-retry // 60))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": "rate_limited",
                    "message": (f"You've run {limiter.limit} checks in the last hour. "
                                f"Try again in {minutes} minute{'s' if minutes != 1 else ''}.")},
            headers={"Retry-After": str(retry)},
        )


def limit_checker(request: Request) -> None:
    """Looked up on the module at call time, so a test can swap the limiter."""
    _limit_checks(sys.modules[__name__].checker_limiter, request)


def limit_handling(request: Request) -> None:
    """The Handling Tuner's free checks, per IP (swappable like limit_checker)."""
    _limit_checks(sys.modules[__name__].handling_limiter, request)


def limit_admin_2fa(request: Request) -> None:
    ok, retry = admin_2fa_limiter.check(ip_key(request))
    if not ok:
        _deny(retry, "two-factor attempts")


def make_deploy_limiter():
    """Build a per-token rate-limit dependency for deploy endpoints. Imported
    lazily by main so deploy.get_deploy_server binds without a circular import."""
    from deploy import get_deploy_server

    def _dep(server=Depends(get_deploy_server)):
        ok, retry = deploy_token_limiter.check(f"server:{server.id}")
        if not ok:
            _deny(retry, "deploy requests")
        return server

    return _dep


def make_generation_limiter():
    """Build a dependency that limits generation per-user AND per-IP.

    Imported lazily by main so it can bind the app's get_current_user without a
    circular import at module load.
    """
    from auth import get_current_user

    def _dep(request: Request, current_user=Depends(get_current_user)):
        ok, retry = generate_user_limiter.check(f"user:{current_user.id}")
        if not ok:
            _deny(retry, "generations")
        ok, retry = generate_ip_limiter.check(ip_key(request))
        if not ok:
            _deny(retry, "generations from this network")
        return current_user

    return _dep


def make_quote_limiter():
    """Per-user limit on size quotes (POST /chat/quote). Built lazily by main."""
    from auth import get_current_user

    def _dep(current_user=Depends(get_current_user)):
        ok, retry = quote_user_limiter.check(f"user:{current_user.id}")
        if not ok:
            _deny(retry, "price quotes")
        return current_user

    return _dep


def make_crypto_limiter(limiter: RateLimiter, scope: str):
    """Per-user limit on one crypto payment action (crypto_order_limiter,
    crypto_check_limiter). Built lazily by main."""
    from auth import get_current_user

    def _dep(current_user=Depends(get_current_user)):
        ok, retry = limiter.check(f"user:{current_user.id}")
        if not ok:
            _deny(retry, scope)
        return current_user

    return _dep


def make_image_upload_limiter():
    """Per-user and per-IP limit on screenshot uploads (POST /uploads/images).
    Built lazily by main, like make_generation_limiter."""
    from auth import get_current_user

    def _dep(request: Request, current_user=Depends(get_current_user)):
        ok, retry = image_upload_user_limiter.check(f"user:{current_user.id}")
        if not ok:
            _deny(retry, "screenshot uploads")
        ok, retry = image_upload_ip_limiter.check(ip_key(request))
        if not ok:
            _deny(retry, "screenshot uploads from this network")
        return current_user

    return _dep
