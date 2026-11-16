"""Transactional email delivery for account-verification links, and the
lead emails (send_lead_email: the double opt-in confirmation and the two
follow-ups leads.py schedules).

Providers: Resend (default) and SendGrid, chosen by the EMAIL_PROVIDER env var.
Both are called over their plain HTTPS REST APIs via httpx — no extra SDK
dependency, Python 3.9-compatible.

When no provider is configured (EMAIL_PROVIDER unset / "none"), no email is sent
and the verification link is logged server-side for local development. The link
is NEVER returned to the HTTP client — that is the whole point of moving it out
of the register response (otherwise the email-verification farming gate is
trivially bypassable).
"""
from __future__ import annotations

import logging
import os
from typing import Optional

import httpx

logger = logging.getLogger("rpforge")

_TIMEOUT = 10.0


def _base_url() -> str:
    # Where the verification link points. Use your public backend origin in prod.
    return os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/")


def verification_link(token: str) -> str:
    """The frontend's /verify-email page when APP_FRONTEND_URL is set (as in
    production): its confirm button's request carries the page's device id
    (X-Device-Id), which the signup-credit rule reads. Without it, the
    backend's own page (GET /auth/verify), which keeps working for links
    already sent."""
    frontend = os.getenv("APP_FRONTEND_URL", "").strip().rstrip("/")
    if frontend:
        return f"{frontend}/verify-email?token={token}"
    return f"{_base_url()}/auth/verify?token={token}"


def _frontend_url() -> str:
    return os.getenv("APP_FRONTEND_URL", "http://localhost:5500").rstrip("/")


def reset_link(token: str) -> str:
    # Points at the FRONTEND form (the user types a new password there), like
    # the verification link whenever APP_FRONTEND_URL is set.
    return f"{_frontend_url()}/reset-password?token={token}"


def survey_link(token: str) -> str:
    # The frontend's /feedback page. Like the reset link, the token rides in the
    # query string, never the path: lib/presence.ts reports location.pathname
    # and admin_metrics.clean_path drops query strings, so the token never
    # reaches site_events.
    return f"{_frontend_url()}/feedback?t={token}"


def _html(link: str) -> str:
    return (
        "<p>Welcome to RP Forge!</p>"
        "<p>Confirm your email address to activate your credits:</p>"
        f'<p><a href="{link}">Verify my email</a></p>'
        f"<p>If the link doesn't work, paste this into your browser:<br>{link}</p>"
    )


def _is_dev() -> bool:
    return (os.getenv("RPFORGE_ENV", "development") or "").strip().lower() == "development"


async def send_verification_email(to_email: str, token: str) -> bool:
    """Send the verification email. Returns True only when a provider actually
    accepted the message. Never raises — delivery failure must not break signup.
    """
    provider = (os.getenv("EMAIL_PROVIDER") or "none").strip().lower()
    link = verification_link(token)

    if provider in ("", "none", "disabled"):
        # The verification link is a bearer credential — logging it is a dev-only
        # convenience so you can click through without a provider. In production
        # (RPFORGE_ENV != "development") never write it to logs: emit a loud
        # misconfiguration error instead so a missing provider is caught, not
        # silently worked around by log-scraping the link.
        if _is_dev():
            logger.warning(
                "EMAIL_PROVIDER not configured — no email sent. "
                "Verification link (dev only, never exposed in prod): %s", link
            )
        else:
            logger.error(
                "EMAIL_PROVIDER not configured in production — verification email "
                "for %s was NOT sent and the link is NOT logged. Configure "
                "EMAIL_PROVIDER (resend/sendgrid) so users can verify.", to_email
            )
        return False

    subject = "Verify your RP Forge email"
    sender = os.getenv("EMAIL_FROM", "RP Forge <onboarding@resend.dev>")
    html = _html(link)
    try:
        if provider == "resend":
            return await _send_resend(sender, to_email, subject, html)
        if provider == "sendgrid":
            return await _send_sendgrid(sender, to_email, subject, html)
    except Exception:
        logger.exception("verification email send failed via %s", provider)
        return False

    logger.error("unknown EMAIL_PROVIDER=%r (expected 'resend' or 'sendgrid')", provider)
    return False


