"""Every threshold of the abuse guard (abuse_guard.py), in one place.

Each one is an env variable with a default here, read when it is used (so a
change on Render applies on the next request after a restart, and a test can
patch os.environ for one call). A value that isn't a number falls back to the
default; one under `minimum` too; one over `ceiling` is cut to it.

The caps of the priced inputs — Fix my script's code, console error and note,
Design mode's instructions — are part of their price: model_tiers' cost-floor
math and tests/test_pricing.py assume them. The screenshot cap is the size
image_upload's peak memory was measured at. The env can lower those, never
raise them (`ceiling` = today's value). The other caps' ceilings are the
limits that applied before the guard (2026-11-15).

docs/superpowers/specs/2026-11-15-abuse-guard-design.md has the why of each.
"""
from __future__ import annotations

import os
from typing import Optional

import handling_meta
import image_upload
from model_tiers import (
    FIX_ERROR_MAX_CHARS, FIX_MAX_CODE_BYTES, FIX_NOTE_MAX_CHARS, HANDLING_NOTE_MAX_CHARS,
    UI_EDIT_INSTRUCTIONS_MAX_CHARS, UI_INSTRUCTION_MAX_CHARS,
)


class Setting:
    """One threshold: `env` read at each use, `default` when unset or invalid."""

    def __init__(self, env: str, default, kind=int, minimum=None, ceiling=None, doc: str = ""):
        self.env, self.default, self.kind = env, default, kind
        self.minimum, self.ceiling, self.doc = minimum, ceiling, doc

    @property
    def value(self):
        raw = (os.getenv(self.env) or "").strip()
        if not raw:
            return self.default
        try:
            value = self.kind(raw)
        except (TypeError, ValueError):
            return self.default
        if self.minimum is not None and value < self.minimum:
            return self.default
        if self.ceiling is not None and value > self.ceiling:
            return self.ceiling
        return value

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Setting({self.env}={self.value!r})"


# ── 1. Input caps ─────────────────────────────────────────────────────────────
# Characters are code points of the trimmed text (the page counts the same
# way, lib/limits.ts); Fix my script's code is counted in UTF-8 bytes.

# The chat message: an idea for the planner, a Plan-off description, a change.
# Also the legacy /generate/script description and Prompt Builder idea.
# The owner's rule: p99 × 2 of real messages, never below the longest one a
# real user sent, never above the 6,000 the schema allowed before. A client's
# "EMPIRE Hud" spec was ~6,000 characters (2026-10-28), so 6,000 until
# tools/abuse_usage_report.py says otherwise.
CAP_MESSAGE_CHARS = Setting("CAP_MESSAGE_CHARS", 6000, minimum=100, ceiling=6000,
                            doc="Chat message: idea, description or change")
# The plan as the user edited it (the Plan card's counter, lib/plan.ts).
CAP_PLAN_CHARS = Setting("CAP_PLAN_CHARS", 16000, minimum=1000, ceiling=16000, doc="Edited plan")
# Code to convert, pasted or read from a zip. p99 × 2 of real conversions,
# within 150,000–250,000 (the owner's rule, 2026-11-15). The largest real
# resource on file is ~140k characters (× 2 is past the ceiling), so 250,000
# until tools/abuse_usage_report.py says otherwise.
CAP_CONVERT_CHARS = Setting("CAP_CONVERT_CHARS", 250000, minimum=10000, ceiling=250000,
                            doc="Code to convert (paste or zip)")
# A conversion's or a fix's note; the legacy endpoints' `features`.
CAP_NOTE_CHARS = Setting("CAP_NOTE_CHARS", FIX_NOTE_MAX_CHARS, minimum=100, ceiling=FIX_NOTE_MAX_CHARS,
                         doc="Convert or fix note")
CAP_FIX_CODE_BYTES = Setting("CAP_FIX_CODE_BYTES", FIX_MAX_CODE_BYTES, minimum=10000,
                             ceiling=FIX_MAX_CODE_BYTES, doc="Fix my script code (UTF-8 bytes)")
CAP_FIX_ERROR_CHARS = Setting("CAP_FIX_ERROR_CHARS", FIX_ERROR_MAX_CHARS, minimum=500,
                              ceiling=FIX_ERROR_MAX_CHARS, doc="Fix my script console error")
CAP_UI_INSTRUCTION_CHARS = Setting("CAP_UI_INSTRUCTION_CHARS", UI_INSTRUCTION_MAX_CHARS, minimum=100,
                                   ceiling=UI_INSTRUCTION_MAX_CHARS, doc="One Design mode instruction")
CAP_UI_INSTRUCTIONS_CHARS = Setting("CAP_UI_INSTRUCTIONS_CHARS", UI_EDIT_INSTRUCTIONS_MAX_CHARS, minimum=100,
                                    ceiling=UI_EDIT_INSTRUCTIONS_MAX_CHARS,
                                    doc="All of a Design mode edit's instructions")
