"""Keeps Resend's contact list in step with our verified users (2026-10-14).

Every account whose email is verified becomes a Resend contact, so broadcasts
reach them without uploading a CSV. Resend's contacts are global (one per email
address across the team; what used to be an Audience is now a Segment), so a
contact is created at POST /contacts and, when RESEND_SEGMENT_ID is set, put in
that segment too.

Off unless RESEND_SYNC_CONTACTS=1 and RESEND_API_KEY are set. `main.lifespan`
runs `sync_loop`: every SYNC_INTERVAL_SECONDS it sends the verified users whose
`resend_synced_at` is still NULL, at most BATCH_SIZE a pass and one request
every REQUEST_SPACING_SECONDS. Resend's rate limit (10 requests/s) is shared
across the team with the verification and reset emails, which must not be the
ones that hit it. That one loop is the backfill of existing users, the sync of
new ones and the retry after an outage: a user is marked only once Resend has
them, so a failure is simply tried again on the next pass.

A contact is never created or updated with `unsubscribed`. A user who
unsubscribed from a broadcast stays unsubscribed: we only ever add.

Deleting a user (`/admin/users/{id}`) deletes their contact (`remove_contact`).

Never raises: the sync must not break signup, verification or a deletion.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime
from typing import Optional
from urllib.parse import quote

import httpx

logger = logging.getLogger("rpforge")

API = "https://api.resend.com"
_TIMEOUT = 10.0

SYNC_INTERVAL_SECONDS = 300
BATCH_SIZE = 50
# Two requests a second at most, so the sync never takes more than a fifth of
# the team's limit away from the transactional emails.
REQUEST_SPACING_SECONDS = 0.5

# Users Resend refused for good in this process (an address it will not take);
# not retried until a restart, so one bad row doesn't cost a request every pass.
_refused: "set[int]" = set()


def enabled() -> bool:
    flag = (os.getenv("RESEND_SYNC_CONTACTS") or "").strip().lower()
    return flag in ("1", "true", "yes", "on") and bool(os.getenv("RESEND_API_KEY"))


def _segment_id() -> Optional[str]:
    return (os.getenv("RESEND_SEGMENT_ID") or "").strip() or None


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=_TIMEOUT)


def _headers() -> dict:
    return {"Authorization": f"Bearer {os.getenv('RESEND_API_KEY', '')}"}


class _ConfigError(Exception):
    """The key is missing, wrong or not allowed to manage contacts: retrying
    another user would fail the same way."""


# Outcomes of one add
ADDED = "added"          # Resend has the contact (new, or it already had it)
RETRY = "retry"          # rate limit, outage, network: try again next pass
REFUSED = "refused"      # Resend will not take this address


async def add_contact(client: httpx.AsyncClient, email: str) -> str:
    """Make `email` a contact (and a member of RESEND_SEGMENT_ID). Raises
    _ConfigError on 401/403; every other failure is an outcome."""
    body: dict = {"email": email}
    segment = _segment_id()
    if segment:
        body["segments"] = [{"id": segment}]
    try:
        resp = await client.post(f"{API}/contacts", headers=_headers(), json=body)
    except httpx.HTTPError as e:
        logger.warning("resend contact sync: %s", type(e).__name__)
        return RETRY
    if resp.status_code < 300:
        return ADDED
    if resp.status_code in (401, 403):
        raise _ConfigError(f"{resp.status_code} {_error_name(resp)}")
    if resp.status_code == 429 or resp.status_code >= 500:
        return RETRY
    # Any other 4xx: most likely the contact exists already (global contacts are
    # unique per address). Check, and put it in the segment if one is set.
    return await _existing(client, email, segment, resp)


async def _existing(client: httpx.AsyncClient, email: str, segment: Optional[str],
                    create: httpx.Response) -> str:
    path = quote(email, safe="@")
    try:
        found = await client.get(f"{API}/contacts/{path}", headers=_headers())
        if found.status_code == 404:
            logger.warning("resend contact sync: create refused (%s %s)",
                           create.status_code, _error_name(create))
            return REFUSED
        if found.status_code >= 300:
            return RETRY
        if segment:
            joined = await client.post(f"{API}/contacts/{path}/segments/{quote(segment, safe='')}",
                                       headers=_headers())
            if joined.status_code == 429 or joined.status_code >= 500:
                return RETRY
            if joined.status_code >= 300:
                # Already in the segment reads as a 4xx too; the contact exists.
                logger.info("resend contact sync: segment add answered %s %s",
                            joined.status_code, _error_name(joined))
    except httpx.HTTPError as e:
        logger.warning("resend contact sync: %s", type(e).__name__)
        return RETRY
    return ADDED


def _error_name(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("name") or "")
    except Exception:
        return ""


async def remove_contact(email: str) -> bool:
    """Delete the contact for `email`. True when Resend no longer has it."""
    if not enabled():
        return False
    try:
        async with _client() as client:
            resp = await client.delete(f"{API}/contacts/{quote(email, safe='@')}",
                                       headers=_headers())
    except httpx.HTTPError as e:
        logger.warning("resend contact delete: %s", type(e).__name__)
        return False
    if resp.status_code < 300 or resp.status_code == 404:
        return True
    logger.warning("resend contact delete answered %s %s", resp.status_code, _error_name(resp))
    return False


async def unsubscribe_contact(email: str) -> bool:
    """Mark the contact for `email` unsubscribed, so the owner's broadcasts skip
    it (the user stopped our emails). True when Resend has it so, or has no such
    contact; never raises."""
    if not enabled():
        return False
    try:
        async with _client() as client:
            resp = await client.patch(f"{API}/contacts/{quote(email, safe='@')}",
                                      headers=_headers(), json={"unsubscribed": True})
    except httpx.HTTPError as e:
        logger.warning("resend contact unsubscribe: %s", type(e).__name__)
        return False
    if resp.status_code < 300 or resp.status_code == 404:
        return True
    logger.warning("resend contact unsubscribe answered %s %s", resp.status_code, _error_name(resp))
    return False


def _pending(session_factory, limit: int) -> "list[tuple[int, str]]":
    from models import User

    with session_factory() as db:
        q = (db.query(User.id, User.email)
             .filter(User.email_verified.is_(True), User.resend_synced_at.is_(None),
                     # Someone who stopped our emails is never added as a subscribed contact.
                     User.email_opt_out_at.is_(None)))
        if _refused:
            q = q.filter(User.id.notin_(_refused))
        return [(uid, email) for uid, email in q.order_by(User.id).limit(limit).all()]


def _mark(session_factory, user_id: int) -> None:
    from models import User

    with session_factory() as db:
        db.query(User).filter(User.id == user_id).update(
            {User.resend_synced_at: datetime.utcnow()}, synchronize_session=False)
        db.commit()


async def sync_once(session_factory, *, limit: int = BATCH_SIZE,
                    spacing: float = REQUEST_SPACING_SECONDS) -> dict:
    """One pass: send up to `limit` verified, unsynced users. Returns the counts."""
    counts = {"added": 0, "retry": 0, "refused": 0}
    if not enabled():
        return counts
    from starlette.concurrency import run_in_threadpool

    rows = await run_in_threadpool(_pending, session_factory, limit)
    if not rows:
        return counts
    async with _client() as client:
        for i, (user_id, email) in enumerate(rows):
            if i:
                await asyncio.sleep(spacing)
            try:
                outcome = await add_contact(client, email)
            except _ConfigError as e:
                logger.error("resend contact sync stopped: %s — check RESEND_API_KEY "
                             "(it needs full access to manage contacts)", e)
                break
            counts[outcome] += 1
            if outcome == ADDED:
                await run_in_threadpool(_mark, session_factory, user_id)
            elif outcome == REFUSED:
                _refused.add(user_id)
            else:
                break  # rate limit or outage: the next pass picks up from here
    if counts["added"] or counts["refused"]:
        logger.info("resend contact sync: %s", counts)
    return counts


async def sync_loop(session_factory) -> None:
    while True:
        try:
            await sync_once(session_factory)
        except Exception:
            logger.exception("resend contact sync failed")
        await asyncio.sleep(SYNC_INTERVAL_SECONDS)
