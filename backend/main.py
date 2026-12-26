import html
import inspect

from fastapi import FastAPI, Depends, HTTPException, status, Request, Header, UploadFile, File, Form, Query, BackgroundTasks
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import AfterValidator, BaseModel, Field, StrictBool, StrictInt, field_validator, model_validator
from sqlalchemy import and_, case, func, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from typing import Annotated, List, Literal, NamedTuple, Optional
from urllib.parse import parse_qsl, urlsplit
from contextlib import asynccontextmanager
import asyncio
import base64
import binascii
import io
import json
import logging
import math
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

logger = logging.getLogger("rpforge")
logging.basicConfig(level=logging.INFO)

from models import (
    User, Generation, StripeEvent, Purchase, AdminAction, LaunchBonus, CreditLedger, Subscription, Lead,
    DeployServer, DeployPairCode, Deployment, Conversation, ChatMessage, SiteSession, SiteEvent,
    GenerationFeedback, ProductSurvey, UserEmail, AdminMfa, AdminSession, UploadedImage, GenerationVersion,
    CreditHold, ModelCall, AbuseStrike, AccountSuspension, AbuseAlert, GenerationJob, CryptoOrder,
    GuidedGate, FeatureMark, MetaEvent,
    SessionLocal, get_db, create_tables,
)
import abuse_config
import abuse_guard
import admin_metrics
import admin_security
import lockout
import meta_tracking
import chat_store
import first_build
import checker_api
import checker_stats
import feedback_store
import fix_input
import handling_meta
import handling_tune
import image_store
import ui_kit
from bg_translate import to_english
import image_upload
import nui_preview
import platforms
import script_checker
import ui_versions
from auth import (
    hash_password, verify_password, create_access_token, access_token_for, get_current_user,
    reset_token_is_current,
    create_email_token, verify_email_token,
    create_password_reset_token, verify_password_reset_token,
    verify_google_id_token, password_problem, password_message, optional_user_id, account_banned_error,
)
from deploy import (
    create_pair_code, consume_pair_code, generate_deploy_token, hash_deploy_token,
    get_deploy_server, unique_resource_name, cached_companion_zip, PAIR_CODE_TTL_MINUTES,
)
import build_parts
import build_size
import generation_jobs
from ai_generator import (
    generate_gang_lore, generate_mission, generate_npc, generate_business,
    generate_script, convert_script, chat_script, is_multi_file_convert,
    stream_generate_script, stream_convert_script, stream_edit_script, stream_expand_script_prompt,
    stream_fix_script, stream_ui_edit, stream_ui_redesign, stream_ui_restyle, stream_tune_handling,
    classify_description, build_optimized_prompt, generate_from_prompt, local_model_configured,
    expand_script_prompt, edit_budget, resource_blocks, UnusableOutputError, PLAN_MODEL, PLAN_MAX_TOKENS, track_spend,
    stream_build_in_parts, convert_lines, pasted_files, write_questions,
    quote_tokens, convert_quote_request, fix_quote_request, build_quote_request, convert_part_code,
    convert_part_names, convert_part_files, restore_part_names, CONVERT_PART_NOTE,
)
from zip_extract import extract_zip, extract_zip_files, serialize_files_as_blocks, ZipExtractionError
from resource_name import resource_name, script_title
from script_preprocess import REQUESTED_CHANGE
from stripe_handler import create_credit_checkout, handle_webhook
import stripe_handler
import leads
import lifecycle_emails
import pricing
import subscriptions
from subscriptions import SubHold
import credit_holds
from credit_holds import Hold
import credits_v2
import crypto_pay
import retention
import size_quote
from pricing import (CREDIT_PACKS, CURRENCY, RETIRED_PACK_LABELS, current_price_cents,
                     catalog as pricing_catalog, subscription_price_cents, valid_subscription_credits,
                     SUBSCRIPTION_PLAN)
from legal import TERMS_VERSION, REFUND_POLICY_VERSION, CONSENT_TEXT, SUBSCRIPTION_CONSENT_TEXT
import legal
from security import (is_valid_email, is_disposable_email, normalize_email, canonical_email, email_domain,
                      network_key, device_id, client_ip, connection_report)
import rate_limit
from rate_limit import (
    RateLimiter, limit_login, limit_register, limit_forgot_password, make_generation_limiter,
    limit_deploy_exchange, limit_deploy_companion, make_deploy_limiter, limit_heartbeat, limit_survey,
    limit_leads, limit_lead_links, limit_checker, limit_handling,
    limit_admin_2fa, make_image_upload_limiter, make_quote_limiter,
)
import resend_contacts
from email_sender import send_verification_email, send_password_reset_email, send_survey_email
import email_sender
from model_tiers import (
    CONVERT_TIER_RESOURCE, CONVERT_TIER_SINGLE, RECOMMENDED_TIER, TIERS, RetiredTierError, convert_min_credits,
    convert_whole_resource, resolve_tier, resolve_tier_strict, tier_model, tier_credits, tier_for_model, tier_label,
    with_tier,
    tier_accepts_trial, usage_cost_usd, fix_brackets, fix_credits, fix_tier_keys, UI_TIER, ui_job_credits, ui_model,
    UI_EDIT_MAX_PINS, UI_RESTYLE_MAX_CODE_BYTES, ui_redesign_job,
    HANDLING_CREDITS, HANDLING_TIER, handling_model,
    CONVERT_INCLUDED_LINES, CONVERT_STEP_CREDITS, CONVERT_STEP_LINES, convert_credits, convert_in_parts,
    QUESTIONS_MODEL,
)

# Free credits for a new account, granted once when its email is first verified
# — never at signup, so an unverified (possibly disposable) address gets nothing.
# Paid into `credits`, recorded in credit_ledger as SIGNUP_BONUS_REASON. A plain
# constant, not an env var: the site copy promises this number
# (tools/check_claims.py compares the two). Not related to the tester-trial
# bucket below (User.trial_credits).
SIGNUP_FREE_CREDITS = 1
SIGNUP_BONUS_REASON = "signup_bonus"
# An admin's POST /admin/users/{id}/remove-bonus: the negative ledger row.
BONUS_REVOKED_REASON = "bonus_revoked"

# Anti-farming (2026-11-16; spec docs/superpowers/specs/2026-11-16-anti-farming-design.md).
# What the verify page and the Account page say when the signup credit was
# withheld — the same sentence is in frontend-react/src/lib/antiFarming.ts
# (tests/test_anti_farming.py keeps them equal).
BONUS_WITHHELD_MESSAGE = ("The free credit was already claimed from this network or device. "
                          "You can still buy credits.")
# New accounts (password or Google) one network may make in a rolling window
# before the next is refused with a 429. A network is security.network_key:
# an IPv4 address, or an IPv6 /64.
SIGNUP_NETWORK_MAX = int(os.getenv("SIGNUP_NETWORK_MAX", "3"))
SIGNUP_NETWORK_WINDOW_HOURS = int(os.getenv("SIGNUP_NETWORK_WINDOW_HOURS", "24"))
ACCOUNT_EXISTS_MESSAGE = "An account with this email already exists"

# Tester trial (POST /admin/grant-trial): an admin gives one user, once, a
# separate bucket of Standard-only credits that expires. Defaults and the caps
# the admin action enforces.
TRIAL_GRANT_DEFAULT_CREDITS = 5
TRIAL_GRANT_MAX_CREDITS = 10
TRIAL_GRANT_DEFAULT_DAYS = 7
TRIAL_GRANT_MAX_DAYS = 30

# Launch promo: the first LAUNCH_BONUS_LIMIT *distinct* paying customers each get
# LAUNCH_BONUS_CREDITS extra credits, once per user, counted globally across all
# users (not per account, not per purchase). Both are env-overridable so the promo
# can be retuned or switched off (set either to 0) without a code change. The bonus
# is granted inside the Stripe-webhook transaction alongside the pack credits and
# recorded in the launch_bonuses table for idempotency + auditability.
LAUNCH_BONUS_LIMIT = int(os.getenv("LAUNCH_BONUS_LIMIT", "10"))
LAUNCH_BONUS_CREDITS = int(os.getenv("LAUNCH_BONUS_CREDITS", "3"))

load_dotenv()

def _purge_images_once() -> int:
    db = SessionLocal()
    try:
        purged = image_store.purge_expired(db)
        if purged:
            logger.info("images.purged count=%s", purged)
        return purged
    finally:
        db.close()


async def _image_sweeper():
    """Deletes expired screenshots (image_store) now and every
    SWEEP_INTERVAL_SECONDS for as long as the app runs."""
    while True:
        try:
            await run_in_threadpool(_purge_images_once)
        except Exception:
            logger.exception("screenshot sweep failed")
        await asyncio.sleep(image_store.SWEEP_INTERVAL_SECONDS)


def _sweep_holds_once() -> int:
    db = SessionLocal()
    try:
        return credit_holds.sweep(db)
    finally:
        db.close()


async def _hold_sweeper():
    """Gives back credit holds whose process died (credit_holds.sweep: still
    open STALE_AFTER after they were taken), now and every
    SWEEP_INTERVAL_SECONDS for as long as the app runs."""
    while True:
        try:
            await run_in_threadpool(_sweep_holds_once)
        except Exception:
            logger.exception("credit hold sweep failed")
        await asyncio.sleep(credit_holds.SWEEP_INTERVAL_SECONDS)


def _retention_once() -> dict:
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        purged = retention.purge_visits(db, now)
        if purged["visits"] or purged["events"]:
            logger.info("retention.visits_purged visits=%s events=%s", purged["visits"], purged["events"])
        abuse = retention.purge_abuse_records(db, now)
        if any(abuse.values()):
            logger.info("retention.abuse_purged %s", " ".join(f"{k}={v}" for k, v in abuse.items()))
        meta = meta_tracking.purge(db, now)
        if any(meta.values()):
            logger.info("retention.meta_purged %s", " ".join(f"{k}={v}" for k, v in meta.items()))
        return {**purged, **abuse, **meta}
    finally:
        db.close()


async def _retention_loop():
    """Deletes visit records older than retention.VISIT_RETENTION and the
    abuse guard's old records (retention.purge_abuse_records), now and once a
    day for as long as the app runs."""
    while True:
        try:
            await run_in_threadpool(_retention_once)
        except Exception:
            logger.exception("retention pass failed")
        await asyncio.sleep(retention.JOB_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(_app):
    """Startup: create new tables and run the additive migrations (models.py),
    then keep the screenshot sweeper and the credit-hold sweeper running until
    shutdown."""
    create_tables()
    _credits_v2_once()
    # The switch to credits v2 at its start, with no request needed (off
    # unless CREDITS_V2_ENABLED).
    v2 = asyncio.create_task(_credits_v2_loop())
    sweeper = asyncio.create_task(_image_sweeper())
    # Credit holds whose process died go back to their owners (credit_holds).
    holds = asyncio.create_task(_hold_sweeper())
    # Visit records older than retention.VISIT_RETENTION are deleted daily.
    visits = asyncio.create_task(_retention_loop())
    # Verified users → Resend contacts (off unless RESEND_SYNC_CONTACTS=1).
    contacts = (asyncio.create_task(resend_contacts.sync_loop(SessionLocal))
                if resend_contacts.enabled() else None)
    # Lead follow-up emails and lead retention (the emails only with LEAD_EMAILS_ENABLED=1).
    lead_job = asyncio.create_task(_lead_email_loop())
    # Automatic account emails (only with LIFECYCLE_EMAILS_ENABLED=1).
    account_job = asyncio.create_task(_lifecycle_email_loop())
    # Chat runs are jobs of the server's own (generation_jobs): this process
    # says its jobs are alive and starts again the ones a shutdown left.
    _note_shutdown_signal()
    jobs = asyncio.create_task(_job_loop())
    try:
        yield
    finally:
        # Running jobs first: they get what is left of the shutdown's grace,
        # and the ones that cannot finish in it are left for the next process.
        # The job loop keeps beating them until the drain returns — stopped
        # first, a job still running 90 s in looked orphaned and the new
        # instance started it again (until 2026-12-09) — and, closing, it
        # takes over nobody's.
        try:
            await _drain_jobs()
        finally:
            jobs.cancel()
        v2.cancel()
        sweeper.cancel()
        holds.cancel()
        visits.cancel()
        lead_job.cancel()
        account_job.cancel()
        if contacts:
            contacts.cancel()


def _credits_v2_once() -> bool:
    """One look at whether this server should be on credits v2 (credits_v2.ensure)
    on a session of its own. Never raises."""
    try:
        db = SessionLocal()
    except Exception:
        logger.exception("credits v2: no database session")
        return False
    try:
        return credits_v2.ensure(db)
    finally:
        db.close()


_CREDITS_V2_POLL_SECONDS = 20


async def _credits_v2_loop():
    """Until this server is on credits v2: look every 20 seconds, so the switch
    happens at its start with no visitor on the site. The request gate below
    makes it exact for whoever is. Ends once switched."""
    while not pricing.credits_v2_live():
        await asyncio.sleep(_CREDITS_V2_POLL_SECONDS)
        if pricing.credits_v2_enabled():
            await asyncio.to_thread(_credits_v2_once)


async def _credits_v2_gate() -> None:
    """Before every request: put the server on the credit unit it should be on
    (credits_v2.ensure), so no request after the start reads an old price or
    an unconverted balance. Nothing but a flag check while nothing is due
    (credits_v2.due) and a boolean once switched; with the flag off, one read
    of an empty table per process. The session is get_db's own (a test's
    override included), opened only when there is something to do."""
    if not credits_v2.due():
        return
    made = app.dependency_overrides.get(get_db, get_db)()
    db = next(made) if inspect.isgenerator(made) else made
    try:
        credits_v2.ensure(db)
    finally:
        if inspect.isgenerator(made):
            made.close()


# The interactive API reference (/docs, /redoc, /openapi.json) is public unless
# API_DOCS is 0/off/false. It stays on by default because a deployment whose
# health check still points at /docs would stop deploying without it: point the
# check at /health first (render.yaml does), then turn the reference off.
_API_DOCS = os.getenv("API_DOCS", "1").strip().lower() not in ("0", "off", "false", "no")
app = FastAPI(title="RP Forge API", version="1.0.0", lifespan=lifespan,
              dependencies=[Depends(_credits_v2_gate)],
              docs_url="/docs" if _API_DOCS else None, redoc_url="/redoc" if _API_DOCS else None,
              openapi_url="/openapi.json" if _API_DOCS else None)



@app.exception_handler(RequestValidationError)
async def _request_validation_error(request: Request, exc: RequestValidationError):
    """A request body that fails its schema: FastAPI's own 422, except for
    text that is not text. JSON can spell a lone surrogate ("\\ud800") and
    UTF-8 cannot: the 422 quotes the input it refused, could not be encoded,
    and the request ended as a 500 — on any endpoint with a bounded string.
    Such a 422 now names the field without quoting it, and the Script
    Checker, whose input is files, answers as it does for any file it cannot
    read: a 400 `bad_input` in one sentence."""
    errors = exc.errors()
    if checker_api.is_api_path(_route_path(request)):
        return checker_api.error_response(400, "bad_input", checker_api.validation_message(errors))
    not_text = any(e.get("type") == "string_unicode" for e in errors)
    if not_text and _route_path(request) == "/checker/check":
        return JSONResponse(status_code=400, content={"detail": {
            "error": "bad_input", "message": f"A file {script_checker.NOT_TEXT}"}})
    try:
        return await request_validation_exception_handler(request, exc)
    except UnicodeEncodeError:
        return JSONResponse(status_code=422, content={"detail": [
            {"type": str(e.get("type")), "loc": [part if isinstance(part, int) else str(part) for part in e.get("loc", ())],
             "msg": str(e.get("msg"))} for e in errors]})


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, exc: StarletteHTTPException):
    """Every HTTPException as FastAPI renders it, except under /api/v1, the
    checker's public API, whose every refusal — a route's own, a 404, a
    405 — is {"error": {"code", "message"}} (checker_api)."""
    if checker_api.is_api_path(_route_path(request)):
        code, message = checker_api.from_http_exception(exc.status_code, exc.detail)
        return checker_api.error_response(exc.status_code, code, message, headers=getattr(exc, "headers", None))
    return await http_exception_handler(request, exc)


@app.exception_handler(Exception)
async def _server_error(request: Request, exc: Exception):
    """An unhandled error: Starlette's plain-text 500, as before, except under
    /api/v1, which answers in its own shape. The error is still raised after
    the response, so it is logged as it always was."""
    if checker_api.is_api_path(_route_path(request)):
        return checker_api.error_response(500, "internal_error", checker_api.INTERNAL_ERROR_MESSAGE)
    return PlainTextResponse("Internal Server Error", status_code=500)


# Localhost dev origins are only allowed outside production. In production
# (RPFORGE_ENV != "development") CORS is restricted to the explicit CORS_ORIGINS
# domains — no hardcoded localhost, no wildcard.
_dev_origins = [
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:5501",
    "http://127.0.0.1:5501",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
_is_dev = os.environ.get("RPFORGE_ENV", "development").lower() == "development"
_extra = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
_allowed_origins = (_dev_origins if _is_dev else []) + _extra
# Optional regex allowlist for origins whose exact URL isn't known ahead of time
# — e.g. Vercel preview deploys, which get a fresh random subdomain every push.
# Scope it TIGHTLY to your own project (not a bare .*\.vercel\.app, which would
# let any Vercel-hosted site call this credentialed API). Example value:
#   CORS_ORIGIN_REGEX=https://rpforge-[a-z0-9]+-project-s-projects-e0aa420a\.vercel\.app
_origin_regex = os.environ.get("CORS_ORIGIN_REGEX") or None
if not _allowed_origins and not _origin_regex:
    logger.warning(
        "No CORS origins configured (RPFORGE_ENV=%s, CORS_ORIGINS empty). "
        "Browser clients will be blocked until CORS_ORIGINS is set.",
        os.environ.get("RPFORGE_ENV"),
    )

# ─── Request guards (outermost first: CORS → security headers → CSRF origin
# check → per-IP limit → body size cap → the routes) ─────────────────────────

# Request bodies: 2 MB is several times the largest legitimate JSON body (a
# 250k-character convert paste, escaped). The zip upload gets its 15 MB file
# plus multipart overhead. Checked against Content-Length first, then counted
# as the body streams in, so a request that doesn't declare its size can't slip
# past it either.
MAX_BODY_BYTES = 2_000_000
MAX_ZIP_UPLOAD_BYTES = 16_000_000
# One screenshot (≤ 5 MB) plus the multipart envelope.
MAX_IMAGE_UPLOAD_BODY = image_upload.MAX_UPLOAD_BYTES + 64_000
# The free Script Checker's zip (≤ 2 MB) plus the multipart envelope.
MAX_CHECKER_ZIP_BODY = script_checker.MAX_ZIP_BYTES + 100_000
_BODY_LIMITS = {"/generate/convert/zip": MAX_ZIP_UPLOAD_BYTES, "/uploads/images": MAX_IMAGE_UPLOAD_BODY,
                "/checker/check/zip": MAX_CHECKER_ZIP_BODY,
                # the public API's 2 MB of code, JSON-escaped (checker_api.MAX_BODY_BYTES)
                "/api/v1/check": checker_api.MAX_BODY_BYTES}


class BodySizeLimit:
    """Plain ASGI middleware (it has to wrap `receive`): 413 for an oversized body."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = _BODY_LIMITS.get(scope.get("path", ""), MAX_BODY_BYTES)
        message = f"Request body too large (over {limit} bytes)."
        for name, value in scope.get("headers") or []:
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = 0
                if declared > limit:
                    if checker_api.is_api_path(scope.get("path", "")):
                        refusal = checker_api.error_response(413, "payload_too_large", message)
                    else:
                        refusal = JSONResponse(status_code=413, content={"detail": message})
                    return await refusal(scope, receive, send)
        seen = 0

        async def counted():
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body") or b"")
                if seen > limit:
                    # Raised while a route reads its body: FastAPI turns it into the 413.
                    raise HTTPException(status_code=413, detail=message)
            return msg

        await self.app(scope, counted, send)


# Added first, so it sits innermost: its 413 still gets the security and CORS
# headers from the layers around it.
app.add_middleware(BodySizeLimit)

def _route_path(request: Request) -> str:
    """The path the request was routed by. Every path-based check here reads
    this, never request.url.path: Starlette rebuilds request.url from the Host
    header, so a client could make it say /health while the router serves
    another route (the "BadHost" advisory, fixed in Starlette 1.3 — this keeps
    the checks safe whatever the version)."""
    return request.scope.get("path") or "/"


# Not counted by the per-IP API limit: the liveness probe and Stripe's webhook
# deliveries (their own retries must never be refused).
_RATE_LIMIT_EXEMPT = frozenset({"/health", "/stripe/webhook"})


@app.middleware("http")
async def api_rate_limit(request: Request, call_next):
    """Every request, per IP (rate_limit.api_limiter): a ceiling under the
    specific login/signup/generation limits. Looked up on rate_limit at call
    time so tests can swap the limiter."""
    if request.method != "OPTIONS" and _route_path(request) not in _RATE_LIMIT_EXEMPT:
        ok, retry = rate_limit.api_limiter.check(rate_limit.ip_key(request))
        if not ok:
            message = f"Too many requests. Try again in {retry}s."
            if checker_api.is_api_path(_route_path(request)):
                return checker_api.error_response(429, "rate_limited", message, {"Retry-After": str(retry)})
            return JSONResponse(status_code=429, headers={"Retry-After": str(retry)}, content={"detail": message})
    return await call_next(request)


# CSRF. Logins travel in the Authorization header, never in a cookie, so a
# browser never attaches them to a forged request — and JSON endpoints refuse a
# body that isn't sent as JSON, which a plain HTML form can't do. On top of
# that, a state-changing request from a page on another origin is refused
# outright. Non-browser callers (the FiveM companion, curl) send no Origin and
# pass. Stripe's webhook is authenticated by its signature instead.
_STATE_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# The email-verification page's own button posts to /auth/verify/confirm from
# the API's origin; its token is the whole credential, so there is nothing a
# forged request could ride on.
_CSRF_EXEMPT = frozenset({"/stripe/webhook", "/auth/verify/confirm"})


def _origin_of(url: str) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return "null"
    return f"{parts.scheme}://{parts.netloc}".lower() if parts.scheme and parts.netloc else "null"


def _origin_allowed(origin: str) -> bool:
    """The CORS allowlist (CORS_ORIGINS, the dev origins, CORS_ORIGIN_REGEX) and
    the API's own origin (APP_BASE_URL: /docs). 'null' never is."""
    if origin in _allowed_origins:
        return True
    if _origin_regex and re.fullmatch(_origin_regex, origin):
        return True
    own = os.getenv("APP_BASE_URL")
    return bool(own) and _origin_of(own) == origin


@app.middleware("http")
async def csrf_origin_guard(request: Request, call_next):
    if request.method in _STATE_CHANGING and _route_path(request) not in _CSRF_EXEMPT:
        origin = request.headers.get("origin")
        if origin is None and request.headers.get("referer"):
            origin = _origin_of(request.headers["referer"])
        if origin is not None and not _origin_allowed(origin.strip().lower()):
            message = "This request came from a page that isn't RP Forge, so it was refused."
            if checker_api.is_api_path(_route_path(request)):
                return checker_api.error_response(403, "forbidden", message)
            return JSONResponse(status_code=403, content={"detail": {"error": "bad_origin", "message": message}})
    return await call_next(request)


# The API serves JSON (and one tiny HTML page, /auth/verify): nothing may load
# from it, frame it or submit a form to it. Swagger UI (/docs) loads its own
# scripts from a CDN and keeps the browser default.
_API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# The verification page: its one form may post back to this API, and its
# button carries an inline style.
_VERIFY_PAGE_CSP = ("default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; "
                    "base-uri 'none'; form-action 'self'")
_DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})
# Responses about an account (or the admin panel) must not sit in a cache.
# "/credits/packs" and "/subscription" carry prices, and prices switch by
# themselves on a set date (pricing.PRICE_TABLES): no browser or proxy may
# answer from a copy made before the switch.
_NO_STORE_PREFIXES = ("/auth/", "/admin", "/user/", "/chat/", "/credits/purchase", "/generations/",
                      "/generate/", "/convert/", "/deploy/", "/survey/", "/uploads/", "/api/v1/check",
                      "/crypto/", "/credits/packs", "/subscription")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Hardening headers on every response. HSTS goes out in production even
    when the request reached the app as plain http from the TLS-terminating
    proxy (and on any https request); browsers ignore it over http, so it
    can't break local development."""
    response = await call_next(request)
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "strict-origin-when-cross-origin"
    h["X-XSS-Protection"] = "0"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    path = _route_path(request)
    if path == "/auth/verify":
        h["Content-Security-Policy"] = _VERIFY_PAGE_CSP
    elif path not in _DOCS_PATHS:
        h["Content-Security-Policy"] = _API_CSP
    if not _is_dev or request.url.scheme == "https":
        h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    if path.startswith(_NO_STORE_PREFIXES) and "cache-control" not in h:
        h["Cache-Control"] = "no-store"
    return response


# CORS goes on last, so it wraps every middleware above: a preflight is answered
# before any limit counts it, and a 429 still carries the Access-Control headers
# the browser needs to read it.
def _cors_allowed_headers(client_ip_header: Optional[str]) -> "list[str]":
    """The request headers a browser page may send us cross-origin.
    X-Admin-Session is the admin panel's 2FA session (see _require_admin).
    X-Device-Id is the page's device id on sign-up, sign-in and verification
    (security.device_id; the signup-credit rule reads it).
    The header named by CLIENT_IP_HEADER joins them so Admin → Security can
    test it: the page sends one request with a made-up address in it and
    shows whether the server believed it (security.client_ip trusts that
    header for every per-IP limit, which is only right while the proxy in
    front of us overwrites it). Letting our own pages send it changes nothing
    for anyone else — a client that is not a browser sends what it likes."""
    allowed = ["Authorization", "Content-Type", "Stripe-Signature", "X-Admin-Session", "X-Device-Id"]
    name = (client_ip_header or "").strip().lower()
    if re.fullmatch(r"[a-z0-9-]+", name):
        allowed.append(name)
    return allowed


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_origin_regex=_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=_cors_allowed_headers(os.getenv("CLIENT_IP_HEADER")),
)


@app.get("/health", tags=["meta"])
async def health():
    """Liveness probe for uptime monitors and the client-side warm-up.

    Deliberately dependency-free (no DB, no auth): it must answer while the
    instance is still booting, and it is the endpoint a keep-alive monitor
    should poll so the host does not spin the service down between visitors.
    """
    return {"ok": True}



# Generation guard: per-user + per-IP rate limit, then require a verified email.
_generation_rate_limit = make_generation_limiter()

# Deploy guard: per-token rate limit for companion (deploy-token) endpoints.
_deploy_rate_limit = make_deploy_limiter()


def _verified_or_403(user: User) -> User:
    if not user.email_verified:
        raise HTTPException(
            status_code=403,
            detail={
                "error": "email_unverified",
                "message": "Verify your email before using credits. Check your inbox for the verification link.",
            },
        )
    return user


def require_verified(current_user: User = Depends(_generation_rate_limit), db: Session = Depends(get_db)) -> User:
    """Rate-limited + verified-email gate for every endpoint that runs a model.

    Credits are granted at signup but stay unusable until the email is verified —
    this is the anti-farming control. Existing (pre-verification) users were
    grandfathered to verified by _migrate_security so they are unaffected.

    An account the abuse guard suspended (or an admin banned) gets its 403
    here, before anything else (abuse_guard.active_block); admins never do.
    """
    user = _verified_or_403(current_user)
    if not user.is_admin:
        block = abuse_guard.active_block(db, user.id, datetime.utcnow())
        if block is not None:
            raise HTTPException(status_code=403, detail=abuse_guard.block_detail(block))
    return user


async def model_admission(request: Request, current_user: User = Depends(require_verified),
                          db: Session = Depends(get_db)):
    """The abuse guard's handle for one request to a model endpoint
    (abuse_guard.Admission): the route checks its inputs and admits the call
    with it. Runs again once the response has ended — FastAPI 0.142 runs a
    yield dependency's exit after a streaming body too — and ends the call
    there, or gives it back when the route refused it with a 4xx; a paid
    stream ends it with its run instead (_sse_response)."""
    adm = abuse_guard.Admission(db, request, current_user)
    adm.beats = True  # this dependency always ends the call, so its heartbeat stops
    try:
        yield adm
    except HTTPException as e:
        adm.finish("refused" if 400 <= e.status_code < 500 else "failed")
        raise
    except BaseException:
        adm.finish("failed")
        raise
    adm.finish("ok")


# Screenshot uploads: their own per-user/per-IP limit, and only for accounts
# that can generate (a screenshot is only ever used by a build or a plan).
_image_upload_rate_limit = make_image_upload_limiter()


def require_verified_upload(current_user: User = Depends(_image_upload_rate_limit)) -> User:
    return _verified_or_403(current_user)


_quote_rate_limit = make_quote_limiter()


def require_verified_quote(current_user: User = Depends(_quote_rate_limit)) -> User:
    return _verified_or_403(current_user)


# ─── Pydantic Schemas ─────────────────────────────────────────────────────────

# Input length caps: every free-text field is bounded so a single request can't
# be inflated into a huge (and expensive) model call. Short dropdown-style fields
# get tight caps here. The long ones a user types or pastes into a model call —
# a message, an edited plan, code to convert or fix, a console error, a note,
# Design mode's words — are capped by the abuse guard in the route instead
# (abuse_config.FIELD_CAPS, a 413 in words; twice the cap is a strike), so
# their schema bound is the body cap (UNCAPPED): an oversized field must reach
# the route, where a 422 recorded no strike and echoed the input back.
UNCAPPED = MAX_BODY_BYTES

# Frameworks a request may name. Any case and spacing is accepted and stored as
# the canonical name; anything else is a 422 — the value goes into the model's
# prompt, so it must never be free text.
FRAMEWORKS = ("QBCore", "ESX", "Qbox", "Standalone")
_FRAMEWORK_KEYS = {fw.lower(): fw for fw in FRAMEWORKS}


def canonical_framework(value: str) -> str:
    key = re.sub(r"[\s_-]", "", (value or "").strip().lower())
    if key not in _FRAMEWORK_KEYS:
        raise ValueError(f"framework must be one of: {', '.join(FRAMEWORKS)}")
    return _FRAMEWORK_KEYS[key]


def _canonical_framework_or_empty(value: str) -> str:
    return canonical_framework(value) if (value or "").strip() else ""


Framework = Annotated[str, Field(max_length=40), AfterValidator(canonical_framework)]
OptionalFramework = Annotated[str, Field(max_length=40), AfterValidator(_canonical_framework_or_empty)]

# The legacy prompt-builder's free-form `context`: a handful of short entries.
MAX_CONTEXT_ENTRIES = 20
MAX_CONTEXT_VALUE_CHARS = 2000


def _bounded_context(value: dict) -> dict:
    if len(value) > MAX_CONTEXT_ENTRIES:
        raise ValueError(f"context: at most {MAX_CONTEXT_ENTRIES} entries")
    for key, item in value.items():
        if len(str(key)) > 60 or len(json.dumps(item, default=str)) > MAX_CONTEXT_VALUE_CHARS:
            raise ValueError("context: an entry is too long")
    return value


Context = Annotated[dict, AfterValidator(_bounded_context)]


class RegisterRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)

class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)

class GoogleAuthRequest(BaseModel):
    credential: str = Field(max_length=8000)

class ForgotPasswordRequest(BaseModel):
    email: str = Field(max_length=254)

class ResetPasswordRequest(BaseModel):
    token: str = Field(max_length=2000)
    new_password: str = Field(max_length=200)

class LoreRequest(BaseModel):
    name: str = Field(max_length=100)
    zone: str = Field(max_length=100)
    style: str = Field(max_length=100)
    tone: str = Field(max_length=100)

class MissionRequest(BaseModel):
    mission_type: str = Field(max_length=100)
    difficulty: str = Field(max_length=60)
    players: str = Field(max_length=60)
    setting: str = Field(max_length=200)

class NPCRequest(BaseModel):
    role: str = Field(max_length=100)
    personality: str = Field(max_length=200)
    backstory_depth: str = Field(max_length=60)

class BusinessRequest(BaseModel):
    business_type: str = Field(max_length=100)
    is_front: bool
    gang_name: Optional[str] = Field(default="", max_length=100)

class ScriptRequest(BaseModel):
    description: str = Field(max_length=UNCAPPED)  # abuse_config CAP_MESSAGE_CHARS
    framework: Framework                       # QBCore | ESX | Qbox | Standalone
    features: Optional[str] = Field(default="", max_length=UNCAPPED)  # comma-separated hints; CAP_NOTE_CHARS
    model: str = Field(default="standard", max_length=20)  # tier key (model_tiers.TIERS)

# The most code a conversion may ever take: the ceiling of abuse_config's
# CAP_CONVERT_CHARS (the cap in force, which the chat Composer reads from
# GET /limits and refuses past up front). 250k chars fits a whole-resource
# paste — the largest real resource on file is ~140k chars.
MAX_CONVERT_CHARS = abuse_config.CAP_CONVERT_CHARS.ceiling

class ConvertRequest(BaseModel):
    code: str = Field(max_length=UNCAPPED)
    from_framework: Framework
    to_framework: Framework

class ChatMessageReq(BaseModel):
    role: str = Field(max_length=20)           # "user" | "assistant"
    content: str = Field(max_length=UNCAPPED)  # the whole history: CAP_CHAT_HISTORY_CHARS

class ScriptChatRequest(BaseModel):
    framework: Framework
    features: Optional[str] = Field(default="", max_length=2000)
    messages: list[ChatMessageReq] = Field(max_length=40)
    model: str = Field(default="standard", max_length=20)  # tier key (model_tiers.TIERS)

class ClassifyRequest(BaseModel):
    description: str = Field(max_length=6000)

class BuildPromptRequest(BaseModel):
    description: str = Field(max_length=6000)
    content_type: str = Field(max_length=60)
    context: Context = {}

class FromPromptRequest(BaseModel):
    prompt: str = Field(max_length=8000)
    content_type: str = Field(default="mixed", max_length=60)
    length: str = Field(default="standard", max_length=40)
    context: Context = {}

class ExpandPromptRequest(BaseModel):
    idea: str = Field(max_length=UNCAPPED)  # EXPAND_IDEA_MAX_CHARS, in the route
    framework: Framework = "QBCore"

# The legacy Prompt Builder's idea: 4,000 characters before the guard, and the
# guard never widens an input (CAP_MESSAGE_CHARS, 6,000, holds it only lower).
EXPAND_IDEA_MAX_CHARS = 4000

# An edited plan sent back with a build (~4k tokens). A revision of it gets
# room to re-write it in full (ai_generator.plan_max_tokens, at most
# PLAN_MAX_TOKENS). The ceiling of abuse_config's CAP_PLAN_CHARS, the cap in
# force; the Plan card counts to it too (lib/plan.ts, GET /limits).
MAX_PLAN_CHARS = abuse_config.CAP_PLAN_CHARS.ceiling

class ConversationCreateRequest(BaseModel):
    framework: Framework = "QBCore"
    model: str = Field(default="standard", max_length=20)   # tier key

class ConversationUpdateRequest(BaseModel):
    title: str = Field(max_length=120)

# Fix my script: one code file of the user's resource, as the browser read it
# out of their zip (or their paste). fix_input.prepare_fix_files checks it all.
class FixFileIn(BaseModel):
    name: str = Field(max_length=1000)
    # The body cap, so a file over the code cap gets prepare_fix_files' 413
    # naming the biggest files (and twice the cap a strike) rather than a 422.
    content: str = Field(max_length=UNCAPPED)
    encoding: str = Field(default="utf-8", max_length=20)

FIX_ERROR_MIN_CHARS = 10

class ChatSendRequest(BaseModel):
    action: str = Field(max_length=10)                              # plan | build | convert | fix
    text: Optional[str] = Field(default="", max_length=UNCAPPED)    # CAP_MESSAGE_CHARS; a note: CAP_NOTE_CHARS
    code: Optional[str] = Field(default="", max_length=UNCAPPED)    # convert only (paste or unzipped); CAP_CONVERT_CHARS
    from_framework: OptionalFramework = ""                          # convert only
    framework: Framework = "QBCore"                                 # target framework
    # The game (platforms.py), "" = the chat's own, or GTA V. Its value is
    # checked in the route: one this account can't use reads as unknown.
    platform: Optional[str] = Field(default="", max_length=20)
    model: str = Field(default="standard", max_length=20)           # tier key
    # The price the button showed. A build/convert whose real price differs is
    # refused before any credits are held — never charge more than was shown.
    expected_credits: Optional[int] = Field(default=None, ge=0)
    fresh: bool = False                                             # build: ignore the thread's last build
    # build: the plan exactly as the user edited it (Plan on). It replaces the
    # thread's latest plan as the spec. With Plan off the client sends `text`
    # instead: the description itself is then the spec. On a plan turn it is
    # the plan as it stands in the editor, which the change in `text` revises.
    # CAP_PLAN_CHARS, checked in the route: an edit over it gets a 413 naming
    # its length rather than a 422 that echoed the whole plan back.
    plan: Optional[str] = Field(default="", max_length=UNCAPPED)
    # fix: the resource's code files, the names of its other files (assets,
    # SQL… kept as they are, never sent to the model), the console error and
    # where the code came from (the zip's name). `text` is the optional note.
    files: Optional[List[FixFileIn]] = Field(default=None, max_length=1000)
    other_files: Optional[List[Annotated[str, Field(max_length=1000)]]] = Field(
        default=None, max_length=fix_input.MAX_OTHER_FILES + 1)
    error_text: Optional[str] = Field(default="", max_length=UNCAPPED)  # CAP_FIX_ERROR_CHARS
    source_name: Optional[str] = Field(default="", max_length=200)
    # plan/build: screenshots uploaded to /uploads/images to send with this
    # message (at most image_store.MAX_IMAGES_PER_MESSAGE; checked in the route).
    image_ids: Optional[List[int]] = Field(default=None, max_length=10)
    # build: the user saw the too_large_to_build offer (a build too big for
    # one generation) and takes one of its two ways: in parts, at the price
    # the offer showed (`expected_credits`), or a core first version at the
    # tier's own. Until 2026-11-30 confirm_large was "Build anyway" — one
    # generation, sent past the warning. convert: the user saw the price of a
    # conversion past model_tiers.CONVERT_INCLUDED_LINES (too_large_to_convert)
    # and confirms it, with that price as `expected_credits`.
    confirm_large: bool = False
    core: bool = False
    # convert / fix / a build with screenshots: the user saw the size quote
    # (size_quote.py — a price above the tier's own, 409 quote_confirm or
    # POST /chat/quote) and confirms it, with that price as `expected_credits`.
    confirm_quote: bool = False
    # convert: one part of the resource in `code` (a top-level folder, or
    # "root files" — size_quote.part_groups), converted on its own at its own
    # quote: the offer next to a quote over pricing.QUOTE_PARTS_OVER_CREDITS.
    part: Optional[str] = Field(default="", max_length=300)
    # plan: the answers to the Plan step's questions (first_build.py) — per
    # question id an option's value or the user's own words — or
    # skip_questions, the card's "Plan anyway" (accounts that bought credits).
    answers: Optional[dict[Annotated[str, Field(max_length=20)],
                           Annotated[str, Field(max_length=first_build.MAX_ANSWER_CHARS)]]] = Field(
        default=None, max_length=8)
    skip_questions: bool = False

    @field_validator("text", "code", "from_framework", "framework", "plan", "error_text", "source_name", "platform")
    @classmethod
    def _strip_nul(cls, v):
        # Postgres text can't hold NUL; one in a note used to fail the flush
        # after the credit hold was taken.
        return v.replace("\x00", "") if isinstance(v, str) else v

    @field_validator("answers")
    @classmethod
    def _strip_nul_answers(cls, v):
        return {k: a.replace("\x00", "") for k, a in v.items()} if isinstance(v, dict) else v

class PurchaseRequest(BaseModel):
    pack: str = Field(max_length=40)
    terms_accepted: StrictBool = False
    terms_version: str = Field(default="", max_length=40)
    refund_policy_version: str = Field(default="", max_length=40)
    amount: int = Field(default=0, ge=0)
    credits: int = Field(default=0, ge=0)
    # The pack promo's bonus the page showed (0 when none): a page opened
    # before a promo started or after it ended sends the wrong one → 409.
    bonus_credits: int = Field(default=0, ge=0)
    currency: str = Field(default="", max_length=3)
    success_url: str = Field(default="http://localhost:5173/pricing?success=1", max_length=500)
    cancel_url: str = Field(default="http://localhost:5173/pricing", max_length=500)
    # Meta tracking (meta_tracking.py): whether the buyer accepted marketing
    # cookies, the Pixel's _fbp / _fbc cookies and the page — used only with
    # consent and while the server events are on, cleaned, never refused.
    marketing_consent: StrictBool = False
    fbp: Optional[str] = Field(default=None, max_length=200)
    fbc: Optional[str] = Field(default=None, max_length=600)
    page_url: Optional[str] = Field(default=None, max_length=500)

class CryptoOrderRequest(BaseModel):
    """A crypto order for a pack: what PurchaseRequest sends for a card
    checkout, without the return addresses. The page echoes the price, the
    credits and the promo bonus it showed; a stale one is the same 409."""
    pack: str = Field(max_length=40)
    terms_accepted: StrictBool = False
    terms_version: str = Field(default="", max_length=40)
    refund_policy_version: str = Field(default="", max_length=40)
    amount: int = Field(default=0, ge=0)
    credits: int = Field(default=0, ge=0)
    bonus_credits: int = Field(default=0, ge=0)
    currency: str = Field(default="", max_length=3)


class CryptoTxRequest(BaseModel):
    # 0x and 64 hex characters; the route says so in words (a 422 would not).
    tx_hash: str = Field(max_length=100)


class CryptoApproveRequest(BaseModel):
    # The transaction the admin looked at. The user may replace a hash that
    # has not matched yet, so an approval names the one it is for: when the
    # order carries another by now, nothing is granted (409 `changed`).
    tx_hash: str = Field(min_length=66, max_length=66)
    # Approving an order whose automatic check is anything but "match" needs
    # this: the admin has looked at the transaction and decides against it.
    confirm_unmatched: StrictBool = False


class CryptoRejectRequest(BaseModel):
    # Shown to the user on their order, so it is required.
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def _strip(cls, v):
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Write why (at least 3 characters)")
        return v


# ─── Deploy-to-Server request bodies ────────────────────────────────────────
# server_id is a client-generated stable id (a UUID the companion self-assigns);
# bounded here so a hostile companion can't send an oversized/garbage value.
class DeployExchangeRequest(BaseModel):
    code: str = Field(max_length=40)                       # pairing code from the web UI
    server_id: str = Field(min_length=8, max_length=64)
    name: Optional[str] = Field(default="", max_length=80)  # human label for the UI

class DeployQueueRequest(BaseModel):
    generation_id: int
    server_id: str = Field(min_length=8, max_length=64)

class DeployStatusRequest(BaseModel):
    status: str = Field(max_length=20)                     # installed | action_required | failed
    error: Optional[str] = Field(default="", max_length=4000)  # also carries action_required's manual-step text


# ─── Auth ─────────────────────────────────────────────────────────────────────

@app.post("/auth/register", tags=["auth"])
async def register(
    req: RegisterRequest,
    request: Request,
    _: None = Depends(limit_register),
    db: Session = Depends(get_db),
):
    email = normalize_email(req.email)
    if not is_valid_email(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address")
    if is_disposable_email(email):
        raise HTTPException(
            status_code=400,
            detail="Disposable email addresses are not allowed. Use a permanent email.",
        )
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    problem = password_problem(req.password)
    if problem:
        raise HTTPException(status_code=400, detail=password_message(problem))
    password_hash = await run_in_threadpool(hash_password, req.password)
    # Nothing awaits from here to the commit, so two signups sent at the same
    # moment can't both pass the checks below (the address, its inbox, the
    # network's cap): the second one sees the first one's row.
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    # Another address of an inbox that already has a verified account
    # (johndoe@ / john.doe+x@gmail.com): one account per person. An unverified
    # one blocks nobody — anyone can register someone else's alias, only the
    # inbox's owner can verify it. The address itself is kept as typed.
    if _verified_inbox_account(db, email) is not None:
        raise HTTPException(status_code=400, detail=ACCOUNT_EXISTS_MESSAGE)
    ip, device, now = client_ip(request), device_id(request), datetime.utcnow()
    _check_signup_network(db, ip, now)

    user = User(
        email=email,
        password_hash=password_hash,
        generations_used=0,
        # Nothing at signup: the free credits come with email verification
        # (_verify_and_grant) — this is the anti-farming gate.
        credits=0,
        email_verified=False,
        signup_ip=ip,
        signup_device=device,
        last_device=device,
        last_device_at=now if device else None,
    )
    _flag_new_account(db, user, device, now)
    db.add(user)
    db.flush()
    # The SIGNUP_IP_FLAG_ACCOUNTS-th account from one network in a day is
    # flagged for review: no signup credit when it verifies (abuse_guard) —
    # unless it is already flagged for a banned account's device or inbox.
    if user.signup_flagged_at is None:
        abuse_guard.flag_signup(db, user)
    db.commit()
    db.refresh(user)
    # A lead who left this address on the site has signed up now.
    leads.link_signup(db, user, datetime.utcnow())
    db.commit()

    # Deliver the verification link by email. The token is intentionally NOT
    # returned in the response — otherwise a farmer could read it from the HTTP
    # body and self-verify, bypassing the whole email gate. When no email
    # provider is configured the link is logged server-side (dev only).
    verify_token = create_email_token(user.id)
    counted = _count_verification_email(db, user.id, now, first=True)   # the first of the day's five
    db.refresh(user)
    emailed = await send_verification_email(user.email, verify_token)
    if not emailed:
        _uncount_verification_email(db, counted)
        db.refresh(user)
    logger.info("verification email sent=%s for user %s", emailed, user.id)

    token = access_token_for(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _user_dict(user),
        "verification_required": True,
    }


_dummy_password_hash: Optional[str] = None


def _dummy_hash() -> str:
    """A real bcrypt hash nobody knows the password of, checked when the email
    has no account so the answer takes as long as a real check."""
    global _dummy_password_hash
    if _dummy_password_hash is None:
        _dummy_password_hash = hash_password(secrets.token_urlsafe(24))
    return _dummy_password_hash


@app.post("/auth/login", tags=["auth"])
async def login(
    req: LoginRequest,
    request: Request,
    _: None = Depends(limit_login),
    db: Session = Depends(get_db),
):
    """Password sign-in. Repeated wrong passwords lock the email for a while —
    5 from one network or 20 from anywhere within 15 minutes (lockout.py) —
    and while locked even the right password is refused. An email without an
    account is treated exactly the same, so neither the answer nor its timing
    tells whether an account exists. Any spelling of the account's inbox signs
    in (_account_by_address), so the failures are counted against the inbox
    (its canonical address): johndoe+1@, j.ohndoe@… share one count."""
    email = normalize_email(req.email)
    inbox = canonical_email(email)
    ip = client_ip(request)
    subject = lockout.login_subject(inbox, ip)
    now = lockout.now()
    wait = max(lockout.retry_after(db, "login_ip", subject, now, lockout.LOGIN_IP_RULES),
               lockout.retry_after(db, "login", inbox, now, lockout.LOGIN_EMAIL_RULES))
    if wait:
        raise HTTPException(status_code=429, headers={"Retry-After": str(wait)}, detail={
            "error": "locked",
            "message": (f"Too many failed sign-ins for this email. Try again in {max(1, round(wait / 60))} "
                        "minute(s), or reset your password."),
            "retry_after": wait,
        })
    # Counted as failed before the check below yields to other requests; a
    # right password takes it back.
    held = lockout.count_attempt(db, [("login_ip", subject), ("login", inbox)], ip, now)
    user = _account_by_address(db, email)
    # bcrypt is CPU-bound and blocks the event loop; run it off-thread so a slow
    # verify (Render's shared CPU) can't stall every other request in flight.
    password_ok = await run_in_threadpool(
        verify_password, req.password, (user.password_hash if user else None) or _dummy_hash())
    if user is None or not password_ok:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    lockout.forget(db, held)
    lockout.clear_failures(db, "login_ip", subject)
    # Only someone with the password learns the account is banned.
    if user.banned_at is not None:
        db.commit()
        raise account_banned_error()
    _seen_device(db, user.id, device_id(request))
    db.commit()

    token = access_token_for(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _user_dict(user),
    }


@app.post("/auth/google", tags=["auth"])
async def google_auth(
    req: GoogleAuthRequest,
    request: Request,
    _: None = Depends(limit_login),
    db: Session = Depends(get_db),
):
    # An HTTPS request to Google: in a worker thread, so the one process goes
    # on serving every other request and stream (until 2026-12-09 it waited).
    claims = await run_in_threadpool(verify_google_id_token, req.credential)
    if not claims:
        raise HTTPException(status_code=401, detail="Invalid Google credential")
    if not claims.get("email_verified"):
        raise HTTPException(status_code=400, detail="Google email is not verified")

    sub = str(claims.get("sub"))
    email = normalize_email(claims.get("email") or "")
    device = device_id(request)

    user = _google_account(db, sub, email)
    # Whether this sign-in completes a registration — a new account, or an
    # unverified one Google verifies now: the page's Meta Pixel
    # CompleteRegistration, as for /auth/verify's `newly_verified`.
    registered = False
    if user is None:
        # Brand-new Google-only account. Store a bcrypt sentinel of a random
        # secret so the NOT NULL constraint on old SQLite DBs is satisfied and
        # verify_password can never accept it (no real password exists).
        sentinel = await run_in_threadpool(hash_password, secrets.token_urlsafe(32))
        # Nothing awaits from here to the commit: a sign-in sent at the same
        # moment (a double click) finds this one's row, and two new accounts
        # from one network can't both pass its cap.
        user = _google_account(db, sub, email)
        if user is None:
            # Google has already verified the address, so the account starts
            # out verified (from this request's network) and gets the signup
            # bonus right away — under the same rules as a verification.
            # Another spelling of an inbox that has a verified account is that
            # account for Gmail (_google_account found it); elsewhere `+` may
            # be part of another mailbox, so it is refused, never linked.
            if _verified_inbox_account(db, email) is not None:
                raise HTTPException(status_code=400, detail=ACCOUNT_EXISTS_MESSAGE)
            ip, now = client_ip(request), datetime.utcnow()
            _check_signup_network(db, ip, now)
            user = User(
                email=email,
                password_hash=sentinel,
                google_sub=sub,
                credits=0,
                email_verified=True,
                signup_ip=ip,
                verify_ip=ip,
                signup_device=device,
                last_device=device,
                last_device_at=now if device else None,
            )
            _flag_new_account(db, user, device, now)
            db.add(user)
            db.flush()
            # The abuse guard's several-accounts-from-one-IP flag, unless the
            # account is already flagged for a banned account's device or inbox.
            if user.signup_flagged_at is None:
                abuse_guard.flag_signup(db, user)
            # The credit check reads the database and the app's sessions don't
            # autoflush: the flag must be written before it.
            db.flush()
            _grant_signup_bonus(db, user.id, device=device)
            leads.link_signup(db, user, datetime.utcnow())
            db.commit()
            db.refresh(user)
            registered = True
    if user.banned_at is not None:
        raise account_banned_error()
    if user.google_sub != sub:
        # An account with this email already exists → link it, and whatever
        # signed in to the row until now stops working: the password is
        # replaced by a random one and every token issued for the row dies
        # (token_version). Google has just proved the inbox is this
        # person's; nothing proves the row's password ever was. Someone
        # who registers a stranger's address keeps the password they chose
        # — until 2026-11-09 through any link, and until 2026-11-18 still
        # when the row was verified: the stranger presses the link in the
        # verification email they were sent, then signs in with Google,
        # and the attacker's password and 7-day token went on working on
        # the account its owner now used. So the first link always resets,
        # verified or not. The owner of a row that was theirs all along
        # sets a password again through "Forgot password". A later Google
        # sign-in finds the row linked and changes nothing.
        taken_over = not user.email_verified
        user.password_hash = await run_in_threadpool(hash_password, secrets.token_urlsafe(32))
        user.token_version = (user.token_version or 0) + 1
        if taken_over:
            logger.info("google sign-in took over unverified account user=%s", user.id)
        else:
            logger.info("google sign-in linked account user=%s: its password and sessions were reset", user.id)
        user.google_sub = sub
        db.commit()
        db.refresh(user)

    # A verified Google claim proves this address only, not a different stored email.
    if normalize_email(user.email) == email and not user.email_verified:
        registered = _verify_flip(db, user, ip=client_ip(request), device=device)[0] or registered
        db.commit()
        db.refresh(user)
    elif _seen_device(db, user.id, device):
        db.commit()
        db.refresh(user)

    token = access_token_for(user)
    return {"access_token": token, "token_type": "bearer", "user": _user_dict(user), "new_account": registered}


verification_resend_limiter = RateLimiter(1, 60, "verification-email")

# How many verification emails one account is sent in any 24 hours, the one at
# registration included (2026-11-18). The limit above — one a minute, in
# memory — was the only one: 1,440 emails a day to an address whose owner
# may never have asked for the account, and a restart forgot even that. The
# count is in the database (auth_failures rows of this kind, as the sign-in
# lockouts are, which keep themselves for lockout.KEEP_DAYS), so it holds
# across restarts and instances.
VERIFICATION_EMAILS_PER_DAY = 5
VERIFY_EMAIL_KIND = "verify_email"
_VERIFY_EMAIL_RULES = [(VERIFICATION_EMAILS_PER_DAY, timedelta(hours=24))]


def _count_verification_email(db: Session, user_id: int, now: datetime, first: bool = False) -> int:
    """Count one verification email about to go to `user_id` and commit, so a
    burst sent at once is counted before any of it is sent. Returns the row's
    id, for _uncount_verification_email if the send fails. `first`: the one
    at registration — an id SQLite hands out again starts from nothing. The
    row is the account and the time, nothing else (no address)."""
    if first:
        lockout.clear_failures(db, VERIFY_EMAIL_KIND, str(user_id))
    row = lockout.record_failure(db, VERIFY_EMAIL_KIND, str(user_id), None, now)
    db.flush()
    row_id = row.id
    db.commit()
    return row_id


def _uncount_verification_email(db: Session, row_id: int) -> None:
    lockout.forget(db, [row_id])
    db.commit()


@app.post("/auth/resend-verification", tags=["auth"])
async def resend_verification(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user.email_verified:
        return {"ok": True, "email_verified": True}
    allowed, retry = verification_resend_limiter.check(str(current_user.id))
    if not allowed:
        raise HTTPException(429, detail="Wait before requesting another verification email.",
                            headers={"Retry-After": str(retry)})
    now = datetime.utcnow()
    wait = lockout.retry_after(db, VERIFY_EMAIL_KIND, str(current_user.id), now, _VERIFY_EMAIL_RULES)
    if wait:
        raise HTTPException(429, headers={"Retry-After": str(wait)}, detail=(
            f"That's {VERIFICATION_EMAILS_PER_DAY} verification emails in 24 hours. Check your inbox and "
            "spam folder, or try again later."))
    email, user_id = current_user.email, current_user.id
    counted = _count_verification_email(db, user_id, now)
    sent = await send_verification_email(email, create_email_token(user_id))
    if not sent:
        _uncount_verification_email(db, counted)   # nothing went out: it is not one of the five
        raise HTTPException(503, detail="Verification email could not be sent. Please try again later.")
    return {"ok": True, "email_verified": False}


def _check_signup_network(db: Session, ip: str, now: datetime) -> None:
    """429 when the request's network (security.network_key: an IPv4 address,
    an IPv6 /64) already made SIGNUP_NETWORK_MAX accounts — password or
    Google — in the last SIGNUP_NETWORK_WINDOW_HOURS, saying when the next one
    can be made: once enough of them are older than the window. Deleted
    accounts don't count; no network ('unknown') is never limited. Signing in
    to an existing account is never limited here."""
    net = network_key(ip)
    if not net or SIGNUP_NETWORK_MAX <= 0:
        return
    window = timedelta(hours=SIGNUP_NETWORK_WINDOW_HOURS)
    made = [r[0] for r in db.query(User.created_at)
            .filter(User.signup_net == net, User.created_at >= now - window)
            .order_by(User.created_at.asc()).all()]
    if len(made) < SIGNUP_NETWORK_MAX:
        return
    wait = max(1, math.ceil((made[len(made) - SIGNUP_NETWORK_MAX] + window - now).total_seconds()))
    hours, minutes = math.ceil(wait / 3600), math.ceil(wait / 60)
    when = f"{hours} hour{'s' if hours != 1 else ''}" if wait >= 3600 else f"{minutes} minute{'s' if minutes != 1 else ''}"
    logger.info("signup refused: network limit net=%s accounts=%s", net, len(made))
    raise HTTPException(status_code=429, headers={"Retry-After": str(wait)}, detail={
        "error": "signup_network_limit",
        "message": f"Too many new accounts from this network today. Try again in {when}.",
        "retry_after": wait,
    })


def _verified_inbox_account(db: Session, email: str) -> Optional[User]:
    """A verified account on the same inbox as `email` (its canonical form),
    the exact address included — what a new account on that inbox is refused
    for. An unverified one is nobody's yet: anyone can register a stranger's
    alias, only the inbox's owner can verify it."""
    return (db.query(User).filter(User.email_canonical == canonical_email(email), User.email_verified.is_(True))
            .order_by(User.id).first())


def _account_by_address(db: Session, email: str) -> Optional[User]:
    """The account an address signs in to (password sign-in, password reset):
    the row with exactly this address, else the one row on the same inbox
    (another spelling: John.Doe@ / johndoe+x@gmail.com). Two or more rows on
    one inbox (aliases from before 2026-11-16): none — each one signs in with
    its own address."""
    user = db.query(User).filter(User.email == email).first()
    if user is not None:
        return user
    rows = db.query(User).filter(User.email_canonical == canonical_email(email)).limit(2).all()
    return rows[0] if len(rows) == 1 else None


def _google_account(db: Session, sub: str, email: str) -> Optional[User]:
    """The account a Google sign-in belongs to: the one linked to this Google
    id, else the one with exactly this address, else — for a Gmail address,
    whose dots and +tags Gmail delivers to one inbox, which Google has just
    proved is this person's — a verified account on the same inbox."""
    user = db.query(User).filter(User.google_sub == sub).first()
    if user is None:
        user = db.query(User).filter(User.email == email).first()
    if user is None and email_domain(email) in ("gmail.com", "googlemail.com"):
        user = _verified_inbox_account(db, email)
    return user


def _seen_device(db: Session, user_id: int, device: Optional[str]) -> bool:
    """Remember the device id a sign-in or verification came from. The caller
    commits. False when the request carried none."""
    if not device:
        return False
    db.query(User).filter(User.id == user_id).update(
        {User.last_device: device, User.last_device_at: datetime.utcnow()}, synchronize_session=False)
    return True


def _banned_device(db: Session, devices: "list[str]", exclude_id: Optional[int] = None) -> bool:
    """True when a banned account has one of `devices` as its signup or last
    device id."""
    devices = [d for d in devices if d]
    if not devices:
        return False
    query = db.query(User.id).filter(User.banned_at.isnot(None),
                                     or_(User.signup_device.in_(devices), User.last_device.in_(devices)))
    if exclude_id is not None:
        query = query.filter(User.id != exclude_id)
    return query.first() is not None


def _flag_new_account(db: Session, user: User, device: Optional[str], now: datetime) -> None:
    """A new account on a banned account's device id or inbox is flagged for
    review in Admin → Users and gets no signup credit. Signup itself goes on.
    (A banned account that verified its inbox doesn't get this far: register
    and a new Google account refuse an inbox with a verified account.)"""
    reason = None
    if _banned_device(db, [device] if device else []):
        reason = "banned_device"
    elif db.query(User.id).filter(User.banned_at.isnot(None),
                                  User.email_canonical == canonical_email(user.email)).first():
        reason = "banned_email"
    if reason:
        user.signup_flagged_at = now
        user.signup_flag_reason = reason


def _rewarded_accounts(db: Session):
    """Accounts that got the signup credit (a later bonus_revoked keeps them
    here: taking the credit back must not free their network or device)."""
    return (db.query(User.id).join(CreditLedger, CreditLedger.user_id == User.id)
            .filter(CreditLedger.reason == SIGNUP_BONUS_REASON))


def _bonus_block_reason(db: Session, user_id: int, device: Optional[str] = None) -> Optional[str]:
    """Why this account gets no signup credit, or None (the spec's sections
    3-4). In order:
    - `flagged`: flagged at signup (a banned account's device id);
    - `banned_email` / `banned_device`: a banned account has its canonical
      email, or one of its device ids;
    - `email`: an account that got the credit is on the same inbox (aliases
      from before the canonical column, or one registered while the other
      was still unverified);
    - `device`: an account that got the credit has one of its device ids;
    - `network`: an account that got the credit has this one's signup or
      verify network as its own signup or verify network.
    Its device ids are its signup and last ones and `device` (the verifying
    request's). 'unknown' and NULL are never a network, nor a missing device
    id a device. A shared network or device only costs the credit — never
    the account, a sign-in or a purchase."""
    me = (db.query(User.email_canonical, User.signup_net, User.verify_net, User.signup_device,
                   User.last_device, User.signup_flagged_at)
          .filter(User.id == user_id).one_or_none())
    if me is None:
        return None
    if me.signup_flagged_at is not None:
        return "flagged"
    others = User.id != user_id
    if me.email_canonical and (db.query(User.id).filter(
            others, User.banned_at.isnot(None), User.email_canonical == me.email_canonical).first()):
        return "banned_email"
    devices = sorted({d for d in (me.signup_device, me.last_device, device) if d})
    if devices and _banned_device(db, devices, exclude_id=user_id):
        return "banned_device"
    if me.email_canonical and _rewarded_accounts(db).filter(
            others, User.email_canonical == me.email_canonical).first():
        return "email"
    if devices:
        same_device = or_(User.signup_device.in_(devices), User.last_device.in_(devices))
        if _rewarded_accounts(db).filter(others, same_device).first():
            return "device"
    nets = sorted({n for n in (me.signup_net, me.verify_net) if n})
    if nets and _rewarded_accounts(db).filter(
            others, or_(User.signup_net.in_(nets), User.verify_net.in_(nets))).first():
        return "network"
    return None


def _signup_credits() -> int:
    """The signup bonus in the server's current credits: SIGNUP_FREE_CREDITS
    Standard builds — 1 credit until the switch to credits v2, the credits of
    one Standard build after it (credits_v2.old_credit)."""
    return SIGNUP_FREE_CREDITS * credits_v2.old_credit()


def _grant_signup_bonus(db: Session, user_id: int, device: Optional[str] = None) -> int:
    """Add the signup bonus (_signup_credits) to `credits` with its `signup_bonus` ledger row,
    unless this user already has one or _bonus_block_reason withholds it —
    a flag at signup (abuse_guard.flag_signup's several accounts from one IP
    in a day, or a banned account's device or inbox), or an inbox, device or
    network that already had one — then the account records when and why (the
    verify and Account pages say BONUS_WITHHELD_MESSAGE), and a banned
    account's device or email also flags it. Returns the credits granted. The
    caller commits; the ledger's partial unique index refuses a second row
    even if two grants race past the check."""
    if SIGNUP_FREE_CREDITS <= 0:
        return 0
    already = (db.query(CreditLedger.id)
               .filter(CreditLedger.user_id == user_id, CreditLedger.reason == SIGNUP_BONUS_REASON)
               .first())
    if already:
        return 0
    reason = _bonus_block_reason(db, user_id, device)
    if reason:
        now = datetime.utcnow()
        db.query(User).filter(User.id == user_id).update(
            {User.bonus_withheld_at: now, User.bonus_withheld_reason: reason}, synchronize_session=False)
        if reason in ("banned_device", "banned_email"):
            db.query(User).filter(User.id == user_id, User.signup_flagged_at.is_(None)).update(
                {User.signup_flagged_at: now, User.signup_flag_reason: reason}, synchronize_session=False)
        logger.info("signup bonus withheld user=%s reason=%s", user_id, reason)
        return 0
    amount = _signup_credits()
    db.add(CreditLedger(user_id=user_id, delta=amount, reason=SIGNUP_BONUS_REASON, unit=credits_v2.unit()))
    db.query(User).filter(User.id == user_id).update(
        {User.credits: User.credits + amount}, synchronize_session=False)
    return amount


def _verify_and_grant(db: Session, user: User, ip: Optional[str] = None, device: Optional[str] = None) -> int:
    return _verify_flip(db, user, ip=ip, device=device)[1]


def _verify_flip(db: Session, user: User, ip: Optional[str] = None,
                 device: Optional[str] = None) -> "tuple[bool, int]":
    """Mark `user` verified and, if this call is what verified them, grant the
    signup bonus. The conditional UPDATE is the gate (as in _reserve_credits):
    when the link is opened twice at once, only one request flips the row, so
    only one grants. Re-verifying an already-verified account grants nothing.
    The verifying request's IP (`verify_ip`, its network) and device id are
    stored in the same UPDATE, so the bonus rule reads them. The caller
    commits. Returns (whether this call verified the account, the credits
    granted); _verify_and_grant returns the credits alone."""
    values = {User.email_verified: True}
    if ip is not None:
        values[User.verify_ip] = ip
        values[User.verify_net] = network_key(ip)      # a bulk UPDATE skips the model's validator
    if device:
        values[User.last_device] = device
        values[User.last_device_at] = datetime.utcnow()
    flipped = (db.query(User)
               .filter(User.id == user.id, User.email_verified.is_(False))
               .update(values, synchronize_session=False))
    return bool(flipped), (_grant_signup_bonus(db, user.id, device=device) if flipped else 0)


def _apply_verification(token: str, db: Session, ip: Optional[str] = None,
                        device: Optional[str] = None) -> "Optional[tuple[int, bool, bool]]":
    """Mark the token's account verified. Returns (the signup-bonus credits
    this granted — 0 if the account was already verified —, whether the
    account's bonus was withheld, whether this call is what verified it), or
    None for an invalid/expired token or unknown user. A banned account is
    refused (403)."""
    user_id = verify_email_token(token)
    if user_id is None:
        return None
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        return None
    if user.banned_at is not None:
        raise account_banned_error()
    newly, granted = _verify_flip(db, user, ip=ip, device=device)
    db.commit()
    withheld = db.query(User.bonus_withheld_at).filter(User.id == user_id).scalar() is not None
    return granted, withheld, newly


_VERIFY_FAILED_PAGE = ("<h1>Verification failed</h1>"
                       "<p>This link is invalid or has expired. Request a new one from the app.</p>")


@app.get("/auth/verify", tags=["auth"], response_class=HTMLResponse)
async def verify_email_page(token: str = Query(..., max_length=2000)):
    """Where the link in the verification email lands when APP_FRONTEND_URL
    is not set, and where links sent before 2026-11-16 land (newer ones open
    the frontend's /verify-email page): a page with one button. Opening the
    link changes nothing — the button's POST does. Until 2026-11-09 the GET
    itself verified, so a mail scanner that opens every link in a message
    confirmed an address its owner never saw the email for (and with it an
    account someone else had registered on that address)."""
    if verify_email_token(token) is None:
        return HTMLResponse(_VERIFY_FAILED_PAGE, status_code=400)
    return HTMLResponse(
        "<h1>Confirm your email</h1>"
        "<p>One more step: press the button to confirm this address for RP Forge.</p>"
        '<form method="post" action="/auth/verify/confirm">'
        f'<input type="hidden" name="token" value="{html.escape(token, quote=True)}">'
        '<button type="submit" style="font-size:1.1rem;padding:.6rem 1.2rem">Confirm my email</button>'
        "</form>"
    )


@app.post("/auth/verify/confirm", tags=["auth"], response_class=HTMLResponse)
async def verify_email_confirm(request: Request, token: str = Form(..., max_length=2000),
                               db: Session = Depends(get_db)):
    """The confirm button of the page above. It can't carry the page's device
    id (another origin's storage), so only the network is recorded."""
    try:
        result = _apply_verification(token, db, ip=client_ip(request))
    except HTTPException as e:
        if e.status_code != 403:
            raise
        return HTMLResponse("<h1>Account suspended</h1>", status_code=403)
    if result is None:
        return HTMLResponse(_VERIFY_FAILED_PAGE, status_code=400)
    granted, withheld, _newly = result
    bonus = f"<p>{granted} free credit{'' if granted == 1 else 's'} added to your balance.</p>" if granted else ""
    note = f"<p>{html.escape(BONUS_WITHHELD_MESSAGE)}</p>" if withheld else ""
    return HTMLResponse(
        "<h1>Email verified ✓</h1>"
        f"{bonus}{note}"
        "<p>Your RP Forge credits are now active. You can close this tab and sign in.</p>"
    )


class VerifyEmailRequest(BaseModel):
    token: str = Field(max_length=2000)


@app.post("/auth/verify", tags=["auth"])
async def verify_email(request: Request, token: Optional[str] = Query(None, max_length=2000),
                       body: Optional[VerifyEmailRequest] = None, db: Session = Depends(get_db)):
    """Programmatic verification: the frontend's /verify-email page sends the
    token in the JSON body (never in a backend URL) with its X-Device-Id; API
    clients may still send ?token=. `bonus_withheld` and `message` say when
    the account's signup credit was withheld (BONUS_WITHHELD_MESSAGE)."""
    value = (body.token if body is not None else None) or token
    result = _apply_verification(value, db, ip=client_ip(request), device=device_id(request)) if value else None
    if result is None:
        raise HTTPException(status_code=400, detail="Invalid or expired verification link")
    granted, withheld, newly = result
    # `newly_verified`: this request is what verified the account — the page's
    # Meta Pixel CompleteRegistration (once per account, with consent).
    return {"ok": True, "email_verified": True, "signup_bonus": granted, "bonus_withheld": withheld,
            "message": BONUS_WITHHELD_MESSAGE if withheld else None, "newly_verified": newly}


@app.post("/auth/forgot-password", tags=["auth"])
async def forgot_password(
    req: ForgotPasswordRequest,
    request: Request,
    background: BackgroundTasks,
    _: None = Depends(limit_forgot_password),
    db: Session = Depends(get_db),
):
    """Always returns {"ok": true} so an attacker can't tell which emails are
    registered. Sends a reset link to any existing account. (For a Google-only
    account this doubles as a "set your first password" path — harmless, since it
    requires control of the inbox — and closes the no-password gap.)"""
    email = normalize_email(req.email)
    # Any spelling of the account's inbox finds it; the link still goes to the
    # address the account has, never to the one typed here.
    user = _account_by_address(db, email)
    if user:
        # A few per inbox per hour, from any network and however it is spelt:
        # a flood of reset emails can't be aimed at someone's inbox. The answer
        # stays the same.
        allowed, _retry = rate_limit.forgot_email_limiter.check(f"email:{canonical_email(email)}")
        if allowed:
            # Sent after the answer has gone out: waiting for the mail provider
            # here made a registered address answer measurably later than an
            # unknown one, which told them apart whatever the body said.
            token = create_password_reset_token(user.id, user.password_hash)
            background.add_task(_send_reset_email, user.id, user.email, token)
        else:
            logger.info("password-reset email skipped (per-address limit) for user %s", user.id)
    return {"ok": True}


async def _send_reset_email(user_id: int, email: str, token: str) -> None:
    try:
        emailed = await send_password_reset_email(email, token)
    except Exception:
        logger.exception("password-reset email failed for user %s", user_id)
        return
    logger.info("password-reset email sent=%s for user %s", emailed, user_id)


@app.post("/auth/reset-password", tags=["auth"])
async def reset_password(req: ResetPasswordRequest, db: Session = Depends(get_db)):
    user_id = verify_password_reset_token(req.token)
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link")
    problem = password_problem(req.new_password)
    if problem:
        raise HTTPException(status_code=400, detail=password_message(problem))
    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not reset_token_is_current(req.token, user.password_hash):
        raise HTTPException(status_code=400, detail="Invalid or expired reset link")
    user.password_hash = await run_in_threadpool(hash_password, req.new_password)
    # Whoever held a login token for this account before the reset is out.
    user.token_version = (user.token_version or 0) + 1
    # The link proved the inbox: a sign-in lockout on this email ends here.
    lockout.clear_login_failures(db, canonical_email(user.email))
    db.commit()
    return {"ok": True}


@app.get("/auth/me", tags=["auth"])
async def get_me(current_user: User = Depends(get_current_user)):
    return _user_dict(current_user)


# ─── Generation Helper ────────────────────────────────────────────────────────

def _trial_is_active(user: User, now: Optional[datetime] = None) -> bool:
    """True while the user's tester trial hasn't expired. Expiry is checked here,
    at read time — there is no job that zeroes expired buckets."""
    return user.trial_expires_at is not None and user.trial_expires_at > (now or datetime.utcnow())


def _active_trial_credits(user: User, now: Optional[datetime] = None) -> int:
    """Spendable trial credits: the bucket while it's active, 0 once it expired."""
    return (user.trial_credits or 0) if _trial_is_active(user, now) else 0


def _trial_balance(user: User) -> dict:
    """The trial half of every balance the API shows. An expired bucket reads as
    no trial at all (0 credits, no expiry date)."""
    active = _trial_is_active(user)
    return {
        "trial_credits": (user.trial_credits or 0) if active else 0,
        "trial_expires_at": user.trial_expires_at.isoformat() if active else None,
    }


def _live_sub_credits(user: User, now: Optional[datetime] = None) -> int:
    """Spendable subscription credits: this period's and the carried ones while
    the period runs, 0 after it ended (subscriptions.py)."""
    return subscriptions.live_sub_credits(user.sub_credits, user.sub_carry_credits, user.sub_expires_at,
                                          now or datetime.utcnow())


def _sub_balance(user: User) -> dict:
    """The subscription half of every balance the API shows; an expired or
    empty bucket reads as none."""
    live = _live_sub_credits(user)
    return {
        "subscription_credits": live,
        "subscription_expires_at": user.sub_expires_at.isoformat() if live else None,
    }


def _spendable(user: User) -> int:
    """What pays for any tier: pack credits plus live subscription credits."""
    return (user.credits or 0) + _live_sub_credits(user)


def _user_dict(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "credits": user.credits or 0,
        **_trial_balance(user),
        **_sub_balance(user),
        "generations_used": user.generations_used,
        "is_admin": user.is_admin,
        "email_verified": bool(user.email_verified),
        # The signup credit was withheld (a network or device that already
        # had one): the Account page says BONUS_WITHHELD_MESSAGE.
        "signup_bonus_withheld": user.bonus_withheld_at is not None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _resolve_tier_or_400(name: Optional[str]) -> str:
    """Resolve a user-supplied tier key, rejecting an unknown value or a
    retired tier with a 400 instead of silently falling back to Standard.
    Empty/None still defaults to Standard (the request field is optional).
    Runs before any hold."""
    try:
        return resolve_tier_strict(name)
    except RetiredTierError as e:
        on_sale = [t["label"] for t in TIERS.values()]
        raise HTTPException(
            status_code=400,
            detail={
                "error": "tier_retired",
                "message": (f"{e.label} is no longer available. Reload the page and pick "
                            f"{', '.join(on_sale[:-1])} or {on_sale[-1]}. Nothing was charged."),
                "valid_tiers": list(TIERS),
            },
        )
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "unknown_tier",
                "message": f"Unknown tier '{name}'. Valid tiers: {', '.join(TIERS)}.",
                "valid_tiers": list(TIERS),
            },
        )


def _sync_balance(db: Session, user: User):
    """Reflect the authoritative balance — `credits`, the trial and the subscription bucket — from
    the DB onto the passed-in `user` object (for the response body / error
    message). A plain re-read plus attribute set — deliberately NOT
    db.refresh(user), which raises "not persistent within this Session" when
    `user` was loaded by a different Session: the SSE path re-fetches its own
    User via db.get(), and tests inject a detached one."""
    row = (db.query(User.credits, User.trial_credits, User.trial_expires_at,
                    User.sub_credits, User.sub_carry_credits, User.sub_expires_at)
           .filter(User.id == user.id).first())
    user.credits = (row.credits if row else None) or 0
    user.trial_credits = (row.trial_credits if row else None) or 0
    user.trial_expires_at = row.trial_expires_at if row else None
    user.sub_credits = (row.sub_credits if row else None) or 0
    user.sub_carry_credits = (row.sub_carry_credits if row else None) or 0
    user.sub_expires_at = row.sub_expires_at if row else None


def _reserve_with_subscription(db: Session, user: User, cost: int) -> Optional[Hold]:
    """The subscription half of the gate: expiring credits first — the carried
    ones, then this period's — topped up from pack credits (subscriptions.
    split_hold). One conditional UPDATE takes every part and refuses to make
    any of them negative; a concurrent change between the read and the write
    makes it match nothing, and it is planned again from a fresh read. None
    when the user has no live subscription credits (the caller's paid-only
    path, byte for byte the old one) or not enough with their pack credits.
    The hold's row (credit_holds) is committed with the debit."""
    for _attempt in range(8):
        now = datetime.utcnow()
        row = (db.query(User.credits, User.sub_credits, User.sub_carry_credits, User.sub_expires_at)
               .filter(User.id == user.id).first())
        if row is None or not subscriptions.live_sub_credits(row.sub_credits, row.sub_carry_credits,
                                                             row.sub_expires_at, now):
            return None
        split = subscriptions.split_hold(cost, row.sub_carry_credits, row.sub_credits, row.credits)
        if split is None:
            return None
        matched = (
            db.query(User)
            .filter(User.id == user.id, User.sub_carry_credits >= split.carry, User.sub_credits >= split.fresh,
                    User.credits >= split.paid, User.sub_expires_at > now)
            .update({User.sub_carry_credits: User.sub_carry_credits - split.carry,
                     User.sub_credits: User.sub_credits - split.fresh,
                     User.credits: User.credits - split.paid}, synchronize_session=False)
        )
        hold = (credit_holds.open_hold(db, user.id, carry=split.carry, fresh=split.fresh, paid=split.paid)
                if matched else None)
        db.commit()
        if hold is not None:
            return hold
    return None


def _reserve_credits(db: Session, user: User, cost: int = 1, tier: Optional[str] = None,
                     offer: Optional[str] = None) -> Hold:
    """Atomic credit HOLD taken up front (the gate). Debits `cost` in a single
    conditional statement —

        UPDATE users SET credits = credits - cost WHERE id = ? AND credits >= cost

    — and 402s if it matched no row. Gate and debit are one step on purpose: the
    old read-then-charge-on-success gate let two parallel requests both pass the
    balance check and each receive a generation for one tier price (an N-for-1
    exploit, worst on the 8-credit Pro tier). The hold is RELEASED (_refund_credits)
    on any non-charge outcome — failure, timeout, unusable output, an unanswered
    chat question, or a client disconnect mid-stream — and simply stays debited on
    success; nothing decrements a second time (see _save_generation).

    Tester trial: when `tier` accepts trial credits (Standard only —
    model_tiers.TRIAL_TIERS), an unexpired trial bucket pays first, with the same
    one-statement conditional debit (`... AND trial_credits >= cost AND
    trial_expires_at > now`); paid `credits` pay only if it can't. Untiered
    callers (the legacy lore/mission/npc/business/prompt generators) never touch
    the trial bucket. Returns True when the trial bucket paid — callers pass it
    back as `trial=` to every release of this hold so a refund lands in the bucket
    it came from, never turning a trial credit into a paid one.

    Subscription (2026-10-18): after the trial, live subscription credits pay,
    topped up from pack credits (_reserve_with_subscription), each part taken
    from its own column. Without live subscription credits nothing below
    changed.

    On record (2026-11-09): the return value is a credit_holds.Hold — what was
    taken from which column, and the id of the `credit_holds` row committed
    with the debit. It is true exactly when the trial paid, as the bool it
    replaces was, and is handed back as `trial=` to whatever settles it:
    _save_generation keeps it on a delivered run, _refund_credits returns each
    part to its own column, and a hold neither reached (the process died) is
    given back by credit_holds.sweep. A refused hold (402) writes no row.

    `offer` (credit_holds.FIRST_PRO): `cost` is a price one account gets once.
    The hold's row says so and a unique index allows one that is held or kept,
    so of two builds started together one is refused here (409 price_changed,
    its debit undone with the row). The pack column alone pays for it: the
    offer is for accounts that have only that credit."""
    if offer is not None:
        try:
            matched = (db.query(User).filter(User.id == user.id, User.credits >= cost)
                       .update({User.credits: User.credits - cost}, synchronize_session=False))
            hold = credit_holds.open_hold(db, user.id, paid=cost, offer=offer) if matched else None
            db.commit()
        except IntegrityError:
            db.rollback()
            _sync_balance(db, user)
            full = credits_v2.build_price(tier)
            raise HTTPException(status_code=409, detail={
                "error": "price_changed", "credits": full,
                "message": (f"Your first {tier_label(tier)} build at that price is already running. This one costs "
                            f"{full} credits. Nothing was charged."),
            })
        if hold is not None:
            _log_hold(user.id, hold, f"paid offer={offer}")
            _sync_balance(db, user)
            return hold
    if tier_accepts_trial(tier):
        matched = (
            db.query(User)
            .filter(User.id == user.id, User.trial_credits >= cost,
                    User.trial_expires_at > datetime.utcnow())
            .update({User.trial_credits: User.trial_credits - cost}, synchronize_session=False)
        )
        hold = credit_holds.open_hold(db, user.id, trial=cost) if matched else None
        db.commit()
        if hold is not None:
            _log_hold(user.id, hold, "trial")
            _sync_balance(db, user)
            return hold
    hold = _reserve_with_subscription(db, user, cost)
    if hold is not None:
        _log_hold(user.id, hold, f"plan carry={hold.carry} fresh={hold.fresh} paid={hold.paid}")
        _sync_balance(db, user)
        return hold
    matched = (
        db.query(User)
        .filter(User.id == user.id, User.credits >= cost)
        .update({User.credits: User.credits - cost}, synchronize_session=False)
    )
    hold = credit_holds.open_hold(db, user.id, paid=cost) if matched else None
    db.commit()
    _sync_balance(db, user)  # reflect the (un)changed row on the passed-in object
    if hold is not None:
        _log_hold(user.id, hold, "paid")
        return hold
    trial = _active_trial_credits(user)
    have = _spendable(user)
    if trial and not tier_accepts_trial(tier):
        raise HTTPException(
            status_code=402,
            detail={
                "error": "trial_standard_only",
                "message": (
                    f"Trial credits work for Standard only. This costs {cost} "
                    f"credit{'s' if cost != 1 else ''} and you have {have} paid "
                    f"credit{'s' if have != 1 else ''}. Pick Standard, or buy a credit pack."
                ),
                "credits": have,
                "trial_credits": trial,
                "required": cost,
            },
        )
    raise HTTPException(
        status_code=402,
        detail={
            "error": "insufficient_credits",
            "message": (
                f"This generation costs {cost} credit{'s' if cost != 1 else ''} and you have "
                f"{have}. Buy a credit pack or pick the Standard tier."
                if cost > 1 else
                "You're out of credits. Buy a credit pack to keep generating."
            ),
            "credits": have,
            "trial_credits": trial,
            "required": cost,
        },
    )


def _log_hold(user_id: int, hold: Hold, bucket: str) -> None:
    """One log line per hold taken, and _refund_credits writes one per hold
    given back; a hold that is kept ends in its run's `generation.billed`
    line. The record itself is the hold's `credit_holds` row: a process
    killed mid-run (a redeploy's SIGKILL, out of memory) releases nothing,
    and credit_holds.sweep gives such a hold back (`credits.hold_swept`)."""
    logger.info("credits.hold user=%s cost=%s bucket=%s hold=%s", user_id, hold.cost, bucket, hold.id)


def _refund_credits(db: Session, user: User, cost: int = 1, trial: "Hold | bool | SubHold" = False):
    """Release a hold taken by _reserve_credits, atomically.
    Called on every reserved-but-not-charged outcome so credits are never silently
    kept for a generation the user didn't receive. No-op for cost <= 0.

    `trial` is what _reserve_credits returned, a Hold: its row is closed as
    released and each part goes back to the column it came from, in one
    commit — the trial's even if the trial expired meanwhile, where it is then
    simply ignored like the rest of that bucket; an expired plan period's
    parts stay expired, and a hold that spanned a renewal lands in the new
    period. A hold already settled — released before, kept by its delivered
    run, or given back by the sweeper — moves no credits (logged as an error):
    until 2026-11-09 a second release added them twice.

    The values a Hold replaced still work and touch no row: True returns
    `cost` to the trial bucket, False to the pack credits, a SubHold its
    parts."""
    if cost <= 0:
        return
    if isinstance(trial, Hold):
        if trial.cost != cost:
            logger.error("refund of %s credits for a hold of %s (%s) — returning the hold's parts",
                         cost, trial.cost, trial)
        if credit_holds.release(db, trial, user.id):
            logger.info("credits.release user=%s cost=%s bucket=%s hold=%s", user.id, trial.cost, trial.bucket,
                        trial.id)
        else:
            logger.error("credits.release refused: hold=%s user=%s cost=%s was settled already — "
                         "nothing was returned", trial.id, user.id, trial.cost)
        db.commit()
        _sync_balance(db, user)
        return
    logger.info("credits.release user=%s cost=%s bucket=%s", user.id, cost,
                "plan" if isinstance(trial, SubHold) else "trial" if trial else "paid")
    if isinstance(trial, SubHold):
        if trial.total != cost:
            logger.error("refund of %s credits for a hold of %s (%s) — returning the hold's parts",
                         cost, trial.total, trial)
        db.query(User).filter(User.id == user.id).update(
            {User.sub_carry_credits: User.sub_carry_credits + trial.carry,
             User.sub_credits: User.sub_credits + trial.fresh,
             User.credits: User.credits + trial.paid}, synchronize_session=False)
        db.commit()
        _sync_balance(db, user)
        return
    column = User.trial_credits if trial else User.credits
    db.query(User).filter(User.id == user.id).update(
        {column: column + cost}, synchronize_session=False)
    db.commit()
    _sync_balance(db, user)


def _failure(e: Exception, prefix: str = "AI generation failed") -> str:
    """"AI generation failed: <reason>." with one period, whether or not the
    reason ends with its own: a validation error is a sentence, and the chat
    showed "...of your own.. No credit was charged."."""
    return f"{prefix}: {str(e).rstrip('. ')}."


# Why a generation delivered nothing, as generations.failure stores it
# (2026-10-28): "<category>: <reason>". Until then the reason was only in the
# chat and the logs, and Admin → Generations said "Failed" for a refused build,
# a crash and a closed tab alike. An UnusableOutputError may carry its own
# `category`; otherwise the first of these whose words are in its reason (the
# texts ai_generator raises) names it, else "unusable".
FAILURE_MAX_CHARS = 2000
_FAILURE_CATEGORIES = (
    ("refusal", ("declined to write",)),
    ("truncated", ("output token limit", "output-token ceiling", "output limit", "too long to write")),
    ("fix_not_applied", ("could not be applied",)),
    ("fix_no_change", ("found nothing to change",)),
    ("lua_compile", ("compile error",)),
    ("screenshot_names", ("copies a store, brand or author name", "brand and author names must not be copied")),
    ("validation", ("failed validation",)),
    ("incomplete", ("incomplete", "did not return a usable", "no converted code", "empty")),
    ("error", ("generation failed",)),
)
_CANCELLED_FAILURE = ("cancelled: the run stopped before it finished — the client left before the code was "
                      "written, or the server shut down. Nothing was charged.")
# /generate/script/chat's answer without a resource: 0 credits, its cost on record.
_QUESTION_FAILURE = "question: the model answered in words instead of writing a resource. Nothing was charged."


def _failure_record(e: Optional[BaseException] = None, reason: str = "") -> str:
    """generations.failure for a run that ended with `e` (an UnusableOutputError:
    its reason; anything else: "error:<class>"), or with only a `reason`."""
    if e is not None and not isinstance(e, UnusableOutputError):
        text = f"error:{type(e).__name__}: {str(e) or 'no message'}"
    else:
        reason = str(e) if e is not None else reason
        lowered = reason.lower()
        category = getattr(e, "category", None) or next(
            (name for name, words in _FAILURE_CATEGORIES if any(w in lowered for w in words)), "unusable")
        text = f"{category}: {reason}"
    return text[:FAILURE_MAX_CHARS]


def _fail_no_charge(db: Session, user: User, gen_type: str, input_params: dict, message: str,
                    model: Optional[str] = None, usage: Optional[dict] = None, cost: int = 1,
                    trial: bool = False, stop_reason: Optional[str] = None,
                    error: Optional[BaseException] = None, run: "Optional[Spend]" = None):
    """Record a failed generation (never charged — output is None) and surface
    an explicit no-credit-charged error to the user. Covers every non-streaming
    failure path: exceptions, timeouts, model errors, and unusable/empty output.
    `cost` is the tier price held at the gate; passing it through lets
    _save_generation release the exact hold (an 8-credit RPForge 2.0 failure must
    refund 8, not the default 1). When the failing call still hit Anthropic (e.g.
    unusable output), `model`/`usage` are recorded so the admin cost view sees the
    real spend even though 0 credits were charged. `trial` is what the gate
    returned, so the refund goes back to the bucket the hold came from.
    `run` is the run's tracked calls (ai_generator.Spend): its stop reasons,
    attempts and last stage go on the row and in the billing line.
    `error` is what ended the run, for the row's `failure` (else `message`)."""
    _save_generation(db, user, gen_type, input_params, None, credits_cost=cost, model=model, usage=usage,
                     trial=trial, stop_reason=stop_reason, run=run,
                     failure=_failure_record(error) if error is not None else _failure_record(reason=message))
    raise HTTPException(status_code=500, detail=f"{message} No credit was charged.")


STAGE_MAX_CHARS = 200


def _hold_parts(trial, credits: int) -> dict:
    """The credits a charge took from each bucket (size_quote.net_per_credit):
    a Hold's own record; a plan hold's split; else all of it from the trial
    or from the pack credits."""
    if isinstance(trial, (Hold, SubHold)):
        return {"trial": getattr(trial, "trial", 0), "carry": trial.carry, "fresh": trial.fresh, "paid": trial.paid}
    return {"trial": credits} if trial else {"paid": credits}


def _paid_for_credits(db: Session, user_id: int, unit: int) -> "tuple[Optional[size_quote.Paid], Optional[size_quote.Paid]]":
    """(what the user's packs netted and the credits they granted, the same
    for the month of their plan paid last) — in credits of `unit`. What a
    payment nets is pricing.net_cents: after Stripe's fee and VAT_RATE. None
    for a source the user never paid for."""
    rows = db.query(Purchase.pack, Purchase.amount, Purchase.credits_granted, Purchase.created_at).filter(
        Purchase.user_id == user_id, Purchase.payment_status == "paid", Purchase.credits_granted > 0,
        Purchase.credit_unit == unit).order_by(Purchase.created_at.asc()).all()
    packs = [r for r in rows if r.pack != "subscription"]
    months = [r for r in rows if r.pack == "subscription"]
    pack = size_quote.Paid(sum(pricing.net_cents(r.amount) for r in packs),
                           sum(r.credits_granted for r in packs)) if packs else None
    plan = size_quote.Paid(pricing.net_cents(months[-1].amount), months[-1].credits_granted) if months else None
    return pack, plan


def _net_per_credit(db: Session, user_id: int, trial, credits: int, unit: int) -> "tuple[float, str]":
    """(EUR one of the `credits` a run was charged brought in, the source of
    that figure): the buyer's own packs or plan, by the buckets the hold took
    (size_quote.net_per_credit); the lowest a credit nets when nobody is
    known to have paid for it — CREDIT_FLOOR_EUR, or a credits v2 credit's
    value."""
    floor = pricing.CREDIT_FLOOR_EUR if unit == 1 else pricing.CREDIT_VALUE_EUR
    pack, plan = _paid_for_credits(db, user_id, unit)
    return size_quote.net_per_credit(_hold_parts(trial, credits), pack, plan, floor)


def _stamp_money(db: Optional[Session], gen: Generation, trial=False, estimate: Optional[dict] = None) -> None:
    """Write on a generation's row what it brought in and what it cost
    (models.Generation, 2026-12-07): its flow and tier, the tokens it was
    billed, its model calls at list prices in EUR, the revenue of the credits
    it was charged at what a credit of their bucket nets, and the margin.
    Nothing charged — a failed run, a free plan — is revenue 0 and a margin of
    minus the cost. `estimate`: the run's size quote. Never raises: a row
    without these figures is still the generation's record."""
    try:
        usage = json.loads(gen.token_usage) if gen.token_usage else None
        gen.flow = admin_metrics.generation_flow(gen.type, gen.image_count or 0)
        gen.tier = size_quote.flow_tier(with_tier(gen.model, gen.tier), planner=gen.flow == "plan")
        gen.input_tokens = admin_metrics.input_tokens(usage)
        gen.actual_cost_eur = round(usage_cost_usd(gen.model, usage) * admin_metrics.USD_TO_EUR, 6)
        if estimate:
            gen.est_input_tokens = estimate.get("input_tokens")
            gen.est_content_tokens = estimate.get("content_tokens")
            gen.est_output_tokens = estimate.get("output_tokens")
            gen.est_cost_eur = estimate.get("cost_eur")
        charged = gen.credits_charged or 0
        per_credit = source = None
        if charged > 0 and db is not None:
            per_credit, source = _net_per_credit(db, gen.user_id, trial, charged, gen.credit_unit or 1)
        money = size_quote.margin(charged, per_credit or 0.0, gen.actual_cost_eur)
        gen.net_per_credit_eur, gen.revenue_source = per_credit, source
        gen.revenue_eur, gen.margin_eur, gen.margin_pct = money
    except Exception:
        logger.exception("generation margin not recorded user=%s type=%s", gen.user_id, gen.type)


def _run_fields(run: "Optional[Spend]", stop_reason: Optional[str], usage: Optional[dict]) -> dict:
    """How a run went, as its generations row keeps it: every model call's stop
    reason, the output tokens billed, the calls made and the stage it ended
    in. A run that tracked no call (the legacy generators, a faked model)
    keeps only what it was told."""
    tokens = (usage or {}).get("output_tokens")
    fields = {"stop_reason": (stop_reason or None), "output_tokens": tokens if isinstance(tokens, int) else None}
    if run is not None:
        fields["attempts"] = run.attempts
        fields["last_stage"] = run.stage[:STAGE_MAX_CHARS]
    return fields


def _keep_run(gen: Generation, run: "Optional[Spend]", usage: Optional[dict]) -> None:
    """_run_fields on a row that is written in place (a plan's)."""
    for name, value in _run_fields(run, run.stop_reason() if run is not None else None, usage).items():
        setattr(gen, name, value)
    _stamp_money(None, gen)   # a plan is free: no revenue, its cost as spent


def _lore_output_usable(output: Optional[dict]) -> bool:
    """Prose generations (lore/mission/npc/business/from-prompt) are usable when
    any section — or the raw text — has content."""
    o = output or {}
    if (o.get("raw") or "").strip():
        return True
    return any((s.get("content") or "").strip() for s in o.get("sections") or [])


def _save_generation(db: Session, user: User, gen_type: str, input_params: dict, output: Optional[dict],
                     credits_cost: int = 1, model: Optional[str] = None,
                     usage: Optional[dict] = None, trial: bool = False, image_count: int = 0,
                     stop_reason: Optional[str] = None, failure: Optional[str] = None,
                     metered_min: Optional[int] = None, run: "Optional[Spend]" = None,
                     estimate: Optional[dict] = None) -> Generation:
    """Record a generation and reconcile its credit hold. Credits are debited up
    front at the gate (_reserve_credits); this function does NOT debit again —
    on success it leaves the hold in place, and on failure (output is None) it
    RELEASES the hold by refunding `credits_cost`. `credits_charged` on the row
    records what actually stuck: `credits_cost` on success, 0 on failure.
    `trial` is the Hold _reserve_credits returned: a delivered run closes its
    `credit_holds` row as kept in the same commit as the generation, a failed
    one releases it to the columns it came from. A run delivered after the
    sweeper already gave its hold back (credit_holds.sweep — it outlived
    STALE_AFTER) is recorded with 0 credits charged, never debited again.

    `model`/`usage` capture which Anthropic model ran and its token counts (for
    the admin cost view) — recorded on both success and billable-but-unusable
    failures. `image_count` is how many screenshots the call carried (they cost
    no credits; their tokens are in `usage`). `run` is the run's tracked calls
    (ai_generator.Spend): every call's stop reason, how many calls it made and
    the stage it ended in are stored with the row (stop_reason, attempts,
    last_stage — and output_tokens, from `usage`), so a failed run says in
    Admin → Generations whether the model was cut off, refused or was never
    reached, and where; `stop_reason` alone is for a caller without a run.
    `failure` is why a failed one delivered nothing (_failure_record); a
    delivered one stores none.

    Credits v2: the row is stamped with the unit its figures are in (the
    hold's; `credit_unit`) and what was held (`credits_quoted`). `metered_min`
    not None marks a run charged by its REAL usage (a fix, a conversion, a
    build in parts): delivered on a v2 hold, it is charged the credits its
    recorded cost needs (credits_v2.charge_for), at least `metered_min`, never
    more than `credits_cost` — the quote the user was shown — and the rest of
    the hold goes back in the same commit (credit_holds.keep).

    `estimate` is the run's size quote as it was made before the run
    (size_quote.Quote.record). Every row also keeps what it brought in and
    what it cost (_stamp_money): revenue 0 and the whole cost as a negative
    margin for a failed one.

    Callers must only pass non-None output that passed a usability check
    (has_usable_files / _lore_output_usable / non-empty prompt) — the parser
    never fails outright, so 'not None' alone does NOT mean usable."""
    hold = trial if isinstance(trial, Hold) else None
    if hold is not None and credits_cost > 0:
        credits_cost = hold.cost    # what was really held (a legacy caller's default is 1 old credit)
    charged = credits_cost if output is not None else 0
    unit = hold.unit if hold is not None else credits_v2.unit()
    if charged > 0 and metered_min is not None and hold is not None and hold.unit == 2:
        charged = credits_v2.charge_for(credits_cost, model, usage, metered_min)
    if run is not None:
        stop_reason = run.stop_reason() or stop_reason
    if output is not None and gen_type == "script":
        # The look a delivered UI kit build shipped with (ui_kit.look_of: its
        # theme, accent and layouts), so the account's next UI can be another
        # (_recent_looks).
        # Reading it must never stop the generation being saved.
        try:
            look = ui_kit.look_of(output.get("files"))
        except Exception:
            logger.exception("ui look not read for a delivered build")
            look = None
        if look is not None:
            input_params = {**input_params, "look": look.record()}
    gen = Generation(
        user_id=user.id,
        type=gen_type,
        input_params=json.dumps(input_params),
        output=json.dumps(output) if output is not None else None,
        model=str(model) if model else None,
        tier=size_quote.flow_tier(model),   # the tier it ran for (TierModel), which the id alone may not say
        token_usage=json.dumps(usage) if usage else None,
        credits_charged=charged,
        image_count=image_count,
        failure=failure if output is None else None,
        credit_unit=unit,
        credits_quoted=credits_cost if unit == 2 and credits_cost > 0 else None,
        **_run_fields(run, stop_reason, usage),
    )
    db.add(gen)
    user.generations_used += 1  # lifetime counter, stats only
    if output is not None and credits_cost > 0 and isinstance(trial, Hold):
        db.flush()  # the generation's id, for the hold's row
        if not credit_holds.keep(db, trial, gen.id, charged=charged, user_id=user.id):
            gen.credits_charged = charged = 0
            logger.error("credits.hold_lost hold=%s user=%s cost=%s: settled before its run was delivered "
                         "(swept?) — generation %s is delivered uncharged", trial.id, user.id, trial.cost, gen.id)
    _stamp_money(db, gen, trial, estimate)
    db.commit()
    db.refresh(gen)
    if output is not None and 0 < charged < credits_cost:
        _sync_balance(db, user)  # part of the hold went back
        logger.info("credits.metered user=%s hold=%s quoted=%s charged=%s", user.id,
                    hold.id if hold is not None else None, credits_cost, charged)
    # The gate already debited `credits_cost`. Success keeps that hold; a failure
    # releases it. There is no second decrement on success — that was the whole
    # point of moving the debit to the atomic gate.
    if output is None:
        _refund_credits(db, user, credits_cost, trial=trial)
    # Per-generation billing line for post-hoc cost-per-tier analysis. The
    # streams and the non-streaming ScriptForge endpoints pass every tracked
    # call's real stop_reason, in order ("interrupted" for one cut short;
    # ai_generator.Spend). With no call tracked (the legacy generators, a faked
    # model) it is read off the kept output's `truncated`, and n/a for a
    # failure — every call's real one is logged at the API boundary
    # (ai_generator._log_scriptforge_call).
    # Reasoning/thinking tokens have no separate API field — they are billed inside
    # output_tokens, so watch output_tokens on Pro.
    u = usage or {}
    if stop_reason is None:
        stop_reason = ("max_tokens" if (output or {}).get("truncated") else "end_turn") \
            if output is not None else "n/a"
    logger.info(
        "generation.billed type=%s tier=%s model=%s input=%s output=%s "
        "cache_read=%s cache_write=%s stop_reason=%s credits_charged=%s images=%s",
        gen_type, tier_for_model(model), model,
        u.get("input_tokens", 0), u.get("output_tokens", 0),
        u.get("cache_read_input_tokens", 0), u.get("cache_creation_input_tokens", 0),
        stop_reason, charged, image_count,
    )
    if output is None:
        # One line a failure can be found by in the server's log (2026-12-06):
        # which tool, tier and stage, why the model stopped, and the tokens.
        logger.warning(
            "generation.failed id=%s user=%s flow=%s tier=%s stage=%s stop_reason=%s input=%s output=%s "
            "category=%s", gen.id, user.id, admin_metrics.generation_flow(gen_type, image_count),
            tier_for_model(model), admin_metrics.run_stage(gen.last_stage), stop_reason,
            admin_metrics.input_tokens(u), u.get("output_tokens", 0), (failure or "").split(":", 1)[0] or "n/a",
        )
    return gen


def _quoted(gen) -> dict:
    """The done event's `credits_quoted`: what a credits v2 run was held at
    (a metered run may be charged less). Absent before the switch."""
    quoted = getattr(gen, "credits_quoted", None)
    return {"credits_quoted": quoted} if isinstance(quoted, int) and quoted > 0 else {}


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


# The run ceiling (2026-11-10): how long one paid run — a build, a conversion,
# a fix, a Design mode job — may take, counted from its start. The longest
# real run timed so far (the dev database's chat builds and the 2026-10-03
# benchmark; production's were not read) took 15 minutes: 112,000 output
# tokens on RPForge 2.0, about 125 a second. The largest budget, 128,000
# tokens, takes 20 minutes at the slowest rate in those runs (107 a second).
# A run still going at 45 is not slow but stuck.
#
# It has to end before two other clocks, both counted from the same start:
# chat_store.PENDING_STALE_AFTER (60 minutes), when the chat calls the build
# dead and takes a new one, and credit_holds.STALE_AFTER (2 hours), when the
# sweeper gives the hold back by its age alone. Until this ceiling nothing
# ended a run before either: one still alive at two hours had its hold swept
# and was then delivered with nothing charged. tests/test_credit_holds.py
# keeps the three in that order.
RUN_MAX_SECONDS = 45 * 60


def _run_timed_out(model: Optional[str] = None) -> UnusableOutputError:
    """What a run that reached RUN_MAX_SECONDS ends as: a failure like any
    other — never delivered, never charged, its hold released by the one
    refund every failure gets — whose reason the user reads, in the chat too
    (`timeout` in generations.failure)."""
    return UnusableOutputError(
        f"it was stopped after {round(RUN_MAX_SECONDS / 60)} minutes without finishing, longer than any run "
        "should take. Please try again", model=model, category="timeout")


async def _within_run_limit(run, model: Optional[str] = None):
    """Await a paid run that answers in one piece (the non-streaming
    endpoints) under the run ceiling. Past it the run is cancelled where it
    is and ends as _run_timed_out, which the endpoint's own failure path
    records and refunds. The streams have theirs in _sse_response."""
    loop = asyncio.get_running_loop()
    started = loop.time()
    try:
        return await asyncio.wait_for(run, RUN_MAX_SECONDS)
    except asyncio.TimeoutError:
        if loop.time() - started < RUN_MAX_SECONDS:
            raise  # a timeout of the run's own, not the ceiling
        logger.warning("run stopped at the %s-second ceiling", RUN_MAX_SECONDS)
        raise _run_timed_out(model) from None


# Paid streams consume their generator in a task of its own (_sse_response);
# one whose client left after the commit point finishes there. The event loop
# keeps only weak references to tasks, so this set holds them until they end.
_STREAM_TASKS: "set[asyncio.Task]" = set()


def _stream_session(db: Session) -> Session:
    """The session a paid stream (_sse_response) and its hooks write through,
    on the request session's database. Never the request's own: FastAPI closes
    get_db's session once the response has ended, in a worker thread, while a
    run whose client left after the commit point is still saving on the event
    loop — and a Session can't be used from two threads at once."""
    return Session(bind=db.get_bind(), autoflush=False)


def _sse_response(events, db: Session, user_id: int, gen_type: str, input_params: dict, cost: int,
                  fallback_model: Optional[str] = None, on_finish=None, on_abort=None,
                  trial: bool = False, image_count: int = 0,
                  admission: "Optional[abuse_guard.Admission]" = None, failure_extra=None,
                  metered_min: Optional[int] = None,
                  job: "Optional[generation_jobs.Job]" = None, prior_usage: Optional[dict] = None,
                  estimate: Optional[dict] = None):
    """Consume a stream_generate_script/stream_convert_script/stream_fix_script
    generator — which yields ('chunk', str), ('file_start', {name,index,total}),
    ('committed', None), ('done', result) — forwarding chunk/file_start/committed
    as SSE and applying the exact same charge rule as the non-streaming endpoints on
    completion: credits_cost on usable output, 0 on any failure
    (UnusableOutputError or otherwise). Never raises — a mid-stream failure
    becomes an 'error' SSE event so the connection closes cleanly instead of
    the client seeing a broken response.

    The commit point: ('committed', None) says the model's first attempt has
    been streamed in full; the checks and the one correction retry come after
    it, silently. The client gets a {"type": "committed"} event right after
    the last chunk, so the page can say the code is written and that leaving
    no longer cancels (until 2026-10-10 it had no way to tell, and said
    "Generating your script…" through the checks and the retry). The
    generator runs in a task of its own (`pipeline`) that this body only
    relays, so a client that leaves before the commit point
    cancels it (serve this body with _SSEResponse, which closes it however the
    response ends) — the model call stops, the hold is refunded and on_abort runs,
    as a closed tab always did — while one that leaves after it doesn't: the
    run finishes, is charged only when delivered, and on_finish saves it (the
    chat thread shows it on reload). Refunding that too gave code away: read
    the whole first draft, disconnect during the checks, pay nothing. For the
    same reason the newest chunk is held back until the next one arrives or
    the commit point is reached, so no client holds the LAST chunk of a first
    draft that leaving would still refund. That is all it withholds: a client
    that leaves before the commit point keeps everything written up to the
    newest chunk, and one that asked for a filler file last keeps every real
    file, refunded (security review 2026-11-18, finding 3 — left open on
    purpose, the commit point was not moved). What bounds it is the abuse
    guard: abuse_config.FREE_CANCELS_PER_DAY, and the budgets, which since
    that date see what such a run cost — a call cut short is recorded with an
    estimate of the output it had streamed (ai_generator._Call.usage), where
    only message_start's input tokens had been counted.

    `db` is the run's own session (_stream_session), never the request's:
    FastAPI closes get_db's session once the response has ended, in a worker
    thread, while a run whose client left after the commit point is still
    saving here — in one shared Session the close met the save's commit, and
    the run refunded a build the client had. The hooks get the same session.
    Takes `user_id`, NOT the request's `current_user` object, which belongs to
    the request's session. Re-querying the user by id is also correct for a
    run that takes minutes: it charges against whatever the balance
    actually is when the stream finishes, not a stale snapshot from when it
    started.

    `on_finish(gen, error)` (optional — the ScriptForge chat uses it to persist
    the assistant message) runs once at a handled terminal outcome, whether or
    not the client is still there: the saved Generation with error=None on
    success, or gen=None with the user-facing error text on failure. Its
    returned dict is merged into the final done/error event; when it delivers
    a `chat_message`, the done event leaves `result` out (the message already
    carries the files). A run cancelled before the commit point (or by the
    server stopping) gets `on_abort()` instead. An exception inside either
    hook is logged and never breaks the stream.

    `trial` is what _reserve_credits returned for this hold; every release below
    refunds into that same bucket. `metered_min` (credits v2): the delivered
    run is charged by its real usage, at least this and never more than `cost`
    (_save_generation); the done event carries both figures.

    Every outcome records what the run's Claude calls cost (ai_generator.Spend):
    a run that fails, raises or is cancelled was still billed by Anthropic,
    and /admin/costs and /admin/profit price the row's token_usage.

    The run ceiling: RUN_MAX_SECONDS after it started, a run still going is
    cancelled where it is, on either side of the commit point, and ends as
    _run_timed_out — a failure like the others: recorded with what it spent,
    its hold released, and on_finish given the text the user reads.

    Every failure path rolls the session back before touching it: a DB error
    mid-stream leaves it unusable (PendingRollbackError), and the refund must
    still go through. The session is closed when the run ends: nothing else
    returns its connection to the pool (about 40 finished chat streams once
    exhausted it).

    Returns the body (_Relay); nothing runs until it is first read. A body
    closed before that — Starlette cancelled the response before it asked for
    a first event — releases the hold there, as a cancelled run does.

    `admission` (the abuse guard's, model_admission): the run takes its call
    over and ends it when the run ends — after the commit point that is later
    than the response — or when the body was never read.

    `failure_extra(category)` (optional): more fields for the error event of
    an unusable run, by its failure category — a chat build that was cut off
    carries what it can be built as instead (main._chat_build).

    `job` (generation_jobs.Job, 2026-11-30): the run is a job of the server's
    own — the chat's builds, conversions and fixes. It starts at once, in its
    task, and writes its events to the job; what is returned only reads them
    (job.follow), as does a client that comes back later (GET
    /chat/conversations/{id}/stream). Nobody leaving ends it, on either side
    of the commit point: until then a client that closed the tab while the
    code was being written cancelled the run, and a deploy ended every run
    nobody was reading. What ends it early is its owner's Stop, before the
    commit point (job.stop: cancelled and refunded as a closed tab used to
    be, on_abort told), or a shutdown: a job that can be started again
    (job.resumable — a build, from its spec on record) keeps its hold and its
    place in the thread and is marked interrupted for the next process
    (_resume_orphans), with what it spent kept for the row it will end as
    (`prior_usage` on that start); one that cannot is cancelled and refunded
    as before."""
    queue: asyncio.Queue = asyncio.Queue()  # SSE strings for the client; then None, or what stopped the run
    committed = False
    end_call = admission.run_hold() if admission is not None else (lambda: None)

    def _finish(gen, error) -> dict:
        if on_finish is None:
            return {}
        try:
            return on_finish(gen, error) or {}
        except Exception:
            logger.exception("%s stream on_finish failed", gen_type)
            db.rollback()
            return {}

    def _extra(category: str) -> dict:
        if failure_extra is None:
            return {}
        try:
            return failure_extra(category) or {}
        except Exception:
            logger.exception("%s stream failure_extra failed", gen_type)
            return {}

    async def pipeline():
        nonlocal committed
        reconciled = False  # True once we've recorded a terminal outcome (success OR
        # handled failure) that reconciled the gate's hold — see the finally block.
        stopped = None
        held: "list[str]" = []  # the newest chunk and the file_start events after it
        spend = track_spend()  # this task's Claude calls, the events generator's included
        task = asyncio.current_task()
        expired = False
        ended = generation_jobs.FAILED  # how a job's row ends, and the generation it delivered
        delivered = None

        def send(*items):
            if job is not None:
                job.publish(*items)
                return
            for item in items:
                queue.put_nowait(item)

        def spent(reported: Optional[dict] = None) -> Optional[dict]:
            # The tracked calls; a stream that made none (a faked one) has only what it reported.
            # A job started again adds what its earlier start had spent.
            usage = spend.usage() or reported
            if prior_usage:
                usage = {k: (prior_usage.get(k) or 0) + ((usage or {}).get(k) or 0)
                         for k in {**prior_usage, **(usage or {})}}
            return usage

        def expire():
            # RUN_MAX_SECONDS are up. Cancelling stops the model call where it
            # is, as for a client that left; `expired` tells the two apart.
            nonlocal expired
            expired = True
            logger.warning("%s stream stopped at the %s-second run ceiling", gen_type, RUN_MAX_SECONDS)
            task.cancel()

        ceiling = asyncio.get_running_loop().call_later(RUN_MAX_SECONDS, expire)
        try:
            result = None
            try:
                async for kind, payload in events:
                    if kind == "chunk":
                        send(*held)
                        held = [_sse({"type": "chunk", "text": payload})]
                    elif kind == "file_start":
                        held.append(_sse({"type": "file_start", **payload}))
                    elif kind == "restart":
                        # The model's call was refused and is sent once more
                        # (ai_generator.REFUSAL_NOTE): what the client has is
                        # no draft of anything, and the answer starts again.
                        held = []
                        send(_sse({"type": "restart"}))
                    elif kind == "done":
                        result = payload
                    if kind in ("committed", "done"):
                        committed = True
                        if job is not None:
                            job.committed = True
                        send(*held)
                        held = []
                    if kind == "committed":
                        send(_sse({"type": "committed"}))
            except asyncio.CancelledError:
                if not expired:
                    raise
                # The ceiling's cancel, not a client's: this task goes on to
                # record the failure and tell the user (UnusableOutputError,
                # below), on both sides of the commit point.
                if hasattr(task, "uncancel"):
                    task.uncancel()
                raise _run_timed_out(fallback_model) from None
            finally:
                ceiling.cancel()  # the run is over: nothing is left to stop
            user = db.get(User, user_id)
            if result is None:
                # Stream ended without a usable result — treat as failure, release hold.
                _save_generation(db, user, gen_type, input_params, None,
                                 credits_cost=cost, model=fallback_model, usage=spent(), trial=trial,
                                 image_count=image_count, run=spend, estimate=estimate,
                                 failure="no_result: the stream ended without a result")
                reconciled = True
                message = "AI generation failed. No credit was charged."
                send(_sse({"type": "error", "message": message, **_finish(None, message)}))
            else:
                gen = _save_generation(db, user, gen_type, input_params, result,
                                       credits_cost=cost, model=result.get("model"),
                                       usage=spent(result.get("usage")), trial=trial, image_count=image_count,
                                       run=spend, metered_min=metered_min, estimate=estimate)
                reconciled = True
                ended, delivered = generation_jobs.DONE, gen.id
                extra = _finish(gen, None)
                done = {"type": "done", "generation_id": gen.id,
                        "tier": tier_for_model(with_tier(gen.model, gen.tier)), "credits_charged": gen.credits_charged,
                        **_quoted(gen)}
                if "chat_message" not in extra:
                    done["result"] = result
                send(_sse({**done, **extra}))
        except UnusableOutputError as e:
            db.rollback()
            user = db.get(User, user_id)
            _save_generation(db, user, gen_type, input_params, None,
                             credits_cost=cost, model=e.model, usage=spent(e.usage), trial=trial,
                             image_count=image_count, run=spend, estimate=estimate, failure=_failure_record(e))
            reconciled = True
            message = f"{_failure(e)} No credit was charged."
            # The category (_failure_record's): the page shows a cut-off's
            # advice above the composer too (lib/sizeWarning.ts).
            category = _failure_record(e).split(":", 1)[0]
            send(_sse({"type": "error", "message": message, "category": category, **_extra(category),
                       **_finish(None, message)}))
        except asyncio.CancelledError as e:
            # The client left before the commit point (the relay below cancels
            # this task), or the server is stopping — reconciled just below.
            stopped = e
        except Exception as e:
            logger.exception("%s stream failed", gen_type)
            db.rollback()
            # A failure while building the final event comes after the outcome
            # was already recorded (and charged) — recording a second, failed
            # generation would refund a build the user received.
            if not reconciled:
                user = db.get(User, user_id)
                _save_generation(db, user, gen_type, input_params, None,
                                 credits_cost=cost, model=fallback_model, usage=spent(), trial=trial,
                                 image_count=image_count, run=spend, estimate=estimate,
                                 failure=_failure_record(e))
                reconciled = True
                message = "AI generation failed. No credit was charged."
                send(_sse({"type": "error", "message": message, **_finish(None, message)}))
        finally:
            if not reconciled and job is not None and job.interrupted and job.resumable:
                # A shutdown, and this job can be started again: its hold and
                # its place in the thread stay, and the next process takes it
                # from its row (_resume_orphans).
                ended = generation_jobs.INTERRUPTED
                interrupt(spent())
            elif not reconciled:
                # Cancelled before any terminal outcome. CancelledError is a
                # BaseException — it bypasses the `except Exception` handlers
                # above — so without this the gate's hold would leak.
                ended = generation_jobs.CANCELLED
                abandon(spent(), spend)
                if job is not None:
                    # Whoever is reading still gets an end to read.
                    message = _STOPPED_TEXT if job.stopped else _CANCELLED_TEXT
                    job.publish(_sse({"type": "error", "message": message, "category": "cancelled"}))
            try:
                if job is not None and ended != generation_jobs.INTERRUPTED:
                    try:
                        generation_jobs.settle(db, job.id, ended, delivered)
                        db.commit()
                    except Exception:
                        logger.exception("%s job %s: its row was not settled", gen_type, job.id)
                        db.rollback()
                db.close()
            finally:
                end_call()  # the abuse guard's call ends with the run (never raises)
                if job is not None:
                    job.finish()
                    generation_jobs.forget_later(job)
                else:
                    queue.put_nowait(stopped)  # the relay ends (or re-raises) either way

    def interrupt(usage=None):
        """A resumable job ended by a shutdown: nothing is refunded and the
        thread keeps its placeholder; the row says interrupted, with what this
        start spent, for the process that starts it again."""
        try:
            db.rollback()
            db.query(GenerationJob).filter(
                GenerationJob.id == job.id, GenerationJob.runner == generation_jobs.RUNNER,
                GenerationJob.status == generation_jobs.RUNNING,
            ).update({"status": generation_jobs.INTERRUPTED, "usage": json.dumps(usage) if usage else None},
                     synchronize_session=False)
            db.commit()
            logger.info("%s job %s interrupted by a shutdown: it starts again on the next process", gen_type, job.id)
        except Exception:
            logger.exception("%s job %s: not marked interrupted (its runner's silence will)", gen_type, job.id)

    def abandon(usage=None, run=None):
        """A run that ends with no outcome: release the hold and record the
        aborted run for stats."""
        try:
            db.rollback()
            user = db.get(User, user_id)
            _refund_credits(db, user, cost, trial=trial)
            _save_generation(db, user, gen_type, input_params, None,
                             credits_cost=0, model=fallback_model, usage=usage,
                             image_count=image_count, run=run, failure=_CANCELLED_FAILURE, estimate=estimate)
        except Exception:
            logger.exception("%s stream cleanup refund failed", gen_type)
        if on_abort is not None:
            try:
                on_abort()
            except Exception:
                logger.exception("%s stream on_abort failed", gen_type)
                db.rollback()

    def never_started():
        abandon()
        db.close()
        end_call()

    if job is not None:
        # A job starts now, whoever reads it or stops reading it.
        job.task = asyncio.create_task(pipeline())
        _STREAM_TASKS.add(job.task)
        job.task.add_done_callback(_STREAM_TASKS.discard)
        return job.follow()
    return _Relay(_relay_events(pipeline, queue, lambda: committed, gen_type), never_started)


class _Relay:
    """The SSE body of a paid stream (_sse_response): `gen` relays the run's
    events. Closed before it was ever read — Starlette cancelled the response
    before it asked for a first event, the client being gone by the time the
    response's first send went through — nothing of the run ever ran, so
    `never_started` releases its hold (until 2026-10-10 the credit was simply
    gone, with no generation row)."""

    def __init__(self, gen, never_started):
        self._gen, self._never_started = gen, never_started
        self._read = False

    def __aiter__(self):
        return self

    def __anext__(self):
        self._read = True
        return self._gen.__anext__()

    async def aclose(self):
        never_read, self._read = not self._read, True
        await self._gen.aclose()  # a generator closed unstarted never starts
        if never_read:
            self._never_started()


# An SSE comment while a paid stream has nothing to send: a proxy in front of
# the API (Cloudflare's limit is 100 s) ends a response silent for too long,
# and a UI job's model call, a correction retry or a Sonnet thinking send no
# event for minutes. Before the commit point that drop cancelled the run.
_SSE_KEEP_ALIVE = ": keep-alive\n\n"
_SSE_KEEP_ALIVE_SECONDS = 20.0


async def _keep_alive(queue: asyncio.Queue):
    while True:
        await asyncio.sleep(_SSE_KEEP_ALIVE_SECONDS)
        queue.put_nowait(_SSE_KEEP_ALIVE)


async def _relay_events(pipeline, queue: asyncio.Queue, committed, gen_type: str):
    """Run `pipeline` in a task of its own and relay what it puts in `queue`
    (_sse_response), with a keep-alive comment while it is silent."""
    task = asyncio.create_task(pipeline())
    _STREAM_TASKS.add(task)
    task.add_done_callback(_STREAM_TASKS.discard)
    ticking = asyncio.create_task(_keep_alive(queue))
    task.add_done_callback(lambda _: ticking.cancel())
    try:
        while (item := await queue.get()) is not None:
            if isinstance(item, BaseException):
                raise item
            yield item
    finally:
        # The run ended, or the client left (CancelledError at the await above;
        # GeneratorExit at the yield, from _SSEResponse closing the body when
        # Starlette cancelled it mid-send): only a run still before its commit
        # point is cancelled. Nothing here may await — Starlette's cancel scope
        # would cancel that again.
        ticking.cancel()
        if not committed():
            task.cancel()
        elif not task.done():
            logger.info("%s stream: client left after the commit point, finishing on the server", gen_type)


_SSE_HEADERS = {"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"}


class _SSEResponse(StreamingResponse):
    """An SSE response that closes its body when it ends, however it ends.

    Starlette (ASGI spec 2.3, as uvicorn serves it) ends a streaming response
    whose client left by cancelling the task that sends it, wherever that task
    is. Waiting for the body's next event, the CancelledError reaches the
    body. In the middle of sending one — the BaseHTTPMiddleware layers make
    every send a real wait, and a burst of model deltas queues several events
    — it stays in Starlette's frame and the body is left suspended at its
    yield, never closed; on spec 2.4 a send to a gone client raises and leaves
    it the same way. Only the garbage collector finalised it, whenever it got
    there: until then a paid run left while its code was still being written
    (_sse_response) went on to its commit point and was charged, and a free
    plan (_chat_plan_sse) recorded nothing (2026-10-10). Closing it here runs
    the body's own finally at once — none of them awaits anything — and a paid
    body never read at all releases its hold (_Relay)."""

    def __init__(self, body):
        super().__init__(body, media_type="text/event-stream", headers=_SSE_HEADERS)

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self.body_iterator.aclose()


# ─── Generators ───────────────────────────────────────────────────────────────
#
# DEPRECATED (2026-07-08): /generate/lore, /generate/mission, /generate/npc and
# /generate/business are the old per-type form endpoints, and the lore
# prompt-builder flow (/generate/classify → /generate/build-prompt →
# /generate/from-prompt) was the AI Generator UI until 2026-07-09, when the UI
# became the ScriptForge Prompt Builder (/generate/expand-prompt). All legacy
# endpoints stay functional because existing history items reference them and
# external callers may still use them — do not remove without an API
# deprecation cycle.
#
# They all run on the self-hosted model (ai_generator._post → AI_SERVER_URL).
# A deployment without one refuses them before anything is held:
# _require_local_model, first in each.

def _require_local_model() -> None:
    """503 when this deployment has no local inference server
    (ai_generator.local_model_configured). Until 2026-11-10 production took a
    credit hold, failed to connect to localhost:8001, answered 500 and gave
    the hold back — on every call, each leaving a failed generation row."""
    if not local_model_configured():
        raise HTTPException(status_code=503, detail={
            "error": "local_model_unavailable",
            "message": ("The lore, mission, NPC and business generators are not available on this server. "
                        "Nothing was charged."),
        })


@app.post("/generate/lore", tags=["generate"])
async def gen_lore(
    req: LoreRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
):
    _require_local_model()
    hold = _reserve_credits(db, current_user, credits_v2.old_credit())
    output: Optional[dict] = None
    try:
        output = await generate_gang_lore(req.name, req.zone, req.style, req.tone)
    except Exception:
        logger.exception("lore generation failed")
        _fail_no_charge(db, current_user, "lore", req.model_dump(), "AI generation failed.", trial=hold)

    if not _lore_output_usable(output):
        _fail_no_charge(db, current_user, "lore", req.model_dump(), "The AI returned empty content.", trial=hold)

    gen = _save_generation(db, current_user, "lore", req.model_dump(), output, trial=hold)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/mission", tags=["generate"])
async def gen_mission(
    req: MissionRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
):
    _require_local_model()
    hold = _reserve_credits(db, current_user, credits_v2.old_credit())
    output: Optional[dict] = None
    try:
        output = await generate_mission(req.mission_type, req.difficulty, req.players, req.setting)
    except Exception:
        logger.exception("mission generation failed")
        _fail_no_charge(db, current_user, "mission", req.model_dump(), "AI generation failed.", trial=hold)

    if not _lore_output_usable(output):
        _fail_no_charge(db, current_user, "mission", req.model_dump(), "The AI returned empty content.", trial=hold)

    gen = _save_generation(db, current_user, "mission", req.model_dump(), output, trial=hold)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/npc", tags=["generate"])
async def gen_npc(
    req: NPCRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
):
    _require_local_model()
    hold = _reserve_credits(db, current_user, credits_v2.old_credit())
    output: Optional[dict] = None
    try:
        output = await generate_npc(req.role, req.personality, req.backstory_depth)
    except Exception:
        logger.exception("npc generation failed")
        _fail_no_charge(db, current_user, "npc", req.model_dump(), "AI generation failed.", trial=hold)

    if not _lore_output_usable(output):
        _fail_no_charge(db, current_user, "npc", req.model_dump(), "The AI returned empty content.", trial=hold)

    gen = _save_generation(db, current_user, "npc", req.model_dump(), output, trial=hold)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/business", tags=["generate"])
async def gen_business(
    req: BusinessRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
):
    _require_local_model()
    hold = _reserve_credits(db, current_user, credits_v2.old_credit())
    output: Optional[dict] = None
    try:
        output = await generate_business(req.business_type, req.is_front, req.gang_name or "")
    except Exception:
        logger.exception("business generation failed")
        _fail_no_charge(db, current_user, "business", req.model_dump(), "AI generation failed.", trial=hold)

    if not _lore_output_usable(output):
        _fail_no_charge(db, current_user, "business", req.model_dump(), "The AI returned empty content.", trial=hold)

    gen = _save_generation(db, current_user, "business", req.model_dump(), output, trial=hold)
    return {"generation_id": gen.id, "result": output}


def _legacy_gone() -> None:
    """410 for the API-only endpoints the site no longer calls, where
    abuse_config.LEGACY_API retires them (abuse_guard spec, section 8)."""
    if abuse_config.legacy_api_retired():
        raise HTTPException(status_code=410, detail={
            "error": "gone",
            "message": ("This API endpoint was retired. Use ScriptForge on the site instead: "
                        "https://www.rpforge.co/scriptforge. Nothing was charged."),
        })


def _legacy_script_sizes(req: "ScriptRequest") -> dict:
    return {"message": len(req.description.strip()), "note": len((req.features or "").strip())}


@app.post("/generate/script", tags=["generate"])
async def gen_script(
    req: ScriptRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
    adm: abuse_guard.Admission = Depends(model_admission),
):
    _legacy_gone()
    adm.check_inputs("legacy:script", _legacy_script_sizes(req))
    tier = _resolve_tier_or_400(req.model)
    model = tier_model(tier)
    cost = credits_v2.build_price(tier)
    adm.admit("legacy:script", "paid")
    trial = _reserve_credits(db, current_user, cost, tier=tier)
    output: Optional[dict] = None
    spend = track_spend()  # what the calls cost, whatever happens after them
    try:
        output = await _within_run_limit(
            generate_script(req.description, req.framework, req.features or "", model=model), model)
    except UnusableOutputError as e:
        # Our own curated, non-sensitive message — safe to surface to the user.
        _fail_no_charge(db, current_user, "script", req.model_dump(),
                        _failure(e), model=e.model, usage=spend.usage() or e.usage,
                        cost=cost, trial=trial, run=spend, error=e)
    except Exception as e:
        logger.exception("script generation failed")
        _fail_no_charge(db, current_user, "script", req.model_dump(), "AI generation failed.",
                        model=model, usage=spend.usage(), cost=cost, trial=trial, run=spend,
                        error=e)

    gen = _save_generation(db, current_user, "script", req.model_dump(), output,
                           credits_cost=cost, model=output.get("model"),
                           usage=spend.usage() or output.get("usage"), trial=trial,
                           run=spend)
    return {"generation_id": gen.id, "result": output,
            "tier": tier, "credits_charged": gen.credits_charged}


@app.post("/generate/script/stream", tags=["generate"])
async def gen_script_stream(
    req: ScriptRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
    adm: abuse_guard.Admission = Depends(model_admission),
):
    """SSE twin of /generate/script — same auth, same tier/credit gate (checked
    up front, before the stream opens), same charge-only-on-usable-output rule.
    Streams the model's text live instead of blocking for the full response."""
    _legacy_gone()
    adm.check_inputs("legacy:script", _legacy_script_sizes(req))
    tier = _resolve_tier_or_400(req.model)
    model = tier_model(tier)
    cost = credits_v2.build_price(tier)
    adm.admit("legacy:script", "paid")
    trial = _reserve_credits(db, current_user, cost, tier=tier)
    events = stream_generate_script(req.description, req.framework, req.features or "", model=model)
    return _SSEResponse(
        _sse_response(events, _stream_session(db), current_user.id, "script", req.model_dump(), cost,
                      fallback_model=model, trial=trial, admission=adm))


@app.post("/generate/script/chat", tags=["generate"])
async def gen_script_chat(
    req: ScriptChatRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
    adm: abuse_guard.Admission = Depends(model_admission),
):
    """Multi-turn script generator. Counts toward usage ONLY when a full script is returned."""
    _legacy_gone()
    adm.check_inputs("legacy:script_chat", {"chat_history": sum(len(m.content) for m in req.messages),
                                            "note": len((req.features or "").strip())})
    if not req.messages:
        raise HTTPException(status_code=400, detail="messages array is empty")
    if req.messages[-1].role != "user":
        raise HTTPException(status_code=400, detail="last message must be from the user")
    tier = _resolve_tier_or_400(req.model)
    model = tier_model(tier)
    cost = credits_v2.build_price(tier)
    adm.admit("legacy:script_chat", "paid")
    trial = _reserve_credits(db, current_user, cost, tier=tier)
    spend = track_spend()  # what the calls cost, whatever happens after them

    try:
        output = await _within_run_limit(chat_script(
            [m.model_dump() for m in req.messages],
            req.framework,
            req.features or "",
            model=model,
        ), model)
    except UnusableOutputError as e:
        # Unusable output still hit Anthropic — record its cost (0 credits charged).
        _save_generation(
            db, current_user, "script",
            {"framework": req.framework, "features": req.features or "",
             "messages": [m.model_dump() for m in req.messages], "model": tier},
            None, credits_cost=cost, model=e.model, usage=spend.usage() or e.usage, trial=trial,
            run=spend, failure=_failure_record(e),
        )
        raise HTTPException(status_code=500, detail=f"{_failure(e)} No credit was charged.")
    except Exception as e:
        logger.exception("script chat generation failed")
        _fail_no_charge(
            db, current_user, "script",
            {"framework": req.framework, "features": req.features or "",
             "messages": [m.model_dump() for m in req.messages], "model": tier},
            "AI generation failed.", model=model, usage=spend.usage(), cost=cost, trial=trial,
            run=spend, error=e,
        )

    if output.get("type") == "script":
        result = output.get("result") or {}
        input_params = {
            "framework": req.framework,
            "features":  req.features or "",
            "messages":  [m.model_dump() for m in req.messages],
            "model":     tier,
        }
        gen = _save_generation(db, current_user, "script", input_params, result,
                               credits_cost=cost, model=result.get("model"),
                               usage=spend.usage() or result.get("usage"), trial=trial,
                               run=spend)
        return {
            "generation_id":   gen.id,
            "type":            "script",
            "result":          result,
            "tier":            tier,
            "credits_charged": gen.credits_charged,
        }

    # A question: an answer that is no resource. Nothing is charged, but the
    # model was called like for any other answer, so it is recorded with what
    # it spent, as an unusable answer is: the hold is released and the 0-credit
    # row carries the usage, which the abuse guard's budgets, /admin/costs and
    # /admin/profit price (until 2026-11-18 the hold was refunded and nothing
    # was written — a model call no budget saw and no cost table held). The
    # overview counts it as a failed run of its tier; the reason says what it
    # was. The answer's own text is not stored.
    _save_generation(
        db, current_user, "script",
        {"framework": req.framework, "features": req.features or "",
         "messages": [m.model_dump() for m in req.messages], "model": tier},
        None, credits_cost=cost, model=output.get("model") or model,
        usage=spend.usage() or output.get("usage"), trial=trial, run=spend,
        failure=_QUESTION_FAILURE,
    )
    return {
        "type": "question",
        "text": output.get("text", ""),
        "tier": tier,
        "credits_charged": 0,
    }


# ─── Prompt-builder flow (new flexible AI Generator) ─────────────────────────

@app.post("/generate/classify", tags=["generate"])
async def gen_classify(
    req: ClassifyRequest,
    current_user: User = Depends(_generation_rate_limit),
):
    """Classify a free-text description. Does NOT count toward the user's generation
    limit — this is called on every debounced keystroke."""
    _require_local_model()
    try:
        return await classify_description(req.description)
    except Exception:
        logger.exception("classification failed")
        raise HTTPException(status_code=500, detail="Classification failed")


@app.post("/generate/build-prompt", tags=["generate"])
async def gen_build_prompt(
    req: BuildPromptRequest,
    current_user: User = Depends(_generation_rate_limit),
):
    """Fill the matching template with the supplied context. Pure string templating —
    no model call, no usage cost."""
    _require_local_model()
    try:
        return await build_optimized_prompt(req.description, req.content_type, req.context or {})
    except Exception:
        logger.exception("prompt build failed")
        raise HTTPException(status_code=500, detail="Prompt build failed")


@app.post("/generate/from-prompt", tags=["generate"])
async def gen_from_prompt(
    req: FromPromptRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
):
    """Final generation step of the prompt-builder flow. Counts toward the limit."""
    _require_local_model()
    hold = _reserve_credits(db, current_user, credits_v2.old_credit())
    output: Optional[dict] = None
    try:
        output = await generate_from_prompt(req.prompt, req.content_type, req.length, req.context or {})
    except Exception:
        logger.exception("from_prompt generation failed")
        _fail_no_charge(db, current_user, "from_prompt", req.model_dump(), "AI generation failed.", trial=hold)

    if not _lore_output_usable(output):
        _fail_no_charge(db, current_user, "from_prompt", req.model_dump(), "The AI returned empty content.", trial=hold)

    gen = _save_generation(db, current_user, "from_prompt", req.model_dump(), output, trial=hold)
    return {"generation_id": gen.id, "result": output}


@app.post("/generate/expand-prompt", tags=["generate"])
async def gen_expand_prompt(
    req: ExpandPromptRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
    adm: abuse_guard.Admission = Depends(model_admission),
):
    """ScriptForge Prompt Builder (the AI Generator UI since 2026-07-09): expand
    a rough idea into a detailed ScriptForge prompt. A real model generation,
    so it follows the standard rule — 1 credit on success, none on failure."""
    _legacy_gone()
    idea = req.idea.strip()
    adm.check_inputs("legacy:expand_prompt", {"message": len(idea)}, caps={"message": EXPAND_IDEA_MAX_CHARS})
    if len(idea) < 3:
        raise HTTPException(status_code=400, detail="Describe your idea in a few words first")
    adm.admit("legacy:expand_prompt", "paid")
    hold = _reserve_credits(db, current_user, credits_v2.old_credit())
    output: Optional[dict] = None
    spend = track_spend()  # what the call cost, whatever happens after it
    try:
        output = await expand_script_prompt(idea, req.framework)
    except Exception as exc:
        logger.exception("script_prompt generation failed")
        _fail_no_charge(db, current_user, "script_prompt", req.model_dump(), "AI generation failed.",
                        model=getattr(exc, "model", None) or PLAN_MODEL,
                        usage=spend.usage() or getattr(exc, "usage", None), run=spend,
                        trial=hold, error=exc)

    if not ((output or {}).get("prompt") or "").strip():
        _fail_no_charge(db, current_user, "script_prompt", req.model_dump(), "The AI returned an empty prompt.",
                        model=PLAN_MODEL, usage=spend.usage() or (output or {}).get("usage"),
                        run=spend, trial=hold)

    gen = _save_generation(db, current_user, "script_prompt", req.model_dump(), output,
                           model=output.get("model"), usage=spend.usage() or output.get("usage"),
                           run=spend, trial=hold)
    return {"generation_id": gen.id, "result": output}


def _convert_tier(code: str) -> str:
    """Every converter's price rule: a whole resource (2+ '=== file ===' blocks)
    runs on Pro (on Advanced until 2026-12-25), a single file on Standard — one
    charge regardless of file count. The chat's price preview (frontend
    lib/convertBlocks.ts convertTier) mirrors this."""
    return CONVERT_TIER_RESOURCE if is_multi_file_convert(code) else CONVERT_TIER_SINGLE


async def _run_convert(
    db: Session, current_user: User, code: str, from_framework: str, to_framework: str,
    input_params: dict, adm: "Optional[abuse_guard.Admission]" = None,
) -> tuple:
    """Shared by the paste and zip-upload convert endpoints: pick the tier from
    whether `code` is single- or whole-resource, gate credits at that tier's
    price (one charge regardless of file count — never a per-file cost), run
    the conversion, and record the generation. Never charges on failure."""
    tier = _convert_tier(code)
    model = tier_model(tier)
    cost = credits_v2.convert_price(tier, len(code))
    if adm is not None:
        adm.admit("legacy:convert", "paid")
    trial = _reserve_credits(db, current_user, cost, tier=tier)
    output: Optional[dict] = None
    spend = track_spend()  # what the calls cost, whatever happens after them
    try:
        output = await _within_run_limit(convert_script(code, from_framework, to_framework, model=model), model)
    except UnusableOutputError as e:
        _fail_no_charge(db, current_user, "convert", input_params,
                        _failure(e), model=e.model, usage=spend.usage() or e.usage,
                        cost=cost, trial=trial, run=spend, error=e)
    except Exception as e:
        logger.exception("convert generation failed")
        _fail_no_charge(db, current_user, "convert", input_params, "AI generation failed.",
                        model=model, usage=spend.usage(), cost=cost, trial=trial, run=spend,
                        error=e)

    gen = _save_generation(db, current_user, "convert", input_params, output,
                           credits_cost=cost, model=output.get("model"),
                           usage=spend.usage() or output.get("usage"), trial=trial,
                           run=spend, metered_min=_metered_min("convert"))
    return gen, output


@app.post("/generate/convert", tags=["generate"])
async def gen_convert(
    req: ConvertRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
    adm: abuse_guard.Admission = Depends(model_admission),
):
    _legacy_gone()
    adm.check_inputs("legacy:convert", {"convert_code": len(req.code.strip())})
    gen, output = await _run_convert(db, current_user, req.code, req.from_framework, req.to_framework,
                                     req.model_dump(), adm)
    return {"generation_id": gen.id, "result": output}


@app.post("/convert/stream", tags=["generate"])
async def gen_convert_stream(
    req: ConvertRequest,
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
    adm: abuse_guard.Admission = Depends(model_admission),
):
    """SSE twin of /generate/convert (paste mode only — zip upload stays on the
    non-streaming /generate/convert/zip). Same tier auto-detection and credit
    gate as the non-streaming endpoint, checked before the stream opens."""
    _legacy_gone()
    adm.check_inputs("legacy:convert", {"convert_code": len(req.code.strip())})
    tier = _convert_tier(req.code)
    model = tier_model(tier)
    cost = credits_v2.convert_price(tier, len(req.code))
    adm.admit("legacy:convert", "paid")
    trial = _reserve_credits(db, current_user, cost, tier=tier)
    events = stream_convert_script(req.code, req.from_framework, req.to_framework, model=model)
    return _SSEResponse(
        _sse_response(events, _stream_session(db), current_user.id, "convert", req.model_dump(), cost,
                      fallback_model=model, trial=trial, admission=adm, metered_min=_metered_min("convert")))


@app.post("/generate/convert/zip", tags=["generate"])
async def gen_convert_zip(
    file: UploadFile = File(...),
    from_framework: str = Form(..., max_length=40),
    to_framework: str = Form(..., max_length=40),
    current_user: User = Depends(require_verified),
    db: Session = Depends(get_db),
    adm: abuse_guard.Admission = Depends(model_admission),
):
    """Whole-resource conversion from an uploaded .zip. Extraction happens
    entirely in memory (zip_extract.extract_zip_files) — same extension
    whitelist and size caps as the deploy companion's filesystem-safety
    boundary, since this is the analogous untrusted-upload surface here."""
    _legacy_gone()
    try:
        from_framework, to_framework = canonical_framework(from_framework), canonical_framework(to_framework)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    data = await file.read()
    try:
        # In a worker thread: reading a zip is CPU work on the upload's bytes,
        # and on the event loop every other request waited for it.
        extracted = await run_in_threadpool(extract_zip_files, data)
    except ZipExtractionError as e:
        raise HTTPException(status_code=400, detail=str(e))

    code = serialize_files_as_blocks(extracted)
    adm.check_inputs("legacy:convert", {"convert_code": len(code.strip())})
    input_params = {
        "from_framework": from_framework, "to_framework": to_framework,
        "zip_filename": file.filename, "file_count": len(extracted),
    }
    gen, output = await _run_convert(db, current_user, code, from_framework, to_framework, input_params, adm)
    return {"generation_id": gen.id, "result": output}


# ─── ScriptForge Chat ─────────────────────────────────────────────────────────
#
# The chat page (2026-09-26) replaces the ScriptForge form + Prompt Builder.
# Persistence helpers live in chat_store; charging reuses _reserve_credits and
# _sse_response unchanged. See docs/superpowers/specs/2026-09-25-scriptforge-chat-design.md.

def _owned_conversation_or_404(db: Session, user: User, conversation_id: int) -> Conversation:
    conv = chat_store.get_owned_conversation(db, user.id, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@app.get("/chat/plan-status", tags=["chat"])
async def chat_plan_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """How many free plans the user has left, so the Plan switch can say it
    before it is used. Both rolling windows count; `left` is the tighter one.
    `next_free_in`: seconds until one is free again while none is left (the
    page asks again then), else null."""
    hourly, daily = chat_store.plan_hourly_limit(), chat_store.plan_daily_limit()
    used_hour = chat_store.plans_used_this_hour(db, current_user.id)
    used_day = chat_store.plans_used_today(db, current_user.id)
    return {
        "hourly_limit": hourly, "used_this_hour": used_hour,
        "daily_limit": daily, "used_today": used_day,
        "left": max(0, min(hourly - used_hour, daily - used_day)),
        "next_free_in": chat_store.plans_free_in(db, current_user.id),
        **_guided_flags(db, current_user),
    }


# ── Guided first build (first_build.py, 2026-12-10) ─────────────────────────

def _has_delivered_build(db: Session, user_id: int) -> bool:
    """Whether the user has a build that was delivered (a script generation
    with output: a build, an update or a build in parts — never a plan, a
    conversion or a fix)."""
    return db.query(Generation.id).filter(Generation.user_id == user_id, Generation.type == "script",
                                          Generation.output.isnot(None)).first() is not None


def _bought_credits(db: Session, user: User) -> bool:
    """Whether the account ever paid for credits (a pack, a plan invoice, an
    approved crypto order: a paid Purchase row). Only those may skip the Plan
    step's questions; an admin may too."""
    if user.is_admin:
        return True
    return db.query(Purchase.id).filter(Purchase.user_id == user.id,
                                        Purchase.payment_status == "paid").first() is not None


def _guided_flags(db: Session, user: User) -> dict:
    """What the chat page needs to guide a first build (GET /chat/plan-status):
    `first_build` — no delivered build yet, so the Plan switch stays on and
    Generate comes only from a plan; `can_skip_questions` — "Plan anyway" is
    offered; `free_credit` — the build would use the signup credit, which the
    plan card says; `first_pro_credits` — what that build costs on Pro
    (_first_pro_credits), null when Pro costs what it says."""
    first = not _has_delivered_build(db, user.id)
    bought = _bought_credits(db, user)
    free = first and not bought and (user.credits or 0) > 0
    return {
        "first_build": first,
        "can_skip_questions": bought,
        "free_credit": free,
        "first_pro_credits": credits_v2.old_credit() if free and credit_holds.offer_open(db, user.id) else None,
    }


# The tier a free first build may use at a Standard build's price.
FIRST_BUILD_TIER = RECOMMENDED_TIER


def _first_pro_credits(db: Session, user: User, tier: str) -> Optional[int]:
    """What this account's free first build costs on Pro — a Standard build's
    price, which is what the signup credit pays for — or None when the offer
    is not theirs: another tier, a build already delivered, an account that
    has bought credits, or an offer already taken. One account gets it once:
    the hold that pays carries it, under a unique index
    (credit_holds.FIRST_PRO), so a second build started at the same moment
    pays Pro's own price, and a build that is not delivered gives it back
    with its credit. The build keeps Pro's own cost cap."""
    if tier != FIRST_BUILD_TIER:
        return None
    return _guided_flags(db, user)["first_pro_credits"]


@app.get("/chat/conversations", tags=["chat"])
async def chat_list(limit: int = 100, offset: int = 0, q: Optional[str] = None,
                    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Newest first, a page at a time (the sidebar asks for more at the end).
    `q` filters by title, case-insensitively — only ever within the caller's
    own chats."""
    query = db.query(Conversation).filter(Conversation.user_id == current_user.id)
    needle = (q or "").strip()[:100]
    if needle:
        escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(Conversation.title.ilike(f"%{escaped}%", escape="\\"))
    convs = (
        query
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .offset(max(0, offset))
        .limit(max(1, min(limit, 100)))
        .all()
    )
    return [chat_store.serialize_conversation(c) for c in convs]


@app.post("/chat/conversations", tags=["chat"])
async def chat_create(req: ConversationCreateRequest, current_user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    tier = _resolve_tier_or_400(req.model)
    conv = Conversation(user_id=current_user.id, framework=req.framework, tier=tier)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return chat_store.serialize_conversation(conv)


@app.get("/chat/conversations/{conversation_id}", tags=["chat"])
async def chat_get(conversation_id: int, current_user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    conv = _owned_conversation_or_404(db, current_user, conversation_id)
    msgs = chat_store.messages_for(db, conv.id)
    gens = chat_store.generations_for(db, msgs, current_user.id)
    # The files each shows now (UI Preview versions), in one query.
    versions = ui_versions.current_rows(db, gens.values())
    # The caller's own rating of each build/convert, in one query.
    ratings = feedback_store.feedback_for(db, current_user.id, gens.keys())
    # The screenshots sent with the user's messages (metadata only).
    images = image_store.by_message(db, [m.id for m in msgs if m.role == "user"])
    messages = []
    for m in msgs:
        d = chat_store.serialize_message(db, m, current_user.id, gens, versions)
        if "files" in d:
            d["feedback"] = ratings.get(m.generation_id)
        if m.id in images:
            d["images"] = images[m.id]
        messages.append(d)
    return {**chat_store.serialize_conversation(conv), "messages": messages}


@app.patch("/chat/conversations/{conversation_id}", tags=["chat"])
async def chat_rename(conversation_id: int, req: ConversationUpdateRequest,
                      current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _owned_conversation_or_404(db, current_user, conversation_id)
    title = " ".join(req.title.split())
    if not title:
        raise HTTPException(status_code=400, detail="Title cannot be empty")
    conv.title = title
    db.commit()
    db.refresh(conv)
    return chat_store.serialize_conversation(conv)


@app.delete("/chat/conversations/{conversation_id}", tags=["chat"])
async def chat_delete(conversation_id: int, current_user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    """Deletes the thread only. Its generations rows stay — they are the billing
    record and still appear in the Dashboard's script history and /admin/costs.
    A build still streaming into it finishes and is saved to that history; its
    message is written nowhere (see chat_store.resolve_pending)."""
    conv = _owned_conversation_or_404(db, current_user, conversation_id)
    db.query(ChatMessage).filter(ChatMessage.conversation_id == conv.id).delete(synchronize_session=False)
    image_store.delete_for_conversation(db, conv.id)
    db.delete(conv)
    db.commit()
    return {"deleted": True}


_CANCELLED_TEXT = ("The connection closed before this finished, so it was cancelled. "
                   "No credits were charged.")
# A chat run is a job of the server's own (generation_jobs): a closed tab no
# longer cancels it. What does is its owner's Stop, while the code is still
# being written.
_STOPPED_TEXT = "You stopped this before its code was written, so it was cancelled. No credits were charged."
# A run the server's restart ended that cannot be started again (a fix: the
# user's files are not kept): said as what happened, never as a closed tab.
_RESTARTED_TEXT = ("The server restarted before this finished, so it was cancelled. No credits were charged — "
                   "please send it again.")
_PLAN_LEFT_TEXT = ("The connection closed before this plan finished, so it was cancelled. "
                   "Plans are free — nothing was charged, but it counts toward today's free plans.")


def _chat_on_finish(db: Session, user_id: int, pending_id: int, kind: str):
    """on_finish hook for _sse_response: turn the thread's placeholder into the
    build/convert result (or the failure text) and hand the serialized message
    to the client. Retried once after a rollback — a charged build whose message
    never lands would leave the thread showing it as still running."""
    def _finish(gen, error):
        for attempt in (1, 2):
            try:
                if error is None:
                    msg = chat_store.resolve_pending(db, pending_id, kind, generation_id=gen.id)
                else:
                    msg = chat_store.resolve_pending(db, pending_id, "error", error)
                break
            except Exception:
                db.rollback()
                if attempt == 2:
                    raise
        return {"chat_message": chat_store.serialize_message(db, msg, user_id)} if msg else {}
    return _finish


def _chat_on_abort(db: Session, pending_id: int, job: "Optional[generation_jobs.Job]" = None):
    """on_abort hook: the run was cancelled before its code was written — its
    owner stopped it (`job.stopped`), or the server shut down under a run
    that cannot be started again — and the hold was refunded: the placeholder
    must not keep the thread looking busy. A run that ends on its own gets
    _chat_on_finish."""
    def text() -> str:
        if job is not None and job.stopped:
            return _STOPPED_TEXT
        return _RESTARTED_TEXT if job is not None and job.interrupted else _CANCELLED_TEXT
    return lambda: chat_store.resolve_pending(db, pending_id, "error", text())


def _log_plan_billing(gen: Generation, usage: Optional[dict], stop_reason: Optional[str]) -> None:
    u = usage or {}
    logger.info(
        "generation.billed type=%s tier=%s model=%s input=%s output=%s "
        "cache_read=%s cache_write=%s stop_reason=%s credits_charged=%s",
        chat_store.PLAN_GENERATION_TYPE, tier_for_model(gen.model), gen.model,
        u.get("input_tokens", 0), u.get("output_tokens", 0),
        u.get("cache_read_input_tokens", 0), u.get("cache_creation_input_tokens", 0),
        stop_reason or "n/a", 0,
    )


def _drop_edit(db: Session, conversation_id: int, message_id: Optional[int]) -> None:
    """A plan turn that carried the card's edit (recorded before the planner
    ran) and brought no plan: the edit goes too, so the thread's latest plan is
    again the one the card shows — Generate builds what the user sees."""
    if message_id is not None:
        db.query(ChatMessage).filter(ChatMessage.id == message_id,
                                     ChatMessage.conversation_id == conversation_id).delete(synchronize_session=False)


async def _chat_plan_sse(events, db: Session, user_id: int, conversation_id: int, generation_id: int,
                         edit_message_id: Optional[int] = None):
    """SSE body for a free plan message. The `chat_plan` Generation row (id=
    generation_id) was already INSERTed by _chat_plan before this generator
    started running — before the cap check's result could possibly be stale —
    so a disconnect mid-stream (CancelledError/GeneratorExit, a BaseException
    that bypasses `except Exception` below) still leaves that row in place and
    counts toward the daily cap. This function only ever UPDATEs that row, or
    DELETEs it when the provider failed before writing a single chunk (an
    outage costs nothing, so it must not use up the user's free plans).

    The row records what the planner's call cost on every outcome — a client
    that leaves mid-plan included (ai_generator.Spend, written in the finally
    block below) — since /admin/costs prices it."""
    started = False
    recorded = False  # the row holds the outcome, or is gone
    spend = track_spend()
    try:
        try:
            result = None
            async for kind, payload in events:
                if kind == "chunk":
                    started = True
                    yield _sse({"type": "chunk", "text": payload})
                elif kind == "done":
                    result = payload
            if not result or not (result.get("prompt") or "").strip():
                raise UnusableOutputError("the planner returned an empty plan",
                                          usage=(result or {}).get("usage"), model=PLAN_MODEL)
            gen = db.get(Generation, generation_id)
            usage = spend.usage() or result.get("usage")
            gen.output = json.dumps(result)
            gen.model = result.get("model") or PLAN_MODEL
            gen.token_usage = json.dumps(usage) if usage else None
            _keep_run(gen, spend, usage)
            db.commit()
            recorded = True
            _log_plan_billing(gen, usage, spend.stop_reason())
            msg = chat_store.add_owned_message(db, user_id, conversation_id, "assistant", "plan",
                                               result["prompt"])
            done = {"type": "done"}
            if msg is not None:
                done["chat_message"] = chat_store.serialize_message(db, msg, user_id)
            yield _sse(done)
        except Exception as e:
            db.rollback()
            unstarted_outage = not started and not isinstance(e, UnusableOutputError)
            if isinstance(e, UnusableOutputError):
                text = f"{_failure(e, 'Planning failed')} Plans are free — nothing was charged."
            else:
                logger.exception("chat plan failed")
                text = "Planning failed. Plans are free — nothing was charged. Please try again."
            gen = db.get(Generation, generation_id)
            if gen is not None:
                if unstarted_outage:
                    db.delete(gen)
                    text += " This attempt doesn't count toward today's free plans."
                else:
                    gen.model = getattr(e, "model", None) or PLAN_MODEL
                    gen.failure = _failure_record(e)
                    usage = spend.usage() or getattr(e, "usage", None)
                    if usage:
                        gen.token_usage = json.dumps(usage)
                    _keep_run(gen, spend, usage)
                    _log_plan_billing(gen, usage, spend.stop_reason())
            _drop_edit(db, conversation_id, edit_message_id)
            db.commit()
            recorded = True
            msg = None
            try:
                msg = chat_store.add_owned_message(db, user_id, conversation_id, "assistant", "error", text)
            except Exception:
                # The client still gets the error event; only the thread misses it.
                logger.exception("chat plan error message failed")
                db.rollback()
            event = {"type": "error", "message": text}
            if msg is not None:
                event["chat_message"] = chat_store.serialize_message(db, msg, user_id)
            yield _sse(event)
    finally:
        if not recorded:
            # The client left mid-plan (CancelledError/GeneratorExit skip the
            # handlers above): the call was still billed for what it had read.
            try:
                db.rollback()
                gen = db.get(Generation, generation_id)
                usage = spend.usage()
                if gen is not None:
                    gen.failure = "cancelled: the client left before the plan was written"
                    if usage:
                        gen.token_usage = json.dumps(usage)
                    _keep_run(gen, spend, usage)
                    db.commit()
                    if usage:
                        _log_plan_billing(gen, usage, spend.stop_reason())
            except Exception:
                logger.exception("chat plan spend not recorded")
                db.rollback()
            # And the thread says what became of the idea, as a paid stream
            # left early says "cancelled" (_chat_on_abort): until 2026-10-10 a
            # reload showed the idea with no answer, its free plan used up.
            try:
                _drop_edit(db, conversation_id, edit_message_id)
                chat_store.add_owned_message(db, user_id, conversation_id, "assistant", "error", _PLAN_LEFT_TEXT)
            except Exception:
                logger.exception("chat plan left note not written")
                db.rollback()
        db.close()


def _set_title_if_new(conv: Conversation, text: str) -> None:
    if conv.title == chat_store.DEFAULT_TITLE:
        conv.title = chat_store.conversation_title(text)


def _metered_min(action: str, minimum: int = 1) -> Optional[int]:
    """_save_generation's `metered_min` for a run of `action` ('fix',
    'convert', 'parts'): `minimum` when credits v2 charges it by its real
    usage, None (charged its quote) otherwise — and always before the switch."""
    return minimum if credits_v2.metered(action) else None


def _price_shown(expected: Optional[int], cost: int) -> bool:
    """Whether the price the page showed (`expected`, None from a caller that
    showed none) lets a run at `cost` go ahead. Until credits v2 it must be
    the price exactly. After it the rule is the promise the site makes —
    never charged more than was shown: a price at or above the real one
    passes, and the run costs the real one."""
    if expected is None:
        return True
    return expected >= cost if credits_v2.live() else expected == cost


def _check_expected_cost(req: ChatSendRequest, cost: int, what: str) -> None:
    """Refuse — before any hold — a build/convert whose real price isn't the one
    the button showed (a stale tier catalog, or a client/server disagreement on
    whether a paste is one file or a whole resource; _price_shown)."""
    if not _price_shown(req.expected_credits, cost):
        raise HTTPException(status_code=409, detail={
            "error": "price_changed",
            "message": (f"This {what} costs {cost} credit{'s' if cost != 1 else ''}, not "
                        f"{req.expected_credits}. Nothing was charged — check the price and try again."),
            "credits": cost,
        })


SCREENSHOT_TEXT_MIN_CHARS = 10


def _turn_images(db: Session, user: User, req: ChatSendRequest, text: str) -> "list[UploadedImage]":
    """The screenshots a plan/build turn sends, checked before any hold: they
    need words with them (what the UI does) and must be the user's own, still
    kept and not sent before."""
    if not req.image_ids:
        return []
    if len((text or "").strip()) < SCREENSHOT_TEXT_MIN_CHARS:
        raise HTTPException(status_code=400, detail={
            "error": "screenshot_needs_text",
            "message": (f"Say what the UI does (at least {SCREENSHOT_TEXT_MIN_CHARS} characters) — the screenshot "
                        "only shows how it looks. Nothing was charged."),
        })
    try:
        return image_store.check_claim(db, user.id, req.image_ids)
    except image_store.ImageClaimError as e:
        raise HTTPException(status_code=400, detail={"error": "bad_images", "message": f"{e} Nothing was charged."})


def _claim_turn_images(db: Session, user: User, conv: Conversation,
                       rows: "list[UploadedImage]") -> "list[UploadedImage]":
    """Take the turn's screenshots (image_store.claim) right before its hold: a
    turn sent at the same moment with the same screenshot (another tab) is
    refused here, before anything is charged, instead of both sending it."""
    if not rows:
        return []
    try:
        return image_store.claim(db, user.id, [r.id for r in rows], conv.id)
    except image_store.ImageClaimError as e:
        raise HTTPException(status_code=400, detail={"error": "bad_images", "message": f"{e} Nothing was charged."})


def _release_turn_images(db: Session, rows: "list[UploadedImage]", conversation_id: int) -> None:
    """A turn refused after its claim: its screenshots can go with the next
    message. Rolls back first (a failed flush refuses every statement)."""
    if not rows:
        return
    try:
        db.rollback()
        image_store.release(db, rows, conversation_id)
    except Exception:
        logger.exception("releasing screenshots failed")
        db.rollback()


# How many of an account's last UI builds the next one must not look like
# (design variety, 2026-12-11).
RECENT_LOOKS = 3


def _recent_looks(db: Session, user_id: int) -> "list[ui_kit.Look]":
    """The looks of the account's RECENT_LOOKS newest delivered chat builds
    that shipped a UI kit page (_save_generation records each), newest first,
    in any of its chats. A Design mode job is another type, a screenshot build
    and a page from before the kit record no look, a failed build has no
    output, and another account's builds are never read."""
    rows = (db.query(Generation.input_params)
            .filter(Generation.user_id == user_id, Generation.type == "script", Generation.output.isnot(None),
                    Generation.input_params.like('%"look"%'))
            .order_by(Generation.id.desc()).limit(RECENT_LOOKS * 4).all())
    looks: "list[ui_kit.Look]" = []
    for (raw,) in rows:
        try:
            params = json.loads(raw or "{}")
        except ValueError:
            continue
        if not isinstance(params, dict) or params.get("conversation_id") is None:
            continue
        look = ui_kit.Look.from_record(params.get("look"))
        if look is not None:
            looks.append(look)
        if len(looks) == RECENT_LOOKS:
            break
    return looks


def _silent_on_look(*texts: str) -> bool:
    """Whether the user's own words say nothing about the look of a UI (no
    style, colour, font, layout or reference: ui_kit.says_look), read as they
    wrote them and in English (a Bulgarian request is read through
    bg_translate). Only then may the server choose a look unlike the
    account's last ones: the user's words always win."""
    words = "\n".join(t for t in texts if t)
    return not ui_kit.says_look(words) and not ui_kit.says_look(to_english(words)["text"])


def _own_words(msgs) -> str:
    """Everything the user typed in the thread (their messages, not plans)."""
    return "\n".join(m.content or "" for m in msgs if m.role == "user" and m.kind == "text")


def _plan_edits(msgs) -> "list[tuple[str, str]]":
    """Each plan the user sent — one they edited before building or revising
    it, or a description or change built with Plan off — with the planner's
    latest plan before it ("" when there is none). What their version adds is
    theirs; what it kept is the planner's. It is the planner's plan the page
    edits, even after a failed build of an earlier edit: compared with that
    edit, a name the planner wrote, edited out then and kept now, counted as
    the user's."""
    edits, before = [], ""
    for m in msgs:
        if m.kind == "plan":
            if m.role == "user":
                edits.append((m.content or "", before))
            else:
                before = m.content or ""
    return edits


def _image_payload(rows: "list[UploadedImage]") -> "list[dict]":
    return [{"media_type": r.media_type, "data": r.data} for r in rows]


def _with_images_done(db: Session, image_ids: "list[int]", on_finish, on_abort):
    """Wrap a stream's hooks so the turn's screenshots start their deletion
    clock (image_store.IMAGE_TTL_AFTER_USE) when the generation ends —
    delivered, failed or cancelled."""
    if not image_ids:
        return on_finish, on_abort

    def mark(gen_id):
        try:
            image_store.mark_used(db, image_ids, gen_id)
        except Exception:
            logger.exception("marking screenshots used failed")
            db.rollback()

    def finish(gen, error):
        mark(gen.id if gen is not None else None)
        return on_finish(gen, error) if on_finish else {}

    def abort():
        mark(None)
        if on_abort:
            on_abort()

    return finish, abort


def _open_questions(msgs) -> "Optional[tuple[ChatMessage, dict]]":
    """The Plan step's questions this turn answers: the thread's questions
    message (first_build.py) when no message of the user's came after it."""
    for m in reversed(msgs):
        if m.role == "user":
            return None
        if m.kind == first_build.QUESTIONS_KIND:
            data = first_build.read_questions(m.content)
            return (m, data) if data is not None else None
    return None


def _answered_turn(db: Session, user: User, conv: Conversation, msgs: list,
                   req: ChatSendRequest) -> "tuple[str, Optional[str], Optional[ChatMessage]]":
    """A plan turn that answers the thread's open questions, as (the text the
    plan is made from, how — GuidedGate.outcome — and the questions message);
    the turn's own text and None for any other. The answers are merged into
    the idea (first_build.merge); "Plan anyway" plans the idea as it is (only
    for accounts that bought credits); words typed in the composer while the
    questions were open answer them in the user's own words."""
    text = (req.text or "").strip()
    asked = _open_questions(msgs)
    if asked is None:
        if req.answers is not None or req.skip_questions:
            raise HTTPException(status_code=409, detail={
                "error": "no_questions",
                "message": "These questions were already answered. Nothing was charged.",
            })
        return text, None, None
    message, questions = asked
    if req.skip_questions:
        if not _bought_credits(db, user):
            raise HTTPException(status_code=403, detail={
                "error": "questions_required",
                "message": ("Answer these questions first: they make sure your free credit builds the script you "
                            "have in mind. Nothing was charged."),
            })
        return questions["idea"], "skipped", message
    if req.answers is not None:
        try:
            merged, framework = first_build.merge(questions, req.answers)
        except first_build.AnswerError as e:
            raise HTTPException(status_code=400, detail={"error": "bad_answers", "message": str(e)})
        if framework:
            req.framework = framework
            conv.framework = framework
        return merged, "answered", message
    if len(text) < 3:
        raise HTTPException(status_code=400, detail="Describe your idea in a few words first")
    return first_build.merge_free_text(questions, text), "composer", message


def _close_gate(db: Session, conversation_id: int, message_id: int, outcome: str) -> None:
    """Record how the questions in `message_id` were answered, once."""
    db.query(GuidedGate).filter(GuidedGate.conversation_id == conversation_id, GuidedGate.message_id == message_id,
                                GuidedGate.outcome.is_(None)).update(
        {GuidedGate.outcome: outcome, GuidedGate.answered_at: datetime.utcnow()}, synchronize_session=False)
    logger.info("guided.answered conversation=%s outcome=%s", conversation_id, outcome)


def _plan_gate(msgs, text: str, previous: Optional[str], images: list) -> Optional[str]:
    """Whether a plan turn asks its questions first (first_build.decide): only
    the first plan of a thread — no plan to revise yet, no questions asked in
    it before — and never with screenshots, which show what the words don't.
    first_build.ASK or UNSURE, or None to plan straight away."""
    if previous or images or any(m.kind == first_build.QUESTIONS_KIND for m in msgs):
        return None
    gate = first_build.decide(text)
    return None if gate == first_build.PLAN else gate


async def _chat_questions_sse(db: Session, user_id: int, conv_id: int, generation_id: int, idea: str,
                              framework: str, gate: str, first: bool, plan):
    """SSE body of a first plan that may ask its questions. The question model
    writes them (and, when the heuristic was UNSURE, decides whether they are
    needed); the questions are a message of their own and a done event, and
    the turn ends there. When they are not needed — or the model failed on an
    idea that was only UNSURE — the plan is made at once: `plan()` inserts its
    row and returns its events, streamed by _chat_plan_sse as on any plan
    turn. The question step is a 0-credit chat_plan row on QUESTIONS_MODEL
    (`generation_id`): priced in /admin/costs, never counted as a free plan."""
    spend = track_spend()
    recorded = False
    try:
        answer, error = None, None
        try:
            answer, _ = await write_questions(idea, framework)
        except Exception as e:
            error = e
            logger.warning("guided.questions failed conversation=%s: %s", conv_id, e)
        gen = db.get(Generation, generation_id)
        usage = spend.usage()
        if gen is not None:
            gen.token_usage = json.dumps(usage) if usage else None
            if error is not None:
                gen.failure = _failure_record(error)
            _keep_run(gen, spend, usage)
        ask = gate == first_build.ASK or bool(answer and answer.get("needs_clarification"))
        if answer is None and error is None:
            logger.warning("guided.questions unreadable conversation=%s", conv_id)
        if not ask:
            # Detailed enough after all, or no answer to judge by: plan it.
            if gen is not None:
                gen.output = json.dumps({"step": "questions", "needs_clarification": False})
            db.commit()
            recorded = True
            logger.info("guided.gate conversation=%s gate=%s decision=plan", conv_id, gate)
            plan_gen_id, events = plan()
            async for event in _chat_plan_sse(events, db, user_id, conv_id, plan_gen_id):
                yield event
            return
        questions = first_build.question_set(idea, framework, answer)
        if gen is not None:
            gen.output = json.dumps({"step": "questions", "needs_clarification": True, "questions": questions})
        db.commit()
        msg = chat_store.add_owned_message(db, user_id, conv_id, "assistant", first_build.QUESTIONS_KIND,
                                           json.dumps(questions))
        recorded = True
        if msg is not None:
            db.add(GuidedGate(user_id=user_id, conversation_id=conv_id, generation_id=generation_id,
                              message_id=msg.id, trigger="short" if gate == first_build.ASK else "model",
                              words=first_build.word_count(idea), language=questions.get("language"),
                              fallback=bool(questions.get("fallback")), first_build=first))
            db.commit()
        logger.info("guided.gate conversation=%s gate=%s decision=ask fallback=%s words=%d first_build=%s",
                    conv_id, gate, bool(questions.get("fallback")), first_build.word_count(idea), first)
        done = {"type": "done"}
        if msg is not None:
            done["chat_message"] = chat_store.serialize_message(db, msg, user_id)
        yield _sse(done)
    finally:
        if not recorded:
            # The client left while the questions were being written.
            try:
                db.rollback()
                gen = db.get(Generation, generation_id)
                usage = spend.usage()
                if gen is not None:
                    gen.failure = "cancelled: the client left before the questions were written"
                    if usage:
                        gen.token_usage = json.dumps(usage)
                    _keep_run(gen, spend, usage)
                    db.commit()
                chat_store.add_owned_message(db, user_id, conv_id, "assistant", "error", _PLAN_LEFT_TEXT)
            except Exception:
                logger.exception("plan questions: left note not written")
                db.rollback()
        db.close()


def _chat_plan(db: Session, user: User, conv: Conversation, msgs: list, req: ChatSendRequest,
               adm: "Optional[abuse_guard.Admission]" = None):
    text, answered, asked_msg = _answered_turn(db, user, conv, msgs, req)
    if len(text) < 3:
        raise HTTPException(status_code=400, detail="Describe your idea in a few words first")
    new_images = _turn_images(db, user, req, text)
    hourly = chat_store.plan_hourly_limit()
    if chat_store.plans_used_this_hour(db, user.id) >= hourly:
        raise HTTPException(status_code=429, detail={
            "error": "plan_limit",
            "window": "hour",
            "message": (f"You've made {hourly} free plans in the last hour. Turn Plan off to generate "
                        "straight from your description, or plan again in a little while. "
                        "Nothing was charged."),
            "limit": hourly,
        })
    limit = chat_store.plan_daily_limit()
    if chat_store.plans_used_today(db, user.id) >= limit:
        raise HTTPException(status_code=429, detail={
            "error": "plan_limit",
            "window": "day",
            "message": (f"You've used today's {limit} free plans. Generating and converting "
                        "still work — free plans unlock again within 24 hours."),
            "limit": limit,
        })
    previous = chat_store.latest_plan(msgs)
    # A change typed while the plan is being edited revises the edit, recorded
    # before the change the way _build_spec records an edited plan. Revising
    # the stored plan instead dropped the edit without a word.
    edited = (req.plan or "").strip()
    if not previous or edited == previous.strip():
        edited = ""
    previous = edited or previous
    # No previous plan (first message in the thread, or every earlier plan
    # failed) means there is nothing to revise — the CURRENT message is the
    # idea. When a previous plan exists, anchor the idea on the message right
    # before the FIRST successful plan (chat_store.plan_idea), not the
    # thread's stale first_user_text — otherwise a failed first attempt, or a
    # convert earlier in the thread, gets used as "the idea" instead of what
    # actually produced the plan being revised. The resource type is then
    # classified from the idea plus every revision so far (plan_requests).
    if previous:
        idea = chat_store.plan_idea(msgs) or text
        revision = text
        classify_from = chat_store.plan_requests(msgs) + [text]
    else:
        idea = text
        revision = None
        classify_from = None
    gta6 = conv.platform == platforms.GTA6
    # The questions, the looks and the resource types are the FiveM planner's.
    gate = None if answered or gta6 else _plan_gate(msgs, text, previous, new_images)
    if adm is not None:
        adm.admit("chat:plan", "free")
    new_images = _claim_turn_images(db, user, conv, new_images)
    try:
        _set_title_if_new(conv, text)
        edit_id = chat_store.add_message(db, conv.id, "user", "plan", edited).id if edited else None
        msg = chat_store.add_message(db, conv.id, "user", "text", text)
        image_store.attach(db, new_images, conv.id, msg.id)
    except BaseException:
        _release_turn_images(db, new_images, conv.id)
        raise
    if answered:
        _close_gate(db, conv.id, asked_msg.id, answered)
        db.commit()
    # The planner sees the screenshots of the thread since its last build (the
    # ones just sent included). Plans are free and don't start their deletion
    # clock — the build they lead to does.
    images = image_store.images_for_turn(db, list(msgs) + [msg])
    framework = req.framework
    # A thread's first plan, with no screenshot, from words that say nothing
    # about the look: told the account's last looks, so its UI is another
    # (no previous plan means no build either: every build records its spec).
    recent = (_recent_looks(db, user.id) if not gta6 and not previous and not images
              and _silent_on_look(_own_words(msgs), text) else [])
    input_params = {"conversation_id": conv.id, "framework": framework, "text": text, "images": len(images)}
    if answered:
        input_params["questions"] = answered
    if gta6:
        input_params["platform"] = conv.platform

    def plan() -> "tuple[int, object]":
        # INSERT the chat_plan Generation row now — before streaming starts —
        # so a disconnect mid-stream still leaves a row that counts toward the
        # daily cap (see _chat_plan_sse). A plan is not a generation for the
        # lifetime generations_used counter; _chat_plan_sse only ever UPDATEs
        # this row (or deletes it after an outage).
        gen = Generation(user_id=user.id, type=chat_store.PLAN_GENERATION_TYPE, model=PLAN_MODEL,
                         input_params=json.dumps(input_params), output=None, credits_charged=0,
                         image_count=len(images))
        db.add(gen)
        db.commit()
        db.refresh(gen)
        extra = {"images": _image_payload(images)} if images else {}
        return gen.id, stream_expand_script_prompt(idea, framework, previous_plan=previous, revision=revision,
                                                   classify_from=classify_from, **extra,
                                                   **({"recent_looks": tuple(recent)} if recent else {}),
                                                   **({"platform": conv.platform} if gta6 else {}))

    if gate is not None:
        # The question step's own row, written before it runs like a plan's.
        step = Generation(user_id=user.id, type=chat_store.PLAN_GENERATION_TYPE, model=QUESTIONS_MODEL,
                          input_params=json.dumps({**input_params, "step": "questions", "gate": gate}),
                          output=None, credits_charged=0)
        db.add(step)
        db.commit()
        db.refresh(step)
        first = not _has_delivered_build(db, user.id)
        return _SSEResponse(_chat_questions_sse(db, user.id, conv.id, step.id, text, framework, gate, first, plan))
    gen_id, events = plan()
    return _SSEResponse(_chat_plan_sse(events, db, user.id, conv.id, gen_id, edit_id))


def _build_spec(db: Session, msgs: list, req: ChatSendRequest) -> "tuple[Optional[str], list]":
    """What a build is built from, and the messages that record it (written
    only once the hold is taken, so a refused build leaves the thread as it was).

    - `plan` (Plan on): the plan as the user edited it before building.
    - `text` (Plan off): the first message's description is the spec. Any later
      message is a change to it: the latest spec (a plan, or the description
      an earlier build used) plus the change.
    - neither: the thread's latest plan, as the chat always did."""
    edited = (req.plan or "").strip()
    text = (req.text or "").strip()
    latest = chat_store.latest_plan(msgs)
    if edited:
        record = [] if edited == (latest or "").strip() else [("user", "plan", edited)]
        return edited, record
    if text:
        spec = f"{latest.rstrip()}\n\n{REQUESTED_CHANGE} {text}" if latest else text
        return spec, [("user", "text", text), ("user", "plan", spec)]
    return latest, []


def _plan_words(msgs) -> Optional[str]:
    """The user's words behind a Generate from the planner's plan: the one
    request (an idea, or a change after a build) the planner turned into it.
    The planner does not refuse a 230-feature spec — it wrote it an
    8,321-character plan keeping nearly all of it (2026-10-28) — and a plan's
    own lines are one resource's details (build_size), so its size is read from
    what was asked. None after a revision (the advice is to ask the planner for
    a smaller first version: the revised plan is the user's choice) and for a
    plan the user wrote or edited. (chat_store.plan_words, which
    tools/cut_off_report.py reads too.)"""
    return chat_store.plan_words(msgs)


def _credits_text(n: int) -> str:
    return f"{n} credit{'s' if n != 1 else ''}"


def _offer_text(offer: "build_size.SplitOffer", update: bool, smaller: bool = True) -> str:
    """What a build too big for one generation can be built as, in a sentence.
    `smaller`: a smaller change would fit (not when the script alone is too
    big to write again)."""
    ways = []
    if offer.parts_credits is not None:
        ways.append(f"{'The update' if update else 'It'} can be built in parts, file by file, for "
                    f"{_credits_text(offer.parts_credits)}")
    if offer.core_credits is not None:
        ways.append(f"{'or as' if ways else 'It can be built as'} a core first version for "
                    f"{_credits_text(offer.core_credits)}, with the rest added as changes")
    elif update and smaller:
        ways.append("or ask for a smaller change" if ways else "Ask for a smaller change")
    elif update and not ways:
        ways.append("Start a fresh build from the plan, or use a model that writes more")
    if offer.parts_credits is None and not update:
        ways.append("or ask the planner for a smaller first version (free)")
    return ", ".join(ways) + "."


def _priced(offer: "build_size.SplitOffer", tier: str, images: bool = False,
            first_pro: Optional[int] = None) -> "build_size.SplitOffer":
    """`offer` at the server's live prices: as build_size wrote it until the
    switch to credits v2, then a build in parts at its v2 quote
    (credits_v2.parts_price) and a core first version at one generation's.
    `first_pro`: what the account's free first build costs on Pro — a core
    first version is one."""
    if first_pro and offer.core_credits is not None:
        return _priced(offer, tier, images)._replace(core_credits=first_pro)
    if not credits_v2.live():
        return offer
    return offer._replace(
        parts_credits=(None if offer.parts_credits is None else
                       credits_v2.parts_price(tier, offer.parts_credits, offer.parts_tokens, images)),
        core_credits=None if offer.core_credits is None else credits_v2.build_price(tier, images))


def _offer_fields(offer: "build_size.SplitOffer") -> dict:
    """The offer as the page reads it (lib/sizeWarning.ts). `can_confirm`: a
    build sent again with confirm_large is built in parts."""
    return {
        "offer": {
            "parts": ({"credits": offer.parts_credits, "lines": build_parts.lines_for(offer.parts_tokens)}
                      if offer.parts_credits is not None else None),
            "core": {"credits": offer.core_credits} if offer.core_credits is not None else None,
        },
        "bigger_tier": offer.bigger_tier, "can_confirm": offer.parts_credits is not None,
    }


def _too_large_detail(size: "build_size.SizeCheck", tier: str, update: bool, offer: "build_size.SplitOffer",
                      from_plan: bool = False) -> dict:
    """The 409 a build too big for one generation gets, before any hold
    (build_size.check_turn). It is never run as one (2026-11-30: 17 of 29
    real-user failures were builds cut off at their output budget): the page
    offers it in parts at a price by its size (confirm_large) or as a core
    first version (core), and the larger tier when it fits one generation
    there. `from_plan`: a Generate from the planner's plan, measured by the
    idea it was written from."""
    label = tier_label(tier)
    if update and size.capacity < 1:
        # The script alone is past the room: no smaller change would fit.
        what = (f"This script is too big for one {label} generation to write again, as every update does.")
    elif update:
        what = (f"This change, with the whole script written again as every update does, is more than one {label} "
                f"generation can write.")
    else:
        # What it asks for beyond the things it lists is why so few of them fit.
        asked = [name for name, on in (("an on-screen interface", size.features.nui),
                                       ("a database", size.features.database)) if on]
        with_ = f", with {' and '.join(asked)}" if asked else ""
        what = (f"{'Your idea' if from_plan else 'This'} asks for about {size.units} separate things{with_} — more "
                f"than one {label} generation can write (about {size.capacity}).")
    bigger = (f" {TIERS[offer.bigger_tier]['label']} writes it in one generation."
              if offer.bigger_tier else "")
    return {
        "error": "too_large_to_build",
        "message": f"{what} {_offer_text(offer, update, smaller=size.capacity >= 1)}{bigger} Nothing was charged.",
        "units": size.units, "capacity": size.capacity, "needed_tokens": size.needed,
        "budget_tokens": size.budget, **_offer_fields(offer),
    }


def _build_gate(msgs: list, req: ChatSendRequest) -> str:
    """How this build reaches the size gate (chat_store.GATE_*): recorded in
    its input_params for tools/cut_off_report.py, and the kind of spec a
    cut-off is compared with (build_size.repeats: words with words)."""
    if (req.plan or "").strip():
        return chat_store.GATE_EDITED_PLAN
    if (req.text or "").strip():
        return chat_store.GATE_PLAN_OFF
    return chat_store.plan_gate(msgs) or chat_store.GATE_PLAN_OFF


# The cut-off builds read per build: the newest, a bound on the work per request.
_CUT_OFFS_READ = 50


def _cut_offs(db: Session, user_id: int) -> "list[build_size.CutOff]":
    """This account's builds cut off at their tier's output budget (failure
    "truncated: …"), newest first, in any conversation — what a new build is
    compared with (build_size.repeated_cut_off)."""
    rows = (db.query(Generation.id, Generation.created_at, Generation.model, Generation.tier, Generation.input_params)
            .filter(Generation.user_id == user_id, Generation.type == "script",
                    Generation.output.is_(None), Generation.failure.like("truncated:%"))
            .order_by(Generation.created_at.desc(), Generation.id.desc())
            .limit(_CUT_OFFS_READ).all())
    out = []
    for r in rows:
        params = _json_dict(r.input_params)
        text = params.get("description") if isinstance(params.get("description"), str) else ""
        gate = params.get("gate")
        tier = tier_for_model(with_tier(r.model, r.tier)) or resolve_tier(params.get("model") if isinstance(params.get("model"), str)
                                                       else None)
        out.append(build_size.CutOff(r.id, r.created_at or datetime.min, tier, text,
                                     build_size.requirement_units(text),
                                     None if gate is None else gate == chat_store.GATE_PLAN_OFF,
                                     update=params.get("edit") is True, in_parts=params.get("parts") is True))
    return out


def _ago(delta: timedelta) -> str:
    minutes = int(max(0.0, delta.total_seconds()) // 60)
    if minutes < 1:
        return "less than a minute ago"
    if minutes == 1:
        return "a minute ago"
    if minutes < 120:
        return f"{minutes} minutes ago"
    return f"about {round(minutes / 60)} hours ago"


def _cut_off_detail(cut: "build_size.CutOff", now: datetime, update: bool, offer: "build_size.SplitOffer") -> dict:
    """The 409 a build gets, before any hold, when it asks for about as much as
    a build of the account that was cut off in the last CUT_OFF_HOURS
    (build_size.repeated_cut_off): the same request never runs as one
    generation again, on any tier — it is offered in parts or as a core first
    version (the owner's rule, 2026-11-30; until then a larger tier got one
    more try, and one account sent the same prompt seven times). After a
    build in parts that ran out of room, only the core first version and the
    planner are left."""
    cut_label = tier_label(cut.tier)
    if cut.in_parts:
        what = (f"A request this size was built in parts {_ago(now - cut.at)} and was bigger than its price paid "
                f"for, so it is not built in parts again.")
    else:
        what = (f"A request this size was cut off {_ago(now - cut.at)} on {cut_label}, so it is not run as one "
                f"generation again.")
    return {
        "error": "cut_off_before",
        "message": f"{what} {_offer_text(offer, update)} Nothing was charged.",
        "cut_off_generation_id": cut.generation_id, "cut_off_tier": cut.tier, "in_parts": cut.in_parts,
        "minutes_ago": int(max(0.0, (now - cut.at).total_seconds()) // 60), **_offer_fields(offer),
    }


# What a core first version adds to the spec it is built from, and so to the
# thread's plan: a later change is then an update of a core version, and adds
# what it asks for — not everything the plan lists (2026-11-30).
CORE_NOTE = ("Build scope: the core first version only. Features left out of it are added one at a time by later "
             "changes.")


def _chat_build(db: Session, user: User, conv: Conversation, msgs: list, req: ChatSendRequest, tier: str,
                adm: "Optional[abuse_guard.Admission]" = None, quote: Optional[size_quote.Quote] = None):
    """`quote`: the size quote of a build sent with screenshots (chat_send
    makes it; None for every other build, whose price is the tier's own)."""
    plan, record = _build_spec(db, msgs, req)
    if not plan:
        raise HTTPException(status_code=400, detail="Describe your script first — the plan is what gets built.")
    if len(plan) < 3:
        raise HTTPException(status_code=400, detail="Describe your script in a few words first.")
    gta6 = conv.platform == platforms.GTA6      # its framework is no pick (chat_send)
    # _build_user_prompt lets a framework the plan's text commits to override
    # the dropdown — building would charge for a resource in a framework the
    # user didn't pick. Refuse instead, before any hold.
    plan_fw = None if gta6 else chat_store.plan_framework(plan)
    if plan_fw and plan_fw != req.framework:
        # Whose words name it: a first description, the newest change (which
        # decides, script_preprocess.changed_framework), or the plan itself.
        what = "This plan is written"
        if (req.text or "").strip() and not (req.plan or "").strip():
            if not chat_store.latest_plan(msgs):
                what = "Your description asks"
            elif chat_store.change_framework(plan) == plan_fw:
                what = "Your change asks"
        raise HTTPException(status_code=409, detail={
            "error": "framework_mismatch",
            "message": (f"{what} for {plan_fw}, but {req.framework} is picked. Pick {plan_fw} to build "
                        f"it, or describe it for {req.framework} instead. Nothing was charged."),
            "plan_framework": plan_fw,
        })
    model = tier_model(tier)
    # The account's free first build on Pro (_first_pro_credits) — one
    # generation without screenshots, whose price is their size quote's.
    first_pro = _first_pro_credits(db, user, tier) if quote is None else None
    cost = first_pro or credits_v2.build_price(tier)
    if not req.confirm_large and not credits_v2.live() and quote is None:
        # A build in parts has its own price, known once the size is (below);
        # so has a build sent with screenshots (its size quote, below).
        _check_expected_cost(req, cost, "build")
    if req.image_ids and not any(kind == "text" for _, kind, _ in record):
        # They attach to the user's message; a build of an edited plan has none.
        raise HTTPException(status_code=400, detail={
            "error": "screenshot_needs_text",
            "message": ("Send screenshots with a message — a description or a change — not with an edited plan. "
                        "Nothing was charged."),
        })
    new_images = _turn_images(db, user, req, req.text or "")
    # Credits v2: a build sent with screenshots has its own price — the ones
    # this turn brings, or the ones a plan in the thread was made from.
    shots = credits_v2.live() and bool(new_images or image_store.images_for_turn(db, msgs))
    if credits_v2.live():
        first_pro = None if shots else first_pro
        cost = first_pro or credits_v2.build_price(tier, images=shots)
        if not req.confirm_large:
            _check_expected_cost(req, cost, "build")
    guard_credits = cost
    latest = chat_store.latest_files(db, msgs)
    prior = None if req.fresh else latest
    # Only the user's own words are measured (build_size): the description or
    # change of a Plan-off turn, or the idea a Generate's plan was written from.
    # An update writes the current resource again on top of them — whatever
    # its words, or with none measured — so a script too big to write again in
    # one generation is offered as an update in parts (below). Until
    # 2026-11-30 it was built fresh from the plan as one generation instead:
    # of a script built in parts, which is bigger than one generation by
    # definition, that could only be cut off. A fresh build the user asks for
    # (`fresh`) writes this tier's own version of the plan: only the words count.
    text = (req.text or "").strip()
    edited = (req.plan or "").strip()
    words = None if edited else (text or _plan_words(msgs))
    # A build cut off at its tier's output budget is never charged, but its
    # whole budget is paid (about €2.25 on RPForge 2.0). For CUT_OFF_HOURS
    # after one, a build asking for about as much again — its spec against
    # the cut-off spec, in any conversation — never runs as one generation,
    # on any tier. Admins are exempt, as from the abuse guard.
    gate = _build_gate(msgs, req)
    cut_offs = [] if user.is_admin else _cut_offs(db, user.id)
    now = abuse_guard.utcnow()
    recent = [c for c in cut_offs if now - c.at < timedelta(hours=abuse_config.CUT_OFF_HOURS.value)]
    request = build_size.build_request(plan, words=gate == chat_store.GATE_PLAN_OFF, word_text=words,
                                       update=bool(prior))
    repeat = build_size.repeated_cut_off(request, recent)
    size = None
    existing = edit_budget(prior, model)[0] if prior else 0
    if words or existing:
        size = build_size.check_turn(words or "", tier, existing)
    # A build too big for one generation — by its size, or because one like it
    # was just cut off — is never run as one (2026-11-30). The page gets the
    # offer (409) and sends the build again as the user chose: in parts
    # (confirm_large, at the offer's price) or as a core first version (core).
    # No model is called and nothing is held until then.
    in_parts = core = False
    parts_tokens = 0
    if repeat or (size is not None and not size.fits):
        own = build_size.split_offer(size, tier, admin_metrics.USD_TO_EUR, update=bool(prior), cut_off=repeat)
        if gta6:        # no build in parts for GTA VI yet
            own = own._replace(parts_credits=None, parts_tokens=0)
        offer = _priced(own, tier, shots, first_pro)
        if req.core and offer.core_credits is not None:
            core = True
        elif req.confirm_large and offer.parts_credits is not None:
            # `guard_credits`: the price model_tiers set, which is also the
            # run's spend ceiling (stream_build_in_parts) — not the v2 quote.
            in_parts, cost, guard_credits, parts_tokens = (True, offer.parts_credits, own.parts_credits,
                                                           offer.parts_tokens)
            first_pro = None    # priced by its size
        elif repeat:
            logger.info("chat.build cut_off_before conv=%s tier=%s units=%s cut_off=#%s tier=%s units=%s parts=%s",
                        conv.id, tier, request.units, repeat.generation_id, repeat.tier, repeat.units,
                        offer.parts_credits)
            raise HTTPException(status_code=409, detail=_cut_off_detail(repeat, now, bool(prior), offer))
        else:
            logger.info("chat.build too_large conv=%s tier=%s units=%s needed=%s budget=%s plan=%s parts=%s",
                        conv.id, tier, size.units, size.needed, size.budget, not text, offer.parts_credits)
            raise HTTPException(status_code=409, detail=_too_large_detail(
                size, tier, update=bool(prior), offer=offer, from_plan=not text))
        logger.info("chat.build %s conv=%s tier=%s credits=%s tokens=%s", "in_parts" if in_parts else "core",
                    conv.id, tier, cost, parts_tokens)
    if quote is not None and (in_parts or core):
        quote = None    # their own prices
    if req.confirm_large and quote is None:
        # In parts: the offer's price. Not too big after all (another tier, a
        # changed request): one generation at the tier's own — or, sent with
        # screenshots, at its size quote (below; the flag skips nothing there).
        _check_expected_cost(req, cost, "build")
    if quote is not None:
        # One generation sent with screenshots: its size quote is its price
        # and its budget. Above the tier's own, it is confirmed first.
        cost = guard_credits = quote.credits
        if quote.over_min and not req.confirm_quote:
            raise HTTPException(status_code=409, detail=_quote_confirm(quote, "build"))
        _check_expected_cost(req, cost, "build")
    if core and CORE_NOTE not in plan:
        plan = f"{plan.rstrip()}\n\n{CORE_NOTE}"
        record = [r for r in record if r[1] != "plan"] + [("user", "plan", plan)]
    _refuse_if_busy(db, conv.id)
    if adm is not None:
        adm.admit("chat:build", "paid")
    new_images = _claim_turn_images(db, user, conv, new_images)
    try:
        trial = _reserve_credits(db, user, cost, tier=tier, offer=credit_holds.FIRST_PRO if first_pro else None)
    except BaseException:
        _release_turn_images(db, new_images, conv.id)
        raise
    # Everything from here to the StreamingResponse being built can still raise
    # (a DB error writing the placeholder, a bug constructing the generator) —
    # that's after the hold was taken but before _sse_response exists to
    # release it on completion, so an exception here must refund by hand.
    pending_id = None
    row = None
    try:
        for role, kind, content in record:
            if kind == "text":
                _set_title_if_new(conv, content)
            message = chat_store.add_message(db, conv.id, role, kind, content)
            if kind == "text" and new_images:
                image_store.attach(db, new_images, conv.id, message.id)
        images = image_store.images_for_turn(db, chat_store.messages_for(db, conv.id))
        # A new UI (not an update, not from a screenshot) from words that say
        # nothing about its look starts from none of the account's last looks;
        # a plan's own Style and Variant lines still decide (ai_generator.kit_use).
        recent = ([] if gta6 or prior or images or not _silent_on_look(_own_words(msgs), text)
                  else _recent_looks(db, user.id))
        pending_id = chat_store.add_pending(db, conv.id, "build").id
        input_params = {"conversation_id": conv.id, "framework": req.framework, "model": tier,
                        "description": plan, "edit": bool(prior),
                        "images": len(images), "gate": gate}
        if in_parts:
            # Written file by file at a price by its size (stream_build_in_parts).
            input_params.update(parts=True, credits=cost, estimate_tokens=parts_tokens)
        if first_pro:
            input_params["offer"] = credit_holds.FIRST_PRO   # why a Pro build charged a Standard one's price
        if gta6:
            input_params["platform"] = conv.platform     # absent = GTA V (FiveM)
        if core:
            input_params["core"] = True  # a core first version of a request too big for one generation
        # Cut off all the same, it is never run as one generation again: its
        # error event carries what the next try can be (the page's buttons).
        # Admins are exempt from that rule, so theirs carries none.
        if_cut_off = {} if user.is_admin else _offer_fields(_priced(build_size.split_offer(
            size, tier, admin_metrics.USD_TO_EUR, update=bool(prior), cut_off=build_size.CutOff(
                0, now, tier, plan, request.units, request.words, update=bool(prior), in_parts=in_parts)), tier, shots,
            first_pro))
        # The build is a job of the server's own (generation_jobs): what it
        # needs to start — and, after a shutdown, to start again — is on record.
        # `guard_credits`: a build in parts' spend ceiling, the price
        # model_tiers set (not the credits v2 quote); `metered_min` (credits
        # v2): a build in parts is charged by what it really used, never under
        # one generation of its tier.
        spec = {"conversation_id": conv.id, "user_id": user.id, "tier": tier, "framework": req.framework,
                "plan": plan, "mode": "parts" if in_parts else "core" if core else "build",
                "update": bool(prior), "cost": cost, "guard_credits": guard_credits, "pending_id": pending_id,
                "hold": _hold_spec(trial), "input_params": input_params, "if_cut_off": if_cut_off,
                "metered_min": (_metered_min("parts", credits_v2.build_price(tier, images=shots))
                                if in_parts else None), **_quote_fields(quote),
                "recent_looks": [look.record() for look in recent],
                **({"platform": conv.platform} if gta6 else {})}
        row = generation_jobs.record(db, user.id, conv.id, "build", spec, pending_id,
                                     hold_id=getattr(trial, "id", None))
        db.commit()
        return _SSEResponse(_run_chat_build(db, spec, adm=adm, job_id=row.id))
    except BaseException:
        _release_chat_hold(db, user, cost, pending_id, trial=trial)
        _release_turn_images(db, new_images, conv.id)
        if row is not None:
            generation_jobs.settle(db, row.id, generation_jobs.FAILED)
            db.commit()
        raise


# ─── Size quotes (2026-12-07) ─────────────────────────────────────────────────
#
# A turn that takes the user's own files — a conversion, a fix, a build sent
# with screenshots — is priced before it runs from the tokens its request
# holds (size_quote.py; the numbers in pricing.py). The request is built as
# the run will send it and counted by Anthropic's count_tokens endpoint (free;
# ai_generator.quote_tokens), on the event loop before the sync _chat_*
# function that holds the credits. A price above the tier's own is shown
# first: the composer asks POST /chat/quote as its input changes and sends the
# turn with `confirm_quote` at that price; a turn sent without it gets the
# same quote as a 409 `quote_confirm`. The run's budget is the quote's
# (pricing.quote_cap_eur) and the estimate goes on the generation's row.
# Credits v2 has its own prices by size and real usage: no size quote there.

def _size_quotes_on() -> bool:
    return not credits_v2.live()


async def _make_quote(flow: str, tier: str, request, **kw) -> size_quote.Quote:
    system, content, exact = await quote_tokens(tier_model(tier), request.system, request.messages)
    return size_quote.make(flow, tier, system, content, admin_metrics.USD_TO_EUR, files=request.files,
                           lines=request.lines, written_share=request.written_share, exact=exact, **kw)


def _cap_usd(spec_or_quote) -> Optional[float]:
    """A quoted run's budget in USD, None for a run without a quote."""
    cap = spec_or_quote.get("cap_eur") if isinstance(spec_or_quote, dict) else getattr(spec_or_quote, "cap_eur", None)
    return cap / admin_metrics.USD_TO_EUR if cap else None


def _quote_fields(quote: Optional[size_quote.Quote]) -> dict:
    """What a job's spec keeps of its quote: the budget and the estimate."""
    return {"cap_eur": quote.cap_eur, "estimate": quote.record()} if quote is not None else {}


def _quote_confirm(quote: size_quote.Quote, what: str, parts: "Optional[list[dict]]" = None) -> dict:
    """The 409 a quoted turn above its tier's own price gets when it was sent
    without `confirm_quote`: the quote, to show and confirm. Credits only."""
    return {
        "error": "quote_confirm",
        "message": (f"This {what} is priced by its size: {size_quote.summary(quote)}. "
                    "Nothing has been charged yet — confirm the price to start"
                    + (", or convert it in parts, each at its own price." if parts else ".")),
        "credits": quote.credits, "quote": quote.public(), "parts": parts or None,
    }


class ConvertReady(NamedTuple):
    """A conversion turn, read before its hold: the code it converts (the
    whole input, or one part of it), the note the model gets, its tier and
    lines, and its size quote (None on credits v2)."""
    code: str
    note: str
    tier: str
    lines: int
    quote: Optional[size_quote.Quote] = None
    part: str = ""
    # A part's files as the resource names them (restore_part_names).
    part_files: "tuple[str, ...]" = ()


async def _convert_ready(code: str, source: str, target: str, note: str, part: str = "") -> ConvertReady:
    names: "tuple[str, ...]" = ()
    if part:
        names = tuple(await run_in_threadpool(convert_part_files, code, part))
        code = await run_in_threadpool(convert_part_code, code, part)
        if not code:
            raise HTTPException(status_code=400, detail={
                "error": "bad_part", "message": "That part is not in this resource. Nothing was charged."})
        note = f"{CONVERT_PART_NOTE.format(part=part)}{' ' + note if note else ''}"
    tier, lines = await run_in_threadpool(_convert_shape, code)
    if not _size_quotes_on():
        return ConvertReady(code, note, tier, lines, None, part, names)
    request = await run_in_threadpool(convert_quote_request, code, source, target, note)
    in_parts = convert_in_parts(lines) and convert_whole_resource(tier)
    quote = await _make_quote("convert", tier, request, steps=request.steps if in_parts else 1)
    return ConvertReady(code, note, tier, lines, quote, part, names)


async def _convert_part_quotes(code: str, source: str, target: str, note: str) -> "list[dict]":
    """Each part of a whole resource with its own quote — "convert in parts",
    offered next to a quote over pricing.QUOTE_PARTS_OVER_CREDITS."""
    names = await run_in_threadpool(convert_part_names, code)
    ready = await asyncio.gather(*(_convert_ready(code, source, target, note, name) for name in names))
    return [{"part": r.part, **r.quote.public()} for r in ready]


def _fix_reason(detected: str, why: str, framework: str) -> str:
    return why if detected == framework else f"picked by the owner; the code looks like {detected}: {why}"


async def _fix_quote(req: ChatSendRequest, tier: str, ready) -> Optional[size_quote.Quote]:
    """A fix's size quote from the request stream_fix_script will send; None
    on credits v2, and for a fix _chat_fix refuses anyway (its tier, its size)."""
    if not _size_quotes_on() or tier not in fix_tier_keys():
        return None
    prepared, detected, why = ready
    request = await run_in_threadpool(
        fix_quote_request, prepared.files, (req.error_text or "").strip(), (req.text or "").strip(), req.framework,
        _fix_reason(detected, why, req.framework), prepared.other_files)
    try:
        return await _make_quote("fix", tier, request, code_bytes=prepared.code_bytes)
    except ValueError:
        return None   # code over the limit: _chat_fix says so


def _screenshot_quote_request(db: Session, user: User, msgs: list, req: ChatSendRequest, tier: str):
    """(the request a build sent with screenshots will send, the output
    tokens the run is estimated to write), or None for a turn that is not one: credits v2,
    no screenshots, or a turn _chat_build refuses (it says why). A turn sent
    with `confirm_large` or `core` is quoted all the same: they are request
    flags, and _chat_build drops the quote only for a build it really runs in
    parts or as a core first version (their own prices) — until 2026-12-09 a
    build that fits skipped its quote with either flag."""
    if not _size_quotes_on():
        return None
    try:
        plan, _ = _build_spec(db, msgs, req)
        if not plan or len(plan) < 3:
            return None
        images = list(image_store.images_for_turn(db, msgs)) + list(_turn_images(db, user, req, req.text or ""))
    except HTTPException:
        return None
    if not images:
        return None
    model = tier_model(tier)
    prior = None if req.fresh else chat_store.latest_files(db, msgs)
    # The current estimate (build_size): the code the user's words ask for —
    # with an interface, which a screenshot always is — as the share of the
    # output it is on this tier (measured with the reasoning and a correction
    # in it, so no correction pass is added on top).
    text, edited = (req.text or "").strip(), (req.plan or "").strip()
    words = None if edited else (text or _plan_words(msgs))
    existing = edit_budget(prior, model)[0] if prior else 0
    size = build_size.check_turn(words or "", tier, existing) if (words or existing) else None
    code_tokens = size.needed if size is not None else build_size.BASE_TOKENS
    if not existing and not (size is not None and size.features.nui):
        code_tokens += build_size.NUI_TOKENS
    run_output = math.ceil(code_tokens / build_size.CODE_OF_OUTPUT[tier])
    return build_quote_request(plan, req.framework, _image_payload(images), model, prior=prior), run_output


def _hold_spec(hold) -> Optional[dict]:
    """A credit hold as a job's spec keeps it (credit_holds.Hold), None for a
    run that holds nothing on record."""
    if not isinstance(hold, Hold):
        return None
    return {"id": hold.id, "cost": hold.cost, "trial": hold.trial, "carry": hold.carry, "fresh": hold.fresh,
            "paid": hold.paid, "unit": hold.unit}


def _spec_hold(spec: dict):
    """The Hold a job's spec carries — what every release path takes as `trial=`."""
    hold = spec.get("hold")
    return Hold(**hold) if isinstance(hold, dict) else False


def _run_chat_build(db: Session, spec: dict, adm: "Optional[abuse_guard.Admission]" = None,
                    job_id: Optional[int] = None, prior_usage: Optional[dict] = None):
    """Start a chat build from its spec — the one _chat_build just wrote, or a
    job's on record that a shutdown interrupted (_resume_orphans): what the
    thread holds decides the rest, as it did the first time. Returns the
    job's events for whoever reads them; the build runs either way."""
    conv_id, user_id, tier, plan = spec["conversation_id"], spec["user_id"], spec["tier"], spec["plan"]
    model, cost, pending_id, framework = tier_model(tier), spec["cost"], spec["pending_id"], spec["framework"]
    # The screenshots sent since the thread's last delivered build: the
    # ones just attached, or the ones a plan was made from. A name the user
    # wrote in the thread — in a message or into a plan — is theirs, not
    # one copied from a screenshot. So is one in the thread's last build
    # (a screenshot of it running shows it again): an update counts the
    # files it re-emits (stream_edit_script); a build that starts over
    # from the plan (`fresh`) gets them here.
    thread = chat_store.messages_for(db, conv_id)
    images = image_store.images_for_turn(db, thread)
    latest = chat_store.latest_files(db, thread)
    prior = latest if spec.get("update") else None
    own_words = _own_words(thread)
    if latest and not prior:
        own_words = f"{own_words}\n{resource_blocks(latest)}"
    extra = {"images": _image_payload(images), "own_words": own_words,
             "plan_edits": _plan_edits(thread)} if images else {}
    mode = spec.get("mode")
    # The account's last looks, as the build was started with (a resumed job
    # picks the same look).
    recent = tuple(look for look in map(ui_kit.Look.from_record, spec.get("recent_looks") or []) if look)
    looks = {"recent_looks": recent} if recent and not prior else {}
    if spec.get("platform"):    # a GTA VI build; one that was started runs even if the flag went off since
        extra["platform"] = spec["platform"]
    if mode == "parts":
        events = stream_build_in_parts(plan, framework, model=model, credits=spec.get("guard_credits") or cost,
                                       files=prior, **extra, **looks)
    else:
        # A quoted build (sent with screenshots) runs under its quote's budget.
        cap = _cap_usd(spec)
        if cap is not None:
            extra = {**extra, "cap_usd": cap}
        if prior:
            events = stream_edit_script(prior, plan, framework, model=model, **extra)
        else:
            events = stream_generate_script(plan, framework, "", model=model, **extra, **looks,
                                            **({"core": True} if mode == "core" else {}))
    if_cut_off = spec.get("if_cut_off") or {}
    run_db = _stream_session(db)
    job = _start_job(conv_id, user_id, job_id)
    job.resumable = job_id is not None
    on_finish, on_abort = _with_images_done(run_db, [i.id for i in images],
                                            _chat_on_finish(run_db, user_id, pending_id, "build"),
                                            _chat_on_abort(run_db, pending_id, job))
    return _sse_response(events, run_db, user_id, "script", spec["input_params"], cost, fallback_model=model,
                         on_finish=on_finish, on_abort=on_abort, trial=_spec_hold(spec), image_count=len(images),
                         admission=adm, job=job, prior_usage=prior_usage, metered_min=spec.get("metered_min"),
                         estimate=spec.get("estimate"),
                         failure_extra=lambda category: if_cut_off if category == "truncated" else {})


def _convert_shape(code: str) -> "tuple[str, int]":
    """(the converter's tier for `code`, its lines of Lua and JavaScript) —
    what its price is made of (model_tiers.convert_credits)."""
    return _convert_tier(code), convert_lines(code)


def _too_large_to_convert(tier: str, lines: int, cost: int, in_parts: bool) -> dict:
    """The 409 a conversion past model_tiers.CONVERT_INCLUDED_LINES gets
    before any hold: its price, for the user to confirm (confirm_large) — the
    page shows it like a build's too_large_to_build offer (lib/sizeWarning.ts)."""
    what = "This resource" if in_parts else "This file"
    how = (" It is converted file by file, so no single step has to write all of it." if in_parts
           else " It is converted in one go, continued where a call stops.")
    if credits_v2.live():
        price = f"Converting it costs up to {cost} credits, charged by what it really uses."
    else:
        price = (f"Converting it costs {cost} credits: {convert_min_credits(tier)} for the first "
                 f"{CONVERT_INCLUDED_LINES} lines and {CONVERT_STEP_CREDITS} for every further "
                 f"{CONVERT_STEP_LINES} lines or part of them.")
    return {
        "error": "too_large_to_convert",
        "message": (f"{what} has {lines:,} lines of Lua and JavaScript, more than the {CONVERT_INCLUDED_LINES} "
                    f"one conversion covers. {price}{how} Nothing has been charged yet."),
        "lines": lines, "credits": cost, "in_parts": in_parts,
        "offer": {"parts": {"credits": cost, "lines": lines}, "core": None},
        "bigger_tier": None, "can_confirm": True,
    }


def _chat_convert(db: Session, user: User, conv: Conversation, req: ChatSendRequest,
                  shape: "Optional[tuple[str, int]]" = None, adm: "Optional[abuse_guard.Admission]" = None,
                  ready: Optional[ConvertReady] = None, parts: "Optional[list[dict]]" = None):
    """A conversion turn. Priced by its size (size_quote.py, 2026-12-07): the
    tokens of the request it sends, never under its tier's own price; a price
    above that is confirmed first (409 quote_confirm, then confirm_quote at
    that price), and over pricing.QUOTE_PARTS_OVER_CREDITS the quote comes
    with the resource's `parts`, each with its own quote, any of which can be
    converted on its own (`part`). Its budget is the quote's. On credits v2
    it keeps that pricing: by its size brackets, confirmed past
    CONVERT_INCLUDED_LINES (409 too_large_to_convert). A whole resource past
    those lines is converted file by file either way. It runs as a job of
    the server's own (generation_jobs) with what it needs on record, so a
    closed tab does not end it and a restart starts it again — until
    2026-12-06 a conversion's code was not kept and a deploy cancelled it
    (#264). `ready`: chat_send's _convert_ready (the code, its shape and its
    quote); `shape`: _convert_shape's answer when the caller has only that."""
    code = (req.code or "").strip()
    source = (req.from_framework or "").strip()
    if not code:
        raise HTTPException(status_code=400, detail="Paste or attach the code to convert.")
    if not source:
        raise HTTPException(status_code=400, detail="Pick the framework the code is written for.")
    if source == req.framework:
        raise HTTPException(status_code=400, detail="Pick a different target framework.")
    note = (req.text or "").strip()
    model_note, quote, part, part_files = note, None, "", ()
    if ready is not None:
        code, model_note, tier, lines, quote, part, part_files = ready
    else:
        tier, lines = shape or _convert_shape(code)
    in_parts = convert_in_parts(lines) and convert_whole_resource(tier)
    if quote is not None:
        # The size quote: the price, and what sizes the run's budget.
        cost = guard_credits = quote.credits
        if quote.over_min and not req.confirm_quote:
            raise HTTPException(status_code=409, detail=_quote_confirm(quote, "conversion", parts))
    else:
        # `guard_credits`: model_tiers' price, which sizes the run's cost cap —
        # real money, whatever the unit the hold is in.
        guard_credits = convert_credits(tier, lines)
        cost = credits_v2.convert_price(tier, len(code), lines)
        if convert_in_parts(lines) and not req.confirm_large:
            raise HTTPException(status_code=409, detail=_too_large_to_convert(tier, lines, cost, in_parts))
    _check_expected_cost(req, cost, "conversion")
    _refuse_if_busy(db, conv.id)
    if adm is not None:
        adm.admit("chat:convert", "paid")
    trial = _reserve_credits(db, user, cost, tier=tier)
    # See _chat_build's matching comment: anything raised between the reserve
    # and the StreamingResponse existing (here, chat_store.add_message included)
    # would otherwise leak the hold, since _sse_response isn't running yet to
    # release it.
    pending_id = None
    row = None
    try:
        label = (f"Convert {source} → {req.framework}" + (f" ({part})" if part else "")
                 + (f": {note}" if note else ""))
        _set_title_if_new(conv, label)
        chat_store.add_message(db, conv.id, "user", "text", label)
        pending_id = chat_store.add_pending(db, conv.id, "convert").id
        input_params = {"conversation_id": conv.id, "from_framework": source, "to_framework": req.framework,
                        "chars": len(code), "lines": lines, "in_parts": in_parts, "note": note,
                        **({"part": part} if part else {})}
        # What the run needs to start — and, after a restart, to start again.
        # The code is on record only while the job runs: settling it clears the spec.
        spec = {"conversation_id": conv.id, "user_id": user.id, "tier": tier, "framework": req.framework,
                "from_framework": source, "code": code, "note": model_note, "in_parts": in_parts, "cost": cost,
                "guard_credits": guard_credits, "pending_id": pending_id, "hold": _hold_spec(trial),
                "input_params": input_params, "metered_min": _metered_min("convert"),
                "part_files": list(part_files), **_quote_fields(quote)}
        row = generation_jobs.record(db, user.id, conv.id, "convert", spec, pending_id,
                                     hold_id=getattr(trial, "id", None))
        db.commit()
        return _SSEResponse(_run_chat_convert(db, spec, adm=adm, job_id=row.id))
    except BaseException:
        _release_chat_hold(db, user, cost, pending_id, trial=trial)
        if row is not None:
            generation_jobs.settle(db, row.id, generation_jobs.FAILED)
            db.commit()
        raise


async def _with_part_names(events, names: "list[str]"):
    """A converted part's stream, its result's files named as the resource
    names them (ai_generator.restore_part_names)."""
    async for kind, payload in events:
        if kind == "done" and isinstance(payload, dict):
            payload = restore_part_names(payload, names)
        yield kind, payload


def _run_chat_convert(db: Session, spec: dict, adm: "Optional[abuse_guard.Admission]" = None,
                      job_id: Optional[int] = None, prior_usage: Optional[dict] = None):
    """Start a chat conversion from its spec — the one _chat_convert just
    wrote, or a job's on record that a restart interrupted (_resume_orphans)."""
    tier, cost, pending_id, user_id = spec["tier"], spec["cost"], spec["pending_id"], spec["user_id"]
    model = tier_model(tier)
    events = stream_convert_script(spec["code"], spec["from_framework"], spec["framework"], model=model,
                                   note=spec.get("note") or "", credits=spec.get("guard_credits"),
                                   in_parts=bool(spec.get("in_parts")), cap_usd=_cap_usd(spec))
    if spec.get("part_files"):
        events = _with_part_names(events, spec["part_files"])
    run_db = _stream_session(db)
    job = _start_job(spec["conversation_id"], user_id, job_id)
    job.resumable = job_id is not None
    return _sse_response(events, run_db, user_id, "convert", spec["input_params"], cost, fallback_model=model,
                         on_finish=_chat_on_finish(run_db, user_id, pending_id, "convert"),
                         on_abort=_chat_on_abort(run_db, pending_id, job), trial=_spec_hold(spec), admission=adm,
                         job=job, prior_usage=prior_usage, metered_min=spec.get("metered_min"),
                         estimate=spec.get("estimate"))


def _fix_refused(status: int, error: str, message: str):
    raise HTTPException(status_code=status, detail={"error": error, "message": f"{message} Nothing was charged."})


def _fix_precheck(req: ChatSendRequest, tier: str) -> str:
    """The refusals of a fix that need no look at its files. Returns the
    console error."""
    if tier not in fix_tier_keys():
        labels = [TIERS[k]["label"] for k in fix_tier_keys()]
        names = f"{', '.join(labels[:-1])} or {labels[-1]}"
        _fix_refused(400, "fix_tier", f"Fix my script runs on {names}.")
    error_text = (req.error_text or "").strip()
    if len(error_text) < FIX_ERROR_MIN_CHARS:
        _fix_refused(400, "fix_error_missing", "Paste the console error first — the red text from your server "
                                               "console or the F8 console.")
    return error_text


def _fix_prepare(req: ChatSendRequest):
    """(prepared files, detected framework, why): the checks of up to 250 KB
    of code, which chat_send runs in a worker thread — on the event loop they
    held every other request up for as long as they took."""
    try:
        prepared = fix_input.prepare_fix_files([f.model_dump() for f in req.files or []], req.other_files or [])
    except fix_input.FixInputError as e:
        if e.code == "escrow":
            raise HTTPException(status_code=e.status, detail={"error": e.code, "message": str(e)})
        _fix_refused(e.status, e.code, str(e))
    detected, why = fix_input.detect_framework(prepared.files)
    return prepared, detected, why


def _chat_fix(db: Session, user: User, conv: Conversation, req: ChatSendRequest, tier: str, ready=None,
              adm: "Optional[abuse_guard.Admission]" = None, quote: Optional[size_quote.Quote] = None):
    """Fix my script: the user's resource (the code files their browser read
    out of the zip, or a paste) and its console error → a minimal fix. Priced by
    the code's size on the tier (model_tiers.fix_credits); everything that can
    be refused is refused before the hold, and a fix that can't be delivered is
    never charged (_sse_response, as for builds). `ready` is _fix_prepare's
    answer when the caller already has it."""
    error_text = _fix_precheck(req, tier)
    prepared, detected, why = ready or _fix_prepare(req)
    # `guard_credits`: model_tiers' price, which also sizes the fix's spend
    # ceiling and its retry (fix_cost_limit_usd) — real money, whatever the unit.
    guard_credits = fix_credits(tier, prepared.code_bytes)
    cost = credits_v2.fix_price(tier, prepared.code_bytes)
    if quote is not None:
        # The size quote (size_quote.py; chat_send made it): the price — never
        # under the bracket's — and the fix's budget. Above the bracket's
        # price it is confirmed first.
        cost = guard_credits = quote.credits
        if quote.over_min and not req.confirm_quote:
            raise HTTPException(status_code=409, detail=_quote_confirm(quote, "fix"))
    _check_expected_cost(req, cost, "fix")
    model = tier_model(tier)
    framework = req.framework
    reason = _fix_reason(detected, why, framework)
    _refuse_if_busy(db, conv.id)
    if adm is not None:
        adm.admit("chat:fix", "paid")
    trial = _reserve_credits(db, user, cost, tier=tier)
    # As in _chat_build: anything raised between the hold and the stream must
    # release the hold by hand.
    pending_id = None
    try:
        note = (req.text or "").strip()
        source = (req.source_name or "").strip() or "pasted code"
        request = {"source": source, "error": error_text, "note": note, "framework": framework,
                   "files": len(prepared.files), "other_files": len(prepared.other_files),
                   "code_bytes": prepared.code_bytes}
        _set_title_if_new(conv, f"Fix: {source}")
        chat_store.add_message(db, conv.id, "user", chat_store.FIX_REQUEST_KIND, json.dumps(request))
        pending_id = chat_store.add_pending(db, conv.id, "fix").id
        # The fixer and its checks see a root-level resource; the result names
        # the files as this request did (the page maps them onto the zip).
        extra = {"name_prefix": prepared.root_prefix} if prepared.root_prefix else {}
        events = stream_fix_script(prepared.files, error_text, note, framework, model=model, tier=tier,
                                   credits=guard_credits, other_files=prepared.other_files, detected_reason=reason,
                                   source_name=source, cap_usd=_cap_usd(quote), **extra)
        input_params = {"conversation_id": conv.id, "framework": framework, "detected_framework": detected,
                        "model": tier, "source_name": source, "code_bytes": prepared.code_bytes,
                        "file_count": len(prepared.files), "other_file_count": len(prepared.other_files),
                        "error": error_text, "note": note}
        run_db = _stream_session(db)
        # A job of the server's own, like a conversion: the user's files are
        # not kept, so a shutdown cancels and refunds it as before.
        job = _start_job(conv.id, user.id)
        return _SSEResponse(
            _sse_response(events, run_db, user.id, "fix", input_params, cost, fallback_model=model,
                          on_finish=_chat_on_finish(run_db, user.id, pending_id, "fix"),
                          on_abort=_chat_on_abort(run_db, pending_id, job), trial=trial, admission=adm, job=job,
                          metered_min=_metered_min("fix"),
                          estimate=quote.record() if quote is not None else None))
    except BaseException:
        _release_chat_hold(db, user, cost, pending_id, trial=trial)
        raise


_BUSY_DETAIL = {
    "error": "busy",
    "message": ("A build is still running in this chat — it will appear here when it "
                "finishes. Nothing was charged."),
}


def _refuse_if_busy(db: Session, conversation_id: int) -> None:
    """The busy check again, right before a paid turn's admission and hold:
    chat_send asks first, then awaits the turn's quote, and another turn in
    the same chat may have started meanwhile — both took a hold until
    2026-12-09 (audit L1). Nothing awaits between this and the hold."""
    if chat_store.running_in(db, conversation_id) is not None:
        raise HTTPException(status_code=409, detail=_BUSY_DETAIL)


def _start_job(key, user_id: int, job_id: Optional[int] = None) -> "generation_jobs.Job":
    """generation_jobs.start for `user_id`'s run, its refusal a 409 `busy`
    (its caller has the hold to give back: every one of them runs inside a
    refunding except)."""
    try:
        return generation_jobs.start(key, job_id, user_id=user_id)
    except generation_jobs.Busy:
        raise HTTPException(status_code=409, detail=_BUSY_DETAIL) from None


def _release_chat_hold(db: Session, user: User, cost: int, pending_id: Optional[int],
                       trial: bool = False) -> None:
    """Undo a build/convert that failed after its hold but before streaming.
    Rolls back first: when the failure was the database itself (a failed flush),
    the session refuses every statement until then — the refund included.
    `trial` returns the hold to the bucket _reserve_credits took it from."""
    db.rollback()
    _refund_credits(db, user, cost, trial=trial)
    if pending_id is not None:
        chat_store.resolve_pending(db, pending_id, "error",
                                   "This could not start, so nothing ran. No credits were charged.")


def _owned_job(db: Session, user: User, conversation_id: int) -> "generation_jobs.Job":
    """The job running in this conversation, in this process — the caller's
    own conversation, or a 404 like every /chat route. No job here: also a
    404 (`not_running`): it ended (the thread has its outcome), or another
    process is running it — the page falls back to re-reading the thread. A
    job of another account under this id (a deleted chat's, whose id SQLite
    gave to this one) is not here either (audit 2026-12-09, L2)."""
    if chat_store.get_owned_conversation(db, user.id, conversation_id) is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    job = generation_jobs.get(conversation_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail={
            "error": "not_running", "message": "Nothing is running in this chat right now."})
    return job


@app.get("/chat/conversations/{conversation_id}/stream", tags=["chat"])
async def chat_stream(conversation_id: int, after: int = Query(0, ge=0),
                      current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Come back to a run in flight (2026-11-30): its events from number
    `after` on — from the start by default — and then the live ones, as the
    response that started it reads them. A reloaded page, another tab or a
    connection that dropped picks the build up where it is; leaving again
    ends nothing. Reading costs nothing and starts nothing."""
    job = _owned_job(db, current_user, conversation_id)
    return _SSEResponse(job.follow(after))


@app.post("/chat/conversations/{conversation_id}/stop", tags=["chat"])
async def chat_stop(conversation_id: int, current_user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """Stop the run in this chat — the only thing that cancels one, now that
    a closed tab does not. Before its code is written it is cancelled and
    refunded, and the thread says so; once it is written (the commit point)
    it finishes on the server and is charged only if delivered: 409
    `already_written`."""
    job = _owned_job(db, current_user, conversation_id)
    if job.stop():
        return {"stopped": True}
    if job.done:
        raise HTTPException(status_code=404, detail={
            "error": "not_running", "message": "Nothing is running in this chat right now."})
    raise HTTPException(status_code=409, detail={
        "error": "already_written",
        "message": ("Its code is already written: the checks finish on the server and it is charged only if it "
                    "is delivered."),
    })


# ── Jobs across a restart (generation_jobs) ──────────────────────────────────

_JOB_GAVE_UP_TEXT = ("This was interrupted by a server restart more than once, so it was stopped. "
                     "No credits were charged — please send it again.")


def _give_job_back(db: Session, row: GenerationJob, text: Optional[str],
                   status: str = generation_jobs.FAILED) -> None:
    """A job that will not be started again: its hold goes back when it is
    still held (one the run already kept or released is left as it is), its
    placeholder — while the thread still has one — says `text`, and its row
    ends as `status` without its spec."""
    user = db.get(User, row.user_id)
    hold = db.get(CreditHold, row.hold_id) if row.hold_id is not None else None
    if user is not None and hold is not None and hold.status == "held":
        # In the unit it was taken in: a credits-v2 hold given back as an
        # old-credit one would be multiplied by the switch's factor.
        _refund_credits(db, user, hold.cost, trial=credit_holds._from_row(hold))
    if text is not None and row.pending_message_id is not None:
        chat_store.resolve_pending(db, row.pending_message_id, "error", text)
    db.query(GenerationJob).filter(GenerationJob.id == row.id).update(
        {"status": status, "finished_at": generation_jobs.utcnow(), "spec": None}, synchronize_session=False)
    db.commit()


def _resume_orphans(db: Session) -> int:
    """Start again every chat build or conversion nobody is running (generation_jobs.orphans):
    interrupted by a shutdown, or left by a process that stopped beating.
    Each is claimed first with one conditional UPDATE, so two processes
    starting together cannot both run it. Returns how many were started."""
    started = 0
    live = {job.id for job in generation_jobs.running()}
    for row in generation_jobs.orphans(db):
        if row.id in live or not generation_jobs.claim(db, row):
            continue
        db.refresh(row)
        spec = generation_jobs.spec_of(row)
        pending = db.get(ChatMessage, row.pending_message_id) if row.pending_message_id is not None else None
        try:
            if pending is None or pending.kind != chat_store.PENDING_KIND or db.get(User, row.user_id) is None:
                # Its outcome is already in the thread (it ended between its
                # save and its row's), or the chat or the account was deleted
                # meanwhile: nothing to start, and a hold nobody settled goes back.
                _give_job_back(db, row, None, generation_jobs.DONE)
                continue
            if spec is None or row.attempts > generation_jobs.MAX_RESUMES:
                logger.warning("job %s is not started again (attempts=%s, spec=%s)", row.id, row.attempts,
                               spec is not None)
                _give_job_back(db, row, _JOB_GAVE_UP_TEXT if spec is not None else chat_store.STALE_PENDING_TEXT)
                continue
            # The placeholder is as old as the first start: keep it from going stale under the new one.
            pending.created_at = datetime.utcnow()
            db.commit()
            logger.info("job %s (conversation %s) starts again, attempt %s", row.id, row.conversation_id,
                        row.attempts + 1)
            run = _run_chat_convert if row.kind == "convert" else _run_chat_build
            run(db, spec, job_id=row.id, prior_usage=_json_dict(row.usage) or None)
            started += 1
        except Exception:
            logger.exception("job %s could not be started again", row.id)
            db.rollback()
            try:
                _give_job_back(db, row, chat_store.STALE_PENDING_TEXT)
            except Exception:
                logger.exception("job %s: its hold was not given back (the sweeper will)", row.id)
                db.rollback()
    return started


async def _job_loop():
    """Say this process's jobs are alive, and take over the ones nobody runs
    (generation_jobs), every HEARTBEAT_SECONDS. Once the process is told to
    stop it only beats: its own jobs are still draining, and an orphan is the
    next process's to start."""
    while True:
        try:
            db = SessionLocal()
            try:
                live = [job.id for job in generation_jobs.running() if job.id is not None]
                generation_jobs.beat(db, live)
                db.commit()
                if not generation_jobs.closing():
                    _resume_orphans(db)
            finally:
                db.close()
        except Exception:
            logger.exception("job loop failed")
        await asyncio.sleep(generation_jobs.HEARTBEAT_SECONDS)


async def _drain_jobs(grace: Optional[float] = None) -> None:
    """A shutdown: let go of whoever still reads a job, then wait for the running jobs — `grace` seconds, DRAIN_SECONDS
    from the moment the process was told to stop — then end the rest. One that
    can be started again is marked interrupted for the next process; the
    others are cancelled and refunded, as a shutdown always did."""
    generation_jobs.release_followers()
    jobs = [job for job in generation_jobs.running() if job.task is not None and not job.task.done()]
    if not jobs:
        return
    if grace is None:
        since = _SHUTDOWN_AT[0] if _SHUTDOWN_AT else time.monotonic()
        grace = max(0.0, generation_jobs.DRAIN_SECONDS - (time.monotonic() - since))
    logger.info("shutdown: waiting up to %.0f s for %s running job(s)", grace, len(jobs))
    _, unfinished = await asyncio.wait([job.task for job in jobs], timeout=grace)
    for job in jobs:
        if job.task in unfinished:
            job.interrupted = True
            job.task.cancel()
    if unfinished:
        await asyncio.wait(unfinished, timeout=10)


# When this process was told to stop (SIGTERM), for _drain_jobs' clock.
_SHUTDOWN_AT: "list[float]" = []


def _note_shutdown_signal() -> None:
    """When SIGTERM arrives: remember the moment (the drain's clock), let go
    of everyone reading a job (generation_jobs.release_followers — or the
    server would wait for them, not for the jobs), then let the server's own
    handler run. Only where signals can be handled (the main thread, as
    uvicorn runs the app); elsewhere the drain counts from when it starts."""
    import signal
    try:
        loop = asyncio.get_running_loop()
        previous = signal.getsignal(signal.SIGTERM)

        def handler(signum, frame):
            if not _SHUTDOWN_AT:
                _SHUTDOWN_AT.append(time.monotonic())
            try:
                loop.call_soon_threadsafe(generation_jobs.release_followers)
            except RuntimeError:  # the loop is already closed
                pass
            if callable(previous):
                previous(signum, frame)
        signal.signal(signal.SIGTERM, handler)
    except (ValueError, OSError, RuntimeError):  # not the main thread, or no loop
        pass


def _chat_input_sizes(req: ChatSendRequest) -> "tuple[dict, tuple]":
    """What a chat turn sends a model, measured for the abuse guard's caps
    (abuse_config.FIELD_CAPS): characters of the trimmed text, Fix's code in
    UTF-8 bytes. A fix over the code cap gets fix_input's own 413, which names
    the biggest files — unless the env lowered the cap under fix_input's."""
    text = len((req.text or "").strip())
    if req.action == "convert":
        return {"convert_code": len((req.code or "").strip()), "note": text}, ()
    if req.action == "fix":
        code = sum(len((f.content or "").encode("utf-8")) for f in req.files or [])
        own = ("fix_code",) if abuse_config.CAP_FIX_CODE_BYTES.value >= fix_input.MAX_CODE_BYTES else ()
        return {"fix_code": code, "fix_error": len((req.error_text or "").strip()), "note": text}, own
    return {"message": text, "plan": len((req.plan or "").strip())}, ()


# ─── Which game a turn is for (GTA VI, 2026-12-25) ────────────────────────────
#
# One build = one platform (platforms.py). GTA VI (SixM) is for admin accounts,
# behind RPFORGE_GTA6=1; for everyone else it does not exist: their requests
# are never read for it, and asking for it gets the answer an unknown platform
# gets. Everything here runs before the size gate, the quote and the hold.

GTA6_FRAMEWORK = "SixM"   # where a GTA V build names its framework


def _available_platforms(user: User):
    """platforms.resolve's `available` for this account."""
    return lambda key: platforms.is_enabled(key) and (key == platforms.GTA5 or bool(user.is_admin))


def _turn_platform(req: ChatSendRequest, user: User, stored: Optional[str] = None,
                   latest_plan: Optional[str] = None) -> str:
    """The platform of this turn: the picked one, else the chat's (`stored`,
    None while it has no message), else GTA V. 400 for one this account can't
    use, 409 when the chat, the attached files or the words are for another."""
    plan = (req.plan or "").strip()
    if plan == (latest_plan or "").strip():
        plan = ""       # the planner's own words, not the user's
    words = "\n".join(filter(None, [(req.text or "").strip(), plan, *(req.answers or {}).values()]))

    def files():        # read only when another platform is on for this account
        if req.action == "fix":
            yield from ({"name": f.name, "content": f.content} for f in req.files or [])
        elif req.action == "convert":
            yield from pasted_files(req.code)
    try:
        return platforms.resolve(req.platform, words, files(), stored=stored, available=_available_platforms(user))
    except platforms.PlatformMismatch as e:
        raise HTTPException(status_code=409, detail={
            "error": "platform_mismatch", "message": str(e), "picked": e.picked, "found": e.found})
    except ValueError:
        raise HTTPException(status_code=400, detail={
            "error": "unknown_platform", "message": "Unknown platform. Nothing was charged."})


def _platform_unsupported(what: str) -> HTTPException:
    return HTTPException(status_code=400, detail={
        "error": "platform_unsupported",
        "message": f"{what} not available for {platforms.label(platforms.GTA6)} yet. Nothing was charged."})


def _built_for_gta6(gen: Generation) -> bool:
    """Whether a generation is a GTA VI (SixM) one: only those name a platform."""
    return _json_dict(gen.input_params).get("platform") == platforms.GTA6


def _refuse_unsupported(req: ChatSendRequest) -> None:
    """What a GTA VI turn can't be yet (docs/handoff/gta6-sixm.md)."""
    if req.action == "convert":
        raise _platform_unsupported("Convert is")
    if req.action == "fix":
        raise _platform_unsupported("Fix my script is")
    if req.image_ids:
        raise _platform_unsupported("Screenshots are")
    if req.confirm_large:
        raise _platform_unsupported("Building in parts is")


@app.post("/chat/conversations/{conversation_id}/message", tags=["chat"])
async def chat_send(conversation_id: int, req: ChatSendRequest,
                    current_user: User = Depends(require_verified), db: Session = Depends(get_db),
                    adm: abuse_guard.Admission = Depends(model_admission)):
    """One chat turn. The client's explicit `action` decides what happens — and
    therefore what it costs: plan (free, daily-capped), build (tier price),
    convert (Standard single-file / Pro whole-resource) or fix (by code
    size, model_tiers.fix_credits). Charging reuses _reserve_credits +
    _sse_response, so failures are never charged."""
    conv = _owned_conversation_or_404(db, current_user, conversation_id)
    if req.action not in ("plan", "build", "convert", "fix"):
        raise HTTPException(status_code=400, detail="action must be 'plan', 'build', 'convert' or 'fix'")
    # Every input over its cap is a 413 before anything else reads it; twice
    # over is a strike (abuse_guard). A revision may be longer than an edit
    # can be (plan_max_tokens): it is built as it is, and an edit of it has to
    # be shortened first.
    sizes, own_413 = _chat_input_sizes(req)
    adm.check_inputs(f"chat:{req.action}", sizes, own_413)
    if req.image_ids and req.action not in ("plan", "build"):
        raise HTTPException(status_code=400, detail={
            "error": "bad_images", "message": "Screenshots go with a Generate message. Nothing was charged."})
    tier = _resolve_tier_or_400(req.model)
    msgs = chat_store.messages_for(db, conv.id)
    platform = _turn_platform(req, current_user, stored=conv.platform if msgs else None,
                              latest_plan=chat_store.latest_plan(msgs))
    if platform == platforms.GTA6:
        _refuse_unsupported(req)
        req.framework = GTA6_FRAMEWORK
    if req.action in ("build", "convert", "fix") and chat_store.running_message(msgs) is not None:
        raise HTTPException(status_code=409, detail=_BUSY_DETAIL)
    conv.platform = platform
    conv.framework = req.framework
    conv.tier = tier
    if req.action == "plan":
        return _chat_plan(db, current_user, conv, msgs, req, adm)
    # A turn that takes the user's own files is priced by its size (Size
    # quotes, above): the quote is made here, where the count can be awaited,
    # and handed to the sync function that checks and holds.
    if req.action == "build":
        quote = None
        counted = _screenshot_quote_request(db, current_user, msgs, req, tier)
        if counted is not None:
            quote = await _make_quote("screenshot", tier, counted[0], run_output=counted[1])
        return _chat_build(db, current_user, conv, msgs, req, tier, adm, quote=quote)
    if req.action == "fix":
        _fix_precheck(req, tier)
        ready = await run_in_threadpool(_fix_prepare, req)
        return _chat_fix(db, current_user, conv, req, tier, ready, adm=adm, quote=await _fix_quote(req, tier, ready))
    code, source, note = (req.code or "").strip(), (req.from_framework or "").strip(), (req.text or "").strip()
    if not code or not source or source == req.framework:
        return _chat_convert(db, current_user, conv, req, adm=adm)   # refused there, in words
    part = (req.part or "").strip()
    ready = await _convert_ready(code, source, req.framework, note, part)
    parts = None
    if (ready.quote is not None and not part and not req.confirm_quote
            and ready.quote.credits > pricing.QUOTE_PARTS_OVER_CREDITS):
        parts = await _convert_part_quotes(code, source, req.framework, note)
    return _chat_convert(db, current_user, conv, req, adm=adm, ready=ready, parts=parts)


@app.post("/chat/quote", tags=["chat"])
async def chat_quote(req: ChatSendRequest, request: Request,
                     current_user: User = Depends(require_verified_quote), db: Session = Depends(get_db)):
    """What a conversion or a fix will cost, before it is sent: its files, its
    lines of Lua, JavaScript and HTML, and its credits (size_quote.py) — never
    a cost. Free: nothing is held and no model runs; the request is only
    counted (Anthropic's count_tokens endpoint). `needs_confirm`: the price is
    above the tier's own, so the turn is sent with `confirm_quote`. A
    conversion quoted over pricing.QUOTE_PARTS_OVER_CREDITS also lists its
    `parts`, each with its own quote. `quote` null: the server is on credits
    v2, which prices these by its own rules (GET /models/tiers)."""
    if req.action not in ("convert", "fix"):
        raise HTTPException(status_code=400, detail="A quote is for a conversion or a fix.")
    sizes, own_413 = _chat_input_sizes(req)
    abuse_guard.Admission(db, request, current_user).check_inputs(f"chat:{req.action}", sizes, own_413)
    tier = _resolve_tier_or_400(req.model)
    if _turn_platform(req, current_user) == platforms.GTA6:
        _refuse_unsupported(req)
    if not _size_quotes_on():
        return {"quote": None, "parts": None}
    if req.action == "fix":
        if tier not in fix_tier_keys():
            raise HTTPException(status_code=400, detail="Fix my script does not run on this model.")
        ready = await run_in_threadpool(_fix_prepare, req)
        quote = await _fix_quote(req, tier, ready)
        return {"quote": quote.public() if quote is not None else None, "parts": None}
    code, source, note = (req.code or "").strip(), (req.from_framework or "").strip(), (req.text or "").strip()
    if not code or not source or source == req.framework:
        raise HTTPException(status_code=400, detail="Attach the code and pick the two frameworks first.")
    ready = await _convert_ready(code, source, req.framework, note, (req.part or "").strip())
    parts = None
    if not ready.part and ready.quote.credits > pricing.QUOTE_PARTS_OVER_CREDITS:
        parts = await _convert_part_quotes(code, source, req.framework, note) or None
    return {"quote": ready.quote.public(), "parts": parts}


# ─── Screenshots (Screenshot → script, 2026-10-08) ───────────────────────────
#
# A screenshot is uploaded on its own as soon as it is picked, cleaned by
# image_upload.process_image (no metadata, ≤ 1568 px, ≤ 3.75 MB once encoded),
# and sent with a plan or build turn by id (ChatSendRequest.image_ids). image_store deletes it within
# 24 hours: unused, 24 h after upload; used, 23 h 30 min after the last
# generation that used it finished.

# Decoding a screenshot takes up to ~130 MB for a moment (image_upload); the
# backend is one process in 512 MB, so uploads decode one at a time — the
# per-user/IP upload limits bound how many wait, not how many run.
IMAGE_PROCESSING_SLOTS = 1
_image_processing = asyncio.Semaphore(IMAGE_PROCESSING_SLOTS)


async def _process_image_upload(data: bytes) -> "image_upload.ProcessedImage":
    async with _image_processing:
        return await run_in_threadpool(image_upload.process_image, data)


@app.post("/uploads/images", tags=["generate"])
async def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(require_verified_upload),
    db: Session = Depends(get_db),
):
    """One PNG, JPEG, WebP or GIF screenshot (a GIF's first frame, stored as a
    PNG), at most 5 MB. Returns its id and size, never its bytes. Uploading is
    free; the build it goes with is priced as usual."""
    data = await file.read(image_upload.MAX_UPLOAD_BYTES + 1)
    cap = abuse_config.CAP_SCREENSHOT_BYTES.value
    if len(data) > cap and cap < image_upload.MAX_UPLOAD_BYTES:
        # The env lowered the cap under image_upload's own (which says it
        # itself): a 413 in the same words. The size is rounded up and the cap
        # down, so a size over the cap never reads as the cap.
        size_tenths, cap_tenths = -(-len(data) * 10 // (1024 * 1024)), cap * 10 // (1024 * 1024)
        raise HTTPException(status_code=413, detail={
            "error": "bad_image", "message": (f"That image is {size_tenths / 10:.1f} MB — a screenshot can "
                                              f"be up to {cap_tenths / 10:.1f} MB.")})
    image_store.purge_expired(db)
    try:
        image = await _process_image_upload(data)
    except image_upload.ImageRejected as e:
        raise HTTPException(status_code=e.status, detail={"error": "bad_image", "message": str(e)})
    image_store.make_room(db, current_user.id)
    row = image_store.create(db, current_user.id, image)
    logger.info("image.upload user=%s id=%s type=%s size=%sx%s from=%sx%s bytes=%s->%s", current_user.id, row.id,
                image.media_type, image.width, image.height, image.original_width, image.original_height,
                len(data), len(image.data))
    return image_store.serialize(row, present=True)


@app.get("/uploads/images/{image_id}", tags=["generate"])
async def get_image(image_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The cleaned screenshot itself, to its owner only, while it is kept."""
    row = image_store.get_owned_live(db, current_user.id, image_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Screenshot not found — they are kept for 24 hours.")
    return Response(content=row.data, media_type=row.media_type, headers={"Cache-Control": "private, no-store"})


@app.delete("/uploads/images/{image_id}", tags=["generate"])
async def delete_image(image_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete one of your screenshots now (removing it from the composer does)."""
    row = (db.query(UploadedImage)
           .filter(UploadedImage.id == image_id, UploadedImage.user_id == current_user.id).first())
    if row is None:
        raise HTTPException(status_code=404, detail="Screenshot not found")
    if row.deleted_at is None:            # every path that drops the bytes stamps deleted_at
        image_store.delete_now(db, row)
    return {"deleted": True}


# ─── User Data ────────────────────────────────────────────────────────────────

@app.get("/user/generations", tags=["user"])
async def get_generations(
    type: Optional[str] = None,
    limit: int = 10,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    limit = max(1, min(limit, 200))
    q = db.query(Generation).filter(Generation.user_id == current_user.id)
    if type:
        types = [t.strip() for t in type.split(",") if t.strip()]
        if types:
            q = q.filter(Generation.type.in_(types))
    else:
        # Free chat_plan messages (one Generation row per planner turn) aren't
        # "generations" to the user — they'd flood the Dashboard history.
        # Only included when explicitly asked for via type=chat_plan. Nor are
        # the UI Preview's edit records: an edit is a version of its script.
        q = q.filter(Generation.type != chat_store.PLAN_GENERATION_TYPE,
                     Generation.type.notin_(ui_versions.UI_GENERATION_TYPES))
    gens = q.order_by(Generation.created_at.desc()).offset(max(0, offset)).limit(limit).all()
    # The files each shows now (UI Preview versions), in one query.
    versions = ui_versions.current_rows(db, gens)
    # The caller's own rating of each, in one query (the history's detail view shows it).
    ratings = feedback_store.feedback_for(db, current_user.id, [g.id for g in gens])
    out = []
    for g in gens:
        output = ui_versions.current_output(db, g, versions)
        if g.type == HANDLING_TYPE and output:
            # A handling tune's row says what it is; its file (up to 300 KB
            # each) is read from GET /handling/tunes/{id} when it is opened.
            output = {k: v for k, v in output.items() if k not in ("file_b64", "raw")}
        item = {
            "id": g.id,
            "type": g.type,
            "input_params": json.loads(g.input_params),
            "output": output,
            "model": g.model,
            "tier": tier_for_model(with_tier(g.model, g.tier)),
            "created_at": g.created_at.isoformat(),
            "feedback": ratings.get(g.id),
        }
        if output and output.get("files"):
            # The folder name the README's `ensure` line and Deploy use.
            item["resource_name"] = resource_name(output.get("title") or "", output["files"])
        out.append(item)
    return out


@app.get("/user/credits", tags=["user"])
async def get_credits(current_user: User = Depends(get_current_user)):
    """Pack credits, the tester-trial bucket and the subscription bucket, kept
    apart (an expired trial or subscription period reads as 0 with no expiry
    date)."""
    return {"credits": current_user.credits or 0, **_trial_balance(current_user), **_sub_balance(current_user)}


@app.get("/limits", tags=["generate"])
async def input_limits():
    """The input caps every model endpoint enforces (abuse_config.limits), so
    the page counts to the same numbers (lib/limits.ts) even after the env
    changed one. Public: the numbers are no secret."""
    return abuse_config.limits()


def _games_offered(authorization: Optional[str], db: Session) -> "list[str]":
    """The games the signed-in account can build for, when there is more than
    GTA V to pick from (_available_platforms); else []. No account is read
    while every other platform is switched off."""
    others = [key for key in platforms.registry()["platforms"] if key != platforms.GTA5 and platforms.is_enabled(key)]
    user_id = optional_user_id(authorization, db) if others else None
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        return []
    available = _available_platforms(user)
    offered = [key for key in others if available(key)]
    return [platforms.GTA5, *offered] if offered else []


@app.get("/models/tiers", tags=["generate"])
async def model_tiers(authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    """Public ScriptForge tier catalog so the frontend renders the model selector
    (labels + credit costs) from one source of truth: the tiers on sale, in the
    order they are shown, never the model behind one. `recommended` marks the
    one the site recommends. `trial` says whether tester-trial credits can pay for it.
    `fix` is the tier's Fix my script price by code size ([{max_bytes,
    credits}], smallest first), or null when the tier has no fix;
    `convert_credits` the least a conversion on it costs (the converter's two
    tiers only). The prices
    are the server's live ones (credits_v2.tier_prices): once it is on credits
    v2 each tier also carries `screenshot_credits` (a build sent with
    screenshots) and `convert` ([{max_chars, credits}], what a conversion on
    that tier is quoted by its size — null for a tier the converter never
    picks); before that the payload is what it always was.

    An account that can build for another game than GTA V also gets
    `platforms`, the games it can pick from (_games_offered); for everyone
    else the key does not exist."""
    prices = credits_v2.tier_prices()
    catalog = {
        key: {"label": t["label"], "recommended": key == RECOMMENDED_TIER, "trial": tier_accepts_trial(key),
              **prices[key]}
        for key, t in TIERS.items()
    }
    games = _games_offered(authorization, db)
    return {**catalog, "platforms": games} if games else catalog


# ─── UI Preview (2026-10-26) ──────────────────────────────────────────────────
#
# A generated resource with a NUI page gets a UI Preview: the page runs in a
# sandboxed frame in the browser (frontend lib/nuiPreview.ts), the events the
# Lua sends come from GET /generations/{id}/ui, and the owner can pick an
# element and have it changed (POST .../ui/edit) or ask for a new design
# (POST .../ui/redesign). Each delivered change is a new version of the
# generation (ui_versions); Undo (POST .../ui/undo) goes back one, free. An
# element edit costs UI_EDIT_CREDITS (none of a generation's first
# UI_EDIT_FREE_PER_GENERATION, 0 today), a new design UI_REDESIGN_CREDITS. Both
# are paid streams (_sse_response): held first, charged only when delivered,
# the commit point the end of the first model call.

# Generations with an element edit or a redesign running (one at a time per
# generation; the version compare-and-swap is what keeps two from both landing).
_UI_JOBS: "set[int]" = set()


class UiElementIn(BaseModel):
    """The element picked in the preview, as the page's picker read it."""
    selector: str = Field(min_length=1, max_length=500)
    tag: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z][A-Za-z0-9-]*$")
    id: Optional[str] = Field(default=None, max_length=64)
    classes: List[Annotated[str, Field(max_length=64)]] = Field(default_factory=list, max_length=20)
    text: str = Field(default="", max_length=300)
    html: str = Field(default="", max_length=2100)
    # The page file it is written in; None when a script built it.
    file: Optional[str] = Field(default=None, max_length=300)

    @field_validator("selector", "text", "html", "file", "id")
    @classmethod
    def _strip_nul(cls, v):
        return v.replace("\x00", "") if isinstance(v, str) else v


class UiPinIn(BaseModel):
    """A pin of Design mode: a picked element and what to change about it
    (empty: the edit's instruction for all of them says)."""
    element: UiElementIn
    instruction: str = Field(default="", max_length=UNCAPPED)  # CAP_UI_INSTRUCTION_CHARS, in the route

    @field_validator("instruction")
    @classmethod
    def _strip_nul(cls, v):
        return v.replace("\x00", "")


class UiEditRequest(BaseModel):
    """One element edit: one `element` and its `instruction`, or Design mode's
    `pins` (each with its own words; `instruction` then for all of them) —
    every pin in one model call, one version and one price."""
    instruction: str = Field(default="", max_length=UNCAPPED)  # CAP_UI_INSTRUCTION_CHARS, in the route
    element: Optional[UiElementIn] = None
    pins: List[UiPinIn] = Field(default_factory=list, max_length=UI_EDIT_MAX_PINS)
    base_version: int = Field(ge=1)
    # The price the button showed (0 for a free edit).
    expected_credits: Optional[int] = Field(default=None, ge=0)

    @field_validator("instruction")
    @classmethod
    def _strip_nul(cls, v):
        return v.replace("\x00", "")

    @model_validator(mode="after")
    def _something_to_change(self):
        if (self.element is None) == (not self.pins):
            raise ValueError("send one element or the pins")
        general = len(self.instruction.strip()) >= 3
        for i, pin in enumerate(self.targets_in(), 1):
            if len(pin.instruction.strip()) < 3 and not general:
                raise ValueError(f"say what to change about element {i}")
        return self

    def words(self) -> "list[str]":
        """Every instruction the edit sends, for the guard's caps."""
        return [self.instruction] + [p.instruction for p in self.pins]

    def targets_in(self) -> "list[UiPinIn]":
        return self.pins or [UiPinIn(element=self.element)]

    def targets(self) -> "list[dict]":
        """ai_generator.ui_edit_targets' shape: [{"element", "instruction"}]."""
        return [{"element": p.element.model_dump(), "instruction": p.instruction.strip()} for p in self.targets_in()]


class UiRedesignRequest(BaseModel):
    note: str = Field(default="", max_length=UNCAPPED)  # CAP_UI_INSTRUCTION_CHARS, in the route
    base_version: int = Field(ge=1)
    expected_credits: Optional[int] = Field(default=None, ge=0)
    # "Try another look": a theme and layout of the UI kit this UI has not had (ui_kit.another_look).
    another_look: bool = False

    @field_validator("note")
    @classmethod
    def _strip_nul(cls, v):
        return v.replace("\x00", "")


class UiUndoRequest(BaseModel):
    version: int = Field(ge=2)              # the version on screen, which Undo leaves


class UiRestoreRequest(BaseModel):
    version: int = Field(ge=1)              # the version on screen
    to: int = Field(ge=1)                   # the version to show instead


def _ui_refused(status: int, error: str, message: str, **extra):
    raise HTTPException(status_code=status, detail={"error": error, "message": message, **extra})


def _ui_generation(db: Session, user: User, generation_id: int) -> "tuple[Generation, dict]":
    """The caller's own generation with a NUI page, and its output as the
    version on screen shows it — else 404, the same for every reason. The
    preview, its edits and new designs know FiveM's NUI only: a GTA VI
    resource's page is refused."""
    gen = db.get(Generation, generation_id)
    if gen is not None and gen.user_id == user.id and _built_for_gta6(gen):
        raise _platform_unsupported("Design mode is")
    out = ui_versions.current_output(db, gen) if gen is not None and gen.user_id == user.id else None
    if not ui_versions.editable(gen, out):
        raise HTTPException(status_code=404, detail="No UI to preview for this generation")
    return gen, out


def _ui_framework(gen: Generation, out: dict) -> str:
    params = _json_dict(gen.input_params)
    return (out.get("to_framework") or out.get("framework") or params.get("to_framework")
            or params.get("framework") or "QBCore")


@app.get("/generations/{generation_id}/ui", tags=["generate"])
async def ui_preview_info(generation_id: int, files: bool = False, current_user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    """What the UI Preview needs beyond the files: the messages the Lua sends,
    each with its role, the screens it can open and what its NUI callbacks
    answer (nui_preview.ui_messages), the page, the folder name
    GetParentResourceName() returns, the versions and what the next edit and
    a new design cost. `files=true` adds the version on screen's files and
    checks (a page whose copy went stale — another tab changed the script —
    asks for them)."""
    gen, out = _ui_generation(db, current_user, generation_id)
    shown = out["files"]
    played = await asyncio.to_thread(nui_preview.ui_messages, shown)
    body = {
        **ui_versions.info(db, gen),
        "events": played["events"],
        "screens": played["screens"],
        "callbacks": played["callbacks"],
        "page": nui_preview.page_name(shown),
        "resource_name": resource_name(out.get("title") or "", shown),
        "busy": gen.id in _UI_JOBS,
        # How New design works on this UI: 'redesign', 'restyle' or None (too large).
        "redesign": ui_redesign_job(_nui_bytes(shown)),
        # A page built on the UI kit can "Try another look" (its look, as the version shows it).
        "look": _look_shown(shown),
    }
    if files:
        body["files"], body["verification"] = shown, out.get("verification")
    return body


def _look_shown(files: "list[dict]") -> Optional[dict]:
    """The look of a kit page for Design mode: its parts and the label the
    page shows; None for a page not built on the kit."""
    look = ui_kit.page_look(files)
    return {**look.record(), "label": look.label()} if look is not None else None


def _used_looks(db: Session, gen: Generation) -> "list[ui_kit.Look]":
    """Every look this generation's UI has had, oldest first: the build's own
    and each Design mode version's (ui_versions)."""
    looks = [ui_kit.page_look((ui_versions.output_of(gen) or {}).get("files"))]
    for row in ui_versions.versions(db, gen.id):
        try:
            looks.append(ui_kit.page_look(json.loads(row.files or "[]")))
        except ValueError:
            continue
    return [look for look in looks if look is not None]


def _nui_bytes(files: "list[dict]") -> int:
    names = set(nui_preview.nui_files(files))
    return sum(len((f.get("content") or "").encode("utf-8")) for f in files if f["name"] in names)


def _ui_stream(db: Session, user: User, gen: Generation, out: dict, job: str, base_version: int,
               expected: Optional[int], run, instruction: str, selector: Optional[str] = None,
               params: Optional[dict] = None, adm: "Optional[abuse_guard.Admission]" = None):
    """Take the price (a free edit, else a hold) and run `run` — a
    stream_ui_edit / stream_ui_redesign generator — as a paid stream. Every
    refusal comes before anything is taken."""
    if gen.id in _UI_JOBS:
        _ui_refused(409, "busy", "An edit of this UI is still running. Wait for it to finish.")
    current = ui_versions.version_of(gen)
    if current != base_version:
        _ui_refused(409, "version_changed", "This script changed since the page loaded it (another tab?). "
                    "Nothing was charged — the page shows the newest version now.", version=current)
    kind = ui_versions.EDIT_TYPE if job == "edit" else ui_versions.REDESIGN_TYPE
    free = job == "edit" and ui_versions.take_free_edit(db, gen.id)
    cost = 0 if free else credits_v2.ui_price(job)
    if not _price_shown(expected, cost):
        if free:
            ui_versions.give_back_free_edit(db, gen.id)
        _ui_refused(409, "price_changed", f"This now costs {cost} credit{'s' if cost != 1 else ''}. "
                    "Nothing was charged.", credits=cost)
    if adm is not None:
        try:
            adm.admit(f"ui:{job}", "free" if free else "paid")
        except BaseException:
            if free:
                ui_versions.give_back_free_edit(db, gen.id)
            raise
    hold = _reserve_credits(db, user, cost, tier=UI_TIER) if cost else False
    _UI_JOBS.add(gen.id)
    try:
        return _ui_stream_start(db, user, gen, out, job, kind, free, cost, hold, base_version, run,
                                instruction, selector, params, adm)
    except Exception:
        # Nothing is running, so nothing would ever release these: the hold
        # stayed taken and the generation "busy" until the next restart.
        logger.exception("ui %s could not start (generation %s)", job, gen.id)
        _UI_JOBS.discard(gen.id)
        db.rollback()
        if free:
            ui_versions.give_back_free_edit(db, gen.id)
        _refund_credits(db, user, cost, trial=hold)
        _ui_refused(500, "not_started", "This could not start, so nothing ran. No credits were charged.")


def _ui_stream_start(db: Session, user: User, gen: Generation, out: dict, job: str, kind: str, free: bool,
                     cost: int, hold, base_version: int, run, instruction: str, selector: Optional[str],
                     params: Optional[dict], adm: "Optional[abuse_guard.Admission]" = None):
    """The part of _ui_stream after the price is taken: the run's own session,
    its hooks and the response."""
    run_db = _stream_session(db)
    gen_id, framework = gen.id, _ui_framework(gen, out)
    state = {"delivered": False, "released": False, "version_id": None, "version": None, "files": None}

    def release():
        """The run ended: the generation is free for the next job, and a free
        edit that wasn't delivered is free again. Once, however it ended."""
        if state["released"]:
            return
        state["released"] = True
        _UI_JOBS.discard(gen_id)
        if free and not state["delivered"]:
            try:
                ui_versions.give_back_free_edit(run_db, gen_id)
            except Exception:
                logger.exception("ui %s: giving back a free edit failed (generation %s)", job, gen_id)
                run_db.rollback()

    async def events():
        try:
            async for step, payload in run:
                if step == "done":
                    parent = run_db.get(Generation, gen_id)
                    row = ui_versions.save_version(
                        run_db, parent, base_version, kind, payload["files"], payload["changes"], instruction,
                        selector, payload.get("verification"), cost, free)
                    if row is None:
                        raise UnusableOutputError("this script changed while the edit ran (another tab?)",
                                                  usage=payload.get("usage"), model=payload.get("model"))
                    state.update(delivered=True, version_id=row.id, version=row.version, files=payload["files"])
                    # The billing record keeps the diffs and the checks, never a second copy of the files.
                    payload = {**{k: v for k, v in payload.items() if k != "files"},
                               "generation_id": gen_id, "version": row.version}
                yield step, payload
        finally:
            release()

    def on_finish(billing, error):
        if billing is None or not state["delivered"]:
            return {}
        ui_versions.link_billing(run_db, state["version_id"], billing.id)
        parent = run_db.get(Generation, gen_id)
        run_db.refresh(parent)
        return {"ui": ui_versions.info(run_db, parent), "files": state["files"], "version": state["version"]}

    input_params = {"generation_id": gen_id, "base_version": base_version, "instruction": instruction,
                    "selector": selector, "framework": framework, "free": free, **(params or {})}
    return _SSEResponse(_sse_response(events(), run_db, user.id, kind, input_params, cost,
                                      fallback_model=ui_model(), on_finish=on_finish, on_abort=release, trial=hold,
                                      admission=adm))


@app.post("/generations/{generation_id}/ui/edit", tags=["generate"])
async def ui_edit_element(generation_id: int, req: UiEditRequest, current_user: User = Depends(require_verified),
                          db: Session = Depends(get_db), adm: abuse_guard.Admission = Depends(model_admission)):
    """Change the picked element — or every pin of Design mode, in one call
    and at one price (SSE, like a chat build). Only the files that make them
    go to the model (nui_preview.relevant_files); the answer is SEARCH/REPLACE
    edits, checked and retried once (ai_generator.stream_ui_edit).
    UI_EDIT_CREDITS, charged only when the new version is delivered."""
    words = [w.strip() for w in req.words()]
    adm.check_inputs("ui:edit", {"ui_instruction": max(len(w) for w in words),
                                 "ui_instructions": sum(len(w) for w in words)})
    gen, out = _ui_generation(db, current_user, generation_id)
    targets = req.targets()
    try:
        nui_preview.relevant_files(out["files"], [t["element"] for t in targets])
    except nui_preview.TooLarge as e:
        _ui_refused(413, "too_large", f"{e}. Nothing was charged.")
    run = stream_ui_edit(out["files"], targets, req.instruction, _ui_framework(gen, out), title=out.get("title") or "")
    return _ui_stream(db, current_user, gen, out, "edit", req.base_version, req.expected_credits, run,
                      _pins_instruction(targets, req.instruction),
                      ", ".join(t["element"]["selector"] for t in targets), adm=adm)


def _pins_instruction(targets: "list[dict]", general: str) -> str:
    """What the version history shows as an edit's instruction: the words of a
    single element, or each pin's numbered, then the ones for all of them."""
    general = general.strip()
    if len(targets) == 1:
        return "\n".join(w for w in (targets[0]["instruction"], general) if w)
    lines = [f"{i}. {t['instruction'] or '(see below)'}" for i, t in enumerate(targets, 1)]
    return "\n".join(lines + ([f"All: {general}"] if general else []))


@app.post("/generations/{generation_id}/ui/redesign", tags=["generate"])
async def ui_redesign(generation_id: int, req: UiRedesignRequest, current_user: User = Depends(require_verified),
                      db: Session = Depends(get_db), adm: abuse_guard.Admission = Depends(model_admission)):
    """A new look for the whole NUI page (SSE), the Lua untouched and the
    page's messages and callbacks kept: up to UI_REDESIGN_MAX_CODE_BYTES every
    NUI file is written out again (ai_generator.stream_ui_redesign); a bigger
    UI, up to UI_RESTYLE_MAX_CODE_BYTES, is restyled with SEARCH/REPLACE edits
    (stream_ui_restyle). UI_REDESIGN_CREDITS either way, charged only when
    delivered."""
    adm.check_inputs("ui:redesign", {"ui_instruction": len(req.note.strip())})
    gen, out = _ui_generation(db, current_user, generation_id)
    files = out["files"]
    size = _nui_bytes(files)
    job = ui_redesign_job(size)
    if job is None:
        _ui_refused(413, "too_large", f"This UI is {size // 1000 + 1} KB of code — a new design can work on at most "
                    f"{UI_RESTYLE_MAX_CODE_BYTES // 1000} KB. Change it element by element instead. "
                    "Nothing was charged.")
    stream = stream_ui_redesign if job == "redesign" else stream_ui_restyle
    instruction, params, look = req.note, {"mode": job}, None
    if req.another_look:
        # "Try another look" (design variety, 2026-12-11): the same paid job,
        # told the theme and layout to write — one this UI has not had, where
        # possible none of the account's last ones. A UI too big to write out
        # again changes its theme and accent only, and its version says so.
        current = ui_kit.page_look(files)
        if current is None:
            _ui_refused(400, "no_kit", "Try another look works on UIs built on RP Forge's UI kit. Use New design "
                        "for this one. Nothing was charged.")
        words = _json_dict(gen.input_params).get("description") or out.get("title") or ""
        look = ui_kit.another_look(current, words, _used_looks(db, gen), _recent_looks(db, current_user.id),
                                   layout=job == "redesign")
        note = req.note.strip()
        instruction = (f"Another look: {look.label()}" + ("" if job == "redesign" else
                       " (colours only: this UI is too big to rearrange)") + (f"\n{note}" if note else ""))
        params = {"mode": job, "another_look": True, "look": look.record()}
    run = stream(files, req.note, _ui_framework(gen, out), title=out.get("title") or "",
                 **({"look": look} if look is not None else {}))
    return _ui_stream(db, current_user, gen, out, "redesign", req.base_version, req.expected_credits, run,
                      instruction, params=params, adm=adm)


@app.post("/generations/{generation_id}/ui/undo", tags=["generate"])
async def ui_undo(generation_id: int, req: UiUndoRequest, current_user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """Go back to the version the one on screen was made from. Free; the
    undone version stays in the history."""
    gen, _out = _ui_generation(db, current_user, generation_id)
    if gen.id in _UI_JOBS:
        _ui_refused(409, "busy", "An edit of this UI is still running. Wait for it to finish.")
    if ui_versions.undo(db, gen, req.version) is None:
        db.refresh(gen)
        _ui_refused(409, "version_changed", "This script changed since the page loaded it (another tab?).",
                    version=ui_versions.version_of(gen))
    return _ui_shown(db, gen)


def _ui_shown(db: Session, gen: Generation) -> dict:
    db.refresh(gen)
    out = ui_versions.current_output(db, gen)
    return {"version": ui_versions.version_of(gen), "files": out["files"], "verification": out.get("verification"),
            "ui": ui_versions.info(db, gen)}


@app.post("/generations/{generation_id}/ui/restore", tags=["generate"])
async def ui_restore(generation_id: int, req: UiRestoreRequest, current_user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """Show any version of the script again (Design mode's version list).
    Free; nothing is deleted, and the next edit starts from the version shown."""
    gen, _out = _ui_generation(db, current_user, generation_id)
    if gen.id in _UI_JOBS:
        _ui_refused(409, "busy", "An edit of this UI is still running. Wait for it to finish.")
    if ui_versions.restore(db, gen, req.version, req.to) is None:
        db.refresh(gen)
        _ui_refused(409, "version_changed", "This script changed since the page loaded it (another tab?), or that "
                    "version doesn't exist.", version=ui_versions.version_of(gen))
    return _ui_shown(db, gen)


# ─── Handling Tuner (2026-11-26) ──────────────────────────────────────────────
#
# /fivem-handling-tuner: the owner uploads a vehicle resource's handling.meta
# and says how one of its vehicles should drive.
#
# POST /handling/check is the free half: public, no account, no model, nothing
# kept. handling_meta.check reads the file (and, when sent, the vehicles.meta
# beside it) and answers with the vehicles it holds and what is wrong with it.
#
# POST /handling/tune is the paid half, a paid stream like a fix: HANDLING_CREDITS
# on Standard, held first, charged only when the tuned file is delivered. The
# model is sent the picked vehicle's values and the form and answers with JSON;
# handling_tune.plan holds that to the field table and handling_meta.apply
# writes it (ai_generator.stream_tune_handling). The file travels as base64
# both ways, so what comes back is the upload byte for byte but for the new
# values. Everything that can be refused is refused before the hold.
#
# The delivered result is the generation's output (type "handling"), tuned file
# included: GET /handling/tunes lists the caller's own, GET /handling/tunes/{id}
# reads one — a tune that finished after its tab closed is found there.

HANDLING_TYPE = admin_metrics.HANDLING_TYPE
# Checks parse up to 1.3 MB of XML in a worker thread; a few at a time is
# plenty, and one that would wait this long for a turn is told to come back.
HANDLING_CHECK_SLOTS = 2
HANDLING_CHECK_WAIT_SECONDS = 15.0
_handling_slots = asyncio.Semaphore(HANDLING_CHECK_SLOTS)
HANDLING_FILE_NAME_MAX_CHARS = 120
_HANDLING_NAME_UNSAFE_RE = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|]')


class HandlingCheckRequest(BaseModel):
    """Both files as base64 of their bytes: a .meta is not always UTF-8, and
    the tuned file must be the upload but for its new values."""
    handling_b64: str = Field(min_length=1, max_length=UNCAPPED)
    vehicles_b64: Optional[str] = Field(default=None, max_length=UNCAPPED)


class HandlingSlidersIn(BaseModel):
    acceleration: Literal["less", "same", "more"] = "same"
    grip: Literal["less", "same", "more"] = "same"
    braking: Literal["less", "same", "more"] = "same"
    stiffness: Literal["less", "same", "more"] = "same"
    ride_height: Literal["less", "same", "more"] = "same"


class HandlingTuneRequest(BaseModel):
    handling_b64: str = Field(min_length=1, max_length=UNCAPPED)   # CAP_HANDLING_META_BYTES, in the route
    file_name: str = Field(default=handling_meta.HANDLING_FILE, max_length=300)
    handling_name: str = Field(min_length=1, max_length=200)
    preset: str = Field(min_length=1, max_length=20)
    sliders: HandlingSlidersIn = Field(default_factory=HandlingSlidersIn)
    drivetrain: Literal["keep", "rwd", "awd", "fwd"] = "keep"
    top_speed: Optional[float] = Field(default=None, gt=0, lt=10_000)
    top_speed_unit: Literal["kmh", "mph"] = "kmh"
    note: str = Field(default="", max_length=UNCAPPED)             # CAP_HANDLING_NOTE_CHARS, in the route
    # The price the button showed.
    expected_credits: Optional[int] = Field(default=None, ge=0)

    @field_validator("note", "file_name", "handling_name")
    @classmethod
    def _strip_nul(cls, v):
        return v.replace("\x00", "")


def _handling_refused(status: int, error: str, message: str, **extra):
    raise HTTPException(status_code=status, detail={"error": error, "message": f"{message} Nothing was charged.",
                                                    **extra})


def _handling_bytes(encoded: str, what: str) -> bytes:
    """The uploaded file's bytes, or a 400: the page sends plain base64."""
    try:
        return base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail={
            "error": "bad_file", "message": f"The {what} did not arrive whole. Choose the file again."})


def _handling_file_name(name: str) -> str:
    """The upload's own name for the download: its last path part, nothing a
    file system or a header would trip on."""
    name = _HANDLING_NAME_UNSAFE_RE.sub("_", (name or "").replace("\\", "/").rsplit("/", 1)[-1]).strip(" .")
    return name[:HANDLING_FILE_NAME_MAX_CHARS] or handling_meta.HANDLING_FILE


@app.post("/handling/check", tags=["handling"])
async def handling_check(req: HandlingCheckRequest, _: None = Depends(limit_handling)):
    """The Handling Tuner's free checks. Works signed out, calls no model and
    stores nothing: XML that does not parse (with its line), duplicate or
    missing handlingName, values that are not numbers or sit outside the range
    stock cars and bikes use, fTractionCurveMin above fTractionCurveMax, and
    — with a vehicles.meta — every handlingId that matches no handlingName."""
    handling = _handling_bytes(req.handling_b64, handling_meta.HANDLING_FILE)
    vehicles = _handling_bytes(req.vehicles_b64, handling_meta.VEHICLES_FILE) if req.vehicles_b64 else None
    try:
        await asyncio.wait_for(_handling_slots.acquire(), HANDLING_CHECK_WAIT_SECONDS)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=503, headers={"Retry-After": "30"}, detail={
            "error": "busy", "message": "The checker is busy right now — try again in a minute."})
    try:
        return await run_in_threadpool(handling_meta.check, handling, vehicles)
    except handling_meta.HandlingInputError as e:
        raise HTTPException(status_code=e.status, detail={"error": e.code, "message": str(e)})
    finally:
        _handling_slots.release()


@app.post("/handling/tune", tags=["handling"])
async def handling_tune_vehicle(req: HandlingTuneRequest, current_user: User = Depends(require_verified),
                                db: Session = Depends(get_db),
                                adm: abuse_guard.Admission = Depends(model_admission)):
    """Retune one vehicle of the uploaded handling.meta (SSE, like a chat
    build): HANDLING_CREDITS on Standard, charged only when the tuned file is
    delivered. The file, the vehicle and the form are checked before anything
    is held; a model answer that cannot be used is asked for once more and
    then fails uncharged."""
    data = _handling_bytes(req.handling_b64, handling_meta.HANDLING_FILE)
    note = req.note.strip()
    adm.check_inputs("handling:tune", {"handling_meta": len(data), "handling_note": len(note)})
    try:
        request = handling_tune.make_request(req.preset, req.sliders.model_dump(), req.drivetrain, note,
                                             req.top_speed, req.top_speed_unit)
    except handling_tune.TuneRequestError as e:
        _handling_refused(400, e.code, str(e))
    try:
        doc = await run_in_threadpool(handling_meta.read, data)
    except handling_meta.HandlingInputError as e:
        _handling_refused(e.status, e.code, str(e))
    if doc.problem is not None:
        _handling_refused(400, "not_readable", f"{doc.problem['message']} Fix the file first.")
    wanted = req.handling_name.strip()
    matches = handling_meta.duplicates(doc, wanted)
    if not matches:
        _handling_refused(404, "no_such_vehicle",
                          f"This handling.meta has no item named {handling_tune.shown_name(wanted)}.")
    item = matches[0]
    why_not = handling_meta.why_not_tunable(doc, item)
    if why_not is not None:
        _handling_refused(400, "not_tunable", f"{handling_tune.shown_name(item.name)} cannot be tuned. {why_not}")
    cost = credits_v2.handling_price(HANDLING_CREDITS)
    if not _price_shown(req.expected_credits, cost):
        _handling_refused(409, "price_changed", f"A tune now costs {cost} credit{'s' if cost != 1 else ''}.",
                          credits=cost)
    adm.admit("handling:tune", "paid")
    hold = _reserve_credits(db, current_user, cost, tier=HANDLING_TIER)
    # As in _chat_fix: anything raised between the hold and the stream must
    # release the hold by hand.
    try:
        file_name = _handling_file_name(req.file_name)
        input_params = {"handling_name": item.name, "vehicle_class": item.klass, "file_name": file_name,
                        "bytes": len(data), "items": len(doc.items), **request.as_dict()}
        run = stream_tune_handling(doc, item, request, file_name=file_name)
        run_db = _stream_session(db)
        return _SSEResponse(_sse_response(run, run_db, current_user.id, HANDLING_TYPE, input_params, cost,
                                          fallback_model=handling_model(), trial=hold, admission=adm))
    except BaseException:
        db.rollback()
        _refund_credits(db, current_user, cost, trial=hold)
        raise


def _handling_row(gen_id: int, created_at: Optional[datetime], params: dict) -> dict:
    preset = params.get("preset")
    return {"id": gen_id, "created_at": created_at.isoformat() if created_at else None,
            "handling_name": params.get("handling_name"), "file_name": params.get("file_name"),
            "preset": preset, "preset_label": handling_tune.PRESETS.get(preset, (preset,))[0]}


@app.get("/handling/tunes", tags=["handling"])
async def handling_tunes(limit: int = Query(10, ge=1, le=50), current_user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    """The caller's delivered tunes, newest first — a row each, never the files."""
    rows = (db.query(Generation.id, Generation.created_at, Generation.input_params)
            .filter(Generation.user_id == current_user.id, Generation.type == HANDLING_TYPE,
                    Generation.output.isnot(None))
            .order_by(Generation.created_at.desc(), Generation.id.desc()).limit(limit).all())
    return [_handling_row(r.id, r.created_at, _json_dict(r.input_params)) for r in rows]


@app.get("/handling/tunes/{generation_id}", tags=["handling"])
async def handling_tune_result(generation_id: int, current_user: User = Depends(get_current_user),
                               db: Session = Depends(get_db)):
    """One delivered tune of the caller's, as its done event carried it: the
    changes, what was held or dropped, and the tuned file. 404 for anyone
    else's, a failed one or another kind of generation — the same answer."""
    gen = db.get(Generation, generation_id)
    if gen is None or gen.user_id != current_user.id or gen.type != HANDLING_TYPE or not gen.output:
        raise HTTPException(status_code=404, detail="No such tune")
    return {**_handling_row(gen.id, gen.created_at, _json_dict(gen.input_params)),
            "credits_charged": gen.credits_charged or 0, "result": _json_dict(gen.output)}


# ─── Deploy to Server ──────────────────────────────────────────────────────
#
# Two separate credentials, never mixed: the web UI (pair/queue/list/revoke) is
# authed by the user JWT via get_current_user; the companion resource
# (pending/files/status) is authed by an opaque per-server deploy token via
# get_deploy_server. A deploy token can only ever touch deployments queued to its
# OWN server by its OWN user. Deploying is FREE — the generation was already paid
# for; nothing here reads or writes credits.

def _deployable_files(gen: Generation, db: Session) -> "Optional[tuple[str, list[dict]]]":
    """Extract (title, [{name, content}]) from a generation, or None if it has no
    deployable files. Only ScriptForge generations carry files; the whitelist of
    what may be written to disk is enforced by the companion, not here. The
    files are the version the UI Preview shows now."""
    if gen is None or not gen.output or _built_for_gta6(gen):   # the companion is a FiveM resource
        return None
    out = ui_versions.current_output(db, gen)
    if out is None:
        return None
    raw_files = out.get("files") or []
    files = [
        {"name": f.get("name"), "content": f.get("content") or ""}
        for f in raw_files
        if f.get("name") and (f.get("content") or "").strip()
    ]
    if not files:
        return None
    title = out.get("title") or json.loads(gen.input_params or "{}").get("description") or "resource"
    return title, files


def _taken_slugs(db: Session, server_id: str, exclude_deployment_id: int, exclude_generation_id: int) -> set:
    """Slugs already resolved for OTHER deployments on this server, so
    unique_resource_name() can dodge them. Only looks at deployments queued BEFORE this
    one (lower id — deployment ids are assigned in creation order): both sides
    of a colliding pair recompute the same base slug from their title, so
    without a deterministic tie-break, whichever one happened to be queried
    first would arbitrarily grab the unsuffixed name. Ordering by id means the
    deployment queued first always keeps the base slug and later ones get
    suffixed — stable regardless of poll/fetch order. Excludes this
    deployment's own row (implied by the id ordering) and any other
    deployment of the SAME generation — a re-deploy ("Deploy again" on the
    same generation/server) should keep reusing its own slug, not grow a
    fresh suffix every time. Excludes `failed` deployments, since those never
    got far enough to write anything under that slug."""
    others = (
        db.query(Deployment)
        .filter(
            Deployment.server_id == server_id,
            Deployment.id < exclude_deployment_id,
            Deployment.generation_id != exclude_generation_id,
            Deployment.status != "failed",
        )
        .all()
    )
    taken = set()
    for other in others:
        gen = db.query(Generation).filter(Generation.id == other.generation_id).first()
        payload = _deployable_files(gen, db) if gen else None
        if payload:
            taken.add(resource_name(*payload))
    return taken


def _serialize_server(s: DeployServer) -> dict:
    return {
        "server_id": s.server_id,
        "name": s.name or s.server_id,
        "last_seen": s.last_seen.isoformat() if s.last_seen else None,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


@app.get("/deploy/companion.zip", tags=["deploy"])
async def deploy_companion_zip(request: Request, _: None = Depends(limit_deploy_companion)):
    """Download the rpforge_deploy companion resource, ready to drop into
    resources/. No auth — the zip carries no secrets, pairing is a separate
    one-time-code step. Per-IP rate-limited since there's no token/user to key
    on. The API URL baked into config.lua is the same public origin used for
    email verification links (APP_BASE_URL) when that's set. If it isn't, we
    fall back to the URL this very request came in on (request.base_url)
    rather than a hardcoded localhost literal — better than nothing in
    production behind a real domain, but still logged as a warning because
    it's a guess: behind a reverse proxy without forwarded-host headers, or
    when the FiveM server installing this zip is on a different
    machine/network than whatever fetched it, that guess can be wrong. Zip
    bytes are cached per URL — the 4 source files never change between
    requests."""
    configured_url = os.getenv("APP_BASE_URL")
    if configured_url:
        public_url = configured_url.rstrip("/")
    else:
        public_url = str(request.base_url).rstrip("/")
        logger.warning(
            "APP_BASE_URL is not set — baking this request's own origin (%s) into the "
            "companion zip's config.lua. Set APP_BASE_URL explicitly if the FiveM server "
            "installing this zip won't be able to reach the backend at that address.",
            public_url,
        )
    data = cached_companion_zip(public_url)
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="rpforge_deploy.zip"'},
    )


@app.post("/deploy/pair", tags=["deploy"])
async def deploy_pair(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Mint a one-time pairing code (shown in the web UI) that a companion
    exchanges for a deploy token via /deploy/exchange."""
    code = create_pair_code(db, current_user.id)
    return {"code": code, "expires_in_minutes": PAIR_CODE_TTL_MINUTES}


@app.post("/deploy/exchange", tags=["deploy"])
async def deploy_exchange(
    req: DeployExchangeRequest,
    _: None = Depends(limit_deploy_exchange),
    db: Session = Depends(get_db),
):
    """Companion exchanges a pairing code + self-generated server_id for a
    long-lived deploy token. The token is returned once and only its hash is
    stored. Re-pairing the same server_id (same owner) rotates its token; a
    server_id already owned by a DIFFERENT user is refused."""
    user_id = consume_pair_code(db, req.code)
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired pairing code")

    token = generate_deploy_token()
    token_hash = hash_deploy_token(token)

    server = db.query(DeployServer).filter(DeployServer.server_id == req.server_id).first()
    if server is not None:
        if server.user_id != user_id:
            # Someone else already registered this server_id — never let a code
            # from user A hijack a server row owned by user B.
            raise HTTPException(status_code=409, detail="server_id already registered to another account")
        server.token_hash = token_hash
        server.name = (req.name or "").strip() or server.name
    else:
        server = DeployServer(
            user_id=user_id,
            server_id=req.server_id,
            token_hash=token_hash,
            name=(req.name or "").strip() or None,
        )
        db.add(server)
    db.commit()
    return {"deploy_token": token, "server_id": req.server_id}


@app.get("/deploy/servers", tags=["deploy"])
async def deploy_servers(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List the caller's paired servers (for the settings UI)."""
    rows = (
        db.query(DeployServer)
        .filter(DeployServer.user_id == current_user.id)
        .order_by(DeployServer.created_at.desc())
        .all()
    )
    return [_serialize_server(s) for s in rows]


@app.delete("/deploy/servers/{server_id}", tags=["deploy"])
async def deploy_revoke(server_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Revoke a paired server: delete the row so its deploy token stops working
    on the next request. Only the owner can revoke. Its deployments still queued
    or installing fail with it: no token can pick them up or report them any
    more, so the web UI would poll them for good, and a companion paired again
    under the same server_id would install what the owner gave up on."""
    server = (
        db.query(DeployServer)
        .filter(DeployServer.server_id == server_id, DeployServer.user_id == current_user.id)
        .first()
    )
    if server is None:
        raise HTTPException(status_code=404, detail="Server not found")
    db.query(Deployment).filter(
        Deployment.server_id == server.server_id,
        Deployment.user_id == current_user.id,
        Deployment.status.in_(("queued", "installing")),
    ).update({
        "status": "failed",
        "error": "The server was revoked before this deployment finished. Pair it again, then deploy again.",
        "updated_at": datetime.utcnow(),
    }, synchronize_session=False)
    db.delete(server)
    db.commit()
    return {"revoked": True, "server_id": server_id}


@app.post("/deploy/queue", tags=["deploy"])
async def deploy_queue(
    req: DeployQueueRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Queue a generation for install on one of the caller's paired servers. The
    caller must own BOTH the generation and the target server. Free — no credits."""
    server = (
        db.query(DeployServer)
        .filter(DeployServer.server_id == req.server_id, DeployServer.user_id == current_user.id)
        .first()
    )
    if server is None:
        raise HTTPException(status_code=404, detail="Paired server not found")

    gen = (
        db.query(Generation)
        .filter(Generation.id == req.generation_id, Generation.user_id == current_user.id)
        .first()
    )
    if gen is None:
        raise HTTPException(status_code=404, detail="Generation not found")
    if _built_for_gta6(gen):
        raise _platform_unsupported("Deploy is")
    if _deployable_files(gen, db) is None:
        raise HTTPException(status_code=400, detail="This generation has no deployable files")

    # Collapse a double-click: reuse an in-flight deployment for the same target.
    existing = (
        db.query(Deployment)
        .filter(
            Deployment.server_id == req.server_id,
            Deployment.generation_id == req.generation_id,
            Deployment.status.in_(("queued", "installing")),
        )
        .first()
    )
    if existing is not None:
        return {"deployment_id": existing.id, "status": existing.status}

    dep = Deployment(
        user_id=current_user.id,
        server_id=req.server_id,
        generation_id=req.generation_id,
        status="queued",
    )
    db.add(dep)
    db.commit()
    db.refresh(dep)
    return {"deployment_id": dep.id, "status": dep.status}


@app.get("/deploy/status/{deployment_id}", tags=["deploy"])
async def deploy_status_get(
    deployment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Poll a deployment's status from the web UI (queued/installing/installed/
    action_required/failed + error — for action_required, `error` holds the
    manual step the operator still needs to take). Owner-only."""
    dep = (
        db.query(Deployment)
        .filter(Deployment.id == deployment_id, Deployment.user_id == current_user.id)
        .first()
    )
    if dep is None:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return {
        "deployment_id": dep.id,
        "server_id": dep.server_id,
        "generation_id": dep.generation_id,
        "status": dep.status,
        "error": dep.error or "",
        "updated_at": dep.updated_at.isoformat() if dep.updated_at else None,
    }


# ── Companion-authenticated endpoints (deploy token, not user JWT) ──

@app.get("/deploy/pending", tags=["deploy"])
async def deploy_pending(
    server_id: Optional[str] = None,
    server: DeployServer = Depends(_deploy_rate_limit),
    db: Session = Depends(get_db),
):
    """Companion polls this for queued deployments. The deploy token identifies
    the server; the optional server_id query param is cross-checked against it as
    defense in depth. Doubles as the liveness ping (updates last_seen)."""
    if server_id is not None and server_id != server.server_id:
        raise HTTPException(status_code=403, detail="server_id does not match this deploy token")
    server.last_seen = datetime.utcnow()
    db.commit()

    deps = (
        db.query(Deployment)
        .filter(Deployment.server_id == server.server_id, Deployment.user_id == server.user_id,
                Deployment.status == "queued")
        .order_by(Deployment.created_at.asc())
        .all()
    )
    out = []
    for d in deps:
        gen = db.query(Generation).filter(Generation.id == d.generation_id).first()
        payload = _deployable_files(gen, db) if gen else None
        if payload is None:
            continue
        title, files = payload
        taken = _taken_slugs(db, server.server_id, d.id, d.generation_id)
        out.append({
            "deployment_id": d.id,
            "generation_id": d.generation_id,
            "resource": unique_resource_name(resource_name(title, files), taken),
            "title": title,
        })
    return {"server_id": server.server_id, "pending": out}


@app.get("/deploy/files/{deployment_id}", tags=["deploy"])
async def deploy_files(
    deployment_id: int,
    server: DeployServer = Depends(_deploy_rate_limit),
    db: Session = Depends(get_db),
):
    """Return a queued deployment's files to the companion and mark it
    installing. The deployment must belong to THIS token's server and its owner —
    a token can never read files for a deployment queued to a different server,
    nor one a previous owner of this server_id left behind."""
    dep = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if dep is None or dep.server_id != server.server_id or dep.user_id != server.user_id:
        raise HTTPException(status_code=404, detail="Deployment not found")

    gen = db.query(Generation).filter(Generation.id == dep.generation_id).first()
    payload = _deployable_files(gen, db) if gen else None
    if payload is None:
        raise HTTPException(status_code=410, detail="Generation is no longer deployable")
    title, files = payload

    if dep.status == "queued":
        dep.status = "installing"
        dep.updated_at = datetime.utcnow()
        db.commit()

    taken = _taken_slugs(db, dep.server_id, dep.id, dep.generation_id)
    return {
        "deployment_id": dep.id,
        "resource": unique_resource_name(resource_name(title, files), taken),
        "files": files,
    }


@app.post("/deploy/status/{deployment_id}", tags=["deploy"])
async def deploy_status_report(
    deployment_id: int,
    req: DeployStatusRequest,
    server: DeployServer = Depends(_deploy_rate_limit),
    db: Session = Depends(get_db),
):
    """Companion reports the install outcome. Only installed|action_required|failed
    are accepted, and only for a deployment owned by this token's server."""
    if req.status not in ("installed", "action_required", "failed"):
        raise HTTPException(status_code=400, detail="status must be 'installed', 'action_required', or 'failed'")
    dep = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if dep is None or dep.server_id != server.server_id or dep.user_id != server.user_id:
        raise HTTPException(status_code=404, detail="Deployment not found")
    dep.status = req.status
    dep.error = (req.error or "").strip()[:4000] if req.status in ("failed", "action_required") else ""
    dep.updated_at = datetime.utcnow()
    db.commit()
    return {"deployment_id": dep.id, "status": dep.status}


# ─── Credits / Stripe ─────────────────────────────────────────────────────────

@app.get("/credits/packs", tags=["credits"])
async def credit_packs():
    """Public pack catalog so the frontend renders prices from one source of truth.
    `amount_cents` is what checkout charges right now (launch or regular — the
    server decides); `promo.ends_at` drives the page's display-only countdown.
    `subscription` carries every monthly plan size already priced, and `tiers`
    what a generation costs on every tier on sale, so the page can say how many
    generations a pack or a plan buys without a number of its own (and, on the
    converter's two tiers, `convert_credits`: the least a conversion costs).

    Credits v2: with CREDITS_V2_ENABLED the payload also carries a `credits_v2`
    block (status scheduled | live, starts_at). Once the server has switched,
    the catalog is pricing.v2_catalog — `packs` (Starter), `plans` (Basic, Pro,
    Max), the credit's value — plus `actions`, what common actions cost
    (credits_v2.actions_table), and `tiers` at the live prices; the keys of the
    old catalog (starter, builder, subscription, promo …) are gone, which is
    how an old page knows not to quote it."""
    prices = credits_v2.tier_prices()
    catalog = {**pricing_catalog(), "tiers": {
        key: {"label": t["label"], "recommended": key == RECOMMENDED_TIER,
              **{k: prices[key][k] for k in ("credits", "convert_credits") if k in prices[key]}}
        for key, t in TIERS.items()}}
    if credits_v2.live():
        catalog["actions"] = credits_v2.actions_table()
        catalog["legacy_plans_until"] = pricing.CREDITS_V2_LEGACY_PLANS_UNTIL.isoformat().replace("+00:00", "Z")
    return catalog


@app.get("/credits/prices", tags=["credits"])
async def credit_prices():
    """What the actions outside the model tiers cost right now — the Handling
    Tuner and Design mode's two jobs — for the pages that show a price before
    a click, and whether the server is on usage-based credits (`credits_v2`):
    only then do pages say "This will use ~N credits (balance: M)" and, for the
    actions in `metered`, that the charge follows what the run really used and
    is never above the price shown. Public: prices are no secret."""
    live = credits_v2.live()
    out = {"credits_v2": live,
           "handling": credits_v2.handling_price(HANDLING_CREDITS),
           "ui_edit": credits_v2.ui_price("edit"),
           "ui_redesign": credits_v2.ui_price("redesign"),
           "metered": list(pricing.CREDITS_V2_METERED) if live else []}
    if live:
        # What the site's copy and checkout need once switched: the Terms a
        # checkout agrees to, when the switch was, how long plans from before
        # keep their terms, and what a new account gets.
        iso = lambda at: at.isoformat().replace("+00:00", "Z")
        out.update(terms_version=_terms_version(), starts_at=iso(pricing.CREDITS_V2_STARTS_AT),
                   legacy_plans_until=iso(pricing.CREDITS_V2_LEGACY_PLANS_UNTIL),
                   signup_credits=_signup_credits(), standard_build=credits_v2.build_price("standard"))
    return out


@app.get("/credits/launch-bonus", tags=["credits"])
async def launch_bonus_status(db: Session = Depends(get_db)):
    """Public status of the launch promo so the pricing page can show
    'first N customers get +M bonus credits — X left' while slots remain, and
    hide it once they're gone. `remaining` is the global count of unused slots."""
    used = db.query(LaunchBonus).count()
    remaining = max(0, LAUNCH_BONUS_LIMIT - used)
    return {
        "active": remaining > 0 and LAUNCH_BONUS_CREDITS > 0,
        "remaining": remaining,
        "bonus_credits": _launch_bonus_credits(),
        "limit": LAUNCH_BONUS_LIMIT,
    }


@app.get("/credits/purchase-status", tags=["credits"])
async def purchase_status(
    session_id: str = Query(..., min_length=1, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The caller's own checkout after Stripe sends them back (`session_id` is
    Stripe's {CHECKOUT_SESSION_ID}), so the pricing page can say what it granted —
    including a launch bonus — only to the buyer who got it. 404 for anyone else's."""
    purchase = db.query(Purchase).filter(
        Purchase.stripe_session_id == session_id, Purchase.user_id == current_user.id,
    ).first()
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    # In the server's current credits: a purchase from before credits v2 reads
    # as what it is worth now (credits_v2.to_live).
    unit = purchase.credit_unit
    return {
        "granted": purchase.granted_at is not None,
        "credits": credits_v2.to_live(purchase.credits_purchased, unit),
        "bonus_credits": credits_v2.to_live(purchase.bonus_credits, unit),
        "promo": purchase.promo,
        "promo_bonus_credits": credits_v2.to_live(purchase.promo_bonus_credits, unit),
        # What was charged, for the page's Meta Pixel Purchase event (the
        # server's Conversions API event sends the same value).
        "amount": purchase.amount_paid if purchase.amount_paid is not None else purchase.amount,
        "currency": purchase.paid_currency or purchase.currency,
    }


def _is_frontend_url(url: str) -> bool:
    """A checkout return address on our own frontend: http(s), no user:password
    part, and an origin the CORS allowlist (or APP_FRONTEND_URL) names — never
    a link that sends a paying customer somewhere else."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.netloc or "@" in parts.netloc:
        return False
    origin = f"{parts.scheme}://{parts.netloc}".lower()
    frontend = os.getenv("APP_FRONTEND_URL")
    return _origin_allowed(origin) or (bool(frontend) and _origin_of(frontend) == origin)


def _meta_context(req, request: Request) -> Optional[dict]:
    """What a checkout keeps for Meta's Conversions API: None without the
    buyer's consent or while the server events are off (meta_tracking)."""
    return meta_tracking.checkout_context(
        req.marketing_consent, fbp=req.fbp, fbc=req.fbc, page_url=req.page_url,
        ip=client_ip(request), user_agent=request.headers.get("user-agent"), allowed_url=_is_frontend_url)


@app.post("/credits/purchase", tags=["credits"])
async def credits_purchase(
    req: PurchaseRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not req.terms_accepted:
        raise HTTPException(status_code=400, detail="Accept the Terms of Service and Refund Policy before checkout.")
    if req.terms_version != _terms_version() or req.refund_policy_version != REFUND_POLICY_VERSION:
        raise HTTPException(status_code=409, detail="The policies have changed. Reload this page and review them again.")
    pack = pricing.packs_on_sale().get(req.pack)   # under credits v2: Starter only
    if not pack:
        raise HTTPException(status_code=400, detail="Unknown credit pack.")
    if not (_is_frontend_url(req.success_url) and _is_frontend_url(req.cancel_url)):
        raise HTTPException(status_code=400, detail="Checkout can only return to the RP Forge site.")
    # The server decides launch vs regular. A page loaded before the deadline and
    # submitted after it sends the stale launch amount and gets a 409 here.
    amount = current_price_cents(req.pack)
    # The pack promo (Black Friday bonus credits) is decided here too, on the
    # server's clock: the page sends the bonus it showed and a stale one is
    # the same 409 as a stale price.
    bonus = pricing.pack_bonus_credits(req.pack)
    promo = pricing.pack_promo_id(req.pack)
    if (req.amount != amount or req.currency != CURRENCY or req.credits != pack["credits"]
            or req.bonus_credits != bonus):
        raise HTTPException(status_code=409, detail="The package has changed. Reload this page and review your purchase.")
    # Purchase.amount is the locked price: the checkout session charges it and
    # the webhook verifies against it, even if the promo ends before payment.
    # promo / promo_bonus_credits lock the bonus the same way.
    purchase = Purchase(
        id=secrets.token_hex(16), user_id=current_user.id, pack=req.pack,
        credits_purchased=pack["credits"], amount=amount, currency=CURRENCY,
        promo=promo, promo_bonus_credits=bonus, credit_unit=credits_v2.unit(),
        terms_accepted=True, terms_version=_terms_version(),
        refund_policy_version=REFUND_POLICY_VERSION, consent_text=CONSENT_TEXT,
        accepted_at=datetime.utcnow(),
    )
    db.add(purchase)
    db.commit()  # Preserve consent even if Stripe times out or the client disconnects.
    try:
        session = await create_credit_checkout(
            pack=req.pack, amount_cents=amount, user_email=current_user.email, user_id=current_user.id,
            success_url=req.success_url, cancel_url=req.cancel_url, purchase_id=purchase.id,
            bonus_credits=bonus, promo=promo, credit_unit=purchase.credit_unit,
            extra_metadata=meta_tracking.stripe_metadata(req.marketing_consent),
        )
        # Only attach the session: a fast webhook may already have fulfilled it.
        purchase.stripe_session_id = session["id"]
        db.commit()
        # Meta tracking's waiting row, with consent only; never raises.
        meta_tracking.record_checkout(db, session_id=session["id"], user_id=current_user.id, kind="pack",
                                      context=_meta_context(req, request))
        return {"checkout_url": session["url"]}
    except Exception:
        db.rollback()
        logger.exception("stripe checkout creation failed for purchase %s", purchase.id)
        raise HTTPException(status_code=500, detail="Could not start checkout. Please try again.")


def _launch_bonus_credits() -> int:
    """The new-buyer bonus in the server's current credits: LAUNCH_BONUS_CREDITS
    Standard builds (credits_v2.old_credit — as they are until the switch)."""
    return LAUNCH_BONUS_CREDITS * credits_v2.old_credit()


def _maybe_launch_bonus(db: Session, user: User, event_id: Optional[str],
                        purchase_id: Optional[str] = None) -> int:
    """New-buyer bonus for this payment (0 if it doesn't apply): LAUNCH_BONUS_CREDITS
    for each of the first LAUNCH_BONUS_LIMIT paying customers, on their first
    successful payment — a pack or a subscription month. Once per user (the
    unique launch_bonuses.user_id), and a customer who had paid before
    (`purchase_id` is the payment being granted now) isn't a new buyer.

    The slot is taken by one INSERT … SELECT that only inserts while fewer than
    LAUNCH_BONUS_LIMIT rows exist and numbers its row max(slot) + 1. slot is
    unique, so two webhooks racing for the last slot on Postgres can't both
    land: the loser's savepoint rolls back, it counts again and finds none
    left. (SQLite serialises the whole grant on its write lock anyway.)

    Nothing is committed here: the caller commits the bonus row in the same
    transaction as the payment's credits and its StripeEvent, and adds the
    returned credits to `credits` (they never expire)."""
    if LAUNCH_BONUS_CREDITS <= 0 or LAUNCH_BONUS_LIMIT <= 0:
        return 0
    if db.query(LaunchBonus.id).filter(LaunchBonus.user_id == user.id).first():
        return 0
    earlier = (db.query(Purchase.id)
               .filter(Purchase.user_id == user.id, Purchase.id != (purchase_id or ""),
                       or_(Purchase.granted_at.isnot(None), Purchase.payment_status == "paid"))
               .first())
    if earlier:
        return 0
    amount = _launch_bonus_credits()
    for _attempt in range(3):
        try:
            with db.begin_nested():
                taken = db.execute(text(
                    "INSERT INTO launch_bonuses (user_id, credits, stripe_event_id, slot, created_at, unit) "
                    "SELECT :user_id, :credits, :event_id, COALESCE(MAX(slot), 0) + 1, :now, :unit "
                    "FROM launch_bonuses HAVING COUNT(*) < :limit"),
                    {"user_id": user.id, "credits": amount, "event_id": event_id, "unit": credits_v2.unit(),
                     "now": datetime.utcnow(), "limit": LAUNCH_BONUS_LIMIT}).rowcount
            return amount if taken else 0
        except IntegrityError:
            # Another payment took that slot number (or this user's row) first.
            if db.query(LaunchBonus.id).filter(LaunchBonus.user_id == user.id).first():
                return 0
    return 0


def _apply_credit_purchase(db: Session, event: dict) -> bool:
    """Atomically record a paid session and grant it once, including its bonus.

    Keep the existing event guard; also deduplicate by session because different
    events can refer to the same payment. User row locks serialize purchases on
    Postgres; unique constraints plus rollback protect racing SQLite deliveries.
    """
    if event.get("type") not in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        return False
    event_id = event.get("id")
    session_obj = event.get("data", {}).get("object", {})
    session_id = session_obj.get("id")
    if not event_id or not session_id or session_obj.get("payment_status") != "paid":
        return False
    if session_obj.get("mode") != "payment":
        return False
    if db.query(StripeEvent).filter_by(id=event_id).first():
        return False
    meta = session_obj.get("metadata") or {}
    try:
        user_id = int(meta.get("user_id", ""))
        credits = int(meta.get("credits", ""))
        # The pack promo's bonus, as the checkout wrote it (0 / absent before
        # Black Friday): what the buyer was shown, granted whatever the promo's
        # state is when the payment lands.
        promo_bonus = int(meta.get("bonus_credits") or 0)
    except (TypeError, ValueError):
        return False
    if credits <= 0 or promo_bonus < 0:
        return False
    promo = meta.get("promo") or None

    user = db.query(User).filter_by(id=user_id).with_for_update().first()
    if not user:
        # The account was deleted while its checkout was open, and the checkout
        # was paid: nobody can receive these credits. Said out loud, as a
        # plan's invoice for a deleted account is, so the payment is refunded
        # by hand — until 2026-11-18 this returned False and nothing more.
        logger.error("checkout session %s (payment intent %s, %s credits, %s %s) paid for a deleted account "
                     "#%s: nothing granted — refund it in Stripe", session_id, session_obj.get("payment_intent"),
                     credits, session_obj.get("amount_total"), session_obj.get("currency"), user_id)
        return False
    purchase_id = meta.get("purchase_id")
    purchase = db.query(Purchase).filter_by(id=purchase_id).first() if purchase_id else (
        db.query(Purchase).filter_by(stripe_session_id=session_id).first()
    )
    if purchase and purchase.granted_at is not None:
        return False
    if purchase_id and not purchase:
        # Missing local evidence is an operational failure: ask Stripe to retry.
        raise RuntimeError("Checkout purchase record is missing")
    if purchase:
        if (purchase.user_id != user_id or purchase.pack != meta.get("pack")
                or purchase.credits_purchased != credits
                or (purchase.promo_bonus_credits or 0) != promo_bonus
                or (purchase.promo or None) != promo
                or purchase.stripe_session_id not in (None, session_id)):
            raise RuntimeError("Checkout metadata does not match purchase")
        expected_amounts, expected_currency = (purchase.amount,), purchase.currency
    else:
        # Sessions opened before rollout have no purchase_id or consent evidence,
        # so no locked price either: accept the pack's regular or launch price.
        # CREDIT_PACKS on purpose, not the price table in force: such a session
        # is older than every later table (pricing.PRICE_TABLES).
        pack = CREDIT_PACKS.get(meta.get("pack"))
        if not pack or pack["credits"] != credits:
            return False
        expected_amounts, expected_currency = (pack["regular_cents"], pack["launch_cents"]), CURRENCY
    if (session_obj.get("amount_total") not in expected_amounts
            or session_obj.get("currency") != expected_currency):
        raise RuntimeError("Paid checkout amount/currency does not match purchase")

    if not purchase:
        purchase = Purchase(
            id=secrets.token_hex(16), user_id=user_id, pack=meta["pack"],
            credits_purchased=credits, amount=session_obj["amount_total"], currency=expected_currency,
            promo=promo, promo_bonus_credits=promo_bonus, credit_unit=1,
        )
        db.add(purchase)
    # Credits v2: a checkout opened in old credits and paid after the switch
    # grants what those credits became — the buyer loses nothing — and its row
    # is rewritten in the unit it was granted in.
    if (purchase.credit_unit or 1) == 1 and credits_v2.live():
        credits, promo_bonus = credits_v2.to_live(credits, 1), credits_v2.to_live(promo_bonus, 1)
        purchase.credits_purchased, purchase.promo_bonus_credits, purchase.credit_unit = credits, promo_bonus, 2
    purchase.stripe_session_id = session_id
    purchase.stripe_payment_intent_id = session_obj.get("payment_intent")
    purchase.stripe_customer_id = session_obj.get("customer")
    purchase.stripe_event_id = event_id
    purchase.amount_paid = session_obj["amount_total"]
    purchase.paid_currency = session_obj["currency"]
    presentment = session_obj.get("presentment_details") or {}
    purchase.presentment_amount = presentment.get("presentment_amount")
    purchase.presentment_currency = presentment.get("presentment_currency")
    purchase.purchased_at = datetime.utcfromtimestamp(event["created"]) if event.get("created") else None
    try:
        # Flush session uniqueness before any balance mutation. Rollback includes
        # the event, purchase, balance and bonus together if another worker wins.
        db.flush()
        claimed = db.query(Purchase).filter(
            Purchase.id == purchase.id, Purchase.granted_at.is_(None),
        ).update({Purchase.granted_at: datetime.utcnow(), Purchase.payment_status: "paid"},
                 synchronize_session=False)
        if not claimed:
            db.rollback()
            return False
        # Both bonuses are ordinary pack credits (they never expire): the
        # new-buyer one (launch_bonuses, unchanged) and the pack promo's.
        bonus = _maybe_launch_bonus(db, user, event_id, purchase.id) + promo_bonus
        purchase.bonus_credits = bonus
        purchase.credits_granted = credits + bonus
        db.query(User).filter_by(id=user_id).update(
            {User.credits: User.credits + credits + bonus,
             User.stripe_customer_id: session_obj.get("customer") or user.stripe_customer_id},
            synchronize_session=False,
        )
        leads.mark_paid(db, user_id, user.email, datetime.utcnow())
        db.add(StripeEvent(id=event_id))
        db.commit()
        db.refresh(user)
        return True
    except IntegrityError:
        db.rollback()
        if (db.query(StripeEvent).filter_by(id=event_id).first()
                or db.query(Purchase).filter(Purchase.stripe_session_id == session_id,
                                             Purchase.granted_at.isnot(None)).first()):
            return False
        raise


def _meta_purchase(event: dict) -> Optional[dict]:
    """The purchase a granted Stripe event is, for Meta's Conversions API: a
    pack's paid checkout (its session id) or a plan's first paid invoice (our
    subscription id, whose row has the checkout's session id) — with the
    amount actually paid. Renewals and anything else: None."""
    obj = _event_obj(event)
    kind = event.get("type")
    if kind in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if obj.get("mode") != "payment" or not obj.get("id"):
            return None
        return {"session_id": obj["id"], "value_cents": obj.get("amount_total"),
                "currency": obj.get("currency"), "event_time": event.get("created")}
    if kind == "invoice.paid" and obj.get("billing_reason") == "subscription_create":
        _sub_id, meta = _invoice_subscription(obj)
        if not meta.get("sub_ref"):
            return None
        return {"sub_ref": str(meta["sub_ref"]), "value_cents": obj.get("amount_paid"),
                "currency": obj.get("currency"), "event_time": event.get("created")}
    return None


def _schedule_meta_purchase(background: BackgroundTasks, event: dict) -> None:
    """After a grant: the Purchase for Meta, sent once the webhook has
    answered (meta_tracking.send_purchase). Never raises."""
    try:
        if not meta_tracking.server_events_on():
            return
        target = _meta_purchase(event)
        if target:
            background.add_task(meta_tracking.send_purchase, SessionLocal, **target)
    except Exception:
        logger.exception("meta.capi could not schedule %s", event.get("id"))


@app.post("/stripe/webhook", tags=["credits"])
async def stripe_webhook(
    request: Request,
    background: BackgroundTasks,
    stripe_signature: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    payload = await request.body()
    logger.info("stripe webhook received (%d bytes)", len(payload))
    try:
        event = await handle_webhook(payload, stripe_signature or "")
    except ValueError as e:
        logger.warning("stripe webhook rejected: %s", e)
        raise HTTPException(status_code=400, detail=str(e))

    granted = await _apply_stripe_event(db, event)
    logger.info(
        "stripe webhook processed: id=%s type=%s applied=%s",
        event.get("id"), event.get("type"), granted,
    )
    if granted:
        _schedule_meta_purchase(background, event)
    return {"status": "ok"}


@app.get("/meta/config", tags=["meta"])
async def meta_config(response: Response):
    """Whether the browser may load the Meta Pixel (META_TRACKING_ENABLED and
    META_PIXEL_ID on this server) — the one switch for both sides; the page
    still asks the visitor first. Public, nothing secret in it."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return {"enabled": meta_tracking.tracking_on()}


# ─── Crypto payments: USDC on Base ────────────────────────────────────────────
#
# crypto_pay.py holds the rules; these routes are its edge. A signed-in user
# creates an order for a pack at the price, the credits and the promo bonus
# /credits/purchase would charge at that moment — the same pricing.py calls in
# the same order, so a changed price or a new promo is the crypto price too —
# sends the USDC from their own wallet and enters the transaction hash. The
# server reads that transaction from the Base network and stores what it
# found. Nothing here grants a credit: an admin approves the order
# (admin_crypto_approve), and that goes through _apply_credit_purchase.
# The receiving address leaves the server only inside the caller's own open
# order. An order starts on the pricing page ("Pay with: Crypto (USDC)" in the
# review box, priced by the public GET /crypto/quote) or on /pay-crypto.

_crypto_order_limit = rate_limit.make_crypto_limiter(rate_limit.crypto_order_limiter, "crypto orders")
_crypto_check_limit = rate_limit.make_crypto_limiter(rate_limit.crypto_check_limiter, "transaction checks")


def _utc_z(dt: Optional[datetime]) -> Optional[str]:
    """A stored (naive UTC) time for a page that counts down to it: with the Z,
    so a browser never reads it as local time."""
    return dt.replace(microsecond=0).isoformat() + "Z" if dt else None


def _crypto_error(e: "crypto_pay.OrderError") -> HTTPException:
    return HTTPException(status_code=e.status, detail={"error": e.code, "message": e.message})


def _crypto_unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail={"error": "crypto_unavailable",
                                                  "message": crypto_pay.UNAVAILABLE_TEXT})


async def _crypto_rate(db: Session, now: datetime) -> Optional["crypto_pay.Rate"]:
    """The rate a new order is priced at, or None while crypto payments are
    off: no address or node configured, prices not in the currency the rate
    converts from, or no usable rate."""
    if not crypto_pay.configured() or CURRENCY != crypto_pay.PRICE_CURRENCY:
        return None
    return await crypto_pay.current_rate(db, now)


_CRYPTO_UNREAD_TEXT = ("We could not read the Base network just now. Your transaction hash is saved: "
                       "check again in a minute.")


def _crypto_granted(db: Session, orders: list) -> dict:
    """Order id → the credits its approval added, for the approved ones: the
    count on its Purchase row, which holds every bonus the grant gave (the
    order's own promo bonus and the new-buyer one), where the order knows
    only what it showed."""
    by_purchase = {o.purchase_id: o.id for o in orders if o.status == "approved" and o.purchase_id}
    if not by_purchase:
        return {}
    rows = db.query(Purchase.id, Purchase.credits_granted, Purchase.credit_unit).filter(
        Purchase.id.in_(list(by_purchase))).all()
    return {by_purchase[pid]: credits_v2.to_live(granted or 0, unit) for pid, granted, unit in rows}


def _crypto_order_json(o: CryptoOrder, now: datetime, granted: Optional[int] = None) -> dict:
    """An order as its owner sees it. The address only while the order can
    still take a payment or a corrected hash, its QR code only while it waits
    for the first one: once a matching payment is found there is nothing left
    to send, and an address still on screen invites a second transfer."""
    state = crypto_pay.shown_status(o, now)
    # A hash can be entered while the order waits for one, and corrected
    # until one matches.
    can_submit = state == "pending" or (state == "submitted" and o.auto_check != "match")
    unit = o.credit_unit or 1
    credits, bonus = credits_v2.to_live(o.credits, unit), credits_v2.to_live(o.bonus_credits or 0, unit)
    tx_hash = o.tx_hash or o.rejected_tx_hash
    return {
        "id": o.id,
        "status": state,
        "pack": o.pack,
        "pack_label": _pack_label(o.pack, o.credits),
        "credits": credits,
        "bonus_credits": bonus,
        "total_credits": credits + bonus,
        # What the approval added (None until then): see _crypto_granted.
        "credits_granted": granted if state == "approved" else None,
        "promo": o.promo,
        "amount": o.eur_cents,
        "currency": crypto_pay.PRICE_CURRENCY,
        "usdc_amount": crypto_pay.usdc_text(o.usdc_cents),
        "fx_rate": o.fx_rate,
        "fx_date": o.fx_date,
        "address": o.address if can_submit else None,
        "qr_svg": admin_security.qr_svg_data_uri(o.address) if state == "pending" else None,
        "created_at": _utc_z(o.created_at),
        "expires_at": _utc_z(o.expires_at),
        "submitted_at": _utc_z(o.submitted_at),
        "decided_at": _utc_z(o.decided_at),
        "tx_hash": tx_hash,
        "explorer_url": crypto_pay.EXPLORER_TX_URL + tx_hash if tx_hash else None,
        "auto_check": o.auto_check,
        # Without a verdict the stored detail says why the node could not be
        # read — the operator's business (Admin → Crypto payments), not the user's.
        "auto_check_detail": (o.auto_check_detail if o.auto_check
                              else _CRYPTO_UNREAD_TEXT if o.tx_hash and o.checked_at else None),
        "checked_at": _utc_z(o.checked_at),
        "reject_reason": o.reject_reason if state == "rejected" else None,
        "can_submit": can_submit,
    }


def _crypto_packs(rate: "crypto_pay.Rate") -> list:
    """The packs on sale at checkout's price, credits and promo bonus — the
    pricing.py calls /credits/purchase makes — with what each comes to in USDC
    at `rate`: what /pay-crypto lists and what the pricing page's "Pay with:
    Crypto (USDC)" quotes."""
    buffer = crypto_pay.fx_buffer()
    packs = []
    for key, pack in pricing.packs_on_sale().items():
        amount = current_price_cents(key)
        bonus = pricing.pack_bonus_credits(key)
        base = crypto_pay.usdc_base_cents(amount, rate.rate, buffer)
        packs.append({
            "key": key, "label": pack["label"], "credits": pack["credits"], "bonus_credits": bonus,
            "total_credits": pack["credits"] + bonus, "promo": pricing.pack_promo_id(key),
            "amount": amount, "currency": CURRENCY,
            # The order's amount ends in one of nine cents above this.
            "usdc_from": crypto_pay.usdc_text(base + 1), "usdc_to": crypto_pay.usdc_text(base + 9),
        })
    return packs


@app.get("/crypto/quote", tags=["crypto"])
async def crypto_quote(db: Session = Depends(get_db)):
    """Public: what the pricing page's "Pay with" selector needs before anyone
    signs in. `enabled` — crypto payments are set up at all (the selector is
    shown only then); `available` — an order can be priced right now; `packs`
    — each pack at checkout's price with what it comes to in USDC, the list
    /pay-crypto shows. No address and nothing about any order: the address
    leaves the server only inside its owner's order."""
    enabled = crypto_pay.configured() and CURRENCY == crypto_pay.PRICE_CURRENCY
    rate = await _crypto_rate(db, datetime.utcnow()) if enabled else None
    return {
        "enabled": enabled,
        "available": rate is not None,
        "unavailable_text": None if rate is not None else crypto_pay.UNAVAILABLE_TEXT,
        "network": crypto_pay.NETWORK_NAME,
        "token": "USDC",
        "order_minutes": int(crypto_pay.ORDER_TTL.total_seconds() // 60),
        "packs": _crypto_packs(rate) if rate is not None else [],
    }


@app.get("/crypto/orders", tags=["crypto"])
async def crypto_orders(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything /pay-crypto shows: whether a new order can be made, the packs
    at checkout's prices with what they come to in USDC, and the caller's own
    orders. `now` is the server's clock, which the countdowns run on. With no
    usable rate `available` is false and no pack is listed, but the caller's
    orders still are: one of them may be paid and waiting for its hash."""
    now = datetime.utcnow()
    crypto_pay.expire_due(db, now)
    db.commit()
    rate = await _crypto_rate(db, now)
    orders = crypto_pay.orders_of(db, current_user)
    granted = _crypto_granted(db, orders)
    packs = _crypto_packs(rate) if rate is not None else []
    return {
        "now": _utc_z(now),
        "available": rate is not None,
        "unavailable_text": None if rate is not None else crypto_pay.UNAVAILABLE_TEXT,
        "network": crypto_pay.NETWORK_NAME,
        "token": "USDC",
        "warning": crypto_pay.WARNING_TEXT,
        "packs": packs,
        "rate": ({"usd_per_eur": str(rate.rate), "date": rate.date, "stale": rate.stale}
                 if rate is not None else None),
        "order_minutes": int(crypto_pay.ORDER_TTL.total_seconds() // 60),
        "max_open": crypto_pay.MAX_OPEN_ORDERS,
        "open": crypto_pay.open_count(db, current_user, now),
        "terms_version": _terms_version(),
        "refund_policy_version": REFUND_POLICY_VERSION,
        "orders": [_crypto_order_json(o, now, granted.get(o.id)) for o in orders],
    }


@app.get("/crypto/orders/summary", tags=["crypto"])
async def crypto_orders_summary(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """How many crypto orders the caller has and how many of them wait for
    what: the Account page's entry to /pay-crypto. Counts only — never an
    order, so never the address."""
    return crypto_pay.counts(db, current_user, datetime.utcnow())


@app.post("/crypto/orders", tags=["crypto"])
async def create_crypto_order(
    req: CryptoOrderRequest,
    current_user: User = Depends(_crypto_order_limit),
    db: Session = Depends(get_db),
):
    """A new order: the pack at checkout's price, credits and promo bonus right
    now (the same checks, in the same order, as /credits/purchase), converted
    at the ECB's rate into an amount no other open order has. 30 minutes."""
    if not req.terms_accepted:
        raise HTTPException(status_code=400, detail="Accept the Terms of Service and Refund Policy before checkout.")
    if req.terms_version != _terms_version() or req.refund_policy_version != REFUND_POLICY_VERSION:
        raise HTTPException(status_code=409, detail="The policies have changed. Reload this page and review them again.")
    pack = pricing.packs_on_sale().get(req.pack)
    if not pack:
        raise HTTPException(status_code=400, detail="Unknown credit pack.")
    amount = current_price_cents(req.pack)
    bonus = pricing.pack_bonus_credits(req.pack)
    promo = pricing.pack_promo_id(req.pack)
    if (req.amount != amount or req.currency != CURRENCY or req.credits != pack["credits"]
            or req.bonus_credits != bonus):
        raise HTTPException(status_code=409, detail="The package has changed. Reload this page and review your purchase.")
    now = datetime.utcnow()
    address = crypto_pay.receiving_address()
    rate = await _crypto_rate(db, now)
    if address is None or rate is None:
        raise _crypto_unavailable()
    try:
        order = crypto_pay.create_order(
            db, current_user, pack=req.pack, credits=pack["credits"], bonus_credits=bonus, promo=promo,
            credit_unit=credits_v2.unit(), eur_cents=amount, rate=rate, address=address, now=now,
            consent={"terms_version": _terms_version(), "refund_policy_version": REFUND_POLICY_VERSION,
                     "consent_text": CONSENT_TEXT})
    except crypto_pay.OrderError as e:
        raise _crypto_error(e)
    logger.info("crypto.order_created order=%s user=%s pack=%s eur_cents=%s usdc=%s rate=%s",
                order.id, order.user_id, order.pack, order.eur_cents, crypto_pay.usdc_text(order.usdc_cents),
                order.fx_rate)
    return {"order": _crypto_order_json(order, now)}


@app.post("/crypto/orders/{order_id}/tx", tags=["crypto"])
async def submit_crypto_tx(
    order_id: str,
    req: CryptoTxRequest,
    current_user: User = Depends(_crypto_check_limit),
    db: Session = Depends(get_db),
):
    """Enter (or correct) the transaction hash of the caller's own order, and
    read that transaction from the network. The same hash again only checks it
    again — for one that was not confirmed yet. Stores the verdict; grants
    nothing."""
    tx_hash = crypto_pay.normalize_tx_hash(req.tx_hash)
    if tx_hash is None:
        raise HTTPException(status_code=400, detail={"error": "bad_tx_hash", "message": crypto_pay.TX_FORMAT_TEXT})
    order = crypto_pay.order_of(db, current_user, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    now = datetime.utcnow()
    try:
        crypto_pay.attach_hash(db, order, tx_hash, now)
    except crypto_pay.OrderError as e:
        raise _crypto_error(e)
    await crypto_pay.check_order(db, order, now)
    return {"order": _crypto_order_json(order, now)}


# ─── Monthly subscription ─────────────────────────────────────────────────────
#
# Credits a month on a slider (pricing.SUBSCRIPTION_PLAN, priced only there),
# billed by Stripe every month until cancelled. Each paid invoice grants the
# plan's credits into the user's expiring bucket (subscriptions.py) and is a
# Purchase row (pack "subscription"). A plan change takes effect at the next
# renewal; cancelling keeps the plan and its credits until the period ends.
# See docs/superpowers/specs/2026-10-18-subscriptions-and-leads-design.md.

_LIVE = tuple(subscriptions.LIVE_STATUSES)


class SubscriptionCheckoutRequest(BaseModel):
    credits: int = Field(ge=0, le=100_000)
    # The price the page showed: a checkout at any other price is refused.
    amount: int = Field(ge=0, le=10_000_000)
    currency: str = Field(default="", max_length=3)
    terms_accepted: StrictBool = False
    terms_version: str = Field(default="", max_length=40)
    refund_policy_version: str = Field(default="", max_length=40)
    success_url: str = Field(max_length=500)
    cancel_url: str = Field(max_length=500)
    # Meta tracking, as PurchaseRequest's.
    marketing_consent: StrictBool = False
    fbp: Optional[str] = Field(default=None, max_length=200)
    fbc: Optional[str] = Field(default=None, max_length=600)
    page_url: Optional[str] = Field(default=None, max_length=500)


class SubscriptionChangeRequest(BaseModel):
    credits: int = Field(ge=0, le=100_000)
    amount: int = Field(ge=0, le=10_000_000)
    currency: str = Field(default="", max_length=3)


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def _terms_version() -> str:
    """The Terms a checkout made now agrees to: the credits v2 text once the
    server has switched (legal.TERMS_VERSION_V2), the earlier one until then."""
    return legal.terms_version(credits_v2.live())


def _legacy_move(row: Subscription) -> Optional[dict]:
    to = pricing.v2_plan_for_legacy(row.amount_cents or 0)
    return to and {"plan_key": to["key"], "label": to["label"], "credits": to["credits"],
                   "amount_cents": to["amount_cents"]}


def _plan_price_or_error(credits: int, amount: int, currency: str,
                         started_at: Optional[datetime] = None) -> int:
    """The server's price for a plan of `credits` a month — 400 for a size the
    slider doesn't offer, 409 when the page showed another price. For a size
    change pass when the subscription started: it is priced on the price table
    it started under (pricing.subscription_rates), so a switch of tables never
    reprices a running plan; one from before the 2027 formula prices keeps the
    2026 rates until the grace ends (pricing.kept_2026_rate)."""
    if not valid_subscription_credits(credits):
        plan = SUBSCRIPTION_PLAN
        raise HTTPException(status_code=400, detail={
            "error": "bad_plan",
            "message": ("Pick one of the monthly plans: " + ", ".join(
                f"{p['label']} ({p['credits']} credits)" for p in pricing.v2_plans()) + "."
                        if credits_v2.live() else
                        f"Pick {plan['min_credits']}–{plan['max_credits']} credits a month, "
                        f"in steps of {plan['step']}."),
        })
    price = subscription_price_cents(credits, started_at=started_at)
    if amount != price or currency != CURRENCY:
        raise HTTPException(status_code=409, detail={
            "error": "price_changed",
            "message": "The plan's price has changed. Reload the page and review it again.",
            "amount_cents": price,
        })
    return price


def _live_subscription(db: Session, user_id: int) -> Optional[Subscription]:
    return (db.query(Subscription)
            .filter(Subscription.user_id == user_id, Subscription.status.in_(_LIVE),
                    Subscription.stripe_subscription_id.isnot(None))
            .order_by(Subscription.created_at.desc()).first())


def _shown_subscription(db: Session, user_id: int) -> Optional[Subscription]:
    """The subscription the account page talks about: the live one, else the
    newest that was ever paid (ended or ending)."""
    return _live_subscription(db, user_id) or (
        db.query(Subscription)
        .filter(Subscription.user_id == user_id, Subscription.first_paid_at.isnot(None))
        .order_by(Subscription.created_at.desc()).first())


def _subscription_view(db: Session, user: User, row: Optional[Subscription]) -> dict:
    """GET /subscription and every account action's answer."""
    _sync_balance(db, user)
    plan_credits = db.query(User.sub_plan_credits).filter(User.id == user.id).scalar()
    now = datetime.utcnow()
    live = subscriptions.bucket_live(user.sub_expires_at, now)
    fresh = (user.sub_credits or 0) if live else 0
    carry = (user.sub_carry_credits or 0) if live else 0
    renewing = bool(row and row.status in _LIVE and not row.cancel_at_period_end)
    # The next renewal's carry-over rule: the Black Friday perk's 100% while
    # the plan has perk renewals left, else the plan's usual half.
    carry_pct = subscriptions.rollover_pct(row.full_rollover_months_left if row else 0, cancelled=not renewing)
    if row is not None and row.plan_key:
        carry_pct = pricing.CREDITS_V2_ROLLOVER_PCT   # a credits v2 plan: every unused credit, once
    credits = {
        "this_month": fresh,
        "carried": carry,
        "total": fresh + carry,
        "expires_at": _iso(user.sub_expires_at) if live else None,
        "plan_credits": plan_credits if live else None,
        # What renewing would carry over at most, from this month's grant.
        "carry_cap": subscriptions.carry_cap(plan_credits, carry_pct) if (live and renewing) else 0,
        "carry_pct": carry_pct,
    }
    if row is None:
        return {"subscription": None, "credits": credits, "options": None}
    failed = bool(row.payment_failed_at) and row.status in _LIVE
    # What a size change of THIS plan costs, every size priced by the server
    # like the catalog's (which quotes a new plan's prices).
    # None once the server is on credits v2: the plans are Basic / Pro / Max
    # by name there (GET /credits/packs), and the slider's sizes are old credits.
    options = [] if credits_v2.live() else pricing.subscription_options(started_at=row.created_at)
    # 2027 prices: a live plan from before them keeps the 2026 rates until the
    # grace ends — the date the account page names. Null before the switch
    # (nothing has changed yet), for a plan started at the new prices, and
    # when the new prices are no different for a plan (nothing is being kept).
    kept = bool(row.status in _LIVE and pricing.prices_2027_active() and pricing.kept_2026_rate(row.created_at)
                and options != pricing.subscription_options())
    # Price tables: a live plan started under an earlier table keeps that
    # table's rates, with no end date (nothing here moves a subscriber) — the
    # account page says so when a new plan would cost something else.
    on_earlier_table = bool(row.status in _LIVE and not credits_v2.live() and not kept
                            and pricing.price_table(row.created_at) is not pricing.price_table()
                            and options != pricing.subscription_options())
    return {
        "options": options,
        "subscription": {
            "status": row.status,
            "credits_per_month": row.credits_per_month,
            "amount_cents": row.amount_cents,
            "currency": row.currency,
            "current_period_end": _iso(row.current_period_end),
            "cancel_at_period_end": bool(row.cancel_at_period_end),
            "renews_at": _iso(row.current_period_end) if renewing else None,
            "ends_at": _iso(row.current_period_end) if not renewing else None,
            # The next invoice bills another size than this month was (a change).
            "changes_next_renewal": bool(renewing and live and plan_credits
                                         and plan_credits != row.credits_per_month),
            "payment_failed": failed,
            "invoice_url": row.invoice_url if failed else None,
            # The Black Friday rollover perk: the promo it came with and the
            # renewals still carrying over at 100% (0 = the usual rule).
            "promo": row.promo,
            "full_rollover_months_left": row.full_rollover_months_left or 0,
            # Credits v2: the plan by name (basic | pro | max), or a plan from
            # before the switch (`legacy`), which keeps its terms until
            # `legacy_until` and is then moved to a v2 plan.
            "plan_key": row.plan_key,
            "legacy": bool(credits_v2.live() and not row.plan_key),
            "legacy_until": (pricing.CREDITS_V2_LEGACY_PLANS_UNTIL.isoformat().replace("+00:00", "Z")
                             if credits_v2.live() and not row.plan_key else None),
            # Where it goes then (pricing.v2_plan_for_legacy): a v2 plan that
            # costs no more, or null — it ends at its period end.
            "legacy_move": _legacy_move(row) if credits_v2.live() and not row.plan_key else None,
            "price_kept_until": (pricing.PRICES_2027_GRACE_ENDS_AT.isoformat().replace("+00:00", "Z")
                                 if kept else None),
            # True while this plan is priced on an earlier price table than a
            # new plan would be (pricing.PRICE_TABLES): its size changes keep
            # the earlier rates.
            "price_kept": on_earlier_table,
        },
        "credits": credits,
    }


def _allow_plan(db: Session, row_id: str, credits: int, amount: int) -> None:
    """Add [credits, amount] to the subscription's price lock, compare-and-swap
    on the JSON so two changes at once can't lose one."""
    for _attempt in range(5):
        current = db.query(Subscription.allowed_plans).filter(Subscription.id == row_id).scalar()
        plans = json.loads(current or "[]")
        if [credits, amount] in plans:
            return
        updated = (db.query(Subscription)
                   .filter(Subscription.id == row_id, Subscription.allowed_plans == current)
                   .update({Subscription.allowed_plans: json.dumps(plans + [[credits, amount]])},
                           synchronize_session=False))
        db.commit()
        if updated:
            return
    raise HTTPException(status_code=409, detail="The plan is being changed elsewhere. Try again.")


@app.get("/subscription", tags=["credits"])
async def get_subscription(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The caller's monthly plan and subscription credits, for the Account page."""
    return _subscription_view(db, current_user, _shown_subscription(db, current_user.id))


@app.post("/subscription/checkout", tags=["credits"])
async def subscription_checkout(
    req: SubscriptionCheckoutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Open Stripe Checkout for a plan of `credits` a month at the server's
    price. One live subscription per account: a second is refused, and an
    unfinished checkout from another tab is closed before a new one opens."""
    if not req.terms_accepted:
        raise HTTPException(status_code=400, detail="Accept the Terms of Service and Refund Policy before checkout.")
    if req.terms_version != _terms_version() or req.refund_policy_version != REFUND_POLICY_VERSION:
        raise HTTPException(status_code=409, detail="The policies have changed. Reload this page and review them again.")
    price = _plan_price_or_error(req.credits, req.amount, req.currency)
    if not (_is_frontend_url(req.success_url) and _is_frontend_url(req.cancel_url)):
        raise HTTPException(status_code=400, detail="Checkout can only return to the RP Forge site.")
    if _live_subscription(db, current_user.id):
        raise HTTPException(status_code=409, detail={
            "error": "subscription_exists",
            "message": "You already have a monthly plan. Change or cancel it in your account.",
        })
    for old in db.query(Subscription).filter(Subscription.user_id == current_user.id,
                                             Subscription.status == "pending").all():
        if old.stripe_checkout_session_id:
            await run_in_threadpool(stripe_handler.expire_checkout, old.stripe_checkout_session_id)
        old.status = "expired"
        old.updated_at = datetime.utcnow()
    now = datetime.utcnow()
    # The Black Friday rollover perk, decided here on the server's clock: a
    # new plan started while the promo is live carries unused credits over at
    # 100% for its first renewals — once per customer (never for one who had
    # a perk plan before), recorded on the row and in Stripe's metadata.
    perk_months = pricing.subscription_perk_months()
    if perk_months and db.query(Subscription.id).filter(
            Subscription.user_id == current_user.id, Subscription.promo == pricing.BLACK_FRIDAY_PROMO_ID,
            Subscription.status.notin_(("pending", "expired"))).first():
        perk_months = 0
    promo = pricing.BLACK_FRIDAY_PROMO_ID if perk_months else None
    # Credits v2: the plan by name, and how Stripe's own page describes it.
    plan_key = pricing.v2_plan_key(req.credits, price) if credits_v2.live() else None
    described = (f"RPForge {pricing.CREDITS_V2_PLANS[plan_key]['label']} — {req.credits} credits a month. Unused "
                 "credits roll over once, up to one month's credits; then they expire." if plan_key else None)
    row = Subscription(
        id=secrets.token_hex(16), user_id=current_user.id, status="pending",
        credits_per_month=req.credits, amount_cents=price, currency=CURRENCY,
        allowed_plans=json.dumps([[req.credits, price]]), plan_key=plan_key,
        promo=promo, full_rollover_months_left=perk_months,
        terms_version=_terms_version(), refund_policy_version=REFUND_POLICY_VERSION,
        consent_text=SUBSCRIPTION_CONSENT_TEXT, accepted_at=now, created_at=now, updated_at=now,
    )
    db.add(row)
    db.commit()  # the consent is kept even if Stripe times out
    # The consent choice on the Stripe session (meta_tracking; nothing while it is off).
    tracked = meta_tracking.stripe_metadata(req.marketing_consent)
    try:
        customer = await run_in_threadpool(stripe_handler.ensure_customer, current_user.email,
                                           current_user.id, current_user.stripe_customer_id)
        if customer != current_user.stripe_customer_id:
            db.query(User).filter(User.id == current_user.id).update(
                {User.stripe_customer_id: customer}, synchronize_session=False)
        session = await run_in_threadpool(
            stripe_handler.create_subscription_checkout, customer, req.credits, price, current_user.id,
            row.id, req.success_url, req.cancel_url, promo, perk_months,
            **({"description": described} if described else {}),
            **({"extra_metadata": tracked} if tracked else {}))
        row.stripe_checkout_session_id = session["id"]
        row.stripe_customer_id = customer
        db.commit()
        # Meta tracking's waiting row, with consent only; never raises.
        meta_tracking.record_checkout(db, session_id=session["id"], user_id=current_user.id, kind="subscription",
                                      context=_meta_context(req, request))
        return {"checkout_url": session["url"]}
    except Exception:
        db.rollback()
        logger.exception("stripe subscription checkout failed for %s", row.id)
        db.query(Subscription).filter(Subscription.id == row.id).update(
            {Subscription.status: "expired"}, synchronize_session=False)
        db.commit()
        raise HTTPException(status_code=500, detail="Could not start checkout. Please try again.")


@app.get("/subscription/checkout-status", tags=["credits"])
async def subscription_checkout_status(
    session_id: str = Query(..., min_length=1, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The caller's own subscription checkout after Stripe sends them back:
    whether its first month was granted yet, and any new-buyer bonus."""
    row = db.query(Subscription).filter(Subscription.stripe_checkout_session_id == session_id,
                                        Subscription.user_id == current_user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Subscription not found")
    # `amount`: the plan's price — what its first invoice charges — for the
    # page's Meta Pixel Purchase event (the Conversions API sends the same).
    return {"status": row.status, "granted": row.first_paid_at is not None,
            "credits": row.credits_per_month, "bonus_credits": row.first_bonus_credits or 0,
            "amount": row.amount_cents, "currency": row.currency}


def _require_live(db: Session, user: User) -> Subscription:
    row = _live_subscription(db, user.id)
    if row is None:
        raise HTTPException(status_code=404, detail={"error": "no_subscription",
                                                     "message": "You don't have an active monthly plan."})
    return row


@app.post("/subscription/change", tags=["credits"])
async def subscription_change(
    req: SubscriptionChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change the plan's size from the next renewal (no proration: this month
    stays as paid). The new [credits, price] joins the price lock before Stripe
    is told, so an invoice made a moment later is accepted."""
    live = _live_subscription(db, current_user.id)
    price = _plan_price_or_error(req.credits, req.amount, req.currency,
                                 started_at=live.created_at if live else None)
    row = _require_live(db, current_user)
    if row.cancel_at_period_end:
        raise HTTPException(status_code=409, detail={"error": "subscription_ending",
                                                     "message": "This plan ends at the end of the month. Resume it first to change its size."})
    if row.credits_per_month == req.credits:
        raise HTTPException(status_code=409, detail={"error": "same_plan",
                                                     "message": f"Your plan is already {req.credits} credits a month."})
    _allow_plan(db, row.id, req.credits, price)
    try:
        await run_in_threadpool(stripe_handler.schedule_plan_change, row.stripe_subscription_id, req.credits, price)
    except Exception:
        logger.exception("stripe plan change failed for %s", row.id)
        raise HTTPException(status_code=502, detail="Couldn't change the plan right now. Nothing changed — try again.")
    values = {Subscription.credits_per_month: req.credits, Subscription.amount_cents: price,
              Subscription.updated_at: datetime.utcnow()}
    if credits_v2.live():
        # A plan from before the switch that changes size becomes a v2 plan.
        values[Subscription.plan_key] = pricing.v2_plan_key(req.credits, price)
    db.query(Subscription).filter(Subscription.id == row.id).update(values, synchronize_session=False)
    db.commit()
    return _subscription_view(db, current_user, db.get(Subscription, row.id))


async def _set_cancel(db: Session, user: User, cancel: bool) -> dict:
    row = _require_live(db, user)
    if bool(row.cancel_at_period_end) != cancel:
        try:
            await run_in_threadpool(stripe_handler.set_cancel_at_period_end, row.stripe_subscription_id, cancel)
        except Exception:
            logger.exception("stripe cancel_at_period_end=%s failed for %s", cancel, row.id)
            raise HTTPException(status_code=502, detail="Couldn't reach the payment provider. Nothing changed — try again.")
        values = {Subscription.cancel_at_period_end: cancel, Subscription.updated_at: datetime.utcnow()}
        if cancel:
            values[Subscription.full_rollover_months_left] = 0   # a cancellation ends the Black Friday perk for good
        db.query(Subscription).filter(Subscription.id == row.id).update(values, synchronize_session=False)
        db.commit()
    return _subscription_view(db, user, db.get(Subscription, row.id))


@app.post("/subscription/cancel", tags=["credits"])
async def subscription_cancel(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One click: the plan stops renewing. It and its credits last until the
    period ends; nothing more is charged."""
    return await _set_cancel(db, current_user, True)


@app.post("/subscription/resume", tags=["credits"])
async def subscription_resume(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Undo a cancellation before the period ends: the plan renews again."""
    return await _set_cancel(db, current_user, False)


# ─── Stripe webhook: every event type ─────────────────────────────────────────

def _event_obj(event: dict) -> dict:
    return (event.get("data") or {}).get("object") or {}


def _unix(value) -> Optional[datetime]:
    try:
        return datetime.utcfromtimestamp(int(value)) if value else None
    except (TypeError, ValueError, OverflowError):
        return None


def _invoice_subscription(inv: dict) -> "tuple[Optional[str], dict]":
    """(subscription id, the subscription's metadata as the invoice copied it)
    in the library's API version (invoice.subscription + subscription_details)
    and in the account's (2025+: invoice.parent.subscription_details)."""
    parent = inv.get("parent") or {}
    details = parent.get("subscription_details") or inv.get("subscription_details") or {}
    sub_id = details.get("subscription") or inv.get("subscription")
    if isinstance(sub_id, dict):
        sub_id = sub_id.get("id")
    return sub_id, dict(details.get("metadata") or {})


def _invoice_period(inv: dict) -> "tuple[Optional[datetime], Optional[datetime]]":
    """The period the invoice pays for: its subscription line's. (A renewal
    invoice's own period_start/end are the period before.)"""
    for line in ((inv.get("lines") or {}).get("data") or []):
        period = line.get("period") or {}
        if period.get("start") and period.get("end"):
            return _unix(period["start"]), _unix(period["end"])
    return None, None


def _invoice_payment_intent(inv: dict) -> Optional[str]:
    pi = inv.get("payment_intent")
    if isinstance(pi, dict):
        pi = pi.get("id")
    if pi:
        return pi
    for p in ((inv.get("payments") or {}).get("data") or []):
        found = (p.get("payment") or {}).get("payment_intent")
        if found:
            return found.get("id") if isinstance(found, dict) else found
    return None


def _subscription_period(sub: dict) -> "tuple[Optional[datetime], Optional[datetime]]":
    """The current period, top-level (library version) or per item (2025+)."""
    start, end = sub.get("current_period_start"), sub.get("current_period_end")
    if not end:
        items = ((sub.get("items") or {}).get("data") or [])
        if items:
            start, end = items[0].get("current_period_start"), items[0].get("current_period_end")
    return _unix(start), _unix(end)


def _subscription_row(db: Session, sub_id: Optional[str], meta: dict) -> Optional[Subscription]:
    row = (db.query(Subscription).filter(Subscription.stripe_subscription_id == sub_id).first()
           if sub_id else None)
    if row is None and meta.get("sub_ref"):
        row = db.query(Subscription).filter(Subscription.id == str(meta["sub_ref"])).first()
    return row


def _meta_user_exists(db: Session, meta: dict) -> bool:
    try:
        user_id = int(meta.get("user_id", ""))
    except (TypeError, ValueError):
        return True  # unreadable: let the caller's checks refuse it loudly
    return db.query(User.id).filter(User.id == user_id).first() is not None


def _seen(db: Session, event_id: Optional[str]) -> bool:
    return not event_id or db.query(StripeEvent.id).filter(StripeEvent.id == event_id).first() is not None


def _grant_subscription_credits(db: Session, user_id: int, credits: int,
                                period_start: datetime, period_end: datetime,
                                carry_pct: Optional[int] = None) -> None:
    """One paid month into the bucket, in one UPDATE: the unused part of the
    month before carries over once — at most `carry_pct` (the plan's usual
    half; a Black Friday plan's 100% while its perk lasts) of the plan that
    granted it, and only when that month ended where this one starts — and the
    old carry and the rest of it expire. sub_credits is read by the UPDATE
    itself, so a hold taken meanwhile is counted; sub_expires_at guards the
    write against another grant (the plan for it was made from the read
    before). Not committed here."""
    for _attempt in range(8):
        before = (db.query(User.sub_plan_credits, User.sub_expires_at)
                  .filter(User.id == user_id).one())
        cap = (subscriptions.carry_cap(before.sub_plan_credits, carry_pct)
               if subscriptions.contiguous(before.sub_expires_at, period_start) else 0)
        carry = case((User.sub_credits < cap, User.sub_credits), else_=cap) if cap > 0 else 0
        same = (User.sub_expires_at.is_(None) if before.sub_expires_at is None
                else User.sub_expires_at == before.sub_expires_at)
        updated = (db.query(User).filter(User.id == user_id, same)
                   .update({User.sub_carry_credits: carry, User.sub_credits: credits,
                            User.sub_plan_credits: credits, User.sub_expires_at: period_end},
                           synchronize_session=False))
        if updated:
            return
    raise RuntimeError("Could not grant subscription credits")


async def _apply_subscription_invoice(db: Session, event: dict) -> bool:
    """invoice.paid for one of our subscriptions: verify it against the local
    row — the user, a [credits, amount] this server set (the price lock), EUR —
    and grant the month: the plan's credits until the period ends, the
    new-buyer bonus on a first payment, the lead marked paid. Idempotent: the
    StripeEvent row, and the invoice's own unique Purchase row whatever event
    refers to it. A mismatch raises (a 500, so Stripe retries and it shows in
    the logs); one invoice that isn't ours returns False.

    Granted: the subscription's first invoice and each renewal, for a period
    that hasn't ended. A paid invoice for a period already over, or one Stripe
    made for another reason (prorations — we never make them), is recorded as
    paid with nothing granted and logged for a manual look. A first invoice of
    a second plan paid while the account already has a live one (two checkout
    tabs) is refunded and that plan cancelled: nothing granted."""
    inv = _event_obj(event)
    event_id = event.get("id")
    if inv.get("status") != "paid":
        return False
    sub_id, meta = _invoice_subscription(inv)
    if not sub_id or not meta.get("sub_ref"):
        return False
    if _seen(db, event_id):
        return False
    row = _subscription_row(db, sub_id, meta)
    if row is None and not _meta_user_exists(db, meta):
        # The account was deleted (its rows with it) while a checkout it had
        # opened was paid, or before its plan could be cancelled: nobody can
        # receive these credits. End the plan, refund the invoice, and say so.
        await run_in_threadpool(stripe_handler.cancel_now, sub_id)
        await run_in_threadpool(stripe_handler.refund_invoice, inv.get("id"))
        logger.error("invoice %s of subscription %s paid for a deleted account: cancelled and refunded",
                     inv.get("id"), sub_id)
        db.add(StripeEvent(id=event_id))
        db.commit()
        return False
    if row is None:
        raise RuntimeError("Subscription record is missing")
    try:
        user_id, credits = int(meta.get("user_id", "")), int(meta.get("credits", ""))
    except (TypeError, ValueError):
        raise RuntimeError("Subscription metadata is unreadable")
    if row.user_id != user_id or row.stripe_subscription_id not in (None, sub_id):
        raise RuntimeError("Invoice metadata does not match the subscription")
    amount, currency = inv.get("subtotal"), inv.get("currency")
    plans = json.loads(row.allowed_plans or "[]")
    if currency != CURRENCY:
        raise RuntimeError("Paid invoice is not in EUR")
    if [credits, amount] not in plans and [credits_v2.to_live(credits, 1), amount] in plans:
        # A plan from before credits v2: Stripe's metadata still counts it in
        # old credits, the row and its price lock were converted at the switch.
        credits = credits_v2.to_live(credits, 1)
    if [credits, amount] not in plans:
        # The metadata and the price can disagree when the plan changed while
        # Stripe held the renewal as a draft (its lines keep the old price):
        # grant what was paid for, if exactly one plan this server set costs it.
        paid_for = [c for c, a in plans if a == amount]
        if len(paid_for) != 1:
            raise RuntimeError("Paid invoice does not match a plan this server set")
        logger.warning("invoice %s: metadata says %s credits, %s cents pays for %s — granting what was paid",
                       inv.get("id"), credits, amount, paid_for[0])
        credits = paid_for[0]
    period_start, period_end = _invoice_period(inv)
    if period_start is None or period_end is None:
        raise RuntimeError("Paid invoice has no billing period")
    user = db.query(User).filter_by(id=user_id).with_for_update().first()
    if user is None:  # deleted between the check above and now
        raise RuntimeError("Subscription invoice for an account that is being deleted")
    reason = inv.get("billing_reason")
    now = datetime.utcnow()
    duplicate = reason == "subscription_create" and (
        db.query(Subscription.id)
        .filter(Subscription.user_id == user_id, Subscription.id != row.id,
                Subscription.status.in_(_LIVE), Subscription.stripe_subscription_id.isnot(None))
        .first() is not None)
    grants = (reason in ("subscription_create", "subscription_cycle") and period_end > now
              and not duplicate)
    purchase = Purchase(
        id=secrets.token_hex(16), user_id=user_id, pack="subscription", credits_purchased=credits,
        amount=amount, currency=currency, stripe_invoice_id=inv.get("id"),
        stripe_customer_id=inv.get("customer"), stripe_event_id=event_id,
        stripe_payment_intent_id=_invoice_payment_intent(inv),
        amount_paid=inv.get("amount_paid"), paid_currency=currency,
        purchased_at=_unix(event.get("created")) or now,
        terms_accepted=True, terms_version=row.terms_version, refund_policy_version=row.refund_policy_version,
        consent_text=row.consent_text, accepted_at=row.accepted_at,
        payment_status="paid", credits_granted=0, bonus_credits=0, credit_unit=credits_v2.unit(),
    )
    try:
        db.add(purchase)
        db.flush()  # the invoice's unique row: a second delivery stops here
        if grants:
            # The Black Friday perk: a renewal carries unused credits over at
            # 100% while the plan has perk renewals left and isn't cancelling;
            # each such renewal uses one up. A first invoice carries nothing new.
            perk = (reason == "subscription_cycle" and (row.full_rollover_months_left or 0) > 0
                    and not row.cancel_at_period_end and row.status != "canceled")
            pct = subscriptions.rollover_pct(row.full_rollover_months_left, cancelled=not perk) if perk else None
            if pct is None and row.plan_key:
                # A credits v2 plan: every unused credit rolls over once, at
                # most one month's amount. A plan from before keeps its half.
                pct = pricing.CREDITS_V2_ROLLOVER_PCT
            _grant_subscription_credits(db, user_id, credits, period_start, period_end, carry_pct=pct)
            if perk:
                row.full_rollover_months_left = (row.full_rollover_months_left or 0) - 1
            bonus = _maybe_launch_bonus(db, user, event_id, purchase.id)
            if bonus:
                db.query(User).filter(User.id == user_id).update(
                    {User.credits: User.credits + bonus}, synchronize_session=False)
            purchase.credits_granted = credits + bonus
            purchase.bonus_credits = bonus
            purchase.granted_at = now
            if row.first_paid_at is None:
                row.first_paid_at = now
                row.first_bonus_credits = bonus
            leads.mark_paid(db, user_id, user.email, now)
        elif duplicate:
            # Refunded through Stripe before this commits: if that fails, the
            # whole event rolls back and Stripe delivers it again.
            await run_in_threadpool(stripe_handler.cancel_now, sub_id)
            await run_in_threadpool(stripe_handler.refund_invoice, inv.get("id"))
            purchase.payment_status = "refunded"
            row.status = "canceled"
            row.canceled_at = now
            logger.warning("duplicate subscription %s for user %s cancelled and refunded", sub_id, user_id)
        else:
            logger.error("subscription invoice %s (%s, period ending %s) paid, nothing granted — review for a refund",
                         inv.get("id"), reason, period_end)
        row.stripe_subscription_id = row.stripe_subscription_id or sub_id
        row.stripe_customer_id = row.stripe_customer_id or inv.get("customer")
        if not duplicate:
            if row.status in ("pending", "expired", "incomplete", "past_due", "unpaid"):
                row.status = "active"
            if grants:
                row.current_period_start, row.current_period_end = period_start, period_end
            row.payment_failed_at = None
            row.invoice_url = None
        row.updated_at = now
        db.add(StripeEvent(id=event_id))
        db.commit()
    except IntegrityError:
        db.rollback()
        if _seen(db, event_id) or db.query(Purchase.id).filter(
                Purchase.stripe_invoice_id == inv.get("id")).first():
            return False
        raise
    return grants


def _apply_invoice_failed(db: Session, event: dict) -> bool:
    """invoice.payment_failed: the account page says so, with Stripe's hosted
    page to pay it with another card. Stripe retries by itself; no credits
    until an invoice is paid."""
    inv = _event_obj(event)
    sub_id, meta = _invoice_subscription(inv)
    if not sub_id or not meta.get("sub_ref") or _seen(db, event.get("id")):
        return False
    row = _subscription_row(db, sub_id, meta)
    if row is None:
        return False
    now = datetime.utcnow()
    row.payment_failed_at = now
    row.invoice_url = inv.get("hosted_invoice_url")
    if row.status == "active":
        row.status = "past_due"
    row.updated_at = now
    db.add(StripeEvent(id=event["id"]))
    db.commit()
    return True


def _apply_subscription_update(db: Session, event: dict) -> bool:
    """customer.subscription.created/updated/deleted: status, cancellation,
    period and plan, as Stripe has them. An event older than the newest one
    applied is recorded and ignored (Stripe doesn't promise order)."""
    sub = _event_obj(event)
    meta = dict(sub.get("metadata") or {})
    row = _subscription_row(db, sub.get("id"), meta)
    if row is None or _seen(db, event.get("id")):
        return False
    created = event.get("created")
    now = datetime.utcnow()
    if row.last_event_created and created and int(created) < row.last_event_created:
        db.add(StripeEvent(id=event["id"]))
        db.commit()
        return False
    status = "canceled" if event.get("type") == "customer.subscription.deleted" else (sub.get("status") or row.status)
    if row.status != "canceled":   # a cancelled duplicate stays cancelled
        row.status = status
    row.cancel_at_period_end = bool(sub.get("cancel_at_period_end") or sub.get("cancel_at"))
    if row.cancel_at_period_end or status == "canceled":
        row.full_rollover_months_left = 0        # a cancellation (also from Stripe's side) ends the perk
    start, end = _subscription_period(sub)
    if end:
        row.current_period_start, row.current_period_end = start, end
    try:
        credits = int(meta.get("credits", ""))
        items = ((sub.get("items") or {}).get("data") or [])
        amount = ((items[0].get("price") or {}).get("unit_amount")) if items else None
        if [credits, amount] in json.loads(row.allowed_plans or "[]"):
            row.credits_per_month, row.amount_cents = credits, amount
    except (TypeError, ValueError):
        pass
    row.stripe_subscription_id = row.stripe_subscription_id or sub.get("id")
    row.stripe_customer_id = row.stripe_customer_id or sub.get("customer")
    if status == "canceled":
        row.canceled_at = row.canceled_at or now
    if created:
        row.last_event_created = int(created)
    row.updated_at = now
    db.add(StripeEvent(id=event["id"]))
    db.commit()
    return True


def _link_subscription_checkout(db: Session, event: dict) -> bool:
    """checkout.session.completed / expired in subscription mode: the local
    row learns its Stripe ids, or that the checkout was never paid. Credits
    come with invoice.paid only."""
    session = _event_obj(event)
    meta = dict(session.get("metadata") or {})
    row = db.query(Subscription).filter(Subscription.id == str(meta.get("sub_ref") or "")).first()
    if row is None or _seen(db, event.get("id")):
        return False
    if event.get("type") == "checkout.session.expired":
        if row.status == "pending":
            row.status = "expired"
    else:
        sub_id = session.get("subscription")
        if isinstance(sub_id, dict):
            sub_id = sub_id.get("id")
        row.stripe_subscription_id = row.stripe_subscription_id or sub_id
        row.stripe_customer_id = row.stripe_customer_id or session.get("customer")
        if row.status in ("pending", "expired"):
            row.status = "incomplete"
    row.updated_at = datetime.utcnow()
    db.add(StripeEvent(id=event["id"]))
    db.commit()
    return True


async def _apply_stripe_event(db: Session, event: dict) -> bool:
    """Route a verified Stripe event. Every handler is idempotent by
    stripe_events.id, written in the same transaction as its effect."""
    kind = event.get("type")
    if kind in ("checkout.session.completed", "checkout.session.async_payment_succeeded",
                "checkout.session.expired"):
        if _event_obj(event).get("mode") == "subscription":
            return _link_subscription_checkout(db, event)
        return _apply_credit_purchase(db, event) if kind != "checkout.session.expired" else False
    if kind == "invoice.paid":
        return await _apply_subscription_invoice(db, event)
    if kind == "invoice.payment_failed":
        return _apply_invoice_failed(db, event)
    if kind in ("customer.subscription.created", "customer.subscription.updated",
                "customer.subscription.deleted"):
        return _apply_subscription_update(db, event)
    if kind in ("charge.refunded", "charge.dispute.created"):
        return await _apply_payment_reversal(db, event)
    return False


REFUND_REASON = "refund"
DISPUTE_REASON = "dispute"


async def _reversed_purchase(db: Session, obj: dict, payment_intent: str) -> Optional[Purchase]:
    """The Purchase a refunded charge or a dispute is about: the one with its
    payment intent, else — a plan's month — the one with its invoice. A plan's
    Purchase is stored with the payment intent its invoice.paid payload named,
    and that payload names one only in some shapes (`payment_intent` in the
    library's API version, `payments` — included on request — in the
    account's), so it can be missing; looked up by payment intent alone, such
    a reversal found nothing and changed nothing. The invoice is the charge's
    own `invoice` where the event has it, else Stripe is asked which invoice
    the payment intent paid (a failure there raises: a 500, so Stripe sends
    the event again). The payment intent is then kept on the row."""
    purchase = db.query(Purchase).filter_by(stripe_payment_intent_id=payment_intent).first()
    if purchase is not None:
        return purchase
    invoice_id = obj.get("invoice")
    if isinstance(invoice_id, dict):
        invoice_id = invoice_id.get("id")
    if not invoice_id:
        invoice_id = await run_in_threadpool(stripe_handler.payment_intent_invoice, payment_intent)
    if not invoice_id or not isinstance(invoice_id, str):
        return None
    purchase = db.query(Purchase).filter_by(stripe_invoice_id=invoice_id).first()
    if purchase is not None and not purchase.stripe_payment_intent_id:
        purchase.stripe_payment_intent_id = payment_intent
    return purchase


def _is_current_plan_invoice(db: Session, purchase: Purchase, user: User, now: datetime) -> bool:
    """Whether `purchase` paid for the plan period the user is in: the bucket
    hasn't expired, and it is the newest plan invoice that granted credits
    (each grant replaces the bucket and its end, _grant_subscription_credits)."""
    if user.sub_expires_at is None or user.sub_expires_at <= now:
        return False
    newest = (db.query(Purchase.id)
              .filter(Purchase.user_id == user.id, Purchase.pack == "subscription",
                      Purchase.granted_at.isnot(None))
              .order_by(Purchase.granted_at.desc(), Purchase.purchased_at.desc(), Purchase.created_at.desc())
              .first())
    return newest is not None and newest[0] == purchase.id


async def _end_disputed_plan(db: Session, user_id: int, now: datetime) -> None:
    """A disputed plan invoice ends the plan: no renewal is charged to a card
    whose holder is charging one back. Every live plan of the account (there
    is one) loses its rollover perk, as on any cancellation, and is cancelled
    at Stripe at once. Stripe failing is logged for the owner to cancel by
    hand and never undoes the reversal, which is committed already; the plan
    then stays as Stripe has it."""
    rows = (db.query(Subscription)
            .filter(Subscription.user_id == user_id, Subscription.status.in_(_LIVE),
                    Subscription.stripe_subscription_id.isnot(None)).all())
    for row in rows:
        row.full_rollover_months_left = 0
        try:
            await run_in_threadpool(stripe_handler.cancel_now, row.stripe_subscription_id)
        except Exception:
            logger.exception("stripe.dispute: subscription %s of user %s could not be cancelled at Stripe — "
                             "cancel it by hand", row.stripe_subscription_id, user_id)
        else:
            row.status = "canceled"
            row.canceled_at = row.canceled_at or now
            logger.warning("stripe.dispute: subscription %s of user %s cancelled", row.stripe_subscription_id,
                           user_id)
        row.updated_at = now
    if rows:
        db.commit()


async def _apply_payment_reversal(db: Session, event: dict) -> bool:
    """A payment that went back to the buyer — refunded in full, or disputed
    with the card's bank — takes its credits back, never below zero. The
    purchase stops being `paid` (so revenue and profit drop it) and negative
    `credit_ledger` rows say what was removed and why. Until 2026-11-09
    neither event was handled: a pack could be spent and charged back with no
    trace on the account.

    A pack: what the purchase granted (bonuses included), or what is left of
    it in `credits`.

    A plan's invoice (2026-11-18; until then it was only marked, and up to 500
    credits stayed spendable until the period ended): the new-buyer bonus it
    granted comes out of `credits` like a pack's, and when it is the invoice
    of the period the account is in, what is left of that period's credits is
    removed — `sub_credits` and `sub_carry_credits` to 0 in one UPDATE. An
    older invoice leaves the current month, which another invoice paid for,
    alone. A refund leaves the plan itself to Stripe (the owner refunds with
    or without cancelling); a dispute also cancels it (_end_disputed_plan).
    Credits a running build holds at that moment are out of the bucket
    already: delivered, they were spent before the reversal; failed, the hold
    goes back to the bucket it came from, so at most one run's price returns
    after the strip, until the period ends.

    Once per purchase (a dispute after a refund finds it no longer paid) and
    once per event. A partial refund is logged and changes nothing — the owner
    decides those by hand."""
    event_id = event.get("id")
    obj = _event_obj(event)
    disputed = event.get("type") == "charge.dispute.created"
    payment_intent = obj.get("payment_intent")
    if not event_id or not isinstance(payment_intent, str) or not payment_intent:
        return False
    if db.query(StripeEvent).filter_by(id=event_id).first():
        return False
    if not disputed and not obj.get("refunded"):
        logger.warning("stripe.partial_refund payment_intent=%s refunded=%s of %s: credits unchanged",
                       payment_intent, obj.get("amount_refunded"), obj.get("amount"))
        return False
    purchase = await _reversed_purchase(db, obj, payment_intent)
    if purchase is None:
        db.rollback()
        logger.warning("stripe.reversal_without_purchase type=%s payment_intent=%s",
                       event.get("type"), payment_intent)
        return False
    status_now = "disputed" if disputed else "refunded"
    reason = DISPUTE_REASON if disputed else REFUND_REASON
    plan = purchase.pack == "subscription"
    now = datetime.utcnow()
    try:
        claimed = db.query(Purchase).filter(
            Purchase.id == purchase.id, Purchase.payment_status == "paid",
        ).update({Purchase.payment_status: status_now}, synchronize_session=False)
        if not claimed:
            db.rollback()
            return False
        taken = plan_taken = 0
        # In the server's current credits: a purchase from before credits v2
        # is taken back as what its credits became (credits_v2.to_live).
        granted = credits_v2.to_live(purchase.credits_granted, purchase.credit_unit)
        # Out of `credits`: a pack's whole grant; of a plan's invoice only the
        # new-buyer bonus (the month itself sits in the plan's bucket).
        from_credits = credits_v2.to_live(purchase.bonus_credits, purchase.credit_unit) if plan else granted
        user = (db.query(User).filter_by(id=purchase.user_id).with_for_update().first()
                if granted > 0 else None)
        if user is not None:
            taken = min(from_credits, max(0, user.credits or 0))
            if taken:
                # One statement, so a charge racing this can't be overwritten.
                db.query(User).filter_by(id=user.id).update(
                    {User.credits: case((User.credits >= taken, User.credits - taken), else_=0)},
                    synchronize_session=False)
                db.add(CreditLedger(user_id=user.id, delta=-taken, reason=reason, unit=credits_v2.unit(),
                                    note=purchase.id))
            if plan and _is_current_plan_invoice(db, purchase, user, now):
                plan_taken = max(0, user.sub_credits or 0) + max(0, user.sub_carry_credits or 0)
                db.query(User).filter(User.id == user.id, User.sub_expires_at > now).update(
                    {User.sub_credits: 0, User.sub_carry_credits: 0}, synchronize_session=False)
                if plan_taken:
                    db.add(CreditLedger(user_id=user.id, delta=-plan_taken, reason=reason,
                                        unit=credits_v2.unit(), note=purchase.id))
        db.add(StripeEvent(id=event_id))
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    logger.warning("stripe.payment_reversed type=%s purchase=%s user=%s pack=%s granted=%s removed=%s "
                   "plan_credits_removed=%s", event.get("type"), purchase.id, purchase.user_id, purchase.pack,
                   granted, taken, plan_taken)
    if plan and disputed:
        await _end_disputed_plan(db, purchase.user_id, now)
    return True


# ─── Email leads ──────────────────────────────────────────────────────────────
#
# The public email form (components/LeadCapture.tsx): an address, and an
# unticked box with leads.CONSENT_TEXT. Ticked → a double opt-in confirmation;
# unticked → kept for the funnel only, never emailed. See leads.py.

class LeadRequest(BaseModel):
    email: str = Field(max_length=254)
    consent: StrictBool = False
    # The box's text as the page showed it: a ticked box with other words is
    # refused (a stale bundle), so the stored consent is what the visitor read.
    consent_text: str = Field(default="", max_length=300)
    source: str = Field(default="/", max_length=500)


class LeadTokenRequest(BaseModel):
    # In the body, never a backend URL, so it can't end up in an access log.
    token: str = Field(min_length=3, max_length=100)


class LeadPricingRequest(BaseModel):
    key: Optional[str] = Field(default=None, max_length=100)


def _lead_facts() -> leads.Facts:
    """What a lead email may quote, read from the server's config right now."""
    def euro(cents: int) -> str:
        return f"€{cents / 100:.2f}"
    operator = ", ".join(v.strip() for v in (os.getenv("LEGAL_OPERATOR"), os.getenv("LEGAL_ADDRESS")) if v and v.strip())
    if credits_v2.live():
        # Credits v2: Starter and the smallest plan, builds at the live prices,
        # a conversion quoted by its size and charged by real usage.
        basic = pricing.v2_plans()[0]
        single = credits_v2.convert_brackets(CONVERT_TIER_SINGLE)
        resource = credits_v2.convert_brackets(CONVERT_TIER_RESOURCE)
        return leads.Facts(
            site=email_sender._frontend_url(),
            packs=[(p["credits"], euro(current_price_cents(k))) for k, p in pricing.packs_on_sale().items()],
            monthly_from=euro(basic["amount_cents"]),
            monthly_min_credits=basic["credits"],
            standard_credits=credits_v2.build_price("standard"),
            plus_credits=credits_v2.build_price("plus"),
            plus_label=TIERS["plus"]["label"],
            pro_credits=credits_v2.build_price("pro"),
            pro_label=TIERS["pro"]["label"],
            resource_credits=resource[0]["credits"],
            operator=operator,
            rollover="Unused credits roll over once, up to one month's credits.",
            convert_text=(f"(a single file costs up to {single[0]['credits']} credits, a whole resource up to "
                          f"{resource[0]['credits']}; you see the price first and pay for what the run really "
                          "used, never more). "),
        )
    return leads.Facts(
        site=email_sender._frontend_url(),
        packs=[(p["credits"], euro(current_price_cents(k))) for k, p in CREDIT_PACKS.items()],
        monthly_from=euro(subscription_price_cents(SUBSCRIPTION_PLAN["min_credits"])),
        monthly_min_credits=SUBSCRIPTION_PLAN["min_credits"],
        standard_credits=TIERS["standard"]["credits"],
        plus_credits=TIERS["plus"]["credits"],
        plus_label=TIERS["plus"]["label"],
        pro_credits=TIERS["pro"]["credits"],
        pro_label=TIERS["pro"]["label"],
        resource_credits=convert_min_credits(CONVERT_TIER_RESOURCE),
        operator=operator,
        # Read off the module at call time, so a test (or an env change) moving the end is seen.
        promo_last_day=(lifecycle_emails.day(pricing.LAUNCH_PROMO_ENDS_AT - timedelta(milliseconds=1))
                        if pricing.launch_prices_on() else ""),
    )


async def _send_lead(db: Session, lead_id: int, kind: str, now: datetime) -> bool:
    return await leads.send_one(db, lead_id, kind, now, _lead_facts(), email_sender._frontend_url(),
                                email_sender._base_url(), email_sender.send_lead_email)


async def _lead_emails_once(now: Optional[datetime] = None) -> int:
    """One pass of the lead job: retention and waiting confirmations always,
    the follow-up emails when enabled."""
    db = SessionLocal()
    try:
        now = now or datetime.utcnow()
        purged = leads.purge(db, now)
        if purged:
            logger.info("leads.purged count=%s", purged)
        # A confirmation the caps held back goes out whenever they allow; the
        # follow-ups only when the owner turned them on.
        kinds = leads.KINDS if leads.enabled() else ("confirm",)
        return await leads.run_due(db, now, _lead_facts(), email_sender._frontend_url(),
                                   email_sender._base_url(), email_sender.send_lead_email, kinds=kinds)
    finally:
        db.close()


async def _lead_email_loop():
    while True:
        try:
            await _lead_emails_once()
        except Exception:
            logger.exception("lead email pass failed")
        await asyncio.sleep(leads.JOB_INTERVAL_SECONDS)


async def _lifecycle_emails_once(now: Optional[datetime] = None) -> int:
    """One pass of the account-email job; nothing unless LIFECYCLE_EMAILS_ENABLED=1."""
    if not lifecycle_emails.enabled():
        return 0
    db = SessionLocal()
    try:
        return await lifecycle_emails.run_due(db, now or datetime.utcnow(), _lead_facts(),
                                              email_sender._frontend_url(), email_sender._base_url(),
                                              email_sender.send_lead_email)
    finally:
        db.close()


async def _lifecycle_email_loop():
    while True:
        try:
            await _lifecycle_emails_once()
        except Exception:
            logger.exception("lifecycle email pass failed")
        await asyncio.sleep(lifecycle_emails.JOB_INTERVAL_SECONDS)


@app.post("/leads", tags=["leads"])
async def capture_lead(req: LeadRequest, _: None = Depends(limit_leads), db: Session = Depends(get_db)):
    """A visitor's email from the site's form. The answer is the same whether
    or not the address has an account or was here before; `key` lets the page
    report a pricing view for this lead."""
    email = normalize_email(req.email)
    if not is_valid_email(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address")
    if req.consent and req.consent_text != leads.CONSENT_TEXT:
        raise HTTPException(status_code=409, detail="This page is out of date. Reload it and try again.")
    now = datetime.utcnow()
    captured = leads.capture(db, email, req.consent, req.source, now)
    if captured.confirm_due:
        await _send_lead(db, captured.lead.id, "confirm", now)
    return {"ok": True, "key": leads.make_token("key", captured.lead), "consent": req.consent}


@app.post("/leads/confirm", tags=["leads"])
async def confirm_lead(req: LeadTokenRequest, _: None = Depends(limit_lead_links), db: Session = Depends(get_db)):
    """The double opt-in link (the frontend's /email-updates page posts it)."""
    status = leads.confirm(db, req.token, datetime.utcnow())
    if status is None:
        raise HTTPException(status_code=400, detail="This confirmation link is invalid or has expired.")
    return {"status": status}


@app.post("/leads/unsubscribe", tags=["leads"])
async def unsubscribe_lead(req: LeadTokenRequest, _: None = Depends(limit_lead_links), db: Session = Depends(get_db)):
    """The unsubscribe link of every lead email."""
    if not leads.unsubscribe(db, req.token, datetime.utcnow()):
        raise HTTPException(status_code=400, detail="This unsubscribe link is invalid.")
    return {"ok": True}


@app.post("/leads/unsubscribe/one-click", tags=["leads"])
async def unsubscribe_lead_one_click(t: str = Query(..., min_length=3, max_length=100),
                                     db: Session = Depends(get_db)):
    """RFC 8058 one-click unsubscribe: the mail client POSTs to the
    List-Unsubscribe URL (the token has to be in it) with no Origin header.
    No per-IP limit beyond the API's own: mailbox providers send these from a
    few shared addresses, and an unsubscribe must never be refused. The token
    is an HMAC, so there is nothing to guess."""
    if not leads.unsubscribe(db, t, datetime.utcnow()):
        raise HTTPException(status_code=400, detail="This unsubscribe link is invalid.")
    return {"ok": True}


@app.post("/leads/seen-pricing", status_code=204, tags=["leads"])
async def lead_seen_pricing(
    req: LeadPricingRequest,
    authorization: Optional[str] = Header(default=None),
    _: None = Depends(limit_heartbeat),
    db: Session = Depends(get_db),
):
    """The pricing page was opened: the lead the browser's key names, and a
    signed-in account's own lead. Only the first view counts."""
    leads.mark_pricing_viewed(db, datetime.utcnow(), key=req.key, user_id=optional_user_id(authorization, db))
    return None


# ─── Account emails (lifecycle_emails.py) ────────────────────────────────────

class AccountEmailsRequest(BaseModel):
    account_emails: StrictBool


async def _stop_account_emails(db: Session, user_id: int) -> None:
    email = lifecycle_emails.opt_out(db, user_id, datetime.utcnow())
    if email:
        # The owner's broadcasts skip the contact too (a no-op unless the contact sync is on).
        if not await resend_contacts.unsubscribe_contact(email) and resend_contacts.enabled():
            # The contact is still subscribed in Resend: the owner marks it by hand.
            logger.warning("resend unsubscribe failed user=%s", user_id)


@app.post("/emails/unsubscribe", tags=["emails"])
async def unsubscribe_account_emails(req: LeadTokenRequest, _: None = Depends(limit_lead_links),
                                     db: Session = Depends(get_db)):
    """The unsubscribe link of every automatic account email (the frontend's
    /email-updates?stop= page posts it). Also stops the lead emails to the address."""
    user = lifecycle_emails.user_for_token(db, req.token)
    if user is None:
        raise HTTPException(status_code=400, detail="This unsubscribe link is invalid.")
    await _stop_account_emails(db, user.id)
    return {"ok": True}


@app.post("/emails/unsubscribe/one-click", tags=["emails"])
async def unsubscribe_account_emails_one_click(t: str = Query(..., min_length=3, max_length=100),
                                               db: Session = Depends(get_db)):
    """RFC 8058 one-click unsubscribe for the account emails; like
    /leads/unsubscribe/one-click, no per-IP limit beyond the API's own."""
    user = lifecycle_emails.user_for_token(db, t)
    if user is None:
        raise HTTPException(status_code=400, detail="This unsubscribe link is invalid.")
    await _stop_account_emails(db, user.id)
    return {"ok": True}


@app.get("/user/email-preferences", tags=["user"])
async def get_email_preferences(current_user: User = Depends(get_current_user)):
    return {"account_emails": current_user.email_opt_out_at is None}


@app.patch("/user/email-preferences", tags=["user"])
async def set_email_preferences(req: AccountEmailsRequest, current_user: User = Depends(get_current_user),
                                db: Session = Depends(get_db)):
    """The Account page's switch. Off works like the unsubscribe link; on clears
    only the account's own opt-out."""
    if req.account_emails:
        lifecycle_emails.opt_in(db, current_user.id)
    else:
        await _stop_account_emails(db, current_user.id)
    return {"account_emails": req.account_emails}


# ─── Time on site ─────────────────────────────────────────────────────────────

class HeartbeatRequest(BaseModel):
    # A random id the tab makes for itself (lib/presence.ts); not a cookie.
    session_id: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    # True when the tab was hidden or idle until now: restart the clock without
    # counting the gap (it may be under MAX_GAP_SECONDS and look like activity).
    resume: bool = False
    # The page the tab is on (location.pathname). A change starts a new journey step.
    path: Optional[str] = Field(default=None, max_length=512)


class SiteEventRequest(BaseModel):
    session_id: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    kind: str = Field(pattern=r"^(action|error)$")
    label: str = Field(min_length=1, max_length=500)


def _session_event_count(db: Session, session_id: str) -> int:
    return db.query(SiteEvent).filter(SiteEvent.session_id == session_id).count()


@app.post("/analytics/heartbeat", status_code=204, tags=["analytics"])
async def analytics_heartbeat(
    req: HeartbeatRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
    _: None = Depends(limit_heartbeat),
):
    """Records that a tab is open, visible and in use, for the admin panel's
    time-on-site figures. Works signed out; a valid access token only links the
    visit to the account. Stores no IP or user agent."""
    now = datetime.utcnow()
    user_id = optional_user_id(authorization, db)
    path = admin_metrics.clean_path(req.path)
    row = db.query(SiteSession).filter(SiteSession.id == req.session_id).first()
    last_page = None
    if row is None:
        db.add(SiteSession(id=req.session_id, user_id=user_id,
                           started_at=now, last_seen_at=now, active_seconds=0))
    else:
        last_page = (db.query(SiteEvent)
                     .filter(SiteEvent.session_id == row.id, SiteEvent.kind == "page")
                     .order_by(SiteEvent.id.desc()).first())
        if not req.resume:
            before = row.active_seconds
            row.active_seconds = admin_metrics.credit_heartbeat(row.active_seconds, row.last_seen_at, now)
            # The time since the last beat was spent on the page the tab was on then.
            if last_page is not None:
                last_page.seconds += row.active_seconds - before
        row.last_seen_at = now
        if user_id is not None and row.user_id is None:
            row.user_id = user_id
    if path and (last_page is None or last_page.label != path) and (
            row is None or _session_event_count(db, row.id) < admin_metrics.MAX_EVENTS_PER_SESSION):
        db.add(SiteEvent(session_id=req.session_id, kind="page", label=path, seconds=0, created_at=now))
    try:
        db.commit()
    except IntegrityError:
        # Two tabs' first beats raced on the same id — the other one recorded it.
        db.rollback()
    return None


@app.post("/analytics/event", status_code=204, tags=["analytics"])
async def analytics_event(
    req: SiteEventRequest,
    db: Session = Depends(get_db),
    _: None = Depends(limit_heartbeat),
):
    """Records something that happened during a visit (an action like starting
    a build or opening checkout, or an error shown to the visitor), for the admin
    panel's visit journeys. Ignored for a visit the server hasn't seen a
    heartbeat from, or one that already hit the per-visit cap."""
    label = admin_metrics.clean_label(req.label)
    if not label or db.query(SiteSession.id).filter(SiteSession.id == req.session_id).first() is None:
        return None
    if _session_event_count(db, req.session_id) >= admin_metrics.MAX_EVENTS_PER_SESSION:
        return None
    db.add(SiteEvent(session_id=req.session_id, kind=req.kind, label=label, seconds=0))
    db.commit()
    return None


# ─── Free Script Checker ──────────────────────────────────────────────────────
#
# /fivem-script-checker: a public page with no account, no credits and no
# model call (script_checker.py is pure). Nothing of the submission is kept;
# the only writes are the aggregate counters in checker_stats. See
# docs/superpowers/specs/2026-11-09-script-checker-design.md.

class CheckerFile(BaseModel):
    name: str = Field(min_length=1, max_length=script_checker.MAX_PATH_CHARS)
    content: str = Field(max_length=script_checker.MAX_FILE_BYTES)


class CheckerRequest(BaseModel):
    files: List[CheckerFile] = Field(min_length=1, max_length=script_checker.MAX_FILES)


class CheckerCtaRequest(BaseModel):
    target: Literal["fix", "convert", "generate", "editor"]


def _checker_refused(e: Exception):
    raise HTTPException(status_code=400, detail={"error": "bad_input", "message": str(e)})


# A check is CPU work for up to script_checker.CHECK_BUDGET_SECONDS, on a page
# anyone can post to. Until 2026-11-18 it ran on the shared thread pool with
# no limit on how many ran at once — the pool every request's database work
# uses — so a handful of crafted checks occupied the whole server. Checks now
# take turns (the per-IP limit bounds how many wait, not how many run), and
# one that would wait longer than CHECKER_WAIT_SECONDS for its turn is told
# the checker is busy instead of holding a connection open.
#
# The turn is shared with the public API, the line for it is not: an API
# check waits CHECKER_API_WAIT_SECONDS and is then told the same "busy".
# With one 20-second line (until 2026-11-20) eight parallel 2 MB API checks
# from one network stood ahead of a visitor's web check, which waited its
# whole 20 seconds and got the 503. Now every API check ahead of a web check
# has either started within those 2 seconds or left, so the web check waits
# for at most that plus one check's budget. A script can retry; a person on
# the page should not have to.
CHECKER_SLOTS = 1
CHECKER_WAIT_SECONDS = 20.0
CHECKER_API_WAIT_SECONDS = 2.0
_checker_slots = asyncio.Semaphore(CHECKER_SLOTS)


async def _run_check(db: Session, mode: str, files: list, all_names=None, resource_name=None,
                     counters: "Optional[dict[str, int]]" = None, wait: Optional[float] = None) -> dict:
    """`wait`: how long this check may stand in line for its turn (the web
    checker's CHECKER_WAIT_SECONDS when not given)."""
    try:
        await asyncio.wait_for(_checker_slots.acquire(), CHECKER_WAIT_SECONDS if wait is None else wait)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=503, headers={"Retry-After": "60"}, detail={
            "error": "busy", "message": "The checker is busy right now — try again in a minute."})
    try:
        # The thread is waited for even if the request is cancelled, so the
        # slot is free only when the check has really ended.
        result = await run_in_threadpool(script_checker.check, files, all_names=all_names,
                                         resource_name=resource_name)
    finally:
        _checker_slots.release()
    keys = {"checks": 1, f"checks:{mode}": 1, **(counters or {})}
    for rule in {f["rule"] for f in result["findings"]}:
        keys[f"rule:{rule}"] = 1
    checker_stats.bump(db, keys)
    return result


@app.post("/checker/check", tags=["checker"])
async def checker_check(req: CheckerRequest, db: Session = Depends(get_db), _: None = Depends(limit_checker)):
    """Static checks over pasted files. Works signed out; stores nothing but
    the counters. Paste mode has no file list, so the manifest's file entries
    are not judged for existence."""
    try:
        files = script_checker.validate_paste([f.model_dump() for f in req.files])
    except script_checker.CheckInputError as e:
        _checker_refused(e)
    return await _run_check(db, "paste", files)


@app.post("/checker/check/zip", tags=["checker"])
async def checker_check_zip(file: UploadFile = File(...), db: Session = Depends(get_db),
                            _: None = Depends(limit_checker)):
    """Static checks over a resource zip, read in memory (zip_extract) at the
    checker's limits: 2 MB, 50 files, 10 MB unpacked. The zip's file list is
    what the manifest's entries are checked against, its root folder the
    resource's name."""
    data = await file.read()
    try:
        extracted = await run_in_threadpool(extract_zip, data, script_checker.ZIP_LIMITS)
    except ZipExtractionError as e:
        _checker_refused(e)
    return await _run_check(db, "zip", extracted.files, all_names=extracted.names,
                            resource_name=extracted.root or None)


@app.post("/checker/cta", status_code=204, tags=["checker"])
async def checker_cta(req: CheckerCtaRequest, db: Session = Depends(get_db), _: None = Depends(limit_heartbeat)):
    """A click on one of the checker page's links (the tools under a result, the
    editor page) — a counter, nothing else."""
    checker_stats.bump(db, {f"cta:{req.target}": 1})
    return None


# ─── The Script Checker's public API (/api/v1) ────────────────────────────────
#
# The same checker for a local MCP server and a VS Code extension: the same
# rules (script_checker.check through _run_check), the same per-IP bucket
# (limit_checker), the same caps, nothing of the submission kept — and a
# shorter wait for a turn (CHECKER_API_WAIT_SECONDS), so a burst of API
# checks never holds up the page's. The shape,
# its versioning and every refusal's {"error": {"code", "message"}} are in
# checker_api.py; docs/api/checker-v1.md is the reference.

@app.post("/api/v1/check", tags=["checker-api"], response_model=checker_api.CheckResponse,
          responses=checker_api.ERROR_RESPONSES, summary="Check a resource's files")
async def api_v1_check(req: checker_api.CheckRequest, db: Session = Depends(get_db),
                       _: None = Depends(limit_checker)):
    """Static checks over the files of one FiveM resource. Nothing is run and
    nothing is kept. Up to 50 files (.lua .js .ts .html .json .sql), 1 MB
    each and 2 MB in all; 30 checks an hour per network, shared with the web
    checker."""
    started = time.monotonic()
    client = req.client or "other"
    version = checker_api.log_safe(req.client_version)
    sent = [f.model_dump() for f in req.files]
    try:
        files, originals, resource_name = checker_api.prepare(sent)
    except script_checker.CheckInputError as e:
        logger.info("checker.api.refused code=bad_input client=%s client_version=%s files=%d",
                    client, version, len(sent))
        _checker_refused(e)
    result = await _run_check(db, "api", files, resource_name=resource_name,
                              counters={f"api:{client}": 1}, wait=CHECKER_API_WAIT_SECONDS)
    body = checker_api.to_response(result, originals)
    logger.info("checker.api.check client=%s client_version=%s files=%d bytes=%d errors=%d warnings=%d "
                "info=%d duration_ms=%d rules=%s", client, version, len(files),
                sum(len(f["content"].encode("utf-8")) for f in files), body["summary"]["errors"],
                body["summary"]["warnings"], body["summary"]["info"],
                round((time.monotonic() - started) * 1000),
                ",".join(sorted({f["rule_id"] for f in body["findings"]})) or "-")
    return body


@app.get("/api/v1/rules", tags=["checker-api"], response_model=List[checker_api.ApiRule],
         summary="Every rule the checker runs",
         responses={304: {"description": "Not modified: the ETag sent in If-None-Match is current."}})
async def api_v1_rules(request: Request):
    """The rule catalog, in the order the checker lists findings of equal
    severity. Cacheable: an ETag (the rules_version a check reports) and an
    hour's max-age; a request whose If-None-Match holds it gets a 304."""
    headers = {"ETag": checker_api.RULES_ETAG, "Cache-Control": "public, max-age=3600"}
    if checker_api.etag_matches(request.headers.get("if-none-match")):
        return Response(status_code=304, headers=headers)
    return JSONResponse(content=checker_api.rules(), headers=headers)


@app.get("/api/v1/check/health", tags=["checker-api"], response_model=checker_api.HealthResponse,
         summary="Whether the checker answers")
async def api_v1_check_health():
    """Answers without a database or a check; not counted against the
    checker's limit."""
    return {"ok": True, "checker_version": checker_api.CHECKER_VERSION}


# ─── Customer feedback ────────────────────────────────────────────────────────
#
# Script ratings (under every built/converted resource) and the one-time product
# survey an admin emails, answered on the frontend's /feedback page. Persistence
# lives in feedback_store. Nothing here reads or writes credits, and answering
# earns nothing. See docs/superpowers/specs/2026-10-03-customer-feedback-design.md.

class FeedbackRequest(BaseModel):
    # A full replacement of any earlier rating; the frontend always sends all three.
    rating: Literal["up", "down"]
    ran_on_server: Optional[Literal["yes", "no", "not_tried"]] = None
    comment: Optional[str] = Field(default=None, max_length=feedback_store.TEXT_MAX_LEN)


class SurveyLookupRequest(BaseModel):
    # The link's token travels in the body, never in a backend URL, so it can't
    # end up in an access log.
    token: str = Field(min_length=1, max_length=200)


class SurveyAnswerRequest(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    usefulness: int = Field(ge=1, le=5)
    purchase_status: Literal["bought", "plan_to", "no"]
    blocker: Optional[Literal["price", "script_quality", "not_needed", "missing_feature", "other"]] = None
    improve: Optional[str] = Field(default=None, max_length=feedback_store.TEXT_MAX_LEN)


@app.post("/generations/{generation_id}/feedback", tags=["feedback"])
async def rate_generation(
    generation_id: int,
    req: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save the caller's rating of one of their own generations, replacing any
    earlier one. The same 404 for a generation that doesn't exist, isn't
    theirs, failed or is a free chat plan. A POST, not a PUT: CORS doesn't
    allow PUT."""
    if feedback_store.rateable_generation(db, current_user.id, generation_id) is None:
        raise HTTPException(status_code=404, detail={
            "error": "not_found",
            "message": "Generation not found.",
        })
    fb = feedback_store.save_feedback(db, current_user.id, generation_id,
                                      req.rating, req.ran_on_server, req.comment)
    db.commit()
    return {"generation_id": generation_id, **feedback_store.serialize_feedback(fb)}


def _survey_or_404(db: Session, token: str) -> ProductSurvey:
    survey = feedback_store.survey_by_token(db, token)
    if survey is None:
        raise HTTPException(status_code=404, detail={
            "error": "invalid_link",
            "message": "This survey link isn't valid. Check that you copied the whole link from the email.",
        })
    return survey


@app.post("/survey/lookup", tags=["feedback"])
async def survey_lookup(
    req: SurveyLookupRequest,
    db: Session = Depends(get_db),
    _: None = Depends(limit_survey),
):
    """What the /feedback page shows for a survey link: the form ("open"), or
    that it was already answered or has expired. No login — the token is the
    only credential."""
    return {"status": feedback_store.survey_status(_survey_or_404(db, req.token))}


@app.post("/survey/answer", tags=["feedback"])
async def survey_answer(
    req: SurveyAnswerRequest,
    db: Session = Depends(get_db),
    _: None = Depends(limit_survey),
):
    """Save the survey's answers, once. Answered wins over expired: someone who
    answered and comes back after the link expired is told they already
    answered. The status check alone can't stop two submits racing — the
    conditional UPDATE in record_survey_answer can, and the loser gets the same
    409."""
    survey = _survey_or_404(db, req.token)
    state = feedback_store.survey_status(survey)
    if state == "expired":
        raise HTTPException(status_code=410, detail={
            "error": "expired",
            "message": "This survey link has expired.",
        })
    if state == "answered" or not feedback_store.record_survey_answer(
            db, survey.id, req.usefulness, req.purchase_status, req.blocker, req.improve):
        db.rollback()
        raise HTTPException(status_code=409, detail={
            "error": "already_answered",
            "message": "You've already answered this survey — thank you!",
        })
    db.commit()
    return {"ok": True}


# ─── Admin ────────────────────────────────────────────────────────────────────

def _require_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """An admin account, before its 2FA: what the /admin/2fa/* sign-in steps need."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    return current_user


def admin_session(request: Request, db: Session = Depends(get_db)) -> Optional[AdminSession]:
    """The admin session the X-Admin-Session header names, or None. A separate
    dependency so tests can stand in a session for their overridden admin."""
    token = (request.headers.get("x-admin-session") or "").strip()
    if not token or len(token) > 200:
        return None
    return (db.query(AdminSession)
            .filter(AdminSession.token_hash == admin_security.hash_token(token)).first())


def _admin_denied(error: str, message: str):
    raise HTTPException(status_code=401, detail={"error": error, "message": message})


def _require_admin(
    request: Request,
    current_user: User = Depends(get_current_user),
    session=Depends(admin_session),
    db: Session = Depends(get_db),
) -> User:
    """Every /admin route: an admin account AND a live 2FA admin session that
    belongs to it. A session ends after admin_security.IDLE_MINUTES without an
    admin request or MAX_HOURS after it opened; each request moves the idle
    clock. Page reads are written to the audit log ("view"); changes log their
    own, more specific action."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin only")
    if session is None or session.user_id != current_user.id:
        _admin_denied("admin_2fa_required", "Enter the code from your authenticator app to open the admin panel.")
    now = admin_security.utcnow()
    if admin_security.session_state(session.created_at, session.last_seen_at, now) != "ok":
        if session.id is not None:
            db.query(AdminSession).filter(AdminSession.id == session.id).delete(synchronize_session=False)
            db.commit()
        _admin_denied("admin_session_expired", "Your admin session timed out. Enter a new code to continue.")
    if session.id is not None:
        db.query(AdminSession).filter(AdminSession.id == session.id).update(
            {AdminSession.last_seen_at: now}, synchronize_session=False)
    request.state.admin_session = session
    if request.method == "GET":
        _log_admin_action(db, request, current_user.id, "view", reason=_audit_request_line(request)[:500])
    db.commit()
    return current_user


def _require_admin_reauth(request: Request, admin: User = Depends(_require_admin)) -> User:
    """Money and access actions (credit grants and corrections, trials, admin
    rights, deleting a user, resetting 2FA) also need a code entered in the
    last admin_security.REAUTH_MINUTES — a stolen session alone can't do them."""
    if not admin_security.reauth_fresh(request.state.admin_session.reauth_at, admin_security.utcnow()):
        _admin_denied("reauth_required", "Enter a fresh code from your authenticator app to confirm this.")
    return admin


MAX_ADMIN_CREDIT_CHANGE = 10_000
# What a user's detail view lists of the admins' credit adjustments.
CREDIT_ADJUSTMENTS_SHOWN = 20
# The audit action of an adjustment. The name is older than the endpoint and
# is read elsewhere: abuse_guard.has_paid counts a positive one as paid,
# remove-bonus refuses after one, tools/abuse_usage_report.py counts them.
CREDIT_ADJUST_ACTION = "add_credits"
# How many times an adjustment re-reads the balance when a generation charges
# the account between its read and its write (see _apply_credit_change).
_CREDIT_ADJUST_ATTEMPTS = 5


class AdjustCreditsRequest(BaseModel):
    # Negative values remove credits (corrections, refund reversals). Bounded so
    # a typo can't mint a fortune; never zero. Strict: "5", 5.0 and true are
    # refused rather than read as numbers.
    delta: StrictInt = Field(ge=-MAX_ADMIN_CREDIT_CHANGE, le=MAX_ADMIN_CREDIT_CHANGE)
    # Required: the audit row is the only record of why the balance changed.
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("delta")
    @classmethod
    def _not_zero(cls, v):
        if v == 0:
            raise ValueError("delta must not be 0")
        return v

    @field_validator("reason")
    @classmethod
    def _strip(cls, v):
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Write why (at least 3 characters)")
        return v

class GrantTrialRequest(BaseModel):
    email: str = Field(max_length=320)
    credits: int = Field(default=TRIAL_GRANT_DEFAULT_CREDITS, ge=1, le=TRIAL_GRANT_MAX_CREDITS)
    days: int = Field(default=TRIAL_GRANT_DEFAULT_DAYS, ge=1, le=TRIAL_GRANT_MAX_DAYS)
    reason: Optional[str] = Field(default="", max_length=500)

class ToggleAdminRequest(BaseModel):
    user_id: int
    reason: Optional[str] = Field(default="", max_length=500)

class SurveySendRequest(BaseModel):
    user_ids: List[int] = Field(min_length=1, max_length=feedback_store.SURVEY_SEND_MAX)


# The query parameters an audit "view" row keeps the value of: the admin
# lists' own controls. Anything else — the search box (`q`) first of all —
# is recorded as asked, never with what was typed: a search is an email, a
# name or an id of someone, and the audit log is kept for good (until
# 2026-11-18 the whole query string was stored, so the address of an account
# that was deleted since stayed in every row that had searched for it).
_AUDIT_QUERY_VALUES = frozenset({"days", "limit", "offset", "status", "kind", "type"})


def _audit_request_line(request: Request) -> str:
    """"GET /admin/generations?q=…&status=failed" — the page and its filters."""
    line = f"GET {_route_path(request)}"
    query = request.scope.get("query_string", b"").decode("latin-1")
    if not query:
        return line
    parts = []
    for name, value in parse_qsl(query, keep_blank_values=True)[:20]:
        name = name[:40]
        keep = name in _AUDIT_QUERY_VALUES and len(value) <= 40
        parts.append(f"{name}={value if keep else '…'}")
    return f"{line}?{'&'.join(parts)}"


def _log_admin_action(
    db: Session,
    request: Optional[Request],
    actor_id: int,
    action: str,
    target_user_id: Optional[int] = None,
    amount: Optional[int] = None,
    reason: Optional[str] = None,
) -> AdminAction:
    """Append an immutable audit record: who (`actor_id`), what (`action`,
    target, amount, reason), when, and from where (the request's IP and user
    agent). The caller commits."""
    row = AdminAction(
        actor_id=actor_id,
        target_user_id=target_user_id,
        action=action,
        amount=amount,
        credit_unit=credits_v2.unit(),   # the unit a credit `amount` is in
        reason=(reason or None),
        ip=client_ip(request) if request is not None else None,
        user_agent=((request.headers.get("user-agent") or "")[:300] or None) if request is not None else None,
    )
    db.add(row)
    return row


@app.get("/admin/stats", tags=["admin"])
async def admin_stats(
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    from sqlalchemy import func
    from datetime import datetime, timedelta

    total_users = db.query(func.count(User.id)).scalar() or 0
    # Free chat plan messages are not generations — one row per planner turn
    # would swamp these counts — nor are the UI Preview's edit records. They
    # still show in type_breakdown.
    gens = db.query(func.count(Generation.id)).filter(
        Generation.type != chat_store.PLAN_GENERATION_TYPE,
        Generation.type.notin_(ui_versions.UI_GENERATION_TYPES))
    total_gens = gens.scalar() or 0
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_gens = gens.filter(Generation.created_at >= today).scalar() or 0
    failed_gens = gens.filter(Generation.output == None).scalar() or 0

    type_counts = db.query(Generation.type, func.count(Generation.id)).group_by(Generation.type).all()
    credits_outstanding = db.query(func.coalesce(func.sum(User.credits), 0)).scalar() or 0

    return {
        "total_users": total_users,
        "total_generations": total_gens,
        "today_generations": today_gens,
        "failed_generations": failed_gens,
        "credits_outstanding": credits_outstanding,
        "type_breakdown": {t: count for t, count in type_counts},
    }


def _pack_label(pack: str, credits: Optional[int]) -> str:
    """A purchase's name in the admin Payments list: a pack on sale, a retired
    pack, or one month of the subscription."""
    if pack == "subscription":
        return f"Monthly — {credits} credits"
    return (CREDIT_PACKS.get(pack) or {}).get("label") or RETIRED_PACK_LABELS.get(pack, pack)


def _live_credits(column, unit_column):
    """A stored credit figure in the server's current credits, in SQL: the
    column itself until credits v2 (the queries are what they were), and after
    the switch a row still in old credits (unit 1) times the factor."""
    by = credits_v2.factor()
    return column if by == 1 else case((unit_column == 1, column * by), else_=column)


def _price_per_credit_eur(db: Session) -> "tuple[float, str]":
    """EUR one charged credit brought in, for the admin cost view's revenue
    estimate, and how it was arrived at. Generations record credits spent, not
    which pack funded them, so this is a blend: paid purchases' locked prices
    over the credits they granted (a launch bonus dilutes it, as it should).
    Until something is paid, the mean per-credit price of the packs on sale now.

    This was a hardcoded €0.36 (the Builder rate) — above every pack at launch
    prices (€0.32–0.349) and below every pack at regular ones (€0.40–0.499).
    Paid subscription months are Purchase rows too (pack "subscription"), so
    they are part of the blend."""
    from sqlalchemy import func

    total_cents, total_credits = db.query(
        func.coalesce(func.sum(Purchase.amount), 0),
        func.coalesce(func.sum(_live_credits(Purchase.credits_granted, Purchase.credit_unit)), 0),
    ).filter(Purchase.payment_status == "paid", Purchase.credits_granted > 0).one()
    if total_credits:
        return round(total_cents / 100 / total_credits, 4), "realised from paid purchases"
    if credits_v2.live():
        on_sale = [pricing.v2_pack(k) for k in pricing.CREDITS_V2_PACKS] + pricing.v2_plans()
        prices = [i["amount_cents"] / 100 / i["credits"] for i in on_sale if i["credits"]]
    else:
        prices = [current_price_cents(k) / 100 / p["credits"] for k, p in CREDIT_PACKS.items()]
    return round(sum(prices) / len(prices), 4), "no paid purchases yet — blended from current list prices"


@app.get("/admin/costs", tags=["admin"])
async def admin_costs(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """Per-tier cost/margin from real recorded token usage, so margins can be
    verified against actual Anthropic spend.

    For each row: generation counts, credits charged (→ EUR revenue at the
    realised per-credit rate, _price_per_credit_eur), summed token usage, the
    real USD cost priced from that usage, the margin, and the average and
    worst cost per credit charged (USD and EUR) against COST_FLOOR_PER_CREDIT.
    Rows: free plans (overhead), the old Prompt Builder's calls, each tier's
    builds, and — separately — its Fix my script runs, its builds sent with
    screenshots and its GTA VI builds and plans (admin_metrics.cost_table). Only generations that
    recorded a `model` (the Claude-backed ScriptForge flows) are included —
    local-model generators cost no Anthropic tokens. Revenue is EUR, cost USD;
    the margin and the per-credit EUR figures convert the cost at USD_TO_EUR.

    `margins` (2026-12-07): per flow × tier over the last `days` (7 or 30 in
    the panel), from what each generation's row recorded (_stamp_money) —
    runs, the average margin % of the delivered ones, the worst run, the
    failed runs' cost, and how the size quotes held (actual cost / estimated,
    average and p90). `output_ratios`: per quoted flow, the configured
    OUTPUT_RATIO beside the median of actual output / the user's content
    tokens over its last delivered runs — to read, never applied."""
    since = datetime.utcnow() - timedelta(days=days)
    stamped = (db.query(Generation.id, Generation.flow, Generation.tier, Generation.credits_charged,
                        Generation.revenue_eur, Generation.actual_cost_eur, Generation.margin_eur,
                        Generation.margin_pct, Generation.est_cost_eur, Generation.est_content_tokens,
                        Generation.output_tokens, Generation.created_at,
                        Generation.output.is_(None).label("failed"))
               .filter(Generation.flow != None))  # noqa: E711
    def _runs(found):
        return [size_quote.Run(r.id, r.flow, r.tier, bool(r.failed), r.credits_charged or 0, r.revenue_eur or 0.0,
                               r.actual_cost_eur or 0.0, r.margin_eur if r.margin_eur is not None else 0.0,
                               r.margin_pct, r.est_cost_eur, r.est_content_tokens, r.output_tokens, r.created_at)
                for r in found]
    margins = size_quote.margin_table(_runs(stamped.filter(Generation.created_at >= since).all()))
    ratios = []
    for flow in sorted(pricing.OUTPUT_RATIO):
        newest = (stamped.filter(Generation.flow == flow, Generation.output.isnot(None),
                                 Generation.est_content_tokens > 0, Generation.output_tokens > 0)
                  .order_by(Generation.id.desc()).limit(size_quote.RATIO_LAST_RUNS).all())
        ratios += [r for r in size_quote.ratio_suggestions(_runs(newest)) if r["flow"] == flow]
    rows = (db.query(Generation.id, Generation.type, Generation.model, Generation.tier, Generation.token_usage,
                     _live_credits(Generation.credits_charged, Generation.credit_unit).label("credits_charged"),
                     Generation.output.is_(None).label("failed"), Generation.image_count,
                     Generation.input_params.like(_GTA6_SQL).label("gta6"))
            .filter(Generation.model != None).all())  # noqa: E711
    price_per_credit, price_basis = _price_per_credit_eur(db)
    floor = admin_metrics.per_credit_floor()
    tiers = admin_metrics.cost_table(
        [(r.id, r.type, with_tier(r.model, r.tier), _json_dict(r.token_usage) or None, r.credits_charged or 0, bool(r.failed),
          r.image_count or 0, platforms.GTA6 if r.gta6 else None) for r in rows],
        price_per_credit, plan_type=chat_store.PLAN_GENERATION_TYPE)
    return {
        "price_per_credit_eur": price_per_credit,
        "price_per_credit_basis": price_basis,
        "usd_to_eur": admin_metrics.USD_TO_EUR,
        "cost_floor_eur": floor if credits_v2.live() else admin_metrics.COST_FLOOR_PER_CREDIT,
        "note": "USD cost is real Anthropic spend from recorded token usage; EUR "
                f"revenue is credits charged × €{price_per_credit:.4f} ({price_basis}). "
                "The margin and the per-credit EUR figures convert the cost at "
                f"$1 = €{admin_metrics.USD_TO_EUR} (USD_TO_EUR); per-credit figures are "
                + (f"judged against €{floor:.4f}, what the cheapest credit on sale nets (credits v2; figures "
                   "from before the switch are shown in today's credits)." if credits_v2.live()
                   else "judged against the €0.30 cost floor."),
        "tiers": tiers,
        "margins": {"days": days, "rows": margins, "credit_floor_eur": pricing.CREDIT_FLOOR_EUR,
                    "target_margin": pricing.QUOTE_TARGET_MARGIN},
        "output_ratios": ratios,
    }


@app.get("/admin/engagement", tags=["admin"])
async def admin_engagement(
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """How long people stay on the site: visits and active time per period.
    Admins' own visits are left out so testing the site doesn't skew it."""
    now = datetime.utcnow()
    rows = _non_admin_visits(db).all()
    summary = admin_metrics.engagement_summary(
        [(r.user_id, r.last_seen_at, r.active_seconds) for r in rows], now)
    # Pages: last 30 days, so the exit table reflects the site as it is now.
    since = now - timedelta(days=30)
    recent = [(r.id, r.last_seen_at) for r in rows if r.last_seen_at >= since]
    ids = [sid for sid, _ in recent]
    page_events = []
    for chunk in range(0, len(ids), 500):
        page_events += (db.query(SiteEvent.session_id, SiteEvent.label, SiteEvent.seconds)
                        .filter(SiteEvent.kind == "page", SiteEvent.session_id.in_(ids[chunk:chunk + 500]))
                        .order_by(SiteEvent.id).all())
    summary["pages"] = admin_metrics.page_summary(recent, page_events, now)
    # Forge, the helper in the corner: the share of these visits (and of the
    # signed-in users among them) that opened its tips.
    buddy_labels = list(admin_metrics.BUDDY_EVENTS.values())
    buddy_events = []
    for chunk in range(0, len(ids), 500):
        buddy_events += (db.query(SiteEvent.session_id, SiteEvent.label)
                         .filter(SiteEvent.kind == "action", SiteEvent.label.in_(buddy_labels),
                                 SiteEvent.session_id.in_(ids[chunk:chunk + 500])).all())
    summary["buddy"] = admin_metrics.buddy_summary(
        [(r.id, r.user_id) for r in rows if r.last_seen_at >= since], buddy_events)
    return summary


def _non_admin_visits(db: Session):
    admin_ids = [u.id for u in db.query(User.id).filter(User.is_admin == True).all()]  # noqa: E712
    q = db.query(SiteSession)
    if admin_ids:
        q = q.filter((SiteSession.user_id == None) | (SiteSession.user_id.notin_(admin_ids)))  # noqa: E711
    return q


@app.get("/admin/visits", tags=["admin"])
async def admin_visits(
    limit: int = 30,
    offset: int = 0,
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """Recent visits, newest activity first, each with its journey: the pages
    it went through (time on each), the actions and errors along the way, and —
    once it ended — the exit page and the last thing that happened."""
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    now = datetime.utcnow()
    visits = (_non_admin_visits(db).order_by(SiteSession.last_seen_at.desc())
              .offset(offset).limit(limit).all())
    ids = [v.id for v in visits]
    events: dict = {sid: [] for sid in ids}
    if ids:
        for e in (db.query(SiteEvent).filter(SiteEvent.session_id.in_(ids))
                  .order_by(SiteEvent.id).all()):
            events[e.session_id].append((e.kind, e.label, e.seconds, e.created_at))
    user_ids = {v.user_id for v in visits if v.user_id is not None}
    emails = dict(db.query(User.id, User.email).filter(User.id.in_(user_ids)).all()) if user_ids else {}
    return [
        admin_metrics.visit_journey({
            "id": v.id,
            "user_email": emails.get(v.user_id),
            "started_at": v.started_at,
            "last_seen_at": v.last_seen_at,
            "active_seconds": v.active_seconds,
        }, events[v.id], now)
        for v in visits
    ]


@app.get("/admin/credits-v2", tags=["admin"])
async def admin_credits_v2(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """Credits v2 in the admin panel: where the switch stands (off / scheduled
    / live, whether the cost basis is the measured one, the conversion's own
    report once made), what is on sale under it, and per action over the last
    `days` the credits charged against the real API cost with the margin that
    leaves (credits_v2.actions_report). Before the switch the credits are the
    old ones and the margin at CREDIT_VALUE_EUR says nothing yet — the
    realised price per credit does."""
    price_per_credit, price_basis = _price_per_credit_eur(db)
    return {
        "status": credits_v2.status(db),
        "on_sale": {"packs": [pricing.v2_pack(k) for k in pricing.CREDITS_V2_PACKS], "plans": pricing.v2_plans(),
                    "floor_per_credit_eur": round(pricing.v2_floor_per_credit(), 4)},
        "price_per_credit_basis": price_basis,
        **credits_v2.actions_report(db, days, price_per_credit_eur=price_per_credit),
    }


@app.get("/admin/profit", tags=["admin"])
async def admin_profit(
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """Real profit: paid purchases (EUR, as charged) minus estimated Stripe fees
    minus real Anthropic spend from recorded token usage, per period and per tier."""
    purchases = [
        (p.purchased_at or p.granted_at or p.created_at,
         p.amount_paid if p.amount_paid is not None else p.amount,
         credits_v2.to_live(p.credits_granted or p.credits_purchased, p.credit_unit))
        for p in db.query(Purchase).filter(Purchase.payment_status == "paid").all()
    ]
    gens = [
        (g.created_at, with_tier(g.model, g.tier), json.loads(g.token_usage) if g.token_usage else None,
         credits_v2.to_live(g.credits_charged, g.credit_unit), g.type)
        for g in db.query(Generation).filter(Generation.model != None).all()  # noqa: E711
    ]
    return admin_metrics.profit_summary(
        purchases, gens, datetime.utcnow(), plan_type=chat_store.PLAN_GENERATION_TYPE,
    )


def _bonus_states(db: Session, ids: "Optional[list[int]]" = None) -> "tuple[dict[int, str], set[int]]":
    """For each user: `granted`, `revoked` (granted, then taken back by an
    admin) or absent; and the users with a paid purchase or plan invoice.
    `ids` narrows both to a few accounts; without it, every account (the user
    list: one pass over each table instead of an IN list as long as it)."""
    bonus = db.query(CreditLedger.user_id, CreditLedger.reason).filter(
        CreditLedger.reason.in_((SIGNUP_BONUS_REASON, BONUS_REVOKED_REASON)))
    buyers = db.query(Purchase.user_id).filter(Purchase.payment_status == "paid")
    if ids is not None:
        if not ids:
            return {}, set()
        bonus = bonus.filter(CreditLedger.user_id.in_(ids))
        buyers = buyers.filter(Purchase.user_id.in_(ids))
    states: dict = {}
    for user_id, reason in bonus.all():
        if reason == BONUS_REVOKED_REASON or states.get(user_id) != "revoked":
            states[user_id] = "revoked" if reason == BONUS_REVOKED_REASON else "granted"
    return states, {r[0] for r in buyers.distinct()}


def _bonus_label(user: User, states: dict) -> str:
    """granted | revoked | withheld | none — the signup credit as Admin shows it."""
    return states.get(user.id) or ("withheld" if user.bonus_withheld_at is not None else "none")


@app.get("/admin/users", tags=["admin"])
async def admin_list_users(
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    states, paid = _bonus_states(db)
    return [
        {
            "id": u.id,
            "email": u.email,
            "credits": u.credits or 0,
            **_trial_balance(u),
            # Set once a trial was ever granted — even spent or expired, it
            # blocks a second grant.
            "trial_granted_at": u.trial_granted_at.isoformat() if u.trial_granted_at else None,
            "generations_used": u.generations_used,
            "is_admin": u.is_admin,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            # Anti-farming (2026-11-16): verified or not, the signup credit, a
            # payment, the signup flag and an admin's ban.
            "email_verified": bool(u.email_verified),
            "bonus": _bonus_label(u, states),
            "bonus_withheld_reason": u.bonus_withheld_reason,
            "paid": u.id in paid,
            "signup_flagged_at": _iso(u.signup_flagged_at),
            "signup_flag_reason": u.signup_flag_reason,
            "banned_at": _iso(u.banned_at),
            "ban_reason": u.ban_reason,
        }
        for u in users
    ]


# Linked accounts listed per kind of link (a busy shared network could link
# hundreds; the panel says when the list was cut).
LINKED_ACCOUNTS_MAX = 200


def _linked_accounts(db: Session, user: User) -> "tuple[dict[int, set[str]], bool]":
    """Accounts linked to `user`, each with why: `email` (the same canonical
    email), `network` (a signup or verify network of theirs is one of its
    own) or `device` (a signup or last device id of theirs is one of its
    own). Never `user` itself. Also whether a kind hit LINKED_ACCOUNTS_MAX."""
    links: dict = {}
    cut = False
    nets = sorted({n for n in (user.signup_net, user.verify_net) if n})
    devices = sorted({d for d in (user.signup_device, user.last_device) if d})
    checks = []
    if user.email_canonical:
        checks.append(("email", User.email_canonical == user.email_canonical))
    if nets:
        checks.append(("network", or_(User.signup_net.in_(nets), User.verify_net.in_(nets))))
    if devices:
        checks.append(("device", or_(User.signup_device.in_(devices), User.last_device.in_(devices))))
    for why, condition in checks:
        ids = [r[0] for r in db.query(User.id).filter(User.id != user.id, condition)
               .order_by(User.id.desc()).limit(LINKED_ACCOUNTS_MAX + 1)]
        cut = cut or len(ids) > LINKED_ACCOUNTS_MAX
        for user_id in ids[:LINKED_ACCOUNTS_MAX]:
            links.setdefault(user_id, set()).add(why)
    return links, cut


def _admin_account(u: User, states: dict, paid: set, used: dict) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "created_at": _iso(u.created_at),
        "credits": u.credits or 0,
        "credits_used": int(used.get(u.id) or 0),
        "bonus": _bonus_label(u, states),
        "bonus_withheld_reason": u.bonus_withheld_reason,
        "paid": u.id in paid,
        "email_verified": bool(u.email_verified),
        "is_admin": bool(u.is_admin),
        "flagged": (u.signup_flag_reason or "flagged") if u.signup_flagged_at is not None else None,
        "banned_at": _iso(u.banned_at),
        "ban_reason": u.ban_reason,
    }


@app.get("/admin/users/{user_id}/linked", tags=["admin"])
async def admin_linked_accounts(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """The user's review panel: the account (with where it signed up and
    verified from, and its device ids) and every account linked to it by its
    canonical email, a network or a device id — created date, the signup
    credit, credits used, paid or not, banned, flagged — for Ban and Ban +
    linked."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    links, cut = _linked_accounts(db, user)
    others = db.query(User).filter(User.id.in_(list(links))).all() if links else []
    ids = [user.id] + [o.id for o in others]
    states, paid = _bonus_states(db, ids)
    used = dict(db.query(Generation.user_id, func.coalesce(func.sum(
                    _live_credits(Generation.credits_charged, Generation.credit_unit)), 0))
                .filter(Generation.user_id.in_(ids)).group_by(Generation.user_id).all())
    accounts = sorted((dict(_admin_account(o, states, paid, used), reasons=sorted(links[o.id])) for o in others),
                      key=lambda a: a["created_at"] or "", reverse=True)
    return {
        "user": dict(_admin_account(user, states, paid, used),
                     signup_ip=user.signup_ip, verify_ip=user.verify_ip,
                     signup_device=user.signup_device, last_device=user.last_device,
                     last_device_at=_iso(user.last_device_at)),
        "linked": accounts,
        "truncated": cut,
    }


class BanRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    # "Ban + linked": the linked accounts the admin's dialog listed — each
    # must be in the user's linked list now (_linked_accounts).
    linked_ids: List[int] = Field(default_factory=list, max_length=LINKED_ACCOUNTS_MAX * 3)

    @field_validator("reason")
    @classmethod
    def _strip(cls, v):
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Write why (at least 3 characters)")
        return v


class AdminReasonRequest(BaseModel):
    reason: str = Field(default="", max_length=500)


async def _close_checkouts_of(db: Session, user_ids: "list[int]") -> None:
    """Close the accounts' checkouts that could still be paid — a plan's or a
    pack's, opened in the last day (Stripe's sessions last 24 hours) — so
    nothing is bought after a ban that the account could neither use nor
    cancel, nor after a deletion for an account that no longer exists. Best
    effort: a failure is logged."""
    since = datetime.utcnow() - timedelta(hours=24)
    sessions = [r[0] for r in db.query(Subscription.stripe_checkout_session_id).filter(
        Subscription.user_id.in_(user_ids), Subscription.status == "pending",
        Subscription.stripe_checkout_session_id.isnot(None), Subscription.created_at >= since)]
    sessions += [r[0] for r in db.query(Purchase.stripe_session_id).filter(
        Purchase.user_id.in_(user_ids), Purchase.payment_status == "pending",
        Purchase.stripe_session_id.isnot(None), Purchase.created_at >= since)]
    for session_id in sessions:
        try:
            await run_in_threadpool(stripe_handler.expire_checkout, session_id)
        except Exception:
            logger.exception("could not close checkout %s", session_id)


async def _end_plans_of(db: Session, user_ids: "list[int]") -> "tuple[list[int], list[int]]":
    """A banned account must never be charged again: each live monthly plan
    of theirs is set to end at its period end, like the user's own Cancel
    (its credits last until then). Returns (users whose plan was set to end,
    users whose plan Stripe could not be told about — the admin cancels those
    in Stripe by hand)."""
    ended, failed = [], []
    for sub in (db.query(Subscription)
                .filter(Subscription.user_id.in_(user_ids), Subscription.stripe_subscription_id.isnot(None),
                        Subscription.status.in_(_LIVE), Subscription.cancel_at_period_end.is_(False)).all()):
        try:
            await run_in_threadpool(stripe_handler.set_cancel_at_period_end, sub.stripe_subscription_id, True)
        except Exception:
            logger.exception("ban: could not set plan %s of user %s to end", sub.stripe_subscription_id, sub.user_id)
            failed.append(sub.user_id)
            continue
        db.query(Subscription).filter(Subscription.id == sub.id).update(
            {Subscription.cancel_at_period_end: True, Subscription.full_rollover_months_left: 0,
             Subscription.updated_at: datetime.utcnow()}, synchronize_session=False)
        db.commit()
        ended.append(sub.user_id)
    return ended, failed


@app.post("/admin/users/{user_id}/ban", tags=["admin"])
async def admin_ban_user(
    user_id: int,
    req: BanRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin_reauth),
):
    """Ban the account and, for "Ban + linked", the linked accounts the admin
    saw (`linked_ids`, each checked against the account's linked list now).
    Never an admin or the admin themself — the whole request is refused and
    nothing changes. From then on every signed-in route, the sign-in routes
    and the account's deploy servers answer 403 "Account suspended". Each
    ban is a `ban_user` row in the audit log; a live plan is set to end and an
    open checkout is closed."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    extra = [i for i in dict.fromkeys(req.linked_ids) if i != user_id]
    if extra:
        links, _cut = _linked_accounts(db, user)
        not_linked = [i for i in extra if i not in links]
        if not_linked:
            raise HTTPException(status_code=400, detail={
                "error": "not_linked", "ids": not_linked,
                "message": "Some of those accounts are not linked to this one. Reload the panel and try again."})
    targets = db.query(User).filter(User.id.in_([user_id] + extra)).all()
    for target in targets:
        if target.id == current_admin.id:
            raise HTTPException(status_code=400, detail="You can't ban yourself")
        if target.is_admin:
            raise HTTPException(status_code=400, detail=f"{target.email} is an admin. Remove admin rights first.")
    now = datetime.utcnow()
    banned, already = [], []
    for target in targets:
        if target.banned_at is not None:
            already.append(target.id)
            continue
        target.banned_at = now
        target.ban_reason = req.reason
        banned.append(target.id)
        _log_admin_action(db, request, current_admin.id, "ban_user", target_user_id=target.id, reason=req.reason)
    db.commit()
    await _close_checkouts_of(db, banned)
    ended, failed = await _end_plans_of(db, banned)
    logger.info("admin %s banned users=%s", current_admin.id, banned)
    return {"ok": True, "banned": banned, "already_banned": already,
            "plans_cancelled": ended, "plans_not_cancelled": failed}


@app.post("/admin/users/{user_id}/unban", tags=["admin"])
async def admin_unban_user(
    user_id: int,
    req: AdminReasonRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin_reauth),
):
    """Lift a ban. A plan the ban set to end stays so (the user can resume it
    from Account until its period ends)."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.banned_at is None:
        raise HTTPException(status_code=409, detail={"error": "not_banned", "message": "This account isn't banned."})
    user.banned_at = None
    user.ban_reason = None
    _log_admin_action(db, request, current_admin.id, "unban_user", target_user_id=user.id, reason=req.reason)
    db.commit()
    return {"ok": True, "user_id": user_id}


@app.post("/admin/users/{user_id}/remove-bonus", tags=["admin"])
async def admin_remove_bonus(
    user_id: int,
    req: AdminReasonRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin_reauth),
):
    """Take back what is left of an account's signup credit — for accounts
    that never paid and only lived on the bonus. A `bonus_revoked` ledger row
    with the negative delta (once per user: a partial unique index), one
    conditional UPDATE that never takes the balance below zero, and a
    `remove_bonus` audit row. The account still counts as rewarded for the
    network and device rules. Refused (409) when it paid, was given credits by
    an admin, never got the bonus, already lost it, or has spent it."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    bonus_row = (db.query(CreditLedger.delta, CreditLedger.unit)
                 .filter(CreditLedger.user_id == user_id, CreditLedger.reason == SIGNUP_BONUS_REASON).first())
    # A bonus granted in old credits is taken back as what it became.
    granted = credits_v2.to_live(bonus_row.delta, bonus_row.unit) if bonus_row else 0
    if not granted:
        raise HTTPException(status_code=409, detail={"error": "no_bonus",
                                                     "message": "This account never got the free credit."})
    if db.query(CreditLedger.id).filter(CreditLedger.user_id == user_id,
                                        CreditLedger.reason == BONUS_REVOKED_REASON).first():
        raise HTTPException(status_code=409, detail={"error": "already_revoked",
                                                     "message": "The free credit was already removed."})
    if db.query(Purchase.id).filter(Purchase.user_id == user_id, Purchase.payment_status == "paid").first():
        raise HTTPException(status_code=409, detail={
            "error": "paid", "message": "This account has paid. Use a credit correction instead."})
    # The balance can't tell the bonus from an admin's grant: such an account
    # is corrected with a credit correction, which says how much.
    if db.query(AdminAction.id).filter(AdminAction.target_user_id == user_id, AdminAction.action == "add_credits",
                                       AdminAction.amount > 0).first():
        raise HTTPException(status_code=409, detail={
            "error": "admin_credits",
            "message": "An admin gave this account credits. Use a credit correction instead."})
    take = min(int(granted), user.credits or 0)
    taken = take > 0 and (db.query(User).filter(User.id == user_id, User.credits >= take)
                          .update({User.credits: User.credits - take}, synchronize_session=False))
    if not taken:
        db.rollback()
        raise HTTPException(status_code=409, detail={
            "error": "bonus_spent", "message": "The free credit was already spent, so there is nothing to take back."})
    db.add(CreditLedger(user_id=user_id, delta=-take, reason=BONUS_REVOKED_REASON, unit=credits_v2.unit()))
    _log_admin_action(db, request, current_admin.id, "remove_bonus", target_user_id=user_id, amount=-take,
                      reason=req.reason)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail={"error": "already_revoked",
                                                     "message": "The free credit was already removed."})
    balance = db.query(User.credits).filter(User.id == user_id).scalar()
    return {"ok": True, "user_id": user_id, "removed": take, "credits": balance}


# The verification report's retry flag, read in SQL so a list or the overview
# never loads a generation's files. json.dumps writes it exactly like this.
_RETRIED_SQL = '%"retried": true%'


def _json_dict(text: Optional[str]) -> dict:
    try:
        value = json.loads(text) if text else {}
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


# A GTA VI generation, read in SQL: json.dumps writes the key exactly so, and a
# request that quotes it is stored with its quotes escaped.
_GTA6_SQL = f'%"platform": "{platforms.GTA6}"%'


def _generation_facts(db: Session, since: datetime) -> "list[admin_metrics.GenFact]":
    """Every generation since `since`, as the overview reads it — token usage,
    outcome, retry flag, framework and chat — without the output payload."""
    rows = (db.query(Generation.id, Generation.created_at, Generation.user_id, Generation.type,
                     Generation.model, Generation.tier, Generation.token_usage,
                     _live_credits(Generation.credits_charged, Generation.credit_unit).label("credits_charged"),
                     Generation.output.is_(None).label("failed"),
                     Generation.output.like(_RETRIED_SQL).label("retried"),
                     Generation.input_params, Generation.image_count)
            .filter(Generation.created_at >= since).all())
    facts = []
    for r in rows:
        params = _json_dict(r.input_params)
        conversation_id = params.get("conversation_id")
        facts.append(admin_metrics.GenFact(
            id=r.id, created_at=r.created_at, user_id=r.user_id, type=r.type, model=with_tier(r.model, r.tier),
            usage=_json_dict(r.token_usage) or None, credits_charged=r.credits_charged or 0,
            failed=bool(r.failed), retried=bool(r.retried) and not r.failed,
            framework=params.get("framework") or params.get("to_framework"),
            conversation_id=conversation_id if isinstance(conversation_id, int) else None,
            image_count=r.image_count or 0, platform=params.get("platform"),
        ))
    return facts


def _paid_purchase_facts(db: Session, since: datetime) -> "list[admin_metrics.PurchaseFact]":
    facts = []
    for p in db.query(Purchase).filter(Purchase.payment_status == "paid").all():
        paid_at = p.purchased_at or p.granted_at or p.created_at
        if paid_at is None or paid_at < since:
            continue
        facts.append(admin_metrics.PurchaseFact(
            paid_at=paid_at, amount_cents=p.amount_paid if p.amount_paid is not None else p.amount,
            credits_purchased=credits_v2.to_live(p.credits_purchased, p.credit_unit),
            credits_granted=credits_v2.to_live(p.credits_granted or p.credits_purchased, p.credit_unit),
            user_id=p.user_id))
    return facts


@app.get("/admin/overview", tags=["admin"])
async def admin_overview(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """The admin panel's first tab, all in EUR: cards for today / 7 days / 30
    days, the daily series behind the charts, the framework split, failure and
    retry rates, and the per-tier cost table (free plan calls counted with the
    build they led to). See admin_metrics.overview."""
    now = datetime.utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    since = min(today - timedelta(days=days - 1), now - timedelta(days=30))
    users = db.query(User.created_at, User.is_admin).filter(User.created_at >= since).all()
    out = admin_metrics.overview(
        _paid_purchase_facts(db, since), _generation_facts(db, since),
        [(u.created_at, bool(u.is_admin)) for u in users], now, days=days,
        plan_type=chat_store.PLAN_GENERATION_TYPE,
        plan_ceiling_usd=usage_cost_usd(PLAN_MODEL, {"output_tokens": PLAN_MAX_TOKENS}),
    )
    out["black_friday"] = _black_friday_summary(db)
    out["christmas"] = _christmas_summary(db)
    out["prices_2027"] = _prices_2027_summary(db)
    out["first_builds"] = _first_builds_summary(db)
    out["price_schedule"] = _price_schedule_summary(db)
    out["meta_tracking"] = meta_tracking.admin_summary(db, now)
    return out


def _first_builds_summary(db: Session, days: int = 30) -> dict:
    """The guided first build's measure (first_build.py): the Down rate of
    users' first delivered builds against every other build — the last
    `days` days, the `days` days before the change went live and since — and
    what became of the Plan step's questions since then. Admins' builds are
    left out (the owner's own tests). A first build is a user's earliest
    delivered build of all time."""
    now = datetime.utcnow()
    mark = db.get(FeatureMark, first_build.FEATURE)
    since = mark.started_at if mark is not None else None
    start = now - timedelta(days=days)
    if since is not None:
        start = min(start, since - timedelta(days=days))
    not_admin = or_(User.is_admin.is_(None), User.is_admin.is_(False))
    delivered = (Generation.type == "script", Generation.output.isnot(None))
    first_ids = {gid for (gid,) in db.query(func.min(Generation.id)).filter(*delivered)
                 .group_by(Generation.user_id).all()}
    builds = (db.query(Generation.id, Generation.created_at, GenerationFeedback.rating)
              .join(User, User.id == Generation.user_id)
              .outerjoin(GenerationFeedback, and_(GenerationFeedback.generation_id == Generation.id,
                                                  GenerationFeedback.user_id == Generation.user_id))
              .filter(*delivered, Generation.created_at >= start, not_admin).all())
    out = first_build.first_build_stats([(g, c, r) for g, c, r in builds], first_ids, now, since, days)
    gates = []
    if since is not None:
        gates = (db.query(GuidedGate.id, GuidedGate.outcome, GuidedGate.conversation_id, GuidedGate.message_id)
                 .join(User, User.id == GuidedGate.user_id)
                 .filter(GuidedGate.created_at >= since, not_admin).all())
    built: dict = {}
    if gates:
        conv_ids = {g.conversation_id for g in gates}
        build_msgs = (db.query(ChatMessage.conversation_id, ChatMessage.id, ChatMessage.generation_id)
                      .filter(ChatMessage.conversation_id.in_(conv_ids), ChatMessage.kind == "build",
                              ChatMessage.generation_id.isnot(None))
                      .order_by(ChatMessage.id).all())
        by_conv: dict = {}
        for m in build_msgs:
            by_conv.setdefault(m.conversation_id, []).append(m)
        firsts = {}
        for g in gates:
            hit = next((m for m in by_conv.get(g.conversation_id, ()) if m.id > (g.message_id or 0)), None)
            if hit is not None:
                firsts[g.id] = hit.generation_id
        ratings = dict(db.query(GenerationFeedback.generation_id, GenerationFeedback.rating)
                       .filter(GenerationFeedback.generation_id.in_(set(firsts.values()))).all()) if firsts else {}
        built = {gid: ratings.get(gen_id, "") for gid, gen_id in firsts.items()}
    out["questions"] = first_build.gate_funnel([(g.id, g.outcome) for g in gates], built)
    return out


def _price_schedule_summary(db: Session) -> dict:
    """Admin → Overview's "Active prices" line: the price table in force on
    the server's clock, the next one and when it takes over
    (pricing.price_schedule), and how many live monthly plans started under an
    earlier table — they go on billing what they were sold at; nothing moves
    them."""
    schedule = pricing.price_schedule()
    active_from = pricing.price_table()["valid_from"].astimezone(timezone.utc).replace(tzinfo=None)
    earlier = db.query(func.count(Subscription.id)).filter(
        Subscription.status.in_(_LIVE), Subscription.stripe_subscription_id.isnot(None),
        Subscription.created_at < active_from,
    ).scalar()
    return {**schedule, "subscriptions_on_earlier_table": int(earlier or 0)}


def _prices_2027_summary(db: Session) -> dict:
    """The 2027 prices block of the admin overview: the switch's state on the
    server's clock, what it is computed from (the cost basis, the margins, the
    VAT rate) and — once the cost basis is measured — every product's old and
    new price with what a credit nets and the margin that leaves, whether an
    RPForge 2.0 build pays for itself, and how many live plans still bill a
    2026 rate. Before the basis is measured there is no table: the flag turns
    nothing on (pricing.prices_2027_status)."""
    now = datetime.now(timezone.utc)
    ready = pricing.prices_2027_ready()
    on_2026_rate = db.query(func.count(Subscription.id)).filter(
        Subscription.status.in_(_LIVE), Subscription.stripe_subscription_id.isnot(None),
        Subscription.created_at < pricing.PRICES_2027_STARTS_AT.astimezone(timezone.utc).replace(tzinfo=None),
    ).scalar()
    return {
        **pricing.prices_2027_catalog(now),
        "enabled": pricing.prices_2027_enabled(),
        "ready": ready,
        "vat_rate": pricing.VAT_RATE,
        "grace_ends_at": pricing.PRICES_2027_GRACE_ENDS_AT.isoformat().replace("+00:00", "Z"),
        "margins": dict(pricing.PRICES_2027["margins"]),
        "cost_avg_eur": pricing.PRICES_2027["cost_avg"],
        "cost_p90_eur": pricing.PRICES_2027["cost_p90"],
        "rows": pricing.prices_2027_table() if ready else [],
        "pro_build": pricing.pro_build_2027(TIERS["pro"]["credits"]) if ready else None,
        "subscriptions_on_2026_rate": int(on_2026_rate or 0),
    }


def _christmas_summary(db: Session) -> dict:
    """The Christmas block of the admin overview, like Black Friday's: the
    promo's state on the server's clock and, over all time, the paid packs
    bought under it and the bonus credits they granted. No plans: Christmas
    has no subscription perk."""
    paid, bonus = db.query(func.count(Purchase.id), func.coalesce(func.sum(Purchase.promo_bonus_credits), 0)).filter(
        Purchase.promo == pricing.CHRISTMAS_PROMO_ID, Purchase.payment_status == "paid").one()
    return {
        **pricing.christmas_catalog(datetime.now(timezone.utc)),
        "enabled": pricing.christmas_enabled(),
        "purchases": int(paid or 0),
        "bonus_credits": int(bonus or 0),
    }


def _black_friday_summary(db: Session) -> dict:
    """The Black Friday block of the admin overview: the promo's state on the
    server's clock (off / scheduled / live / ended, pricing.black_friday_status)
    and, over all time, the paid packs bought under it and the bonus credits
    they granted."""
    paid, bonus = db.query(func.count(Purchase.id), func.coalesce(func.sum(Purchase.promo_bonus_credits), 0)).filter(
        Purchase.promo == pricing.BLACK_FRIDAY_PROMO_ID, Purchase.payment_status == "paid").one()
    # Plans started under the promo and paid at least once (their perk applies
    # to the renewals that follow).
    subs = db.query(func.count(Subscription.id)).filter(
        Subscription.promo == pricing.BLACK_FRIDAY_PROMO_ID, Subscription.first_paid_at.isnot(None)).scalar()
    return {
        **pricing.black_friday_catalog(datetime.now(timezone.utc)),
        "enabled": pricing.black_friday_enabled(),
        "purchases": int(paid or 0),
        "bonus_credits": int(bonus or 0),
        "subscriptions": int(subs or 0),
        "rollover_months_total": pricing.BLACK_FRIDAY_ROLLOVER_MONTHS,
    }


def _typed_id(text: str) -> Optional[int]:
    """A row id typed into an admin search box, or None: ASCII digits, few
    enough to be an id. Never `str.isdigit`, which is true for '²' (int()
    raises on it) and for other scripts' digits (int() reads them)."""
    text = text.strip()
    return int(text) if text.isascii() and text.isdecimal() and len(text) <= 12 else None


def _user_id_query(needle: str) -> Optional[int]:
    """'user:42' → 42 (the admin lists' way to search one account by id)."""
    return _typed_id(needle[5:]) if needle.lower().startswith("user:") else None


_GENERATION_KINDS = {"convert": "Convert", "chat_plan": "Plan", "script_prompt": "Prompt", "fix": "Fix",
                     "ui_edit": "UI edit", "ui_redesign": "UI redesign", HANDLING_TYPE: "Handling"}


def _generation_title(gen_type: str, params: dict) -> str:
    if gen_type == "convert":
        src, dst = params.get("from_framework"), params.get("to_framework")
        return f"Convert {src} → {dst}" if src and dst else "Convert"
    if gen_type == "fix":
        return f"Fix: {params.get('source_name') or 'pasted code'}"
    if gen_type == HANDLING_TYPE:
        preset = handling_tune.PRESETS.get(params.get("preset"), ("",))[0]
        name = handling_tune.shown_name(str(params.get("handling_name") or ""))
        return f"Handling: {name}" + (f" · {preset}" if preset else "")
    if gen_type in ui_versions.UI_GENERATION_TYPES:
        what = "New design" if gen_type == ui_versions.REDESIGN_TYPE else "UI edit"
        return f"{what} of #{params.get('generation_id')}"
    text = params.get("description") or params.get("text") or params.get("idea") or ""
    if not text and isinstance(params.get("messages"), list) and params["messages"]:
        text = (params["messages"][-1] or {}).get("content", "")
    if text:
        return script_title(text)
    return gen_type.replace("_", " ").capitalize()


@app.get("/admin/generations", tags=["admin"])
async def admin_generations(
    q: Optional[str] = Query(None, max_length=200),
    type: Optional[str] = Query(None, max_length=40),
    status_filter: Optional[str] = Query(None, alias="status", pattern="^(ok|failed)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=1_000_000),
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """Recent generations, newest first, for the admin list. `q` searches:
    '#123' a generation id, 'user:7' an account id, plain digits either, and
    anything else the email (contains, any case). Free chat plans only appear
    with type=chat_plan. Rows carry the API cost in EUR, never the output, and
    a failed one why it delivered nothing (`failure`, _failure_record; null on
    rows from before 2026-10-28)."""
    query = (db.query(Generation.id, Generation.created_at, Generation.user_id, Generation.type,
                      Generation.model, Generation.tier, Generation.token_usage, Generation.credits_charged,
                      Generation.credit_unit, Generation.credits_quoted,
                      Generation.input_params, Generation.failure, Generation.stop_reason,
                      Generation.output_tokens, Generation.attempts, Generation.last_stage,
                      Generation.image_count, Generation.output.is_(None).label("failed"),
                      Generation.output.like(_RETRIED_SQL).label("retried"), User.email,
                      Generation.est_cost_eur, Generation.actual_cost_eur, Generation.revenue_eur,
                      Generation.margin_eur, Generation.margin_pct, Generation.net_per_credit_eur,
                      Generation.revenue_source, Generation.est_input_tokens, Generation.est_output_tokens)
             .join(User, User.id == Generation.user_id))
    if type:
        query = query.filter(Generation.type == type)
    else:
        query = query.filter(Generation.type != chat_store.PLAN_GENERATION_TYPE)
    if status_filter == "failed":
        query = query.filter(Generation.output.is_(None))
    elif status_filter == "ok":
        query = query.filter(Generation.output.isnot(None))
    needle = (q or "").strip()
    user_id = _user_id_query(needle)
    row_id = _typed_id(needle[1:]) if needle.startswith("#") else None
    either = _typed_id(needle)
    if row_id is not None:
        query = query.filter(Generation.id == row_id)
    elif user_id is not None:
        query = query.filter(Generation.user_id == user_id)
    elif either is not None:
        query = query.filter(or_(Generation.id == either, Generation.user_id == either))
    elif needle:
        query = query.filter(User.email.icontains(needle, autoescape=True))
    rows = (query.order_by(Generation.created_at.desc(), Generation.id.desc())
            .offset(offset).limit(limit + 1).all())
    items = []
    for r in rows[:limit]:
        params = _json_dict(r.input_params)
        # A planner call is no tier's, though its Sonnet 4.6 maps to Standard.
        planner = r.type in (chat_store.PLAN_GENERATION_TYPE, admin_metrics.PROMPT_TYPE)
        tier = None if planner else tier_for_model(with_tier(r.model, r.tier))
        kind = _GENERATION_KINDS.get(r.type) or (
            ("Update" if params.get("edit") else "Build") if r.type == "script" else r.type.capitalize())
        items.append({
            "id": r.id,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "user_id": r.user_id,
            "user_email": r.email,
            "type": r.type,
            "kind": kind,
            "title": _generation_title(r.type, params),
            "tier": tier,
            "tier_label": tier_label(tier),
            "model": r.model,
            "framework": admin_metrics.normalize_framework(params.get("framework") or params.get("to_framework")),
            "status": "failed" if r.failed else "ok",
            "failure": r.failure if r.failed else None,
            # How the run went (2026-11-30): every model call's stop reason, the
            # output tokens billed, the calls made and the stage it ended in.
            "stop_reason": r.stop_reason, "output_tokens": r.output_tokens, "attempts": r.attempts,
            "last_stage": r.last_stage,
            # Which tool ran and where a run ended (2026-12-06): generate /
            # screenshot / convert / fix / design / handling / plan, and
            # generate / validate / correct; the input tokens beside the output.
            "flow": admin_metrics.generation_flow(r.type, r.image_count),
            "stage": admin_metrics.run_stage(r.last_stage),
            "input_tokens": admin_metrics.input_tokens(_json_dict(r.token_usage)),
            "retried": bool(r.retried) and not r.failed,
            # Sent past the size gate with "Build anyway" (main._chat_build, until
            # 2026-11-30); since then a build too big for one generation is built
            # in parts or as a core first version.
            "confirm_large": params.get("confirm_large") is True,
            "parts": params.get("parts") is True,
            "core": params.get("core") is True,
            "credits_charged": r.credits_charged or 0,
            # The unit that figure is in (1 = old credits, 2 = credits v2) and,
            # for a v2 run, the quote it was held at (a metered run may be
            # charged less).
            "credit_unit": r.credit_unit or 1,
            "credits_quoted": r.credits_quoted,
            "api_cost_eur": round(usage_cost_usd(r.model, _json_dict(r.token_usage) or None)
                                  * admin_metrics.USD_TO_EUR, 4),
            # What it brought in and what it cost (2026-12-07, _stamp_money):
            # the size quote's estimate, the revenue of the credits charged at
            # what a credit of their bucket nets, and the margin — negative for
            # a failed run, which is charged nothing. Null on rows from before.
            "est_cost_eur": r.est_cost_eur, "est_input_tokens": r.est_input_tokens,
            "est_output_tokens": r.est_output_tokens,
            "net_per_credit_eur": r.net_per_credit_eur, "revenue_source": r.revenue_source,
            "revenue_eur": r.revenue_eur, "margin_eur": r.margin_eur, "margin_pct": r.margin_pct,
            "conversation_id": params.get("conversation_id"),
        })
    return {"items": items, "has_more": len(rows) > limit}


@app.get("/admin/payments", tags=["admin"])
async def admin_payments(
    q: Optional[str] = Query(None, max_length=200),
    status_filter: Optional[str] = Query(None, alias="status", pattern="^(paid|pending|refunded|disputed)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=1_000_000),
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """Checkouts, newest first: paid ones, ones opened but never paid
    (pending), and paid ones refunded in full or disputed since
    (_apply_payment_reversal) — with `credits_removed`, what the reversal took
    back (its negative credit_ledger rows, which name the purchase since
    2026-12-09; None without one). `q` searches 'user:7', an email (contains,
    any case), a purchase id (prefix) or a Stripe checkout session / payment
    intent id. EUR."""
    query = db.query(Purchase, User.email).outerjoin(User, User.id == Purchase.user_id)
    if status_filter:
        query = query.filter(Purchase.payment_status == status_filter)
    needle = (q or "").strip()
    user_id = _user_id_query(needle)
    if user_id is not None:
        query = query.filter(Purchase.user_id == user_id)
    elif needle:
        query = query.filter(or_(
            User.email.icontains(needle, autoescape=True),
            Purchase.id.startswith(needle, autoescape=True),
            Purchase.stripe_session_id == needle,
            Purchase.stripe_payment_intent_id == needle,
        ))
    rows = (query.order_by(Purchase.created_at.desc(), Purchase.id.desc())
            .offset(offset).limit(limit + 1).all())
    reversed_ids = [p.id for p, _ in rows[:limit] if p.payment_status in ("refunded", "disputed")]
    removed: dict = {}
    if reversed_ids:
        for note, total in (db.query(CreditLedger.note, func.sum(CreditLedger.delta))
                            .filter(CreditLedger.reason.in_((REFUND_REASON, DISPUTE_REASON)),
                                    CreditLedger.note.in_(reversed_ids))
                            .group_by(CreditLedger.note).all()):
            removed[note] = -int(total or 0)
    items = []
    for p, email in rows[:limit]:
        paid_cents = p.amount_paid if p.amount_paid is not None else p.amount
        items.append({
            "id": p.id,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "paid_at": (p.purchased_at or p.granted_at).isoformat() if (p.purchased_at or p.granted_at) else None,
            "user_id": p.user_id,
            "user_email": email,
            "pack": p.pack,
            "pack_label": _pack_label(p.pack, p.credits_purchased),
            "credits_purchased": p.credits_purchased,
            "bonus_credits": p.bonus_credits or 0,
            "promo": p.promo,
            "promo_bonus_credits": p.promo_bonus_credits or 0,
            "credits_granted": p.credits_granted or 0,
            "credit_unit": p.credit_unit or 1,   # 1 = old credits, 2 = credits v2
            "amount_eur": round((paid_cents or 0) / 100, 2),
            "currency": (p.paid_currency or p.currency or "").upper(),
            "presentment": ({"amount": p.presentment_amount, "currency": (p.presentment_currency or "").upper()}
                            if p.presentment_amount is not None else None),
            "status": p.payment_status,
            "credits_removed": removed.get(p.id),
            "stripe_session_id": p.stripe_session_id,
            "stripe_payment_intent_id": p.stripe_payment_intent_id,
        })
    return {"items": items, "has_more": len(rows) > limit}


# ─── Admin → Crypto payments ─────────────────────────────────────────────────

def _crypto_owner_join():
    """The account an order belongs to — never one created after the order:
    SQLite hands a deleted account's id to the next signup."""
    return and_(User.id == CryptoOrder.user_id,
                or_(User.created_at.is_(None), User.created_at <= CryptoOrder.created_at))


def _crypto_order_owner(db: Session, order: CryptoOrder) -> Optional[User]:
    return db.query(User).filter(_crypto_owner_join(), CryptoOrder.id == order.id).first()


def _crypto_admin_json(o: CryptoOrder, email: Optional[str], now: datetime) -> dict:
    state = crypto_pay.shown_status(o, now)
    tx_hash = o.tx_hash or o.rejected_tx_hash
    unit = o.credit_unit or 1
    return {
        "id": o.id,
        "status": state,
        "created_at": _utc_z(o.created_at),
        "expires_at": _utc_z(o.expires_at),
        "submitted_at": _utc_z(o.submitted_at),
        "decided_at": _utc_z(o.decided_at),
        "user_id": o.user_id,
        "user_email": email,
        "pack": o.pack,
        "pack_label": _pack_label(o.pack, o.credits),
        "credits": credits_v2.to_live(o.credits, unit),
        "bonus_credits": credits_v2.to_live(o.bonus_credits or 0, unit),
        "promo": o.promo,
        "credit_unit": unit,
        "amount_eur": round(o.eur_cents / 100, 2),
        "usdc_amount": crypto_pay.usdc_text(o.usdc_cents),
        "fx_rate": o.fx_rate,
        "fx_date": o.fx_date,
        "tx_hash": tx_hash,
        "explorer_url": crypto_pay.EXPLORER_TX_URL + tx_hash if tx_hash else None,
        "auto_check": o.auto_check,
        "auto_check_detail": o.auto_check_detail,
        "checked_at": _utc_z(o.checked_at),
        "tx_block_time": _utc_z(o.tx_block_time),
        "tx_from": o.tx_from,
        "reject_reason": o.reject_reason,
        "purchase_id": o.purchase_id if state == "approved" else None,
    }


def _crypto_admin_order(db: Session, order_id: str) -> CryptoOrder:
    order = db.query(CryptoOrder).filter(CryptoOrder.id == order_id).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def _crypto_admin_row(db: Session, order: CryptoOrder, now: datetime) -> dict:
    owner = _crypto_order_owner(db, order)
    return _crypto_admin_json(order, owner.email if owner is not None else None, now)


@app.get("/admin/crypto/orders", tags=["admin"])
async def admin_crypto_orders(
    q: Optional[str] = Query(None, max_length=200),
    status_filter: Optional[str] = Query(None, alias="status",
                                         pattern="^(submitted|pending|approved|rejected|expired)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=1_000_000),
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """Crypto orders, the ones waiting for a decision first (the longest wait
    on top), then the ones waiting for a transaction hash, then the rest,
    newest first. `q` searches 'user:7', an email (contains, any case), an
    order id (prefix) or a transaction hash. `config` says whether crypto
    payments are on and, when they are not, what is missing; it never holds
    the address or the node's URL."""
    now = datetime.utcnow()
    crypto_pay.expire_due(db, now)
    db.commit()
    query = db.query(CryptoOrder, User.email).outerjoin(User, _crypto_owner_join())
    if status_filter:
        query = query.filter(CryptoOrder.status == status_filter)
    needle = (q or "").strip()
    user_id = _user_id_query(needle)
    if user_id is not None:
        query = query.filter(CryptoOrder.user_id == user_id)
    elif needle:
        query = query.filter(or_(
            User.email.icontains(needle, autoescape=True),
            CryptoOrder.id.startswith(needle, autoescape=True),
            CryptoOrder.tx_hash == needle.lower(),
            CryptoOrder.rejected_tx_hash == needle.lower(),
        ))
    rank = case((CryptoOrder.status == "submitted", 0), (CryptoOrder.status == "pending", 1), else_=2)
    waiting_since = case((CryptoOrder.status == "submitted", CryptoOrder.submitted_at), else_=None)
    rows = (query.order_by(rank, waiting_since, CryptoOrder.created_at.desc(), CryptoOrder.id.desc())
            .offset(offset).limit(limit + 1).all())
    rate = crypto_pay.stored_rate(db, now)
    return {
        "items": [_crypto_admin_json(o, email, now) for o, email in rows[:limit]],
        "has_more": len(rows) > limit,
        "waiting": db.query(func.count(CryptoOrder.id)).filter(CryptoOrder.status == "submitted").scalar() or 0,
        "config": {
            "enabled": crypto_pay.configured() and CURRENCY == crypto_pay.PRICE_CURRENCY,
            "problems": crypto_pay.config_problems(),
            "rate": ({"usd_per_eur": str(rate.rate), "date": rate.date, "fetched_at": _utc_z(rate.fetched_at),
                      "usable": now - rate.fetched_at < crypto_pay.RATE_MAX_AGE} if rate is not None else None),
            "buffer_pct": float(crypto_pay.fx_buffer() * 100),
        },
    }


@app.post("/admin/crypto/orders/{order_id}/recheck", tags=["admin"])
async def admin_crypto_recheck(
    order_id: str,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(_require_admin),
):
    """Read the order's transaction from the network again and store the new
    verdict. Only for an order that waits for a decision."""
    order = _crypto_admin_order(db, order_id)
    if order.status != "submitted" or not order.tx_hash:
        raise HTTPException(status_code=409, detail={
            "error": "not_reviewable", "message": "Only an order that is waiting for review can be checked again."})
    now = datetime.utcnow()
    verdict = await crypto_pay.check_order(db, order, now)
    _log_admin_action(db, request, admin.id, "crypto_recheck", target_user_id=order.user_id,
                      reason=f"order {order.id}: {verdict.result or 'network not read'}")
    db.commit()
    return {"order": _crypto_admin_row(db, order, now)}


def _crypto_checkout_event(order: CryptoOrder, now: datetime) -> dict:
    """An approved crypto order in the shape _apply_credit_purchase reads — a
    paid Checkout session — so the grant, its bonuses and its once-only guards
    are the card path's own. Its ids are the order's (crypto_pay.grant_ref);
    the amount is the EUR price the order locked, and what was really sent is
    kept the way Stripe reports a foreign-currency payment."""
    ref = crypto_pay.grant_ref(order.id)
    paid_at = order.tx_block_time or now
    return {
        "id": ref,
        "type": "checkout.session.completed",
        "created": int(paid_at.replace(tzinfo=timezone.utc).timestamp()),
        "data": {"object": {
            "id": ref,
            "mode": "payment",
            "payment_status": "paid",
            "amount_total": order.eur_cents,
            "currency": crypto_pay.PRICE_CURRENCY,
            "payment_intent": None,
            "customer": None,
            "presentment_details": {"presentment_amount": order.usdc_cents, "presentment_currency": "usdc"},
            "metadata": {
                "user_id": str(order.user_id),
                "credits": str(order.credits),
                "bonus_credits": str(order.bonus_credits or 0),
                "promo": order.promo or "",
                "pack": order.pack,
                "purchase_id": order.purchase_id,
            },
        }},
    }


async def _crypto_approved(db: Session, order: CryptoOrder, user: Optional[User], granted: bool,
                           now: datetime) -> dict:
    """What an approval answers, the first time and every time after: the
    order, what its payment granted, and what became of the email (sent once
    per order — lifecycle_emails.send_crypto_approved)."""
    purchase = db.query(Purchase).filter(Purchase.id == order.purchase_id).first()
    total = credits_v2.to_live(purchase.credits_granted or 0, purchase.credit_unit) if purchase else 0
    bonus = credits_v2.to_live(purchase.bonus_credits or 0, purchase.credit_unit) if purchase else 0
    email = "no_account"
    if user is not None and purchase is not None:
        email = await lifecycle_emails.send_crypto_approved(
            db, user, order.id, credits=total, usdc=crypto_pay.usdc_text(order.usdc_cents), now=now,
            facts=_lead_facts(), frontend=email_sender._frontend_url(), backend=email_sender._base_url(),
            send=email_sender.send_lead_email)
    return {"order": _crypto_admin_json(order, user.email if user is not None else None, now),
            "granted": granted, "credits_granted": total, "bonus_credits": bonus, "email": email}


@app.post("/admin/crypto/orders/{order_id}/approve", tags=["admin"])
async def admin_crypto_approve(
    order_id: str,
    req: CryptoApproveRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(_require_admin_reauth),
):
    """Approve an order that waits for review: its credits are granted by
    _apply_credit_purchase, the function the Stripe webhook uses, from a
    Purchase row made of what the order locked. Once: the order's move to
    `approved`, its Purchase row, the audit row and the grant commit together,
    and a second approval — a double click, another admin, a retry — grants
    nothing and answers what the first one did. An order whose automatic check
    is not "match" is approved only with `confirm_unmatched`, and every
    approval names the transaction it is for (`tx_hash`): the one the admin
    saw, not whatever the order carries by the time the click arrives."""
    order = _crypto_admin_order(db, order_id)
    now = datetime.utcnow()
    user = _crypto_order_owner(db, order)
    if order.status == "approved":
        return await _crypto_approved(db, order, user, False, now)
    if order.status != "submitted" or not order.tx_hash:
        raise HTTPException(status_code=409, detail={
            "error": "not_reviewable",
            "message": "Only an order with a transaction hash that is waiting for review can be approved."})
    if crypto_pay.normalize_tx_hash(req.tx_hash) != order.tx_hash:
        raise HTTPException(status_code=409, detail={
            "error": "changed",
            "message": "This order carries another transaction hash now. Reload the list and look at it again."})
    if order.auto_check != "match" and not req.confirm_unmatched:
        raise HTTPException(status_code=409, detail={
            "error": "not_matched",
            "message": "The automatic check does not say this payment matches. Look at the transaction first; "
                       "approving it anyway has to be confirmed."})
    if user is None:
        raise HTTPException(status_code=409, detail={
            "error": "no_account",
            "message": "The account this order was made by no longer exists, so nothing can be granted. "
                       "Reject the order; if it was paid, send the payment back by hand."})
    tx_hash, usdc = order.tx_hash, crypto_pay.usdc_text(order.usdc_cents)
    purchase = Purchase(
        id=order.purchase_id, user_id=order.user_id, pack=order.pack, credits_purchased=order.credits,
        amount=order.eur_cents, currency=crypto_pay.PRICE_CURRENCY, promo=order.promo,
        promo_bonus_credits=order.bonus_credits or 0, credit_unit=order.credit_unit or 1,
        terms_accepted=True, terms_version=order.terms_version,
        refund_policy_version=order.refund_policy_version, consent_text=order.consent_text,
        accepted_at=order.accepted_at, created_at=order.created_at,
    )
    try:
        db.add(purchase)
        db.flush()   # a second approval racing this one stops here, on the row's id
        claimed = db.query(CryptoOrder).filter(
            CryptoOrder.id == order.id, CryptoOrder.status == "submitted", CryptoOrder.tx_hash == tx_hash,
        ).update({CryptoOrder.status: "approved", CryptoOrder.decided_at: now, CryptoOrder.decided_by: admin.id},
                 synchronize_session=False)
        _log_admin_action(
            db, request, admin.id, "crypto_approve", target_user_id=order.user_id,
            amount=credits_v2.to_live(order.credits + (order.bonus_credits or 0), order.credit_unit or 1),
            reason=f"order {order.id}: {usdc} USDC, tx {tx_hash}, check {order.auto_check or 'none'}")
        granted = bool(claimed) and _apply_credit_purchase(db, _crypto_checkout_event(order, now))
    except IntegrityError:
        granted = False
    except RuntimeError:
        db.rollback()
        logger.exception("crypto order %s could not be granted", order_id)
        raise HTTPException(status_code=500, detail="The order could not be granted. Nothing was changed.")
    if not granted:
        db.rollback()
        order = _crypto_admin_order(db, order_id)
        db.refresh(order)
        if order.status == "approved":
            return await _crypto_approved(db, order, _crypto_order_owner(db, order), False, now)
        raise HTTPException(status_code=409, detail={
            "error": "changed", "message": "This order changed while you were looking at it. Reload the list."})
    db.refresh(order)
    logger.info("crypto.approved order=%s user=%s admin=%s usdc=%s check=%s",
                order.id, order.user_id, admin.id, usdc, order.auto_check)
    return await _crypto_approved(db, order, user, True, now)


@app.post("/admin/crypto/orders/{order_id}/reject", tags=["admin"])
async def admin_crypto_reject(
    order_id: str,
    req: CryptoRejectRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(_require_admin),
):
    """Close an open order without granting anything. The reason is shown to
    the user on the order. Its transaction hash is released, so a payment
    entered on the wrong order can be entered on another one."""
    order = _crypto_admin_order(db, order_id)
    now = datetime.utcnow()
    crypto_pay.expire_due(db, now)
    if not crypto_pay.reject(db, order.id, admin.id, req.reason, now):
        db.rollback()
        db.refresh(order)
        words = ("This order was approved and its credits were granted. It can no longer be rejected."
                 if order.status == "approved" else "This order is already closed.")
        raise HTTPException(status_code=409, detail={"error": "closed", "message": words})
    _log_admin_action(db, request, admin.id, "crypto_reject", target_user_id=order.user_id,
                      reason=f"order {order.id}: {req.reason}"[:500])
    db.commit()
    db.refresh(order)
    logger.info("crypto.rejected order=%s user=%s admin=%s", order.id, order.user_id, admin.id)
    return {"order": _crypto_admin_row(db, order, now)}


@app.get("/admin/leads", tags=["admin"])
async def admin_leads(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """The email leads: the funnel's counts, then a page of leads (newest first)."""
    rows = db.query(Lead).order_by(Lead.id.desc()).offset(offset).limit(limit).all()
    return {
        "funnel": leads.funnel(db),
        "emails_enabled": leads.enabled(),
        "items": [{
            "id": r.id, "email": r.email, "status": r.status, "source_page": r.source_page,
            "created_at": _iso(r.created_at), "consent_at": _iso(r.consent_at),
            "confirmed_at": _iso(r.confirmed_at), "unsubscribed_at": _iso(r.unsubscribed_at),
            "viewed_pricing_at": _iso(r.viewed_pricing_at), "signed_up_at": _iso(r.signed_up_at),
            "paid_at": _iso(r.paid_at), "user_id": r.user_id, "emails_sent": r.emails_sent,
            "last_email_at": _iso(r.last_email_at),
        } for r in rows],
    }


@app.get("/admin/checker", tags=["admin"])
async def admin_checker(db: Session = Depends(get_db), _: User = Depends(_require_admin)):
    """The free Script Checker's counters: checks by mode, every rule with the
    checks it fired in, clicks on the links under a result."""
    return checker_stats.admin_view(db, script_checker.RULES)


@app.get("/admin/feedback", tags=["admin"])
async def admin_feedback(
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """Script ratings: totals over all of them, then a page of the ratings
    themselves (latest change first) with what was rated and by whom."""
    limit = max(1, min(limit, 200))
    rows = (
        db.query(GenerationFeedback, Generation, User.email)
        .outerjoin(Generation, Generation.id == GenerationFeedback.generation_id)
        .outerjoin(User, User.id == GenerationFeedback.user_id)
        .order_by(GenerationFeedback.updated_at.desc(), GenerationFeedback.id.desc())
        .offset(max(0, offset))
        .limit(limit)
        .all()
    )
    return {
        "summary": feedback_store.feedback_summary(db),
        "items": [feedback_store.serialize_admin_feedback(fb, gen, email) for fb, gen, email in rows],
    }


@app.get("/admin/survey", tags=["admin"])
async def admin_survey(
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """The product survey: who can be sent it, and every survey sent so far
    (latest first) with its answers. Surveys of users who no longer exist are
    left out. The token hash is never returned."""
    now = datetime.utcnow()
    rows = (
        db.query(ProductSurvey, User.email)
        .join(User, User.id == ProductSurvey.user_id)
        .order_by(ProductSurvey.sent_at.desc(), ProductSurvey.id.desc())
        .all()
    )
    return {
        "eligible": feedback_store.eligible_survey_users(db),
        "surveys": [feedback_store.serialize_survey(s, email, now) for s, email in rows],
    }


@app.post("/admin/survey/send", tags=["admin"])
async def admin_survey_send(
    req: SurveySendRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin),
):
    """Email the one-time product survey to the chosen users (duplicates
    ignored, order kept). Once per user, ever: each survey row is committed
    BEFORE its email goes out and its unique user_id is the gate, so two admins
    clicking at once can't both email someone. When the email can't be sent the
    row is deleted again and the user stays eligible. Every email sent is
    logged to admin_actions as send_survey. Credits are not involved."""
    admin_id = current_admin.id
    sent, skipped, failed = [], [], []
    for user_id in dict.fromkeys(req.user_ids):
        user = db.query(User).filter(User.id == user_id).first()
        reason = "not_found" if user is None else feedback_store.survey_ineligibility(db, user)
        if reason:
            skipped.append({"user_id": user_id, "reason": reason})
            continue
        email = user.email
        token, token_hash = feedback_store.new_survey_token()
        survey = ProductSurvey(user_id=user_id, token_hash=token_hash, sent_by=admin_id)
        db.add(survey)
        try:
            db.commit()
        except IntegrityError:
            # Another send for this user got its row in first.
            db.rollback()
            skipped.append({"user_id": user_id, "reason": "already_asked"})
            continue
        if not await send_survey_email(email, token):
            db.delete(survey)
            db.commit()
            failed.append(user_id)
            continue
        _log_admin_action(db, request, admin_id, "send_survey", target_user_id=user_id)
        db.commit()
        sent.append(user_id)
    return {"sent": sent, "skipped": skipped, "failed": failed}


def _apply_credit_change(db: Session, user_id: int, delta: int) -> "tuple[int, int]":
    """Move the account's paid balance by `delta`, never below 0, and return
    (before, after). A compare-and-swap — `UPDATE … WHERE credits = <read>` —
    retried when a generation charged the account between the read and the
    write, so that charge is never overwritten and `after - before` is exactly
    what changed (a removal larger than the balance takes it to 0 and changes
    it by the balance). Leaves the transaction open; the caller commits."""
    for _ in range(_CREDIT_ADJUST_ATTEMPTS):
        before = db.query(User.credits).filter(User.id == user_id).scalar()
        if before is None:
            db.rollback()
            raise HTTPException(status_code=404, detail="User not found")
        after = max(before + delta, 0)
        if after == before:
            db.rollback()
            raise HTTPException(status_code=409, detail={
                "error": "nothing_to_remove", "message": "The balance is already 0, so there is nothing to remove."})
        if db.query(User).filter(User.id == user_id, User.credits == before).update(
                {User.credits: after}, synchronize_session=False):
            return before, after
    db.rollback()
    raise HTTPException(status_code=409, detail={
        "error": "balance_changing", "message": "The balance changed while saving. Nothing was changed — try again."})


def _credit_adjustment(row: AdminAction, admin_email: Optional[str]) -> dict:
    return {"id": row.id, "delta": row.amount, "reason": row.reason, "admin_id": row.actor_id,
            "admin_email": admin_email, "created_at": _iso(row.created_at)}


@app.post("/admin/users/{user_id}/adjust-credits", tags=["admin"])
async def admin_adjust_credits(
    user_id: int,
    req: AdjustCreditsRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin_reauth),
):
    """Add (positive `delta`) or remove (negative) paid credits, with the
    admin's reason. The balance never goes below 0: a removal larger than the
    balance takes it to 0, and one from a balance of 0 is refused (409
    `nothing_to_remove`). The change and its audit row — admin, user, the delta
    applied, the reason, the time, the IP — are one transaction. When the
    floor cut the removal, the reason starts with what was asked and what the
    balance was, so the record says both."""
    if db.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")
    before, after = _apply_credit_change(db, user_id, req.delta)
    applied = after - before
    reason = req.reason if applied == req.delta else f"asked {req.delta:+d}, the balance was {before} — {req.reason}"
    row = _log_admin_action(db, request, current_admin.id, CREDIT_ADJUST_ACTION,
                            target_user_id=user_id, amount=applied, reason=reason)
    db.commit()
    logger.info("credits.admin_adjust user=%s admin=%s delta=%+d requested=%+d balance=%s",
                user_id, current_admin.id, applied, req.delta, after)
    return {"ok": True, "user_id": user_id, "delta": applied, "requested": req.delta, "credits": after,
            "adjustment": _credit_adjustment(row, current_admin.email)}


@app.get("/admin/users/{user_id}/credit-adjustments", tags=["admin"])
async def admin_credit_adjustments(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """The account's last CREDIT_ADJUSTMENTS_SHOWN admin credit adjustments,
    newest first, with who made each. Rows from before the account was created
    are left out: SQLite reuses a deleted account's id, and the audit log keeps
    that account's rows."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    query = db.query(AdminAction).filter(AdminAction.target_user_id == user_id,
                                         AdminAction.action == CREDIT_ADJUST_ACTION)
    if user.created_at is not None:
        query = query.filter(AdminAction.created_at >= user.created_at)
    rows = query.order_by(AdminAction.id.desc()).limit(CREDIT_ADJUSTMENTS_SHOWN).all()
    actors = {r.actor_id for r in rows}
    emails = dict(db.query(User.id, User.email).filter(User.id.in_(actors)).all()) if actors else {}
    return {"user_id": user_id, "credits": user.credits,
            "adjustments": [_credit_adjustment(r, emails.get(r.actor_id)) for r in rows]}


@app.post("/admin/grant-trial", tags=["admin"])
async def admin_grant_trial(
    req: GrantTrialRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin_reauth),
):
    """Give a tester a trial bucket: `credits` (1–10, default 5) Standard-only
    credits that expire after `days` (default 7). Once per user, ever — a second
    grant is refused even after the first was spent or expired. The grant is one
    conditional UPDATE on `trial_granted_at IS NULL`, so two admins clicking at
    once can't both grant. Paid `credits` are never touched. Logged to
    admin_actions (who, when, how much, for how long)."""
    email = normalize_email(req.email)
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    now = datetime.utcnow()
    expires_at = now + timedelta(days=req.days)
    # `credits` counts Standard builds: under credits v2 each is what a
    # Standard build costs today (credits_v2.old_credit), 1 until then.
    amount = req.credits * credits_v2.old_credit()
    granted = (
        db.query(User)
        .filter(User.id == user.id, User.trial_granted_at == None)  # noqa: E711
        .update({User.trial_credits: amount, User.trial_expires_at: expires_at,
                 User.trial_granted_at: now}, synchronize_session=False)
    )
    if not granted:
        db.rollback()
        raise HTTPException(status_code=409, detail={
            "error": "trial_already_granted",
            "message": f"{user.email} already had a trial. Each user can get one trial grant.",
        })
    note = f"{req.days} day{'s' if req.days != 1 else ''}, expires {expires_at.isoformat(timespec='minutes')} UTC"
    reason = (req.reason or "").strip()
    _log_admin_action(db, request, current_admin.id, "grant_trial", target_user_id=user.id,
                      amount=amount, reason=f"{note} — {reason}" if reason else note)
    db.commit()
    return {"ok": True, "user_id": user.id, "email": user.email,
            "trial_credits": amount, "trial_expires_at": expires_at.isoformat()}


@app.post("/admin/toggle-admin", tags=["admin"])
async def admin_toggle_admin(
    req: ToggleAdminRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin_reauth),
):
    if req.user_id == current_admin.id:
        raise HTTPException(status_code=400, detail="Cannot modify your own admin status")
    user = db.query(User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_admin = not user.is_admin
    if not user.is_admin:
        # Losing admin rights ends their admin sessions at once.
        db.query(AdminSession).filter(AdminSession.user_id == user.id).delete(synchronize_session=False)
    _log_admin_action(db, request, current_admin.id, "toggle_admin",
                      target_user_id=user.id, amount=int(user.is_admin), reason=req.reason)
    db.commit()
    return {"ok": True, "user_id": user.id, "is_admin": user.is_admin}


@app.delete("/admin/users/{user_id}", tags=["admin"])
async def admin_delete_user(
    user_id: int,
    request: Request,
    reason: str = Query("", max_length=500),
    db: Session = Depends(get_db),
    current_admin: User = Depends(_require_admin_reauth),
):
    if user_id == current_admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    # A live monthly plan is cancelled at Stripe first: a deleted account must
    # never be charged again. If Stripe can't be reached, nothing is deleted.
    for sub in db.query(Subscription).filter(Subscription.user_id == user_id,
                                             Subscription.stripe_subscription_id.isnot(None),
                                             Subscription.status.in_(_LIVE)).all():
        try:
            await run_in_threadpool(stripe_handler.cancel_now, sub.stripe_subscription_id)
        except Exception:
            logger.exception("could not cancel subscription %s of user %s", sub.stripe_subscription_id, user_id)
            raise HTTPException(status_code=502, detail="Couldn't cancel this user's Stripe subscription, "
                                                        "so nothing was deleted. Try again.")
    # An open checkout could still be paid after the account is gone: close
    # it — a plan's or a pack's (a pack's stayed open until 2026-11-18, and
    # paid then it charged a card for an account that no longer exists).
    await _close_checkouts_of(db, [user_id])
    # The Stripe Customer goes once the account is gone (below): its email and
    # saved cards are the account's data; Stripe keeps the payments.
    customers = {user.stripe_customer_id} | {
        r[0] for r in db.query(Subscription.stripe_customer_id).filter(Subscription.user_id == user_id)}
    customers.discard(None)
    # Their subscription rows go (a reused id must not inherit a plan); the paid
    # months stay as Purchase rows like every payment. A plan paid after this
    # anyway is cancelled and refunded by the webhook. Their leads go too.
    db.query(Subscription).filter(Subscription.user_id == user_id).delete(synchronize_session=False)
    leads.delete_for_user(db, user_id, user.email)
    conv_ids = [c.id for c in db.query(Conversation.id).filter(Conversation.user_id == user_id).all()]
    if conv_ids:
        db.query(ChatMessage).filter(ChatMessage.conversation_id.in_(conv_ids)).delete(synchronize_session=False)
        db.query(Conversation).filter(Conversation.id.in_(conv_ids)).delete(synchronize_session=False)
    # Paired servers, their tokens and deploy history go too: SQLite reuses the
    # id, and a new account must not inherit someone's servers. Purchase and
    # LaunchBonus rows are the payment record and deliberately stay. Ledger rows
    # go: a leftover signup_bonus would deny a reused id its own bonus.
    db.query(CreditLedger).filter(CreditLedger.user_id == user_id).delete(synchronize_session=False)
    # Hold rows too: the sweeper must never pay a reused id for a deleted
    # account's open hold.
    db.query(CreditHold).filter(CreditHold.user_id == user_id).delete(synchronize_session=False)
    # And its jobs' rows (generation_jobs): one of them may hold a plan, and
    # none is to be started again for an account that is gone.
    db.query(GenerationJob).filter(GenerationJob.user_id == user_id).delete(synchronize_session=False)
    # Feedback goes too: a reused id must not inherit someone's ratings, or count
    # as already asked the one-time survey.
    db.query(GenerationFeedback).filter(GenerationFeedback.user_id == user_id).delete(synchronize_session=False)
    db.query(ProductSurvey).filter(ProductSurvey.user_id == user_id).delete(synchronize_session=False)
    # And the record of the automatic emails they were sent.
    db.query(UserEmail).filter(UserEmail.user_id == user_id).delete(synchronize_session=False)
    # Meta tracking's rows: a checkout's browser context and its send record.
    db.query(MetaEvent).filter(MetaEvent.user_id == user_id).delete(synchronize_session=False)
    # Open crypto orders are closed (nobody could receive their credits); the
    # ones a payment was entered on stay, like Purchase rows.
    crypto_pay.close_for_user(db, user_id, datetime.utcnow())
    # Their screenshots too (rows and any bytes still kept).
    image_store.delete_for_user(db, user_id)
    db.query(Deployment).filter(Deployment.user_id == user_id).delete(synchronize_session=False)
    db.query(DeployPairCode).filter(DeployPairCode.user_id == user_id).delete(synchronize_session=False)
    db.query(DeployServer).filter(DeployServer.user_id == user_id).delete(synchronize_session=False)
    ui_versions.delete_for_user(db, user_id)
    db.query(Generation).filter(Generation.user_id == user_id).delete()
    visit_ids = [r.id for r in db.query(SiteSession.id).filter(SiteSession.user_id == user_id).all()]
    if visit_ids:
        db.query(SiteEvent).filter(SiteEvent.session_id.in_(visit_ids)).delete(synchronize_session=False)
    db.query(SiteSession).filter(SiteSession.user_id == user_id).delete(synchronize_session=False)
    # An admin's authenticator and sessions go with the account.
    db.query(AdminMfa).filter(AdminMfa.user_id == user_id).delete(synchronize_session=False)
    db.query(AdminSession).filter(AdminSession.user_id == user_id).delete(synchronize_session=False)
    # The abuse guard's records of the account: on SQLite the next signup takes
    # the same id, and had inherited this one's ban, strikes and calls.
    for model in (ModelCall, AbuseStrike, AccountSuspension, AbuseAlert):
        db.query(model).filter(model.user_id == user_id).delete(synchronize_session=False)
    email = user.email
    db.delete(user)
    _log_admin_action(db, request, current_admin.id, "delete_user", target_user_id=user_id, reason=reason)
    db.commit()
    # Their Resend contact goes too (a no-op unless the contact sync is on).
    await resend_contacts.remove_contact(email)
    # And their Stripe Customer, now that no plan is left on it. Best effort:
    # the account is gone either way, and a failure is logged for the owner.
    for customer_id in sorted(customers):
        try:
            await run_in_threadpool(stripe_handler.delete_customer, customer_id)
        except Exception:
            logger.exception("deleted user %s: could not delete Stripe customer %s — delete it in Stripe",
                             user_id, customer_id)
    return {"ok": True}


class AbuseActionRequest(BaseModel):
    reason: str = Field(default="", max_length=500)


def _abuse_target(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@app.get("/admin/abuse", tags=["admin"])
async def admin_abuse(db: Session = Depends(get_db), _: User = Depends(_require_admin)):
    """Admin → Abuse: strikes, suspensions, flagged signups, each account's
    free and refunded spend in the budget window, the emails sent and every
    threshold in force (abuse_guard.admin_view)."""
    return abuse_guard.admin_view(db, datetime.utcnow())


@app.post("/admin/abuse/users/{user_id}/unsuspend", tags=["admin"])
async def admin_abuse_unsuspend(user_id: int, req: AbuseActionRequest, request: Request,
                                db: Session = Depends(get_db), admin: User = Depends(_require_admin_reauth)):
    """Lift every suspension or ban in force on the account. Its strikes stay
    (Clear strikes removes them); the ones that led to a suspension are spent."""
    _abuse_target(db, user_id)
    lifted = abuse_guard.lift_blocks(db, user_id, admin.id, datetime.utcnow())
    _log_admin_action(db, request, admin.id, "abuse_unsuspend", target_user_id=user_id, amount=lifted,
                      reason=req.reason)
    db.commit()
    return {"ok": True, "lifted": lifted}


@app.post("/admin/abuse/users/{user_id}/ban", tags=["admin"])
async def admin_abuse_ban(user_id: int, req: AbuseActionRequest, request: Request,
                          db: Session = Depends(get_db), admin: User = Depends(_require_admin_reauth)):
    """An admin's ban: no model endpoint until an admin lifts it. Login,
    history, Deploy and purchases keep working; credits are untouched."""
    user = _abuse_target(db, user_id)
    if user.is_admin:
        raise HTTPException(status_code=400, detail="Admin accounts are exempt from the abuse guard.")
    abuse_guard.ban(db, user_id, admin.id, req.reason, datetime.utcnow())
    _log_admin_action(db, request, admin.id, "abuse_ban", target_user_id=user_id, reason=req.reason)
    db.commit()
    return {"ok": True}


@app.post("/admin/abuse/users/{user_id}/clear-strikes", tags=["admin"])
async def admin_abuse_clear_strikes(user_id: int, req: AbuseActionRequest, request: Request,
                                    db: Session = Depends(get_db), admin: User = Depends(_require_admin_reauth)):
    """Mark every strike of the account cleared: none of them counts toward a
    suspension any more. A suspension in force stays until Unsuspend."""
    _abuse_target(db, user_id)
    cleared = abuse_guard.clear_strikes(db, user_id, admin.id, datetime.utcnow())
    _log_admin_action(db, request, admin.id, "abuse_clear_strikes", target_user_id=user_id, amount=cleared,
                      reason=req.reason)
    db.commit()
    return {"ok": True, "cleared": cleared}


@app.get("/admin/actions", tags=["admin"])
async def admin_actions(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
    kind: Optional[str] = Query(None, pattern="^(changes|security|views)$"),
    db: Session = Depends(get_db),
    _: User = Depends(_require_admin),
):
    """The admin audit trail, newest first: who did what, when, from which IP.
    `kind`: changes (everything but page reads and sign-in steps), security
    (2FA and re-auth events) or views (page reads); all of it when omitted."""
    query = db.query(AdminAction)
    security_actions = AdminAction.action.like("2fa%") | AdminAction.action.like("reauth%")
    if kind == "views":
        query = query.filter(AdminAction.action == "view")
    elif kind == "security":
        query = query.filter(security_actions)
    elif kind == "changes":
        query = query.filter(AdminAction.action != "view", ~security_actions)
    rows = query.order_by(AdminAction.id.desc()).offset(offset).limit(limit).all()
    ids = {a.actor_id for a in rows} | {a.target_user_id for a in rows if a.target_user_id is not None}
    emails = dict(db.query(User.id, User.email).filter(User.id.in_(ids)).all()) if ids else {}
    return [
        {
            "id": a.id,
            "actor_id": a.actor_id,
            "actor_email": emails.get(a.actor_id),
            "target_user_id": a.target_user_id,
            "target_email": emails.get(a.target_user_id),
            "action": a.action,
            "amount": a.amount,
            "reason": a.reason,
            "ip": a.ip,
            "user_agent": a.user_agent,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]


# ─── Admin two-factor authentication ──────────────────────────────────────────
#
# Setting up: POST /admin/2fa/setup with the account password → secret + QR;
# POST /admin/2fa/confirm with the first code → backup codes (shown once) and
# an admin session. After that every visit unlocks with POST /admin/2fa/verify.
# The browser keeps the session token in sessionStorage and sends it as
# X-Admin-Session. See admin_security for the rules and timeouts.

class TwoFactorPasswordRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class TwoFactorCodeRequest(BaseModel):
    code: Optional[str] = Field(default=None, max_length=16)
    backup_code: Optional[str] = Field(default=None, max_length=32)


class TwoFactorResetRequest(BaseModel):
    user_id: int


_ADMIN_LOCK_RULES = [
    (admin_security.MAX_FAILURES, timedelta(minutes=admin_security.LOCK_MINUTES)),
    (admin_security.DAILY_MAX_FAILURES, timedelta(days=1)),
]


def _refuse_if_locked(db: Session, kind: str, user: User, now: datetime) -> None:
    wait = lockout.retry_after(db, kind, str(user.id), now, _ADMIN_LOCK_RULES)
    if wait:
        raise HTTPException(status_code=429, headers={"Retry-After": str(wait)}, detail={
            "error": "locked",
            "message": f"Too many wrong attempts. Try again in {max(1, round(wait / 60))} minute(s).",
            "retry_after": wait,
        })


def _wrong(db: Session, request: Request, user: User, kind: str, action: str, now: datetime, message: str):
    lockout.record_failure(db, kind, str(user.id), client_ip(request), now)
    _log_admin_action(db, request, user.id, action)
    db.commit()
    raise HTTPException(status_code=401, detail={"error": "wrong_code", "message": message})


def _session_view(session: AdminSession, now: datetime) -> dict:
    hard_end, idle_end = admin_security.session_deadlines(session.created_at, session.last_seen_at)
    fresh = admin_security.reauth_fresh(session.reauth_at, now)
    reauth_until = session.reauth_at + timedelta(minutes=admin_security.REAUTH_MINUTES) if fresh else None
    return {
        "expires_at": hard_end.isoformat(),
        "idle_expires_at": idle_end.isoformat(),
        "reauth_until": reauth_until.isoformat() if reauth_until else None,
    }


def _start_admin_session(db: Session, request: Request, user: User, now: datetime) -> dict:
    """Open an admin session (a fresh code counts as re-auth too) and drop this
    admin's expired ones. Returns what the browser needs."""
    for old in db.query(AdminSession).filter(AdminSession.user_id == user.id).all():
        if admin_security.session_state(old.created_at, old.last_seen_at, now) != "ok":
            db.delete(old)
    token = admin_security.new_session_token()
    session = AdminSession(user_id=user.id, token_hash=admin_security.hash_token(token), created_at=now,
                           last_seen_at=now, reauth_at=now, ip=client_ip(request),
                           user_agent=(request.headers.get("user-agent") or "")[:300] or None)
    db.add(session)
    return {"admin_token": token, "session": _session_view(session, now)}


def _check_second_factor(db: Session, request: Request, user: User, mfa: AdminMfa,
                         req: TwoFactorCodeRequest, now: datetime, failed_action: str) -> str:
    """Accept an authenticator code or a backup code, each only once — the
    conditional UPDATEs are what stop two requests using the same one. Returns
    "code" or "backup_code"; raises 401 (counted toward the lockout) otherwise."""
    if req.backup_code:
        stored = json.loads(mfa.backup_codes or "[]")
        left = admin_security.use_backup_code(stored, req.backup_code)
        if left is not None and db.query(AdminMfa).filter(
                AdminMfa.id == mfa.id, AdminMfa.backup_codes == mfa.backup_codes,
        ).update({AdminMfa.backup_codes: json.dumps(left)}, synchronize_session=False):
            return "backup_code"
        _wrong(db, request, user, "admin_2fa", failed_action, now, "That backup code is not valid or was already used.")
    secret = admin_security.decrypt_secret(mfa.secret_enc)
    step = admin_security.verify_totp(secret, req.code, admin_security.unix_now(), mfa.last_step) if secret else None
    if step is not None and db.query(AdminMfa).filter(
            AdminMfa.id == mfa.id,
            (AdminMfa.last_step == None) | (AdminMfa.last_step < step),  # noqa: E711
    ).update({AdminMfa.last_step: step}, synchronize_session=False):
        return "code"
    _wrong(db, request, user, "admin_2fa", failed_action, now,
           "That code is not right. Check the time on your phone and use the newest code.")
    return ""  # unreachable: _wrong raises


@app.get("/admin/2fa/status", tags=["admin"])
async def admin_2fa_status(
    current_user: User = Depends(_require_admin_user),
    session=Depends(admin_session),
    db: Session = Depends(get_db),
):
    """Where this admin stands: set up or not, and the open admin session (if
    the request carries a live one) with its deadlines."""
    mfa = db.query(AdminMfa).filter(AdminMfa.user_id == current_user.id).first()
    enrolled = bool(mfa and mfa.confirmed_at)
    now = admin_security.utcnow()
    live = None
    if (session is not None and session.user_id == current_user.id
            and admin_security.session_state(session.created_at, session.last_seen_at, now) == "ok"):
        live = _session_view(session, now)
    return {
        "enrolled": enrolled,
        "enrolled_at": mfa.confirmed_at.isoformat() if enrolled else None,
        # A secret the current key can't read (JWT_SECRET or ADMIN_MFA_KEY
        # changed): only tools/admin_2fa_reset.py gets this admin back in.
        "readable": mfa is None or admin_security.decrypt_secret(mfa.secret_enc) is not None,
        "backup_codes_left": len(json.loads(mfa.backup_codes or "[]")) if enrolled else 0,
        "session": live,
        "idle_minutes": admin_security.IDLE_MINUTES,
        "max_hours": admin_security.MAX_HOURS,
        "reauth_minutes": admin_security.REAUTH_MINUTES,
    }


@app.post("/admin/2fa/setup", tags=["admin"])
async def admin_2fa_setup(
    req: TwoFactorPasswordRequest,
    request: Request,
    current_user: User = Depends(_require_admin_user),
    _: None = Depends(limit_admin_2fa),
    db: Session = Depends(get_db),
):
    """Step 1 of turning 2FA on: the account password again (a stolen login
    token alone can't attach an attacker's phone), then a new secret and its QR
    code. Refused once 2FA is on — reset it first."""
    now = admin_security.utcnow()
    _refuse_if_locked(db, "admin_password", current_user, now)
    mfa = db.query(AdminMfa).filter(AdminMfa.user_id == current_user.id).first()
    if mfa is not None and mfa.confirmed_at is not None:
        raise HTTPException(status_code=409, detail={
            "error": "already_enrolled",
            "message": "Two-factor is already on for this account. Reset it first to move to a new phone.",
        })
    # Counted before bcrypt yields to other requests (as in /auth/login); the
    # success path below clears it with the rest.
    lockout.count_attempt(db, [("admin_password", str(current_user.id))], client_ip(request), now)
    ok = bool(current_user.password_hash) and await run_in_threadpool(
        verify_password, req.password, current_user.password_hash)
    if not ok:
        _log_admin_action(db, request, current_user.id, "2fa_password_failed")
        db.commit()
        raise HTTPException(status_code=401, detail={
            "error": "wrong_password",
            "message": ("That password is not right. Signed in with Google and never set a password? "
                        "Log out, use “Forgot password” to set one, then come back."),
        })
    secret = admin_security.new_totp_secret()
    if mfa is None:
        mfa = AdminMfa(user_id=current_user.id, secret_enc=admin_security.encrypt_secret(secret))
        db.add(mfa)
    else:
        mfa.secret_enc = admin_security.encrypt_secret(secret)
        mfa.last_step = None
        mfa.backup_codes = None
    lockout.clear_failures(db, "admin_password", str(current_user.id))
    _log_admin_action(db, request, current_user.id, "2fa_setup_started")
    db.commit()
    uri = admin_security.otpauth_uri(secret, current_user.email)
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": admin_security.qr_svg_data_uri(uri)}


@app.post("/admin/2fa/confirm", tags=["admin"])
async def admin_2fa_confirm(
    req: TwoFactorCodeRequest,
    request: Request,
    current_user: User = Depends(_require_admin_user),
    _: None = Depends(limit_admin_2fa),
    db: Session = Depends(get_db),
):
    """Step 2: the first code from the app turns 2FA on. Returns the 10 backup
    codes — shown this once, stored only as HMACs — and opens an admin session."""
    now = admin_security.utcnow()
    _refuse_if_locked(db, "admin_2fa", current_user, now)
    mfa = db.query(AdminMfa).filter(AdminMfa.user_id == current_user.id).first()
    if mfa is None or mfa.confirmed_at is not None:
        raise HTTPException(status_code=409, detail={
            "error": "no_setup_in_progress", "message": "Start the two-factor setup first."})
    _check_second_factor(db, request, current_user, mfa, TwoFactorCodeRequest(code=req.code), now, "2fa_failed")
    codes, hashes = admin_security.new_backup_codes()
    mfa.confirmed_at = now
    mfa.backup_codes = json.dumps(hashes)
    payload = _start_admin_session(db, request, current_user, now)
    lockout.clear_failures(db, "admin_2fa", str(current_user.id))
    _log_admin_action(db, request, current_user.id, "2fa_enrolled")
    db.commit()
    return {**payload, "backup_codes": codes}


@app.post("/admin/2fa/verify", tags=["admin"])
async def admin_2fa_verify(
    req: TwoFactorCodeRequest,
    request: Request,
    current_user: User = Depends(_require_admin_user),
    _: None = Depends(limit_admin_2fa),
    db: Session = Depends(get_db),
):
    """Unlock the admin panel with a code from the app or a backup code. Wrong
    ones count toward a lockout that refuses even the right code for a while."""
    now = admin_security.utcnow()
    _refuse_if_locked(db, "admin_2fa", current_user, now)
    mfa = db.query(AdminMfa).filter(AdminMfa.user_id == current_user.id).first()
    if mfa is None or mfa.confirmed_at is None:
        raise HTTPException(status_code=409, detail={
            "error": "not_enrolled", "message": "Set up two-factor first."})
    used = _check_second_factor(db, request, current_user, mfa, req, now, "2fa_failed")
    payload = _start_admin_session(db, request, current_user, now)
    lockout.clear_failures(db, "admin_2fa", str(current_user.id))
    _log_admin_action(db, request, current_user.id,
                      "2fa_backup_code_used" if used == "backup_code" else "2fa_login")
    db.commit()
    return payload


@app.post("/admin/2fa/reauth", tags=["admin"])
async def admin_2fa_reauth(
    req: TwoFactorCodeRequest,
    request: Request,
    admin: User = Depends(_require_admin),
    _: None = Depends(limit_admin_2fa),
    db: Session = Depends(get_db),
):
    """A fresh code inside an open admin session: unlocks money and access
    actions for admin_security.REAUTH_MINUTES."""
    now = admin_security.utcnow()
    _refuse_if_locked(db, "admin_2fa", admin, now)
    mfa = db.query(AdminMfa).filter(AdminMfa.user_id == admin.id).first()
    if mfa is None or mfa.confirmed_at is None:
        raise HTTPException(status_code=409, detail={"error": "not_enrolled", "message": "Set up two-factor first."})
    used = _check_second_factor(db, request, admin, mfa, req, now, "reauth_failed")
    session = request.state.admin_session
    if session.id is not None:
        db.query(AdminSession).filter(AdminSession.id == session.id).update(
            {AdminSession.reauth_at: now}, synchronize_session=False)
    lockout.clear_failures(db, "admin_2fa", str(admin.id))
    _log_admin_action(db, request, admin.id, "reauth_backup_code" if used == "backup_code" else "reauth")
    db.commit()
    until = now + timedelta(minutes=admin_security.REAUTH_MINUTES)
    return {"ok": True, "reauth_until": until.isoformat()}


@app.post("/admin/2fa/logout", tags=["admin"])
async def admin_2fa_logout(request: Request, admin: User = Depends(_require_admin),
                           db: Session = Depends(get_db)):
    """Close this admin session (the panel's lock button, and logging out)."""
    session = request.state.admin_session
    if session.id is not None:
        db.query(AdminSession).filter(AdminSession.id == session.id).delete(synchronize_session=False)
    _log_admin_action(db, request, admin.id, "2fa_logout")
    db.commit()
    return {"ok": True}


@app.get("/admin/2fa/sessions", tags=["admin"])
async def admin_2fa_sessions(request: Request, admin: User = Depends(_require_admin),
                             db: Session = Depends(get_db)):
    """This admin's open sessions — where and when — so a stranger's shows up."""
    now = admin_security.utcnow()
    current = getattr(request.state.admin_session, "id", None)
    rows = (db.query(AdminSession).filter(AdminSession.user_id == admin.id)
            .order_by(AdminSession.last_seen_at.desc()).all())
    return [
        {"id": s.id, "current": s.id == current, "ip": s.ip, "user_agent": s.user_agent,
         "created_at": s.created_at.isoformat(), "last_seen_at": s.last_seen_at.isoformat(),
         **_session_view(s, now)}
        for s in rows
        if admin_security.session_state(s.created_at, s.last_seen_at, now) == "ok"
    ]


@app.post("/admin/2fa/sessions/end-others", tags=["admin"])
async def admin_2fa_end_other_sessions(request: Request, admin: User = Depends(_require_admin),
                                       db: Session = Depends(get_db)):
    """Close every admin session of this admin except the one asking."""
    current = getattr(request.state.admin_session, "id", None)
    ended = (db.query(AdminSession)
             .filter(AdminSession.user_id == admin.id, AdminSession.id != current)
             .delete(synchronize_session=False))
    _log_admin_action(db, request, admin.id, "2fa_sessions_ended", amount=ended)
    db.commit()
    return {"ok": True, "ended": ended}


@app.post("/admin/2fa/reset", tags=["admin"])
async def admin_2fa_reset(
    req: TwoFactorResetRequest,
    request: Request,
    admin: User = Depends(_require_admin_reauth),
    db: Session = Depends(get_db),
):
    """Turn off an admin's 2FA (a lost phone, or moving to a new one — your own
    included): deletes the authenticator and every admin session of theirs. The
    next visit sets it up again. Needs a fresh code."""
    target = db.query(User).filter(User.id == req.user_id).first()
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    db.query(AdminMfa).filter(AdminMfa.user_id == target.id).delete(synchronize_session=False)
    db.query(AdminSession).filter(AdminSession.user_id == target.id).delete(synchronize_session=False)
    _log_admin_action(db, request, admin.id, "2fa_reset", target_user_id=target.id)
    db.commit()
    return {"ok": True}


@app.get("/admin/security/connection", tags=["admin"])
async def admin_connection(request: Request, _: User = Depends(_require_admin)):
    """What the server sees of this request's origin — the IP every per-IP
    limit and the audit log use, and the proxy headers it came with — so the
    deployment's CLIENT_IP_HEADER / TRUSTED_PROXY_HOPS can be checked."""
    return connection_report(request)


# ─── Entry Point ──────────────────────────────────────────────────────────────

def dev_server_address(argv: "list[str]") -> "tuple[str, int]":
    """Where `python3 main.py` listens: this machine only (127.0.0.1:8000)
    unless --host / --port say otherwise. It listened on every interface
    until 2026-11-18 — a development API, with its database and keys, open to
    whatever network the laptop was on. `--host 0.0.0.0` is for the rare case
    another device has to reach it (a phone on the same Wi-Fi). Production
    starts uvicorn itself (render.yaml) and never runs this."""
    import argparse
    parser = argparse.ArgumentParser(description="Run the RP Forge backend for development.")
    parser.add_argument("--host", default="127.0.0.1",
                        help="address to listen on (default: this machine only; 0.0.0.0 for every interface)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    return args.host, args.port


if __name__ == "__main__":
    import sys
    import uvicorn
    _host, _port = dev_server_address(sys.argv[1:])
    uvicorn.run("main:app", host=_host, port=_port, reload=True)