# The legacy multi-turn /generate/script/chat: its whole history.
CAP_CHAT_HISTORY_CHARS = Setting("CAP_CHAT_HISTORY_CHARS", 30000, minimum=1000, ceiling=30000,
                                 doc="Legacy chat history")
CAP_SCREENSHOT_BYTES = Setting("CAP_SCREENSHOT_BYTES", image_upload.MAX_UPLOAD_BYTES, minimum=100_000,
                               ceiling=image_upload.MAX_UPLOAD_BYTES, doc="One screenshot upload (bytes)")
# The Handling Tuner (2026-11-26): the handling.meta as uploaded (bytes — only
# the picked vehicle's values reach the model, so this bounds the parsing, not
# the price) and the form's note, which is part of the request the price
# assumes (model_tiers.HANDLING_REQUEST_MAX_BYTES).
CAP_HANDLING_META_BYTES = Setting("CAP_HANDLING_META_BYTES", handling_meta.MAX_HANDLING_BYTES, minimum=10_000,
                                  ceiling=handling_meta.MAX_HANDLING_BYTES, doc="Handling Tuner handling.meta (bytes)")
CAP_HANDLING_NOTE_CHARS = Setting("CAP_HANDLING_NOTE_CHARS", HANDLING_NOTE_MAX_CHARS, minimum=50,
                                  ceiling=HANDLING_NOTE_MAX_CHARS, doc="Handling Tuner note")

# What each capped input is called in a 413 (the screenshot cap is upload_image's own 413).
FIELD_CAPS = {
    "message": CAP_MESSAGE_CHARS,
    "plan": CAP_PLAN_CHARS,
    "convert_code": CAP_CONVERT_CHARS,
    "note": CAP_NOTE_CHARS,
    "fix_code": CAP_FIX_CODE_BYTES,
    "fix_error": CAP_FIX_ERROR_CHARS,
    "ui_instruction": CAP_UI_INSTRUCTION_CHARS,
    "ui_instructions": CAP_UI_INSTRUCTIONS_CHARS,
    "chat_history": CAP_CHAT_HISTORY_CHARS,
    "handling_meta": CAP_HANDLING_META_BYTES,
    "handling_note": CAP_HANDLING_NOTE_CHARS,
}

# ── 2. Budgets (rolling 24 hours, euros of real API spend) ───────────────────
# Free spend: every generation charged 0 credits — plans, failed and cancelled
# runs, free Design mode edits. Over it, free features stop; for an account that
# never paid, paid-type runs too.
FREE_DAILY_BUDGET_EUR = Setting("FREE_DAILY_BUDGET_EUR", 0.30, kind=float, minimum=0.0,
                                doc="Free spend a day before free features stop")
# Refunded spend of a paying account: failed and cancelled paid-type runs.
REFUNDED_DAILY_BUDGET_EUR = Setting("REFUNDED_DAILY_BUDGET_EUR", 3.00, kind=float, minimum=0.0,
                                    doc="Refunded runs a day before a paying account's runs pause")
# Paid-type runs cancelled before their code was written (a closed tab).
# Provisional until tools/abuse_usage_report.py (section 6) gives real numbers.
FREE_CANCELS_PER_DAY = Setting("FREE_CANCELS_PER_DAY", 10, minimum=1, doc="Cancelled runs a day")
BUDGET_WINDOW_HOURS = Setting("BUDGET_WINDOW_HOURS", 24, minimum=1, doc="Budget window (hours)")

# ── 3. Rate limits (per user and per IP) ──────────────────────────────────────
RL_MODEL_MAX = Setting("RL_MODEL_MAX", 10, minimum=1, doc="Model calls per window")
RL_MODEL_WINDOW = Setting("RL_MODEL_WINDOW", 600, minimum=10, doc="Rate window (seconds)")
RL_MODEL_CONCURRENT = Setting("RL_MODEL_CONCURRENT", 3, minimum=1, doc="Model calls running at once")
# The owner's addition (2026-11-15): one paid-type run at a time per user.
RL_PAID_CONCURRENT = Setting("RL_PAID_CONCURRENT", 1, minimum=1, doc="Paid runs at once per user")

# ── 4. Strikes and suspension ─────────────────────────────────────────────────
STRIKE_OVERSIZE_FACTOR = Setting("STRIKE_OVERSIZE_FACTOR", 2.0, kind=float, minimum=1.0,
                                 doc="Input over this many times its cap is a strike")
STRIKE_RATE_LIMITED = Setting("STRIKE_RATE_LIMITED", 20, minimum=2,
                              doc="Rate-limited requests in the strike window that make a strike")