def _reset_html(link: str) -> str:
    return (
        "<p>You asked to reset your RP Forge password.</p>"
        f'<p><a href="{link}">Choose a new password</a></p>'
        "<p>This link expires in 30 minutes. If you didn't request it, ignore this email.</p>"
        f"<p>If the link doesn't work, paste this into your browser:<br>{link}</p>"
    )


async def send_password_reset_email(to_email: str, token: str) -> bool:
    """Send the reset email. Same provider dispatch + never-raises contract as
    send_verification_email. Returns True only when a provider accepted it."""
    provider = (os.getenv("EMAIL_PROVIDER") or "none").strip().lower()
    link = reset_link(token)

    if provider in ("", "none", "disabled"):
        if _is_dev():
            logger.warning(
                "EMAIL_PROVIDER not configured — no email sent. "
                "Password-reset link (dev only): %s", link
            )
        else:
            logger.error(
                "EMAIL_PROVIDER not configured in production — password-reset "
                "email for %s was NOT sent.", to_email
            )
        return False

    subject = "Reset your RP Forge password"
    sender = os.getenv("EMAIL_FROM", "RP Forge <onboarding@resend.dev>")
    html = _reset_html(link)
    try:
        if provider == "resend":
            return await _send_resend(sender, to_email, subject, html)
        if provider == "sendgrid":
            return await _send_sendgrid(sender, to_email, subject, html)
    except Exception:
        logger.exception("password-reset email send failed via %s", provider)
        return False

    logger.error("unknown EMAIL_PROVIDER=%r", provider)
    return False


def _survey_html(link: str) -> str:
    return (
        "<p>Hi,</p>"
        "<p>You've used RP Forge to generate FiveM scripts — thank you! "
        "We'd love to know how it went.</p>"
        "<p>Two quick questions, plus a couple of optional ones, about a minute:</p>"
        f'<p><a href="{link}"><strong>Share your feedback</strong></a></p>'
        "<p>We'll only ask this once. If the link doesn't work, paste this into your browser:"
        f"<br>{link}</p>"
        "<p>— The RP Forge team</p>"
    )


async def send_survey_email(to_email: str, token: str) -> bool:
    """Send the one-time product survey. Same provider dispatch + never-raises
    contract as send_password_reset_email. Returns True only when a provider
    accepted it — /admin/survey/send deletes the survey row otherwise, so the
    user can be sent it again."""
    provider = (os.getenv("EMAIL_PROVIDER") or "none").strip().lower()
    link = survey_link(token)

    if provider in ("", "none", "disabled"):
        # The link is the survey's only credential: logged in development only.
        if _is_dev():
            logger.warning(
                "EMAIL_PROVIDER not configured — no email sent. "
                "Survey link (dev only): %s", link
            )
        else:
            logger.error(
                "EMAIL_PROVIDER not configured in production — survey email "
                "for %s was NOT sent and the link is NOT logged.", to_email
            )
        return False

    subject = "How is RP Forge working for you?"
    sender = os.getenv("EMAIL_FROM", "RP Forge <onboarding@resend.dev>")
    html = _survey_html(link)
    try:
        if provider == "resend":
            return await _send_resend(sender, to_email, subject, html)
        if provider == "sendgrid":
            return await _send_sendgrid(sender, to_email, subject, html)
    except Exception:
        logger.exception("survey email send failed via %s", provider)
        return False

    logger.error("unknown EMAIL_PROVIDER=%r", provider)
    return False


async def _send_resend(sender: str, to_email: str, subject: str, html: Optional[str],
                       text: Optional[str] = None, headers: Optional[dict] = None) -> bool:
    key = os.getenv("RESEND_API_KEY")
    if not key:
        logger.error("EMAIL_PROVIDER=resend but RESEND_API_KEY is not set")
        return False
    body = {"from": sender, "to": [to_email], "subject": subject}
    if html is not None:
        body["html"] = html
    if text is not None:
        body["text"] = text
    if headers:
        body["headers"] = headers
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {key}"},
            json=body,
        )
    resp.raise_for_status()
    return True


