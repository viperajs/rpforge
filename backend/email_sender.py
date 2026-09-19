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


# ── shared shell ──────────────────────────────────────────────────────────────
# Inline styles only, no tables, no external images: Gmail strips <style> blocks
# and Outlook drops a lot besides. Kept deliberately plain so it renders the same
# everywhere rather than looking broken in one client.
_BRAND = "#f97316"


def _shell(heading: str, body_html: str, cta_label: str, link: str,
           footer: str) -> str:
    return (
        '<div style="margin:0;padding:24px 0;background:#0b0e14;'
        'font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif">'
        '<div style="max-width:520px;margin:0 auto;padding:28px 28px 24px;'
        'background:#12151d;border-radius:12px;color:#d7dae0;font-size:15px;'
        'line-height:1.6">'
        f'<div style="color:{_BRAND};font-weight:700;font-size:18px;'
        'letter-spacing:.02em;margin-bottom:18px">RP Forge</div>'
        f'<div style="color:#ffffff;font-size:20px;font-weight:700;'
        f'margin-bottom:12px">{heading}</div>'
        f"{body_html}"
        f'<p style="margin:22px 0"><a href="{link}" '
        f'style="background:{_BRAND};color:#12151d;text-decoration:none;'
        'font-weight:700;padding:12px 22px;border-radius:8px;display:inline-block">'
        f'{cta_label}</a></p>'
        "<p style=\"margin:0 0 6px;color:#8b93a1;font-size:13px\">"
        "If the button doesn't work, paste this into your browser:</p>"
        f'<p style="margin:0;word-break:break-all;font-size:13px">'
        f'<a href="{link}" style="color:{_BRAND}">{link}</a></p>'
        f'<p style="margin:22px 0 0;color:#6b7280;font-size:12px;'
        f'border-top:1px solid #232834;padding-top:14px">{footer}</p>'
        "</div></div>"
    )


def _html(link: str) -> str:
    from auth import EMAIL_TOKEN_EXPIRE_MINUTES
    hours = EMAIL_TOKEN_EXPIRE_MINUTES // 60
    return _shell(
        "Confirm your email",
        "<p style=\"margin:0\">Your RP Forge account is created. Confirm this "
        "address to activate your credits — generation stays locked until you "
        "do.</p>",
        "Verify my email",
        link,
        f"This link is valid for {hours} hours. If you didn't create an RP Forge "
        "account, ignore this email — nothing happens until the link is opened.",
    )


def _text(link: str) -> str:
    """Plain-text alternative. HTML-only mail scores worse with spam filters,
    and the verification link is the only thing between a paying customer and
    the credits they bought — it must not land in spam."""
    from auth import EMAIL_TOKEN_EXPIRE_MINUTES
    hours = EMAIL_TOKEN_EXPIRE_MINUTES // 60
    return (
        "RP Forge\n\n"
        "Your account is created. Confirm this address to activate your "
        "credits — generation stays locked until you do.\n\n"
        f"Verify your email:\n{link}\n\n"
        f"This link is valid for {hours} hours. If you didn't create an "
        "RP Forge account, ignore this email.\n"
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
    text = _text(link)
    try:
        if provider == "resend":
            return await _send_resend(sender, to_email, subject, html, text)
        if provider == "sendgrid":
            return await _send_sendgrid(sender, to_email, subject, html, text)
    except Exception:
        logger.exception("verification email send failed via %s", provider)
        return False

    logger.error("unknown EMAIL_PROVIDER=%r (expected 'resend' or 'sendgrid')", provider)
    return False


def _reset_html(link: str) -> str:
    from auth import PASSWORD_RESET_TOKEN_EXPIRE_MINUTES as MINS
    return _shell(
        "Reset your password",
        "<p style=\"margin:0\">You asked to reset your RP Forge password. "
        "Choose a new one below.</p>",
        "Choose a new password",
        link,
        f"This link expires in {MINS} minutes. If you didn't request it, ignore "
        "this email — your password stays as it is.",
    )


def _reset_text(link: str) -> str:
    from auth import PASSWORD_RESET_TOKEN_EXPIRE_MINUTES as MINS
    return (
        "RP Forge\n\n"
        "You asked to reset your RP Forge password.\n\n"
        f"Choose a new password:\n{link}\n\n"
        f"This link expires in {MINS} minutes. If you didn't request it, "
        "ignore this email.\n"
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
    text = _reset_text(link)
    try:
        if provider == "resend":
            return await _send_resend(sender, to_email, subject, html, text)
        if provider == "sendgrid":
            return await _send_sendgrid(sender, to_email, subject, html, text)
    except Exception:
        logger.exception("password-reset email send failed via %s", provider)
        return False

    logger.error("unknown EMAIL_PROVIDER=%r", provider)
    return False


async def _send_resend(sender: str, to_email: str, subject: str, html: str,
                       text: str | None = None) -> bool:
    key = os.getenv("RESEND_API_KEY")
    if not key:
        logger.error("EMAIL_PROVIDER=resend but RESEND_API_KEY is not set")
        return False
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {key}"},
            json={"from": sender, "to": [to_email], "subject": subject,
                  "html": html, **({"text": text} if text else {})},
        )
    resp.raise_for_status()
    return True


async def _send_sendgrid(sender: str, to_email: str, subject: str, html: str,
                         text: str | None = None) -> bool:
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
                # SendGrid изисква реда: text/plain преди text/html.
                "content": ([{"type": "text/plain", "value": text}] if text else [])
                           + [{"type": "text/html", "value": html}],
            },
        )
    resp.raise_for_status()
    return True