STRIKE_RATE_WINDOW = Setting("STRIKE_RATE_WINDOW", 600, minimum=10, doc="Strike window for rate limits (seconds)")
STRIKES_TO_SUSPEND = Setting("STRIKES_TO_SUSPEND", 3, minimum=1, doc="Strikes that suspend")
STRIKE_WINDOW_HOURS = Setting("STRIKE_WINDOW_HOURS", 24, minimum=1, doc="Strike window (hours)")
SUSPEND_HOURS = Setting("SUSPEND_HOURS", 24, minimum=1, doc="Suspension length (hours)")
REPEAT_SUSPENSION_DAYS = Setting("REPEAT_SUSPENSION_DAYS", 30, minimum=1,
                                 doc="A second suspension within this many days waits for an admin")

# ── 5. Multi-account ─────────────────────────────────────────────────────────
SIGNUP_IP_FLAG_ACCOUNTS = Setting("SIGNUP_IP_FLAG_ACCOUNTS", 3, minimum=2,
                                  doc="Accounts from one signup IP that flag the newest")
SIGNUP_IP_FLAG_HOURS = Setting("SIGNUP_IP_FLAG_HOURS", 24, minimum=1, doc="Signup flag window (hours)")

# ── 6. Contact and alerts ────────────────────────────────────────────────────
ABUSE_CONTACT_URL = Setting("ABUSE_CONTACT_URL", "mailto:rpforgeai@proton.me", kind=str,
                            doc="Where a blocked account can write")
# Comma-separated; empty = every admin account's address.
ABUSE_ALERT_EMAILS = Setting("ABUSE_ALERT_EMAILS", "", kind=str, doc="Who gets the abuse emails")

# ── 7. Legacy API-only endpoints ─────────────────────────────────────────────
# /generate/script, /generate/script/stream, /generate/script/chat,
# /generate/convert, /convert/stream, /generate/convert/zip and
# /generate/expand-prompt: the site stopped calling them when the chat
# replaced the form (2026-09-26). "on" keeps them (guarded like the chat),
# "off" answers 410. Unset: RETIRE_LEGACY_IN_PRODUCTION decides where
# RPFORGE_ENV is "production"; everywhere else they stay on.
LEGACY_API = Setting("LEGACY_API", "", kind=str, doc="Legacy API endpoints: on | off")
# Retired in production since 2026-11-18 (security review, finding 2): the
# site calls none of them, and /generate/script/chat answered a "question"
# with its hold refunded and nothing on record — a free model call.
# LEGACY_API=on brings them back.
RETIRE_LEGACY_IN_PRODUCTION = True

# ── 8. Cut-off builds ────────────────────────────────────────────────────────
# A build cut off at its tier's output budget is never charged, but its whole
# budget is paid: about €2.25 on RPForge 2.0. For this many hours after one,
# main._chat_build refuses a build that asks for about as much again on a tier
# that writes no more (409 cut_off_before, build_size.repeats), and the size
# gate offers no "Build anyway" (2026-11-21: one account was cut off three
# times in 31 minutes for one script).
CUT_OFF_HOURS = Setting("CUT_OFF_HOURS", 24, minimum=1,
                        doc="Hours a cut-off build is remembered (no repeat, no Build anyway)")

ALL = [v for v in list(globals().values()) if isinstance(v, Setting)]


def legacy_api_retired() -> bool:
    flag = LEGACY_API.value.strip().lower()
    if flag in ("on", "1", "true", "yes"):
        return False
    if flag in ("off", "0", "false", "no"):
        return True
    return RETIRE_LEGACY_IN_PRODUCTION and (os.getenv("RPFORGE_ENV") or "").strip().lower() == "production"


def limits() -> dict:
    """The caps the page enforces too (GET /limits, lib/limits.ts)."""
    return {
        "message_chars": CAP_MESSAGE_CHARS.value,
        "plan_chars": CAP_PLAN_CHARS.value,
        "convert_chars": CAP_CONVERT_CHARS.value,
        "note_chars": CAP_NOTE_CHARS.value,
        "fix_code_bytes": CAP_FIX_CODE_BYTES.value,
        "fix_error_chars": CAP_FIX_ERROR_CHARS.value,
        "ui_instruction_chars": CAP_UI_INSTRUCTION_CHARS.value,
        "ui_instructions_chars": CAP_UI_INSTRUCTIONS_CHARS.value,
        "screenshot_bytes": CAP_SCREENSHOT_BYTES.value,
        "handling_meta_bytes": CAP_HANDLING_META_BYTES.value,
        "handling_note_chars": CAP_HANDLING_NOTE_CHARS.value,
    }


def settings() -> "list[dict]":
    """Every threshold with its current value, for Admin → Abuse."""
    return [{"env": s.env, "value": s.value, "default": s.default, "doc": s.doc} for s in ALL]


def contact_address(url: Optional[str] = None) -> str:
    """The contact link as text: the address of a mailto:, else the URL."""
    url = url if url is not None else ABUSE_CONTACT_URL.value
    return url[len("mailto:"):] if url.lower().startswith("mailto:") else url