async def _send_sendgrid(sender: str, to_email: str, subject: str, html: Optional[str],
                         text: Optional[str] = None, headers: Optional[dict] = None) -> bool:
    key = os.getenv("SENDGRID_API_KEY")
    if not key:
        logger.error("EMAIL_PROVIDER=sendgrid but SENDGRID_API_KEY is not set")
        return False
    # SendGrid's "from" must be a bare address; strip a "Name <email>" wrapper.
    from_email = sender
    if "<" in sender and ">" in sender:
        from_email = sender[sender.index("<") + 1 : sender.index(">")].strip()
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(
            "https://api.sendgrid.com/v3/mail/send",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "personalizations": [{"to": [{"email": to_email}]}],
                "from": {"email": from_email},
                "subject": subject,
                "content": ([{"type": "text/plain", "value": text}] if text is not None else [])
                           + ([{"type": "text/html", "value": html}] if html is not None else []),
                **({"headers": headers} if headers else {}),
            },
        )
    resp.raise_for_status()
    return True


def _lead_dry_run(provider: str) -> bool:
    """Lead emails are only logged when EMAIL_DRY_RUN is on — by default in
    development without a provider — and then count as sent, so the flows can
    be walked through locally without an email leaving the machine. Never by
    default in production: a confirmation that counted as sent there would
    never arrive, and the lead could never confirm."""
    flag = (os.getenv("EMAIL_DRY_RUN") or "").strip().lower()
    if flag:
        return flag in ("1", "true", "yes", "on")
    return provider in ("", "none", "disabled") and _is_dev()


async def send_lead_email(to_email: str, subject: str, text: str, unsubscribe_url: str,
                          one_click_url: str) -> bool:
    """A plain-text email to a lead, with the unsubscribe link in the body and
    RFC 8058 one-click unsubscribe headers (List-Unsubscribe must hold exactly
    one HTTPS URI: the backend's one-click endpoint). True when a provider
    accepted it, or in a dry run; never raises."""
    provider = (os.getenv("EMAIL_PROVIDER") or "none").strip().lower()
    headers = {"List-Unsubscribe": f"<{one_click_url}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
    if _lead_dry_run(provider):
        if _is_dev():
            logger.warning("EMAIL_DRY_RUN — lead email NOT sent.\nTo: %s\nSubject: %s\n\n%s",
                           to_email, subject, text)
        else:
            # The body holds the lead's links: never logged outside development.
            logger.info("EMAIL_DRY_RUN — lead email not sent (%s)", subject)
        return True
    if provider in ("", "none", "disabled"):
        logger.error("EMAIL_PROVIDER not configured in production — lead email (%s) NOT sent", subject)
        return False
    sender = os.getenv("EMAIL_FROM", "RP Forge <onboarding@resend.dev>")
    try:
        if provider == "resend":
            return await _send_resend(sender, to_email, subject, None, text=text, headers=headers)
        if provider == "sendgrid":
            return await _send_sendgrid(sender, to_email, subject, None, text=text, headers=headers)
    except Exception:
        logger.exception("lead email send failed via %s", provider)
        return False
    logger.error("unknown EMAIL_PROVIDER=%r", provider)
    return False


def admin_link(path: str = "/admin/abuse") -> str:
    return f"{_frontend_url()}{path}"


async def send_admin_alert(to_email: str, subject: str, text: str) -> bool:
    """A plain-text email to an admin from the abuse guard (an automatic
    suspension, a paying account over its refunded-runs budget). True when a
    provider accepted it or in a dry run; never raises. The text names an
    account and its numbers, never a prompt or code."""
    provider = (os.getenv("EMAIL_PROVIDER") or "none").strip().lower()
    if _lead_dry_run(provider):
        logger.warning("EMAIL_DRY_RUN — admin alert NOT sent.\nTo: %s\nSubject: %s\n\n%s", to_email, subject, text)
        return True
    if provider in ("", "none", "disabled"):
        logger.error("EMAIL_PROVIDER not configured — admin alert (%s) NOT sent", subject)
        return False
    sender = os.getenv("EMAIL_FROM", "RP Forge <onboarding@resend.dev>")
    try:
        if provider == "resend":
            return await _send_resend(sender, to_email, subject, None, text=text)
        if provider == "sendgrid":
            return await _send_sendgrid(sender, to_email, subject, None, text=text)
    except Exception:
        logger.exception("admin alert send failed via %s", provider)
        return False
    logger.error("unknown EMAIL_PROVIDER=%r", provider)
    return False
