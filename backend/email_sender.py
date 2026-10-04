"""Transactional email delivery for account-verification links.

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

import httpx

logger = logging.getLogger("rpforge")

_TIMEOUT = 10.0


def _base_url() -> str:
    # Where the verification link points. Use your public backend origin in prod.
    return os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/")


def verification_link(token: str) -> str:
    return f"{_base_url()}/auth/verify?token={token}"


def _frontend_url() -> str:
    return os.getenv("APP_FRONTEND_URL", "http://localhost:5500").rstrip("/")


def reset_link(token: str) -> str:
    # Points at the FRONTEND form (user types a new password there), unlike the
    # verification link which lands on a backend HTML page.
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


async def _send_resend(sender: str, to_email: str, subject: str, html: str) -> bool:
    key = os.getenv("RESEND_API_KEY")
    if not key:
        logger.error("EMAIL_PROVIDER=resend but RESEND_API_KEY is not set")
        return False
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {key}"},
            json={"from": sender, "to": [to_email], "subject": subject, "html": html},
        )
    resp.raise_for_status()
    return True


async def _send_sendgrid(sender: str, to_email: str, subject: str, html: str) -> bool:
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
                "content": [{"type": "text/html", "value": html}],
            },
        )
    resp.raise_for_status()
    return True
