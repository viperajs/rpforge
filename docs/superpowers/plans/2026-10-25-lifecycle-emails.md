# Automatic Account Emails Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Send four automatic, once-only, plain-text emails to registered users — monthly credits about to expire, credits used up, a question after the first script, unused credits after 21 days away — with unsubscribe, an Account switch and a preview tool.

**Architecture:** A new module `backend/lifecycle_emails.py`, built like `backend/leads.py`. It has four SQL "due" rules, a claim (a `user_emails` row) committed before each send and deleted if the send fails, and copy that reads prices from `pricing.py`. A 10-minute loop in `main.lifespan` drives it, and it sends nothing unless `LIFECYCLE_EMAILS_ENABLED=1`. Unsubscribing uses an HMAC token and also stops lead emails and Resend broadcasts to the same address.

**Tech Stack:** FastAPI, SQLAlchemy (SQLite in tests, Postgres in production), plain `unittest`; React + TypeScript + Vite, `node --test`.

**Spec:** `docs/superpowers/specs/2026-10-25-lifecycle-emails-design.md`

## Global Constraints

- Branch `feature/lifecycle-emails` (already created off `origin/main`). Commit after every task; **never push** (the owner says when).
- Every commit message ends with a blank line and `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Project rule: before each `git commit` of code (not docs-only or tests-only), run the `verify` skill.
- Backend tests: `cd backend && export JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")`, then `.venv/bin/python tests/<file>.py` (`backend/.venv` is Python 3.12; `-k Name` runs one class).
- Names (exact): module `lifecycle_emails`, table `user_emails`, column `users.email_opt_out_at`, env `LIFECYCLE_EMAILS_ENABLED`, kinds `plan_expiring`, `credits_out`, `first_script`, `inactive` (sent in that order).
- Constants (exact): `GAP = timedelta(hours=72)`, `PLAN_WARN_BEFORE = timedelta(days=3)`, `PLAN_WARN_UNTIL = timedelta(hours=12)`, `CREDITS_OUT_AFTER = timedelta(days=1)`, `FIRST_SCRIPT_AFTER = timedelta(days=2)`, `RECENT_WINDOW = timedelta(days=14)`, `INACTIVE_AFTER = timedelta(days=21)`, `INACTIVE_REPEAT = timedelta(days=60)`, `BATCH_LIMIT = 50`, `SEND_SPACING_SECONDS = 0.5`, `JOB_INTERVAL_SECONDS = 600`.
- Recipients: verified, not admin, `email_opt_out_at IS NULL`. Inactive users with balance 0 get nothing.
- Copy: English, plain text, calm — no `!`, never "guarantee", "best", "amazing", "limited time", "hurry", "act now", "tested", "one-click", "every check". Numbers come from `pricing.py` / `model_tiers.py` at send time.
- All datetimes are naive UTC (`datetime.utcnow()`), like the rest of the backend.

## File Structure

| File | Responsibility |
|---|---|
| `backend/lifecycle_emails.py` (new) | Tokens, opt-out/in, the four due rules, the 72 h gap, claim/release, the copy, `send_one`/`run_due` |
| `backend/models.py` | `UserEmail` table, `User.email_opt_out_at`, `_migrate_lifecycle_emails` |
| `backend/leads.py` | `sign()` for other email links, `unsubscribe_address()`, a lead unsubscribe opts the account out, `Facts.promo_last_day` |
| `backend/resend_contacts.py` | `unsubscribe_contact()`, the sync skips opted-out users |
| `backend/main.py` | `_lead_facts` promo day, the job loop + lifespan, `/emails/unsubscribe` (+ one-click), `/user/email-preferences`, user deletion |
| `backend/tools/preview_lifecycle_emails.py` (new) | Prints who is due what right now; writes nothing |
| `backend/tests/test_lifecycle_emails.py` (new) | Every behaviour above |
| `frontend-react/src/lib/leads.ts` | `emailLink` knows `stop` |
| `frontend-react/src/lib/accountEmails.ts` (new) | The Account switch's label and hint |
| `frontend-react/src/lib/accountEmailsApi.ts` (new) | `stopAccountEmails`, `getAccountEmails`, `setAccountEmails` |
| `frontend-react/src/pages/EmailUpdates.tsx` | The `stop` link and its "stopped" view |
| `frontend-react/src/components/AccountEmails.tsx` (new) | The Account page's switch |
| `frontend-react/src/pages/Dashboard.tsx` | Mounts `AccountEmails` |
| `frontend-react/src/pages/Legal.tsx` | Privacy Policy section, legal basis, Providers sentence, version |
| `frontend-react/tests/leads.test.mjs`, `tests/accountEmails.test.mjs` (new) | Frontend tests |
| `CLAUDE.md`, `backend/.env.example` | Docs |

---

### Task 1: Storage, unsubscribe tokens and opting out

**Files:**
- Modify: `backend/models.py` (User columns after `sub_expires_at` ~line 68; new `UserEmail` class after `ProductSurvey`; `create_tables` ~line 550; new migration function next to `_migrate_resend_contacts` ~line 600)
- Modify: `backend/leads.py` (after `lead_for_token` ~line 125; `unsubscribe` ~line 195)
- Create: `backend/lifecycle_emails.py`
- Create: `backend/tests/test_lifecycle_emails.py`

**Interfaces:**
- Produces: `models.UserEmail(id, user_id, kind, key, sent_at)` with unique index `uq_user_emails_once` on (user_id, kind, key); `User.email_opt_out_at`; `models._migrate_lifecycle_emails(engine)`; `leads.sign(purpose: str, record_id: int, email: str) -> str` (32 chars); `leads.unsubscribe_address(db, email, now) -> None` (caller commits); `lifecycle_emails.enabled() -> bool`, `make_token(user: User) -> str`, `user_for_token(db, token: str) -> Optional[User]`, `opt_out(db, user_id: int, now) -> Optional[str]` (returns the email, None for no such user), `opt_in(db, user_id: int) -> None`; the test file's `EmailBase` helpers (`user`, `script`, `purchase`, `plan`, `visit`, `mailed`, `surveyed`, `lead`, `due`, `run`) used by every later task.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_lifecycle_emails.py`:

```python
"""Automatic account emails (2026-10-25, lifecycle_emails.py): who is due
which email and when, once per key, the 72 h gap (lead emails included), a
failed send given back, what the emails say, unsubscribing (link, one-click,
the Account switch, both ways with the lead emails, the Resend contact), the
preview tool and the Privacy Policy. No test sends an email: the sender is
faked.

Run directly:  python3 tests/test_lifecycle_emails.py
"""
import asyncio
import importlib.util
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

import feedback_store
import leads
import lifecycle_emails as le
import main
import models
import pricing
import rate_limit
import resend_contacts
import subscriptions
from lifecycle_emails import Due
from models import (Generation, Lead, ProductSurvey, Purchase, SiteSession, Subscription, User, UserEmail,
                    get_db)
from test_credits import make_session, make_user

T0 = datetime(2026, 11, 2, 9, 0, 0)
D, H, M = timedelta(days=1), timedelta(hours=1), timedelta(minutes=1)
FRONT, BACK = "https://www.rpforge.co", "https://api.rpforge.co"


class EmailBase(unittest.TestCase):
    def setUp(self):
        self.db, self.engine = make_session()
        self.sent = []
        self.deliver = True
        self._visits = 0

        async def fake_send(to, subject, text, unsubscribe_url, one_click_url):
            self.sent.append({"to": to, "subject": subject, "text": text,
                              "unsubscribe": unsubscribe_url, "one_click": one_click_url})
            return self.deliver

        self.send = fake_send
        env = patch.dict(os.environ, {"APP_FRONTEND_URL": FRONT, "APP_BASE_URL": BACK,
                                      "LEGAL_OPERATOR": "", "LEGAL_ADDRESS": ""})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    # ─── the world a test sets up ───
    def user(self, email="u@test.io", credits=0, created=T0 - 30 * D, **kw):
        kw.setdefault("email_verified", True)
        return make_user(self.db, credits=credits, email=email, created_at=created, **kw).id

    def set(self, uid, **values):
        self.db.query(User).filter(User.id == uid).update(
            {getattr(User, k): v for k, v in values.items()}, synchronize_session=False)
        self.db.commit()

    def script(self, uid, at, charged=1, output="{}", type_="script"):
        self.db.add(Generation(user_id=uid, type=type_, input_params="{}", output=output,
                               credits_charged=charged, created_at=at))
        self.db.commit()

    def purchase(self, uid, at):
        self.db.add(Purchase(id=f"p{uid}-{int(at.timestamp())}", user_id=uid, pack="starter",
                             credits_purchased=10, amount=499, currency="eur", payment_status="paid",
                             purchased_at=at, created_at=at, credits_granted=10))
        self.db.commit()

    def plan(self, uid, status="active", cancelling=False):
        self.db.add(Subscription(id=f"sub{uid}", user_id=uid, status=status, credits_per_month=20,
                                 amount_cents=700, currency="eur", allowed_plans="[[20, 700]]",
                                 cancel_at_period_end=cancelling, created_at=T0, updated_at=T0))
        self.db.commit()

    def visit(self, uid, at):
        self._visits += 1
        self.db.add(SiteSession(id=f"visit-{uid}-{self._visits:08d}", user_id=uid, started_at=at, last_seen_at=at))
        self.db.commit()

    def mailed(self, uid, kind, at, key="k"):
        self.db.add(UserEmail(user_id=uid, kind=kind, key=key, sent_at=at))
        self.db.commit()

    def surveyed(self, uid):
        self.db.add(ProductSurvey(user_id=uid, token_hash=f"h{uid}", sent_by=1, sent_at=T0 - 90 * D))
        self.db.commit()

    def lead(self, email, status):
        c = leads.capture(self.db, email, status != "no_consent", "/", T0)
        self.db.query(Lead).filter(Lead.id == c.lead.id).update({Lead.status: status}, synchronize_session=False)
        self.db.commit()
        return c.lead.id

    def get(self, model, ident):
        self.db.expire_all()
        return self.db.get(model, ident)

    # ─── the job ───
    def due(self, now):
        self.db.expire_all()
        return [(d.user_id, d.kind) for d in le.due(self.db, now)]

    def run_job(self, now):
        return asyncio.run(le.run_due(self.db, now, main._lead_facts(), FRONT, BACK, self.send, spacing=0))


# ─── Storage, tokens, opting out ──────────────────────────────────────────────

class MigrationTest(unittest.TestCase):
    def test_adds_the_opt_out_column_once(self):
        engine = create_engine("sqlite://", poolclass=StaticPool)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
        models._migrate_lifecycle_emails(engine)
        models._migrate_lifecycle_emails(engine)
        self.assertIn("email_opt_out_at", [c["name"] for c in inspect(engine).get_columns("users")])


class TokenTest(EmailBase):
    def test_the_link_names_its_user_and_nothing_else(self):
        uid = self.user()
        token = le.make_token(self.get(User, uid))
        self.assertEqual(le.user_for_token(self.db, token).id, uid)
        head, mac = token.split(".")
        for bad in (f"{uid}.{'A' * 32}", f"{uid + 1}.{mac}", mac, "", f"{uid}.", f"x.{mac}", f"{'9' * 13}.{mac}"):
            self.assertIsNone(le.user_for_token(self.db, bad), bad)

    def test_a_lead_link_is_not_an_account_link(self):
        uid = self.user()
        lead = leads.capture(self.db, "u@test.io", True, "/", T0).lead
        self.assertEqual(lead.id, uid, "same id, different purpose")
        self.assertIsNone(le.user_for_token(self.db, leads.make_token("unsubscribe", lead)))

    def test_off_unless_enabled(self):
        for value, on in (("", False), ("0", False), ("1", True), ("yes", True)):
            with patch.dict(os.environ, {"LIFECYCLE_EMAILS_ENABLED": value}):
                self.assertEqual(le.enabled(), on, value)


class OptOutTest(EmailBase):
    def test_stops_the_account_emails_and_the_lead_emails(self):
        uid = self.user()
        lead_id = self.lead("u@test.io", "subscribed")
        self.assertEqual(le.opt_out(self.db, uid, T0), "u@test.io")
        self.assertEqual(self.get(User, uid).email_opt_out_at, T0)
        self.assertEqual(self.get(Lead, lead_id).status, "unsubscribed")
        le.opt_out(self.db, uid, T0 + H)
        self.assertEqual(self.get(User, uid).email_opt_out_at, T0, "the first date stays")

    def test_a_lead_that_never_consented_is_left_to_its_retention(self):
        uid = self.user()
        lead_id = self.lead("u@test.io", "no_consent")
        le.opt_out(self.db, uid, T0)
        self.assertEqual(self.get(Lead, lead_id).status, "no_consent")

    def test_a_lead_unsubscribe_stops_the_account_emails_too(self):
        uid = self.user()
        lead = leads.capture(self.db, "u@test.io", True, "/", T0).lead
        self.assertTrue(leads.unsubscribe(self.db, leads.make_token("unsubscribe", lead), T0 + H))
        self.assertEqual(self.get(User, uid).email_opt_out_at, T0 + H)

    def test_opt_in_clears_it(self):
        uid = self.user(email_opt_out_at=T0)
        le.opt_in(self.db, uid)
        self.assertIsNone(self.get(User, uid).email_opt_out_at)

    def test_unknown_user(self):
        self.assertIsNone(le.opt_out(self.db, 999, T0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py`
Expected: `ModuleNotFoundError: No module named 'lifecycle_emails'` (or `ImportError` for `UserEmail`).

- [ ] **Step 3: Add the column, the table and the migration**

In `backend/models.py`, inside `class User`, right after `sub_expires_at = Column(DateTime, nullable=True)`:

```python
    # Automatic account emails (2026-10-25, lifecycle_emails.py): when the user
    # stopped them (a link in one of them, the Account switch, or a lead
    # unsubscribe for the same address). NULL = they may be sent.
    email_opt_out_at = Column(DateTime, nullable=True)
```

After the whole `class ProductSurvey` block, add:

```python
class UserEmail(Base):
    """One automatic account email sent to a user (lifecycle_emails.py,
    2026-10-25). The unique (user_id, kind, key) makes each one once-only: the
    row is committed before the email goes out and deleted again if the send
    fails. Brand-new table — created by create_all, no migration."""
    __tablename__ = "user_emails"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    kind = Column(String, nullable=False)     # plan_expiring | credits_out | first_script | inactive
    key = Column(String, nullable=False)      # a period end, a purchase time, "once", a last activity
    sent_at = Column(DateTime, nullable=False, index=True)

    __table_args__ = (Index("uq_user_emails_once", "user_id", "kind", "key", unique=True),)
```

In `create_tables()`, after `_migrate_subscriptions(engine)`, add `_migrate_lifecycle_emails(engine)`. Next to `_migrate_resend_contacts`, add:

```python
def _migrate_lifecycle_emails(target_engine):
    """Additive migration (2026-10-25): `email_opt_out_at` on a pre-existing
    users table. Added only if absent, so safe to re-run; every existing user
    reads NULL (not opted out)."""
    from sqlalchemy import inspect, text

    inspector = inspect(target_engine)
    if "users" not in inspector.get_table_names():
        return
    columns = [c["name"] for c in inspector.get_columns("users")]
    if "email_opt_out_at" in columns:
        return
    with target_engine.begin() as conn:
        conn.execute(text("ALTER TABLE users ADD COLUMN email_opt_out_at TIMESTAMP"))
```

- [ ] **Step 4: Give leads.py what the account emails share with it**

In `backend/leads.py`, after `lead_for_token`:

```python
def sign(purpose: str, record_id: int, email: str) -> str:
    """An HMAC with the lead tokens' secret, for the other email links that must
    keep working without being stored (lifecycle_emails' unsubscribe link)."""
    return _mac(purpose, record_id, email)
```

In `unsubscribe`, inside `if lead.status != UNSUBSCRIBED:`, between the lead UPDATE and `db.commit()`:

```python
        # An objection to our emails covers the account emails to this address too.
        db.query(User).filter(User.email == lead.email, User.email_opt_out_at.is_(None)).update(
            {User.email_opt_out_at: now}, synchronize_session=False)
```

After `unsubscribe`:

```python
def unsubscribe_address(db: Session, email: str, now: datetime) -> None:
    """The address asked to stop our emails somewhere else (an account email's
    link or the Account switch, lifecycle_emails.opt_out): its lead gets nothing
    more either. A lead that never consented is left to its retention. The
    caller commits."""
    db.query(Lead).filter(Lead.email == normalize_email(email), Lead.status.in_((PENDING, SUBSCRIBED))).update(
        {Lead.status: UNSUBSCRIBED, Lead.unsubscribed_at: now, Lead.updated_at: now}, synchronize_session=False)
```

- [ ] **Step 5: Create the module with its tokens and opt-out**

Create `backend/lifecycle_emails.py`:

```python
"""Automatic emails to registered users (2026-10-25; spec
docs/superpowers/specs/2026-10-25-lifecycle-emails-design.md).

Four kinds, each due from what the database says, each sent once per key:
  plan_expiring  3 days (down to 12 h) before the monthly plan's credits expire,
                 while some are left; says what the renewal carries over
  credits_out    a paying customer whose balance reached 0 on a charge 1-14 days
                 ago, with no plan that renews: the current prices
  first_script   2-14 days after the first usable script: the one-time survey
                 (a product_surveys row, so the admin's manual send never repeats
                 it) and what to try next
  inactive       21 days without a script, a signed-in visit or signup, while
                 credits are left; 60 days apart, once per stretch
Only to verified, non-admin users who haven't opted out, and only with
LIFECYCLE_EMAILS_ENABLED=1. At most one per user every GAP (72 h), lead emails
to the same address included. A send is claimed by INSERTing its user_emails
row (unique user, kind, key) and committing BEFORE the email goes out; a failed
send deletes it again (`claim` / `release`), so a later pass can try again.

The unsubscribe link is an HMAC (leads.sign), never stored and never expiring.
Opting out also unsubscribes the address's lead (and main marks the Resend
contact unsubscribed); a lead's unsubscribe opts the account out (leads.py).
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import feedback_store
import leads
from models import Generation, Lead, ProductSurvey, Purchase, SiteSession, Subscription, User, UserEmail
from subscriptions import LIVE_STATUSES, bucket_live, carry_over

logger = logging.getLogger("rpforge")

KINDS = ("plan_expiring", "credits_out", "first_script", "inactive")   # the time-bound ones first

GAP = timedelta(hours=72)
PLAN_WARN_BEFORE = timedelta(days=3)
PLAN_WARN_UNTIL = timedelta(hours=12)
CREDITS_OUT_AFTER = timedelta(days=1)
FIRST_SCRIPT_AFTER = timedelta(days=2)
# credits_out and first_script look back this far, so turning the job on doesn't
# mail people about a purchase or a script from weeks ago.
RECENT_WINDOW = timedelta(days=14)
INACTIVE_AFTER = timedelta(days=21)
INACTIVE_REPEAT = timedelta(days=60)
BATCH_LIMIT = 50
# Resend's 10 requests/s is per team and shared with the verification emails.
SEND_SPACING_SECONDS = 0.5
JOB_INTERVAL_SECONDS = 600

TOKEN_PURPOSE = "account-emails-off"


def enabled() -> bool:
    """The job sends nothing unless the owner turns it on (LIFECYCLE_EMAILS_ENABLED=1)."""
    return (os.getenv("LIFECYCLE_EMAILS_ENABLED") or "").strip().lower() in ("1", "true", "yes")


# ─── Unsubscribing ───────────────────────────────────────────────────────────

def make_token(user: User) -> str:
    return f"{user.id}.{leads.sign(TOKEN_PURPOSE, user.id, user.email)}"


def user_for_token(db: Session, token: str) -> Optional[User]:
    """The user an unsubscribe token was made for, or None for a forged or mangled one."""
    head, _, mac = (token or "").partition(".")
    if not head.isdigit() or len(head) > 12 or len(mac) != 32:
        return None
    user = db.query(User).filter(User.id == int(head)).first()
    if user is None or not hmac.compare_digest(mac, leads.sign(TOKEN_PURPOSE, user.id, user.email)):
        return None
    return user


def opt_out(db: Session, user_id: int, now: datetime) -> Optional[str]:
    """Stop the account emails, and the lead emails to the same address. The
    first date stays. Returns the address (for the Resend contact), or None
    when there is no such user."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        return None
    db.query(User).filter(User.id == user_id, User.email_opt_out_at.is_(None)).update(
        {User.email_opt_out_at: now}, synchronize_session=False)
    leads.unsubscribe_address(db, user.email, now)
    db.commit()
    return user.email


def opt_in(db: Session, user_id: int) -> None:
    """The Account switch turned back on. Never resubscribes a lead or the Resend
    contact: an unsubscribe made there stays the user's to undo."""
    db.query(User).filter(User.id == user_id).update({User.email_opt_out_at: None}, synchronize_session=False)
    db.commit()
```

(`asyncio`, `case`, `exists`, `func`, `or_`, `select`, `IntegrityError`, the extra models and `carry_over` are used by Tasks 2–3; leave the imports in.)

- [ ] **Step 6: Run the tests and the lead suite**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py && .venv/bin/python tests/test_leads.py`
Expected: all pass (MigrationTest, TokenTest, OptOutTest; test_leads unchanged).

- [ ] **Step 7: Commit**

Run the `verify` skill first, then:

```bash
git add backend/models.py backend/leads.py backend/lifecycle_emails.py backend/tests/test_lifecycle_emails.py
git commit -F - <<'EOF'
feat(emails): account email opt-out, its unsubscribe link and the sent-emails table

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
```

---

### Task 2: Who is due which email

**Files:**
- Modify: `backend/lifecycle_emails.py` (append)
- Modify: `backend/tests/test_lifecycle_emails.py` (add classes before `if __name__`)

**Interfaces:**
- Consumes: Task 1's models, `EmailBase`.
- Produces: `Due(user_id: int, kind: str, key: str)` (frozen dataclass), `_stamp(dt) -> str`, `_candidates(db, kind, now, *, user_id=None, exclude=(), limit=None) -> list[Due]`, `_recently_emailed(db, now, user_id=None) -> set[int]`, `due(db, now, limit=BATCH_LIMIT) -> list[Due]`.

- [ ] **Step 1: Write the failing tests**

Add to `backend/tests/test_lifecycle_emails.py`:

```python
# ─── Who is due what ──────────────────────────────────────────────────────────

class FirstScriptDueTest(EmailBase):
    def test_two_to_fourteen_days_after_the_first_script(self):
        uid = self.user()
        self.script(uid, T0)
        self.assertEqual(self.due(T0 + 2 * D - M), [])
        self.assertEqual(self.due(T0 + 2 * D), [(uid, "first_script")])
        self.assertEqual(self.due(T0 + 14 * D - M), [(uid, "first_script")])
        self.assertEqual(self.due(T0 + 14 * D), [])
        self.assertEqual(le.due(self.db, T0 + 3 * D)[0].key, "once")

    def test_counts_only_scripts_the_user_received(self):
        uid = self.user()
        self.script(uid, T0, output=None)              # a failed build
        self.script(uid, T0, type_="chat_plan")        # a free plan
        self.assertEqual(self.due(T0 + 3 * D), [])
        self.script(uid, T0 + D)
        self.assertEqual(self.due(T0 + 3 * D), [(uid, "first_script")])

    def test_never_once_the_survey_was_sent(self):
        uid = self.user()
        self.script(uid, T0)
        self.surveyed(uid)
        self.assertEqual(self.due(T0 + 3 * D), [])

    def test_only_verified_non_admin_users_who_kept_the_emails(self):
        for kw in ({"email_verified": False}, {"is_admin": True}, {"email_opt_out_at": T0}):
            uid = self.user(f"{len(kw)}{list(kw)[0]}@test.io", **kw)
            self.script(uid, T0)
        self.assertEqual(self.due(T0 + 3 * D), [])


class CreditsOutDueTest(EmailBase):
    def setUp(self):
        super().setUp()
        self.uid = self.user()
        self.surveyed(self.uid)              # keeps first_script out of these tests
        self.purchase(self.uid, T0 - 5 * D)
        self.script(self.uid, T0)            # the charge that took the balance to 0

    def test_a_day_after_the_last_charge_within_two_weeks(self):
        self.assertEqual(self.due(T0 + D - M), [])
        self.assertEqual(self.due(T0 + D), [(self.uid, "credits_out")])
        self.assertEqual(self.due(T0 + 14 * D - M), [(self.uid, "credits_out")])
        self.assertEqual(self.due(T0 + 14 * D), [])
        self.assertEqual(le.due(self.db, T0 + D)[0].key, le._stamp(T0 - 5 * D))

    def test_not_while_any_credit_is_left(self):
        for left in ({"credits": 1}, {"trial_credits": 1, "trial_expires_at": T0 + 30 * D},
                     {"sub_credits": 1, "sub_expires_at": T0 + 30 * D},
                     {"sub_carry_credits": 1, "sub_expires_at": T0 + 30 * D}):
            self.set(self.uid, **left)
            self.assertEqual(self.due(T0 + 2 * D), [], left)
            self.set(self.uid, credits=0, trial_credits=0, sub_credits=0, sub_carry_credits=0)

    def test_expired_trial_and_plan_credits_count_as_none(self):
        self.set(self.uid, trial_credits=3, trial_expires_at=T0, sub_credits=5, sub_expires_at=T0)
        self.assertEqual(self.due(T0 + 2 * D), [(self.uid, "credits_out")])

    def test_not_for_a_plan_that_renews(self):
        self.plan(self.uid)
        self.assertEqual(self.due(T0 + 2 * D), [])
        self.db.query(Subscription).update({Subscription.cancel_at_period_end: True})
        self.db.commit()
        self.assertEqual(self.due(T0 + 2 * D), [(self.uid, "credits_out")])

    def test_only_customers_who_paid(self):
        other = self.user("free@test.io")
        self.surveyed(other)
        self.script(other, T0)
        self.assertEqual(self.due(T0 + 2 * D), [(self.uid, "credits_out")])

    def test_a_purchase_after_the_last_charge_is_not_running_out(self):
        self.purchase(self.uid, T0 + H)
        self.assertEqual(self.due(T0 + 2 * D), [])

    def test_once_per_purchase(self):
        self.mailed(self.uid, "credits_out", T0 + 2 * D, key=le._stamp(T0 - 5 * D))
        self.assertEqual(self.due(T0 + 6 * D), [], "the same purchase, after the 72 h gap")
        self.purchase(self.uid, T0 + 7 * D)
        self.script(self.uid, T0 + 8 * D)
        self.assertEqual(self.due(T0 + 9 * D), [(self.uid, "credits_out")])
        self.assertEqual(le.due(self.db, T0 + 9 * D)[0].key, le._stamp(T0 + 7 * D))


class PlanExpiringDueTest(EmailBase):
    def setUp(self):
        super().setUp()
        self.uid = self.user()
        self.end = T0 + 3 * D
        self.visit(self.uid, T0 - D)         # active, so inactive stays out of these tests
        self.set(self.uid, sub_credits=5, sub_plan_credits=20, sub_expires_at=self.end)
        self.plan(self.uid)

    def test_from_three_days_to_twelve_hours_before_the_end(self):
        self.assertEqual(self.due(self.end - 3 * D - M), [])
        self.assertEqual(self.due(self.end - 3 * D), [(self.uid, "plan_expiring")])
        self.assertEqual(self.due(self.end - 12 * H - M), [(self.uid, "plan_expiring")])
        self.assertEqual(self.due(self.end - 12 * H), [])
        self.assertEqual(le.due(self.db, T0)[0].key, le._stamp(self.end))

    def test_carried_credits_alone_count(self):
        self.set(self.uid, sub_credits=0, sub_carry_credits=2)
        self.assertEqual(self.due(T0 + D), [(self.uid, "plan_expiring")])

    def test_nothing_left_nothing_sent(self):
        self.set(self.uid, sub_credits=0)
        self.assertEqual(self.due(T0 + D), [])

    def test_not_while_a_payment_has_failed(self):
        for status in ("past_due", "unpaid"):
            self.db.query(Subscription).update({Subscription.status: status})
            self.db.commit()
            self.assertEqual(self.due(T0 + D), [], status)


class InactiveDueTest(EmailBase):
    def setUp(self):
        super().setUp()
        self.uid = self.user(credits=2, created=T0 - 60 * D)
        self.visit(self.uid, T0 - 21 * D)

    def test_after_21_days_without_activity_while_credits_are_left(self):
        self.assertEqual(self.due(T0 - M), [])
        self.assertEqual(self.due(T0), [(self.uid, "inactive")])
        self.assertEqual(le.due(self.db, T0)[0].key, le._stamp(T0 - 21 * D))

    def test_a_plan_counts_as_activity(self):
        self.script(self.uid, T0 - 10 * D, charged=0, type_="chat_plan")
        self.assertEqual(self.due(T0), [])
        self.assertEqual(self.due(T0 + 11 * D), [(self.uid, "inactive")])

    def test_a_new_account_waits_21_days_too(self):
        self.user("new@test.io", credits=1, created=T0 - 20 * D)
        self.assertEqual(self.due(T0), [(self.uid, "inactive")])

    def test_not_at_balance_zero(self):
        self.set(self.uid, credits=0)
        self.assertEqual(self.due(T0), [])

    def test_once_per_stretch_and_60_days_apart(self):
        self.mailed(self.uid, "inactive", T0, key=le._stamp(T0 - 21 * D))
        self.assertEqual(self.due(T0 + 70 * D), [], "no activity since the last one")
        self.visit(self.uid, T0 + D)
        self.assertEqual(self.due(T0 + 22 * D), [], "inactive again, but within 60 days of the last one")
        self.assertEqual(self.due(T0 + 60 * D), [(self.uid, "inactive")])
        self.assertEqual(le.due(self.db, T0 + 60 * D)[0].key, le._stamp(T0 + D))


class GapAndOrderTest(EmailBase):
    def test_72_hours_between_any_two_emails_lead_emails_included(self):
        uid = self.user(credits=1)                                  # inactive since signup
        self.mailed(uid, "first_script", T0 - 71 * H, key="once")
        self.assertEqual(self.due(T0), [])
        self.assertEqual(self.due(T0 + H), [(uid, "inactive")])
        self.db.add(Lead(email="u@test.io", status="subscribed", emails_sent=1, last_email_at=T0 + H,
                         created_at=T0, updated_at=T0))
        self.db.commit()
        self.assertEqual(self.due(T0 + 2 * H), [])
        self.assertEqual(self.due(T0 + 73 * H), [(uid, "inactive")])

    def test_one_email_per_user_per_pass_time_bound_first(self):
        uid = self.user()
        self.set(uid, sub_credits=5, sub_plan_credits=20, sub_expires_at=T0 + 2 * D)   # also inactive
        self.assertEqual(self.due(T0), [(uid, "plan_expiring")])

    def test_at_most_limit_per_pass(self):
        ids = [self.user(f"u{i}@test.io", credits=1) for i in range(5)]
        self.assertEqual([d.user_id for d in le.due(self.db, T0, limit=3)], ids[:3])
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py`
Expected: FAIL/ERROR with `AttributeError: module 'lifecycle_emails' has no attribute 'due'` (and no `Due` at import: `ImportError: cannot import name 'Due'`).

- [ ] **Step 3: Implement the due rules**

Append to `backend/lifecycle_emails.py`:

```python
# ─── Who is due what ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Due:
    user_id: int
    kind: str
    key: str


def _stamp(dt: Optional[datetime]) -> str:
    return dt.replace(microsecond=0).isoformat() if dt else ""


def _eligible() -> list:
    # A NULL is_admin is not an admin (as in feedback_store).
    return [User.email_verified.is_(True), User.is_admin.isnot(True), User.email_opt_out_at.is_(None)]


def _balance(now: datetime):
    """What the navbar shows: pack credits + live plan credits + a live trial."""
    return (User.credits
            + case((User.sub_expires_at > now, User.sub_credits + User.sub_carry_credits), else_=0)
            + case((User.trial_expires_at > now, User.trial_credits), else_=0))


def _sent_since(kind: str, since):
    return exists().where(and_(UserEmail.user_id == User.id, UserEmail.kind == kind, UserEmail.sent_at > since))


def _plan_expiring(db: Session, now: datetime):
    q = (db.query(User.id, User.sub_expires_at)
         .filter(*_eligible(),
                 User.sub_expires_at > now + PLAN_WARN_UNTIL,
                 User.sub_expires_at <= now + PLAN_WARN_BEFORE,
                 User.sub_credits + User.sub_carry_credits > 0,
                 # A failed payment: the Account page already shows its link.
                 ~exists().where(and_(Subscription.user_id == User.id,
                                      Subscription.status.in_(("past_due", "unpaid")))),
                 ~_sent_since("plan_expiring", now - PLAN_WARN_BEFORE)))
    return q, lambda row: _stamp(row[1])


def _credits_out(db: Session, now: datetime):
    bought = (db.query(Purchase.user_id.label("user_id"),
                       func.max(func.coalesce(Purchase.purchased_at, Purchase.created_at)).label("at"))
              .filter(Purchase.payment_status == "paid").group_by(Purchase.user_id).subquery())
    spent = (db.query(Generation.user_id.label("user_id"), func.max(Generation.created_at).label("at"))
             .filter(Generation.credits_charged > 0).group_by(Generation.user_id).subquery())
    # A plan that renews brings credits by itself.
    renewing = exists().where(and_(Subscription.user_id == User.id,
                                   Subscription.status.in_(tuple(LIVE_STATUSES)),
                                   Subscription.cancel_at_period_end.is_(False)))
    q = (db.query(User.id, bought.c.at)
         .join(bought, bought.c.user_id == User.id)
         .join(spent, spent.c.user_id == User.id)
         .filter(*_eligible(), _balance(now) <= 0, ~renewing,
                 spent.c.at > bought.c.at,
                 spent.c.at <= now - CREDITS_OUT_AFTER,
                 spent.c.at > now - RECENT_WINDOW,
                 ~_sent_since("credits_out", bought.c.at)))
    return q, lambda row: _stamp(row[1])


def _first_script(db: Session, now: datetime):
    # The survey's own rule for a script the user received (no failed builds, no free plans).
    first = (feedback_store._usable(db.query(Generation.user_id.label("user_id"),
                                             func.min(Generation.created_at).label("at")))
             .group_by(Generation.user_id).subquery())
    q = (db.query(User.id)
         .join(first, first.c.user_id == User.id)
         .filter(*_eligible(),
                 first.c.at <= now - FIRST_SCRIPT_AFTER,
                 first.c.at > now - RECENT_WINDOW,
                 User.id.notin_(select(ProductSurvey.user_id))))
    return q, lambda row: "once"


def _inactive(db: Session, now: datetime):
    cutoff = now - INACTIVE_AFTER
    made = (db.query(Generation.user_id.label("user_id"), func.max(Generation.created_at).label("at"))
            .group_by(Generation.user_id).subquery())
    seen = (db.query(SiteSession.user_id.label("user_id"), func.max(SiteSession.last_seen_at).label("at"))
            .filter(SiteSession.user_id.isnot(None)).group_by(SiteSession.user_id).subquery())
    mailed = (db.query(UserEmail.user_id.label("user_id"), func.max(UserEmail.sent_at).label("at"))
              .filter(UserEmail.kind == "inactive").group_by(UserEmail.user_id).subquery())
    q = (db.query(User.id, User.created_at, made.c.at, seen.c.at)
         .outerjoin(made, made.c.user_id == User.id)
         .outerjoin(seen, seen.c.user_id == User.id)
         .outerjoin(mailed, mailed.c.user_id == User.id)
         .filter(*_eligible(), _balance(now) > 0,
                 # The newest of signup, a generation and a visit is at least INACTIVE_AFTER ago.
                 or_(User.created_at.is_(None), User.created_at <= cutoff),
                 or_(made.c.at.is_(None), made.c.at <= cutoff),
                 or_(seen.c.at.is_(None), seen.c.at <= cutoff),
                 # Never one before, or the last one INACTIVE_REPEAT ago with activity since.
                 or_(mailed.c.at.is_(None),
                     and_(mailed.c.at <= now - INACTIVE_REPEAT,
                          or_(User.created_at > mailed.c.at, made.c.at > mailed.c.at,
                              seen.c.at > mailed.c.at)))))
    return q, lambda row: _stamp(max((t for t in row[1:] if t is not None), default=None))


_QUERIES = {"plan_expiring": _plan_expiring, "credits_out": _credits_out,
            "first_script": _first_script, "inactive": _inactive}


def _candidates(db: Session, kind: str, now: datetime, *, user_id: Optional[int] = None,
                exclude=(), limit: Optional[int] = None) -> "list[Due]":
    q, key = _QUERIES[kind](db, now)
    if user_id is not None:
        q = q.filter(User.id == user_id)
    if exclude:
        q = q.filter(User.id.notin_(list(exclude)))
    q = q.order_by(User.id)
    if limit is not None:
        q = q.limit(limit)
    return [Due(row[0], kind, key(row)) for row in q.all()]


def _recently_emailed(db: Session, now: datetime, user_id: Optional[int] = None) -> "set[int]":
    """Users who got one of these, or a lead email to their address, in the last GAP."""
    since = now - GAP
    ours = db.query(UserEmail.user_id).filter(UserEmail.sent_at > since)
    lead = db.query(User.id).join(Lead, Lead.email == User.email).filter(Lead.last_email_at > since)
    if user_id is not None:
        ours = ours.filter(UserEmail.user_id == user_id)
        lead = lead.filter(User.id == user_id)
    return {u for (u,) in ours.distinct()} | {u for (u,) in lead.distinct()}


def due(db: Session, now: datetime, limit: int = BATCH_LIMIT) -> "list[Due]":
    """The emails that may go out now: one per user, the time-bound kinds first,
    nobody emailed in the last GAP, at most `limit`. Reads only."""
    taken = _recently_emailed(db, now)
    out: "list[Due]" = []
    for kind in KINDS:
        if len(out) >= limit:
            break
        for d in _candidates(db, kind, now, exclude=taken, limit=limit - len(out)):
            taken.add(d.user_id)
            out.append(d)
    return out
```

- [ ] **Step 4: Run the tests**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py`
Expected: all pass. If a `func.max(...)` column comes back as `str` on SQLite (then `_stamp` raises `AttributeError: 'str' object has no attribute 'replace'`), add `type_=DateTime` to the `func.max`/`func.min`/`func.coalesce` calls (`from sqlalchemy import DateTime`) and run again.

- [ ] **Step 5: Commit**

Run the `verify` skill first, then:

```bash
git add backend/lifecycle_emails.py backend/tests/test_lifecycle_emails.py
git commit -F - <<'EOF'
feat(emails): who is due which account email, once per key, 72 h apart

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
```

---

### Task 3: Claiming, the copy and sending

**Files:**
- Modify: `backend/lifecycle_emails.py` (append)
- Modify: `backend/leads.py` (`Facts`, ~line 312)
- Modify: `backend/main.py` (imports ~lines 62–67; `_lead_facts` ~line 4166)
- Modify: `backend/tests/test_lifecycle_emails.py`

**Interfaces:**
- Consumes: `Due`, `due`, `_candidates`, `_recently_emailed`, `make_token` (Tasks 1–2); `leads.Facts`; `feedback_store.new_survey_token() -> (token, hash)`; `subscriptions.carry_over`, `bucket_live`.
- Produces: `leads.Facts.promo_last_day: str = ""`; `day(dt) -> str` ("4 November 2026"); `Account` dataclass + `account(db, user, now) -> Account`; `links_for(user, frontend, backend) -> dict` (`unsubscribe`, `one_click`); `compose(kind, facts, account, links) -> (subject, body)` (`links["survey"]` required for `first_script`); `Claim(row_id, survey_id=None, survey_token=None)`; `claim(db, d, now) -> Optional[Claim]`; `release(db, claim)`; `Sender = Callable[[str, str, str, str, str], Awaitable[bool]]`; `send_one(db, d, now, facts, frontend, backend, send) -> bool`; `run_due(db, now, facts, frontend, backend, send, spacing=SEND_SPACING_SECONDS) -> int`.

- [ ] **Step 1: Write the failing tests**

Add to `backend/tests/test_lifecycle_emails.py`:

```python
# ─── Sending ──────────────────────────────────────────────────────────────────

class SendTest(EmailBase):
    def test_first_script_sends_the_survey_once(self):
        uid = self.user()
        self.script(uid, T0)
        self.assertEqual(self.run_job(T0 + 2 * D), 1)
        mail = self.sent[0]
        self.assertEqual((mail["to"], mail["subject"]), ("u@test.io", "How did your first script go?"))
        token = mail["text"].split(f"{FRONT}/feedback?t=", 1)[1].split()[0]
        survey = feedback_store.survey_by_token(self.db, token)
        self.assertEqual((survey.user_id, survey.sent_by), (uid, None))
        self.assertEqual(self.run_job(T0 + 10 * D), 0)
        self.assertNotIn(uid, [u["user_id"] for u in feedback_store.eligible_survey_users(self.db)])

    def test_a_failed_send_is_given_back_and_tried_again(self):
        uid = self.user()
        self.script(uid, T0)
        self.deliver = False
        self.assertEqual(self.run_job(T0 + 2 * D), 0)
        self.assertEqual((self.db.query(UserEmail).count(), self.db.query(ProductSurvey).count()), (0, 0))
        self.deliver = True
        self.assertEqual(self.run_job(T0 + 2 * D + 10 * M), 1)
        self.assertEqual(self.db.query(UserEmail).filter(UserEmail.user_id == uid).count(), 1)

    def test_a_send_that_raises_is_given_back(self):
        self.user(credits=1)

        async def broken(*_):
            raise RuntimeError("provider down")
        self.send = broken
        with self.assertLogs("rpforge", level="ERROR"):
            self.assertEqual(self.run_job(T0), 0)
        self.assertEqual(self.db.query(UserEmail).count(), 0)

    def test_a_claim_is_refused_when_no_longer_due(self):
        uid = self.user(credits=1)                         # inactive
        d = le.due(self.db, T0)[0]
        self.assertIsNone(le.claim(self.db, Due(uid, "inactive", "another key"), T0))
        self.assertIsNotNone(le.claim(self.db, d, T0))
        self.assertIsNone(le.claim(self.db, d, T0), "taken")


class ClaimRaceTest(unittest.TestCase):
    def test_four_passes_at_once_send_one(self):
        from test_payment_races import FileDb, run_together
        with FileDb() as fdb:
            uid = fdb.user(email="race@gmail.com", credits=1, created_at=T0 - 30 * D)
            d = Due(uid, "inactive", le._stamp(T0 - 30 * D))

            def go(_):
                with fdb.Session() as db:
                    return le.claim(db, d, T0) is not None
            self.assertEqual(sorted(run_together(4, go)), [False, False, False, True])
            with fdb.Session() as db:
                self.assertEqual(db.query(UserEmail).count(), 1)


class ContentTest(EmailBase):
    def mail(self, now):
        self.sent.clear()
        self.assertEqual(self.run_job(now), 1)
        return self.sent[0]

    def with_promo_end(self, end):
        old = pricing.LAUNCH_PROMO_ENDS_AT
        pricing.LAUNCH_PROMO_ENDS_AT = end
        self.addCleanup(setattr, pricing, "LAUNCH_PROMO_ENDS_AT", old)

    def ran_out(self):
        uid = self.user()
        self.surveyed(uid)
        self.purchase(uid, T0 - 5 * D)
        self.script(uid, T0)
        return uid

    def test_credits_out_quotes_pricing_py(self):
        self.ran_out()
        self.with_promo_end(datetime.now(timezone.utc) - D)
        mail = self.mail(T0 + 2 * D)
        self.assertEqual(mail["subject"], "You've used all your RPForge credits")
        self.assertIn("- Credit packs: 10 credits for €4.99, 50 credits for €19.99. Pack credits never expire.",
                      mail["text"])
        self.assertIn("from 20 credits for €7.00 a month", mail["text"])
        self.assertIn("A script costs 1 credit on Standard, 4 on Advanced and 8 on RPForge 2.0.", mail["text"])
        self.assertIn(f"Buy credits: {FRONT}/pricing", mail["text"])

    def test_credits_out_says_when_launch_prices_end(self):
        self.ran_out()
        self.with_promo_end(datetime(2099, 1, 1, tzinfo=timezone.utc))
        self.assertIn("10 credits for €3.49, 50 credits for €15.99 until 31 December 2098.",
                      self.mail(T0 + 2 * D)["text"])

    def plan_user(self, fresh, carry, renews=True):
        uid = self.user()
        self.visit(uid, T0 - D)
        self.set(uid, sub_credits=fresh, sub_carry_credits=carry, sub_plan_credits=20, sub_expires_at=T0 + 2 * D)
        self.plan(uid, cancelling=not renews)
        return uid

    def test_plan_expiring_says_what_the_renewal_carries_over(self):
        self.plan_user(fresh=15, carry=3)
        mail = self.mail(T0)
        self.assertEqual(mail["subject"], "Your monthly credits expire on 4 November 2026")
        carry = subscriptions.carry_over(15, 20, T0 + 2 * D, T0 + 2 * D)
        self.assertEqual(carry, 10)
        self.assertIn("You have 18 unused credits from your RPForge monthly plan. "
                      "Your plan renews on 4 November 2026.", mail["text"])
        self.assertIn(f"If you don't use them by then, {carry} carry over into the next month "
                      "(at most half of your 20-credit plan) and 8 expire.", mail["text"])
        self.assertIn(f"Your plan: {FRONT}/dashboard#subscription", mail["text"])

    def test_plan_expiring_when_all_of_them_carry_over(self):
        self.plan_user(fresh=4, carry=0)
        self.assertIn("If you don't use them by then, all 4 carry over into the next month.",
                      self.mail(T0)["text"])

    def test_plan_expiring_with_only_carried_credits_left(self):
        self.plan_user(fresh=0, carry=1)
        self.assertIn("You have 1 unused credit from your RPForge monthly plan. Your plan renews on "
                      "4 November 2026.\n\nIt was carried over from last month and expires then.",
                      self.mail(T0)["text"])

    def test_plan_expiring_for_a_plan_that_ends(self):
        self.plan_user(fresh=5, carry=0, renews=False)
        self.assertIn("Your RPForge monthly plan ends on 4 November 2026, and your 5 unused plan credits "
                      "expire then. Pack credits never expire.", self.mail(T0)["text"])

    def test_first_script_points_at_the_survey_fix_and_convert(self):
        uid = self.user()
        self.script(uid, T0)
        text = self.mail(T0 + 2 * D)["text"]
        self.assertIn("We ask this only once.", text)
        self.assertIn(f"{FRONT}/scriptforge?mode=fix", text)
        self.assertIn(f"{FRONT}/scriptforge?mode=convert", text)

    def test_inactive_names_each_part_that_expires(self):
        uid = self.user(credits=2)
        self.set(uid, trial_credits=1, trial_expires_at=T0 + 5 * D)
        mail = self.mail(T0)
        self.assertEqual(mail["subject"], "You still have 3 RPForge credits")
        self.assertIn("You still have 3 credits in your RPForge account. 1 trial credit for the Standard model "
                      "expires on 7 November 2026. Pack credits never expire.", mail["text"])
        uid2 = self.user("plan@test.io")
        self.set(uid2, sub_credits=2, sub_plan_credits=20, sub_expires_at=T0 + 10 * D)
        self.assertIn("2 credits are from your monthly plan and expire on 12 November 2026.",
                      self.mail(T0)["text"])

    def all_four(self):
        a = self.user("a@test.io")
        self.script(a, T0 - 3 * D)                                       # first_script
        b = self.user("b@test.io")
        self.purchase(b, T0 - 5 * D)
        self.script(b, T0 - 2 * D)                                       # credits_out
        c = self.user("c@test.io")
        self.visit(c, T0 - D)
        self.set(c, sub_credits=5, sub_plan_credits=20, sub_expires_at=T0 + 2 * D)
        self.plan(c)                                                     # plan_expiring
        self.user("d@test.io", credits=1)                                # inactive
        self.assertEqual(self.run_job(T0), 4)
        return self.sent

    def test_calm_true_and_every_one_can_be_unsubscribed(self):
        mails = self.all_four()
        self.assertEqual([m["to"] for m in mails], ["c@test.io", "b@test.io", "a@test.io", "d@test.io"])
        for m in mails:
            self.assertNotIn("!", m["text"] + m["subject"])
            for word in ("guarantee", "best", "amazing", "limited time", "hurry", "act now", "tested",
                         "one-click", "every check"):
                self.assertNotIn(word, m["text"].lower(), (m["subject"], word))
            self.assertIn(f"Unsubscribe: {m['unsubscribe']}", m["text"])
            token = m["unsubscribe"].split("/email-updates?stop=", 1)[1]
            self.assertEqual(m["one_click"], f"{BACK}/emails/unsubscribe/one-click?t={token}")
            self.assertEqual(le.user_for_token(self.db, token).email, m["to"])
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py -k SendTest -k ContentTest -k ClaimRaceTest`
Expected: ERROR `AttributeError: module 'lifecycle_emails' has no attribute 'run_due'` / `'claim'`.

- [ ] **Step 3: Give the email facts the launch prices' last day**

In `backend/leads.py`, `class Facts`, after `operator: str = ""`:

```python
    promo_last_day: str = ""         # the launch prices' last day while they run ("31 October 2026")
```

In `backend/main.py`, next to `import leads` add `import lifecycle_emails` and `import pricing`. In `_lead_facts()`, after `operator=operator,`:

```python
        # Read off the module at call time, so a test (or an env change) moving the end is seen.
        promo_last_day=(lifecycle_emails.day(pricing.LAUNCH_PROMO_ENDS_AT - timedelta(milliseconds=1))
                        if pricing.promo_active() else ""),
```

- [ ] **Step 4: Implement claim, release, the copy and sending**

Append to `backend/lifecycle_emails.py`:

```python
# ─── What an email may say ───────────────────────────────────────────────────

def day(dt: datetime) -> str:
    return f"{dt.day} {dt:%B} {dt.year}"


def _n(count: int, noun: str = "credit") -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _verb(count: int, singular: str, plural: str) -> str:
    return singular if count == 1 else plural


@dataclass
class Account:
    """A user's credits as they stand when the email is written."""
    pack: int
    sub_fresh: int                       # this period's plan credits, while live
    sub_carry: int                       # carried from last period, while live
    sub_plan: Optional[int]              # the plan size that granted sub_fresh
    sub_expires_at: Optional[datetime]
    trial: int
    trial_expires_at: Optional[datetime]
    renews: bool                         # a plan that is active and not cancelling

    @property
    def balance(self) -> int:
        return self.pack + self.sub_fresh + self.sub_carry + self.trial


def account(db: Session, user: User, now: datetime) -> Account:
    sub_live = bucket_live(user.sub_expires_at, now)
    trial_live = bucket_live(user.trial_expires_at, now)
    renews = db.query(Subscription.id).filter(
        Subscription.user_id == user.id, Subscription.status.in_(("active", "trialing")),
        Subscription.cancel_at_period_end.is_(False)).first() is not None
    return Account(pack=user.credits or 0,
                   sub_fresh=(user.sub_credits or 0) if sub_live else 0,
                   sub_carry=(user.sub_carry_credits or 0) if sub_live else 0,
                   sub_plan=user.sub_plan_credits,
                   sub_expires_at=user.sub_expires_at if sub_live else None,
                   trial=(user.trial_credits or 0) if trial_live else 0,
                   trial_expires_at=user.trial_expires_at if trial_live else None,
                   renews=renews)


def links_for(user: User, frontend: str, backend: str) -> dict:
    token = make_token(user)
    return {"unsubscribe": f"{frontend}/email-updates?stop={token}",
            "one_click": f"{backend}/emails/unsubscribe/one-click?t={token}"}


def _footer(f: leads.Facts, unsubscribe_url: str) -> str:
    who = f"\n{f.operator}" if f.operator else ""
    return ("\n\n--\nYou're getting this because you have an RPForge account. "
            "You can also turn these emails off in your account.\n"
            f"Unsubscribe: {unsubscribe_url}\nRPForge · {f.site}{who}\n")


def _plan_text(a: Account, when: str) -> str:
    left = a.sub_fresh + a.sub_carry
    if not a.renews:
        return (f"Your RPForge monthly plan ends on {when}, and your {_n(left, 'unused plan credit')} "
                f"{_verb(left, 'expires', 'expire')} then. Pack credits never expire.")
    text = (f"You have {_n(left, 'unused credit')} from your RPForge monthly plan. "
            f"Your plan renews on {when}.\n\n")
    # What the renewal will carry over, by the renewal's own rule.
    carry = carry_over(a.sub_fresh, a.sub_plan, a.sub_expires_at, a.sub_expires_at)
    them = _verb(left, "it", "them")
    if carry and carry == left:
        return text + (f"If you don't use {them} by then, "
                       f"{_verb(left, 'it carries', f'all {left} carry')} over into the next month.")
    if carry:
        return text + (f"If you don't use them by then, {carry} carry over into the next month "
                       f"(at most half of your {a.sub_plan}-credit plan) and {left - carry} "
                       f"{_verb(left - carry, 'expires', 'expire')}.")
    return text + (f"{_verb(left, 'It was', 'They were')} carried over from last month and "
                   f"{_verb(left, 'expires', 'expire')} then.")


def compose(kind: str, f: leads.Facts, a: Account, links: dict) -> "tuple[str, str]":
    """(subject, plain-text body). Calm, short, nothing the server can't check."""
    footer = _footer(f, links["unsubscribe"])
    if kind == "plan_expiring":
        when = day(a.sub_expires_at)
        body = (f"Hi,\n\n{_plan_text(a, when)}\n\n"
                f"Use them in ScriptForge: {f.site}/scriptforge\n"
                f"Your plan: {f.site}/dashboard#subscription" + footer)
        return f"Your monthly credits expire on {when}", body
    if kind == "credits_out":
        packs = ", ".join(f"{c} credits for {p}" for c, p in f.packs)
        until = f" until {f.promo_last_day}" if f.promo_last_day else ""
        body = (
            "Hi,\n\nYou've used all your RPForge credits.\n\n"
            f"- Credit packs: {packs}{until}. Pack credits never expire.\n"
            f"- Monthly plan: from {f.monthly_min_credits} credits for {f.monthly_from} a month. "
            "Unused credits carry over for one month, up to half the plan. Cancel any time in your account.\n"
            f"- A script costs {_n(f.standard_credits)} on Standard, {f.advanced_credits} on {f.advanced_label} "
            f"and {f.pro_credits} on {f.pro_label}. Planning a script is free and failed builds are not charged.\n\n"
            f"Buy credits: {f.site}/pricing" + footer)
        return "You've used all your RPForge credits", body
    if kind == "first_script":
        body = (
            "Hi,\n\nYou made your first script with RPForge a few days ago. How did it go? "
            "Two quick questions, about a minute:\n\n"
            f"{links['survey']}\n\n"
            "We ask this only once.\n\n"
            "If a script shows an error on your server, Fix my script reads the resource and the console error "
            "and returns the files with its changes; a fix that can't be delivered costs nothing: "
            f"{f.site}/scriptforge?mode=fix\n"
            f"To move a resource between ESX, QBCore and Qbox: {f.site}/scriptforge?mode=convert" + footer)
        return "How did your first script go?", body
    if kind == "inactive":
        parts = [f"You still have {_n(a.balance)} in your RPForge account."]
        plan = a.sub_fresh + a.sub_carry
        if plan:
            parts.append(f"{_n(plan)} {_verb(plan, 'is', 'are')} from your monthly plan and "
                         f"{_verb(plan, 'expires', 'expire')} on {day(a.sub_expires_at)}.")
        if a.trial:
            parts.append(f"{_n(a.trial, 'trial credit')} for the Standard model "
                         f"{_verb(a.trial, 'expires', 'expire')} on {day(a.trial_expires_at)}.")
        if a.pack:
            parts.append("Pack credits never expire.")
        body = (
            "Hi,\n\n" + " ".join(parts) + "\n\n"
            "With them you can describe a FiveM resource in ScriptForge and get its files, fix a script "
            "that shows an error on your server, or convert a resource between ESX, QBCore and Qbox. "
            "Planning a script is free.\n\n"
            f"ScriptForge: {f.site}/scriptforge" + footer)
        return f"You still have {a.balance} RPForge {_verb(a.balance, 'credit', 'credits')}", body
    raise ValueError(kind)


# ─── Claiming and sending ────────────────────────────────────────────────────

@dataclass
class Claim:
    row_id: int
    survey_id: Optional[int] = None
    survey_token: Optional[str] = None


def claim(db: Session, d: Due, now: datetime) -> Optional[Claim]:
    """Take the right to send `d` now: still due with the same key, nobody
    emailed in the last GAP, and its row (with first_script's survey row)
    committed before the send. None when not; when two passes race, the unique
    index lets one through."""
    if d not in _candidates(db, d.kind, now, user_id=d.user_id) or _recently_emailed(db, now, d.user_id):
        return None
    row = UserEmail(user_id=d.user_id, kind=d.kind, key=d.key, sent_at=now)
    db.add(row)
    survey, token = None, None
    if d.kind == "first_script":
        token, token_hash = feedback_store.new_survey_token()
        survey = ProductSurvey(user_id=d.user_id, token_hash=token_hash, sent_by=None, sent_at=now)
        db.add(survey)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    return Claim(row.id, survey.id if survey is not None else None, token)


def release(db: Session, c: Claim) -> None:
    """The send failed: delete the claim (and its survey) so a later pass tries again."""
    db.query(UserEmail).filter(UserEmail.id == c.row_id).delete(synchronize_session=False)
    if c.survey_id is not None:
        db.query(ProductSurvey).filter(ProductSurvey.id == c.survey_id).delete(synchronize_session=False)
    db.commit()


# send(to, subject, text, unsubscribe_url, one_click_url) -> delivered?
Sender = Callable[[str, str, str, str, str], Awaitable[bool]]


async def send_one(db: Session, d: Due, now: datetime, facts: leads.Facts, frontend: str, backend: str,
                   send: Sender) -> bool:
    """Claim, compose, send; release the claim if the send fails."""
    c = claim(db, d, now)
    if c is None:
        return False
    user = db.query(User).filter(User.id == d.user_id).one()
    links = links_for(user, frontend, backend)
    if c.survey_token:
        # Same link as email_sender.survey_link: the token in the query string, never the path.
        links["survey"] = f"{frontend}/feedback?t={c.survey_token}"
    subject, text = compose(d.kind, facts, account(db, user, now), links)
    try:
        ok = await send(user.email, subject, text, links["unsubscribe"], links["one_click"])
    except Exception:
        logger.exception("lifecycle email failed user=%s kind=%s", d.user_id, d.kind)
        ok = False
    if not ok:
        release(db, c)
        return False
    logger.info("lifecycle email sent user=%s kind=%s", d.user_id, d.kind)
    return True


async def run_due(db: Session, now: datetime, facts: leads.Facts, frontend: str, backend: str,
                  send: Sender, spacing: float = SEND_SPACING_SECONDS) -> int:
    """One pass of the job: every due email, each claimed on its own, `spacing` apart."""
    sent = 0
    for i, d in enumerate(due(db, now)):
        if i and spacing:
            await asyncio.sleep(spacing)
        if await send_one(db, d, now, facts, frontend, backend, send):
            sent += 1
    return sent
```

- [ ] **Step 5: Run the tests and the lead suite**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py && .venv/bin/python tests/test_leads.py`
Expected: all pass.

- [ ] **Step 6: Commit**

Run the `verify` skill first, then:

```bash
git add backend/lifecycle_emails.py backend/leads.py backend/main.py backend/tests/test_lifecycle_emails.py
git commit -F - <<'EOF'
feat(emails): the four account emails' copy, claimed before each send

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
```

---

### Task 4: The job, the unsubscribe endpoints, the Account switch API, Resend

**Files:**
- Modify: `backend/main.py` (`from models import (...)` ~line 25; `lifespan` ~line 137; after `_lead_email_loop` ~line 4222; after `lead_seen_pricing` ~line 4282; `admin_delete_user` ~line 5262)
- Modify: `backend/resend_contacts.py` (after `remove_contact` ~line 151; `_pending` ~line 153)
- Modify: `backend/tests/test_lifecycle_emails.py`

**Interfaces:**
- Consumes: `lifecycle_emails.enabled`, `run_due`, `user_for_token`, `opt_out`, `opt_in` (Tasks 1–3); `main._lead_facts`, `limit_lead_links`, `LeadTokenRequest`.
- Produces: `main._lifecycle_emails_once(now=None) -> int`, `main._lifecycle_email_loop()`; `POST /emails/unsubscribe` {token} → `{"ok": true}` / 400; `POST /emails/unsubscribe/one-click?t=` → same; `GET /user/email-preferences` → `{"account_emails": bool}`; `PATCH /user/email-preferences` {account_emails: bool} → same shape; `resend_contacts.unsubscribe_contact(email) -> bool`.

- [ ] **Step 1: Write the failing tests**

Add to `backend/tests/test_lifecycle_emails.py`:

```python
# ─── The job and the endpoints ────────────────────────────────────────────────

class EndpointTest(EmailBase):
    def setUp(self):
        super().setUp()
        self.client = TestClient(main.app)
        main.app.dependency_overrides[get_db] = lambda: self.db
        self.addCleanup(main.app.dependency_overrides.clear)
        for limiter in (rate_limit.lead_link_limiter, rate_limit.api_limiter):
            limiter.reset()
        self.resend = AsyncMock(return_value=True)
        p = patch.object(resend_contacts, "unsubscribe_contact", new=self.resend)
        p.start()
        self.addCleanup(p.stop)

    def test_the_link_stops_everything(self):
        uid = self.user()
        lead_id = self.lead("u@test.io", "subscribed")
        token = le.make_token(self.get(User, uid))
        r = self.client.post("/emails/unsubscribe", json={"token": token})
        self.assertEqual((r.status_code, r.json()), (200, {"ok": True}))
        self.assertIsNotNone(self.get(User, uid).email_opt_out_at)
        self.assertEqual(self.get(Lead, lead_id).status, "unsubscribed")
        self.resend.assert_awaited_once_with("u@test.io")
        self.assertEqual(self.client.post("/emails/unsubscribe", json={"token": token}).status_code, 200)

    def test_one_click_as_a_mail_client_sends_it(self):
        uid = self.user()
        token = le.make_token(self.get(User, uid))
        r = self.client.post(f"/emails/unsubscribe/one-click?t={token}", content=b"List-Unsubscribe=One-Click",
                             headers={"content-type": "application/x-www-form-urlencoded"})
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(self.get(User, uid).email_opt_out_at)

    def test_forged_links(self):
        uid = self.user()
        for path, kw in (("/emails/unsubscribe", {"json": {"token": f"{uid}.{'B' * 32}"}}),
                         (f"/emails/unsubscribe/one-click?t={uid}.{'B' * 32}", {})):
            self.assertEqual(self.client.post(path, **kw).status_code, 400)
        self.assertIsNone(self.get(User, uid).email_opt_out_at)
        self.resend.assert_not_awaited()

    def test_the_account_switch(self):
        uid = self.user()
        user = self.get(User, uid)
        main.app.dependency_overrides[main.get_current_user] = lambda: user
        self.assertEqual(self.client.get("/user/email-preferences").json(), {"account_emails": True})
        r = self.client.patch("/user/email-preferences", json={"account_emails": False})
        self.assertEqual((r.status_code, r.json()), (200, {"account_emails": False}))
        self.db.expire_all()
        self.assertEqual(self.client.get("/user/email-preferences").json(), {"account_emails": False})
        self.resend.assert_awaited_once_with("u@test.io")
        self.client.patch("/user/email-preferences", json={"account_emails": True})
        self.assertIsNone(self.get(User, uid).email_opt_out_at)
        self.assertEqual(self.resend.await_count, 1, "turning them on never resubscribes the Resend contact")

    def test_the_job_is_off_unless_enabled(self):
        self.user(credits=1)                                            # inactive
        self.db.close = lambda: None      # the job closes its session; keep the test's
        with patch("main.SessionLocal", return_value=self.db), \
                patch("email_sender.send_lead_email", side_effect=self.send):
            with patch.dict(os.environ, {"LIFECYCLE_EMAILS_ENABLED": ""}):
                self.assertEqual(asyncio.run(main._lifecycle_emails_once(T0)), 0)
            with patch.dict(os.environ, {"LIFECYCLE_EMAILS_ENABLED": "1"}):
                self.assertEqual(asyncio.run(main._lifecycle_emails_once(T0)), 1)
        self.assertEqual(self.sent[0]["subject"], "You still have 1 RPForge credit")

    def test_deleting_a_user_deletes_their_email_record(self):
        from admin_session import trust_admin_session
        admin = make_user(self.db, email="admin@test.io", is_admin=True)
        main.app.dependency_overrides[main.get_current_user] = lambda: admin
        trust_admin_session(main)
        uid = self.user()
        self.mailed(uid, "inactive", T0)
        r = self.client.delete(f"/admin/users/{uid}?reason=test")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.db.query(UserEmail).filter(UserEmail.user_id == uid).count(), 0)


class ResendUnsubscribeTest(unittest.TestCase):
    ON = {"RESEND_SYNC_CONTACTS": "1", "RESEND_API_KEY": "re_test"}

    def call(self, handler, env=ON):
        transport = httpx.MockTransport(handler)
        with patch.dict(os.environ, env), \
                patch.object(resend_contacts, "_client", lambda: httpx.AsyncClient(transport=transport)):
            return asyncio.run(resend_contacts.unsubscribe_contact("fan@test.io"))

    def test_marks_the_contact_unsubscribed(self):
        seen = []

        def handler(request):
            seen.append((request.method, request.url.path, json.loads(request.content)))
            return httpx.Response(200, json={"object": "contact", "id": "c1"})
        self.assertTrue(self.call(handler))
        self.assertEqual(seen, [("PATCH", "/contacts/fan@test.io", {"unsubscribed": True})])

    def test_no_such_contact_is_done_and_an_outage_is_not(self):
        self.assertTrue(self.call(lambda r: httpx.Response(404, json={"name": "not_found"})))
        self.assertFalse(self.call(lambda r: httpx.Response(503, json={"name": "down"})))

    def test_off_unless_the_sync_is_on(self):
        def handler(request):
            raise AssertionError("no request when the sync is off")
        self.assertFalse(self.call(handler, env={"RESEND_SYNC_CONTACTS": "", "RESEND_API_KEY": ""}))

    def test_the_sync_skips_opted_out_users(self):
        from sqlalchemy.orm import sessionmaker
        db, engine = make_session()
        try:
            make_user(db, email="keep@test.io", email_verified=True)
            make_user(db, email="stop@test.io", email_verified=True, email_opt_out_at=T0)
            pending = resend_contacts._pending(sessionmaker(bind=engine), 10)
            self.assertEqual([email for _, email in pending], ["keep@test.io"])
        finally:
            db.close()
            engine.dispose()
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py -k EndpointTest -k ResendUnsubscribeTest`
Expected: FAIL — 404/405 on `/emails/unsubscribe`, `AttributeError: ... 'unsubscribe_contact'`, `'_lifecycle_emails_once'`.

- [ ] **Step 3: Resend — mark a contact unsubscribed; never add an opted-out user**

In `backend/resend_contacts.py`, after `remove_contact`:

```python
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
```

In `_pending`, change the filter to:

```python
             .filter(User.email_verified.is_(True), User.resend_synced_at.is_(None),
                     # Someone who stopped our emails is never added as a subscribed contact.
                     User.email_opt_out_at.is_(None)))
```

- [ ] **Step 4: The job, the endpoints and the deletion in main.py**

Add `UserEmail` to the `from models import (...)` list.

In `lifespan`, after `lead_job = asyncio.create_task(_lead_email_loop())`:

```python
    # Automatic account emails (only with LIFECYCLE_EMAILS_ENABLED=1).
    account_job = asyncio.create_task(_lifecycle_email_loop())
```

and in its `finally:` after `lead_job.cancel()`: `account_job.cancel()`.

After `_lead_email_loop`:

```python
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
```

After `lead_seen_pricing`:

```python
# ─── Account emails (lifecycle_emails.py) ────────────────────────────────────

class AccountEmailsRequest(BaseModel):
    account_emails: bool


async def _stop_account_emails(db: Session, user_id: int) -> None:
    email = lifecycle_emails.opt_out(db, user_id, datetime.utcnow())
    if email:
        # The owner's broadcasts skip the contact too (a no-op unless the contact sync is on).
        await resend_contacts.unsubscribe_contact(email)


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
```

In `admin_delete_user`, right after the `db.query(ProductSurvey)...delete(...)` line:

```python
    # And the record of the automatic emails they were sent.
    db.query(UserEmail).filter(UserEmail.user_id == user_id).delete(synchronize_session=False)
```

- [ ] **Step 5: Run the tests and the suites this touches**

Run: `cd backend && for t in tests/test_lifecycle_emails.py tests/test_leads.py tests/test_resend_contacts.py tests/test_request_hardening.py tests/test_abuse_limits.py; do .venv/bin/python "$t" || echo "FAILED $t"; done`
Expected: no `FAILED` line.

- [ ] **Step 6: Commit**

Run the `verify` skill first, then:

```bash
git add backend/main.py backend/resend_contacts.py backend/tests/test_lifecycle_emails.py
git commit -F - <<'EOF'
feat(emails): the account-email job, its unsubscribe link and the Account switch API

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
```

---

### Task 5: The preview tool

**Files:**
- Create: `backend/tools/preview_lifecycle_emails.py`
- Modify: `backend/tests/test_lifecycle_emails.py`

**Interfaces:**
- Consumes: `due`, `account`, `compose`, `BATCH_LIMIT`; `main._lead_facts`.
- Produces: `preview(db, now, facts, limit=BATCH_LIMIT) -> list[str]` and a CLI (`--at ISO`, `--limit N`).

- [ ] **Step 1: Write the failing test**

Add to `backend/tests/test_lifecycle_emails.py`:

```python
class PreviewToolTest(EmailBase):
    def tool(self):
        path = Path(__file__).resolve().parents[1] / "tools" / "preview_lifecycle_emails.py"
        spec = importlib.util.spec_from_file_location("preview_lifecycle_emails", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_prints_the_due_emails_and_writes_nothing(self):
        a = self.user("a@test.io")
        self.script(a, T0 - 3 * D)                       # first_script
        self.user("d@test.io", credits=1)                # inactive
        out = self.tool().preview(self.db, T0, main._lead_facts())
        self.assertEqual(len(out), 2)
        self.assertIn("first_script", out[0])
        self.assertIn("Subject: How did your first script go?", out[0])
        self.assertIn(f"{FRONT}/feedback?t=…", out[0])
        self.assertIn("Subject: You still have 1 RPForge credit", out[1])
        self.assertEqual((self.db.query(UserEmail).count(), self.db.query(ProductSurvey).count()), (0, 0))
        self.assertEqual(self.sent, [])
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py -k PreviewToolTest`
Expected: ERROR `FileNotFoundError` (no such tool).

- [ ] **Step 3: Write the tool**

Create `backend/tools/preview_lifecycle_emails.py`:

```python
"""Print who is due which automatic account email right now, and each email,
without sending anything or writing to the database (lifecycle_emails.py).

EMAIL_DRY_RUN counts a send as done, so it can't be used to look at production
first. Run this where the app's environment is (the Render shell) before
setting LIFECYCLE_EMAILS_ENABLED=1:

    cd backend && python3 tools/preview_lifecycle_emails.py [--at 2026-11-01T09:00] [--limit 50]

Links are shown by their path only: no unsubscribe or survey token is printed.
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import lifecycle_emails  # noqa: E402
from models import User  # noqa: E402


def preview(db, now: datetime, facts, limit: int = lifecycle_emails.BATCH_LIMIT) -> "list[str]":
    """Each due email as text, in the order a pass would send them. Reads only."""
    links = {"unsubscribe": f"{facts.site}/email-updates?stop=…", "one_click": "…",
             "survey": f"{facts.site}/feedback?t=…"}
    out = []
    for d in lifecycle_emails.due(db, now, limit=limit):
        user = db.query(User).filter(User.id == d.user_id).one()
        subject, text = lifecycle_emails.compose(d.kind, facts, lifecycle_emails.account(db, user, now), links)
        out.append(f"=== user {d.user_id} <{user.email}> · {d.kind} · key {d.key}\nSubject: {subject}\n\n{text}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Preview the automatic account emails; sends nothing.")
    parser.add_argument("--at", help="as of this UTC time (ISO 8601), default now")
    parser.add_argument("--limit", type=int, default=lifecycle_emails.BATCH_LIMIT)
    args = parser.parse_args()
    import main as app                    # the server's own config (JWT_SECRET, prices, site URL)
    from models import SessionLocal
    now = datetime.fromisoformat(args.at) if args.at else datetime.utcnow()
    db = SessionLocal()
    try:
        emails = preview(db, now, app._lead_facts(), args.limit)
        print("\n\n".join(emails) if emails else f"Nobody is due an email at {now.isoformat()}.")
        print(f"\n{len(emails)} email(s) due. Nothing was sent or written.")
    finally:
        db.rollback()
        db.close()


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run the test, then the tool against a throwaway database**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py -k PreviewToolTest`
Expected: PASS.

Run: `cd backend && DATABASE_URL=sqlite:////private/tmp/claude-501/-Users-ediz-Desktop-rpforge/86b6f2ec-6b57-41c2-98f1-a766389e2c0f/scratchpad/preview.db .venv/bin/python -c "import main; main.create_tables()" && DATABASE_URL=sqlite:////private/tmp/claude-501/-Users-ediz-Desktop-rpforge/86b6f2ec-6b57-41c2-98f1-a766389e2c0f/scratchpad/preview.db .venv/bin/python tools/preview_lifecycle_emails.py`
Expected: `Nobody is due an email at …` and `0 email(s) due. Nothing was sent or written.`

- [ ] **Step 5: Commit**

Run the `verify` skill first, then:

```bash
git add backend/tools/preview_lifecycle_emails.py backend/tests/test_lifecycle_emails.py
git commit -F - <<'EOF'
feat(emails): preview who is due which account email, without sending

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
```

---

### Task 6: Frontend — the stop link and the Account switch

**Files:**
- Modify: `frontend-react/src/lib/leads.ts` (`emailLink`, ~line 47)
- Create: `frontend-react/src/lib/accountEmails.ts`, `frontend-react/src/lib/accountEmailsApi.ts`, `frontend-react/src/components/AccountEmails.tsx`
- Modify: `frontend-react/src/pages/EmailUpdates.tsx`, `frontend-react/src/pages/Dashboard.tsx` (imports ~line 12; after the `PairedServers` block ~line 202)
- Modify: `frontend-react/tests/leads.test.mjs`; Create: `frontend-react/tests/accountEmails.test.mjs`

**Interfaces:**
- Consumes: `POST /emails/unsubscribe`, `GET`/`PATCH /user/email-preferences` (Task 4); `GAP`, `INACTIVE_AFTER` text in `backend/lifecycle_emails.py`.
- Produces: `emailLink(...)` → `{ action: 'confirm' | 'unsubscribe' | 'stop'; token }`; `ACCOUNT_EMAILS_LABEL`, `ACCOUNT_EMAILS_HINT`; `stopAccountEmails(token)`, `getAccountEmails()`, `setAccountEmails(on)`; `<AccountEmails />` (section `#emails`).

- [ ] **Step 1: Write the failing tests**

In `frontend-react/tests/leads.test.mjs`, inside the test `'which email link the page was opened with, from the URL or the history entry'`, add:

```js
  assert.deepEqual(emailLink(new URLSearchParams('stop=4.ghi'), null), { action: 'stop', token: '4.ghi' });
  assert.deepEqual(emailLink(new URLSearchParams(''), { stop: '5.x' }), { action: 'stop', token: '5.x' });
```

Create `frontend-react/tests/accountEmails.test.mjs`:

```js
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { ACCOUNT_EMAILS_HINT, ACCOUNT_EMAILS_LABEL } from '../src/lib/accountEmails.ts';

const PY = readFileSync(new URL('../../backend/lifecycle_emails.py', import.meta.url), 'utf8');

test('the Account switch says what the server sends and how often', () => {
  assert.equal(ACCOUNT_EMAILS_LABEL, 'Emails about my account');
  assert.match(PY, /^GAP = timedelta\(hours=72\)$/m);
  assert.match(ACCOUNT_EMAILS_HINT, /Never more than one every 3 days\./);
  assert.match(PY, /^INACTIVE_AFTER = timedelta\(days=21\)$/m);
  assert.match(ACCOUNT_EMAILS_HINT, /after 3 weeks away/);
});
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `cd frontend-react && npm test 2>&1 | tail -20`
Expected: FAIL — `stop` returns `null` in leads.test.mjs; `Cannot find module '../src/lib/accountEmails.ts'`.

- [ ] **Step 3: The link parser, the copy and the API**

In `frontend-react/src/lib/leads.ts`, replace `emailLink` with:

```ts
/** /email-updates?confirm=…, ?unsubscribe=… (lead emails) or ?stop=… (account emails): which link this is. */
export function emailLink(params: URLSearchParams, state: unknown): { action: 'confirm' | 'unsubscribe' | 'stop'; token: string } | null {
  const fromState = state && typeof state === 'object' ? (state as Record<string, unknown>) : {};
  for (const action of ['confirm', 'unsubscribe', 'stop'] as const) {
    const token = params.get(action) || (typeof fromState[action] === 'string' ? fromState[action] as string : '');
    if (token) return { action, token };
  }
  return null;
}
```

Create `frontend-react/src/lib/accountEmails.ts`:

```ts
/** The Account page's switch for the automatic account emails (backend
 * lifecycle_emails.py). tests/accountEmails.test.mjs ties the numbers to it. */
export const ACCOUNT_EMAILS_LABEL = 'Emails about my account';
export const ACCOUNT_EMAILS_HINT =
  'When your monthly plan credits are about to expire, when you have used all your credits, a one-time question after your first script, and the credits you still have after 3 weeks away. Never more than one every 3 days.';
```

Create `frontend-react/src/lib/accountEmailsApi.ts`:

```ts
import { apiFetch } from './api';

/** The account emails' endpoints (backend main.py "Account emails"). */

export const stopAccountEmails = (token: string) =>
  apiFetch<{ ok: boolean }>('/emails/unsubscribe', { method: 'POST', body: JSON.stringify({ token }) });

export const getAccountEmails = () =>
  apiFetch<{ account_emails: boolean }>('/user/email-preferences');

export const setAccountEmails = (on: boolean) =>
  apiFetch<{ account_emails: boolean }>('/user/email-preferences', {
    method: 'PATCH',
    body: JSON.stringify({ account_emails: on }),
  });
```

- [ ] **Step 4: The /email-updates page handles `stop`**

In `frontend-react/src/pages/EmailUpdates.tsx`:

Add the import `import { stopAccountEmails } from '../lib/accountEmailsApi';`.

Replace `type View = 'working' | 'confirmed' | 'unsubscribed' | 'invalid' | 'error';` with:

```ts
type View = 'working' | 'confirmed' | 'unsubscribed' | 'stopped' | 'invalid' | 'error';
```

Replace the `const run = …;` statement with:

```ts
    const run = link.action === 'confirm'
      ? confirmLead(link.token).then(() => 'confirmed' as const)
      : link.action === 'stop'
        ? stopAccountEmails(link.token).then(() => 'stopped' as const)
        : unsubscribeLead(link.token).then(() => {
          try { forgetLeadKey(window.localStorage); } catch { /* blocked storage */ }
          return 'unsubscribed' as const;
        });
```

In the `text` record, after the `unsubscribed` entry:

```ts
    stopped: {
      title: 'You won’t get emails about your account',
      body: 'We’ve also stopped our email updates to this address. Emails about signing in, your password and your payments still arrive. You can turn these back on in your account.',
    },
```

Also update the doc comment's first line to: `/** /email-updates?confirm=… (the double opt-in link), ?unsubscribe=… (the link in every lead email) or ?stop=… (the link in every account email).`

- [ ] **Step 5: The Account switch**

Create `frontend-react/src/components/AccountEmails.tsx`:

```tsx
import { useEffect, useState } from 'react';
import { useToast } from '../lib/toast';
import { ACCOUNT_EMAILS_HINT, ACCOUNT_EMAILS_LABEL } from '../lib/accountEmails';
import { getAccountEmails, setAccountEmails } from '../lib/accountEmailsApi';

/** Account page: the switch for the automatic account emails. Off works like the
 * unsubscribe link in them; on clears only the account's own opt-out. */
export default function AccountEmails() {
  const { show } = useToast();
  const [on, setOn] = useState<boolean | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let live = true;
    getAccountEmails()
      .then((r) => { if (live) setOn(r.account_emails); })
      .catch(() => { if (live) setOn(null); });
    return () => { live = false; };
  }, []);

  async function toggle() {
    if (on === null || saving) return;
    setSaving(true);
    try {
      const r = await setAccountEmails(!on);
      setOn(r.account_emails);
    } catch {
      show('Couldn’t save your email setting. Try again.', 'error');
    } finally {
      setSaving(false);
    }
  }

  return (
    <section id="emails" className="card scroll-mt-24 flex items-start justify-between gap-4">
      <div className="min-w-0">
        <div className="field-label">{ACCOUNT_EMAILS_LABEL}</div>
        <p className="mt-1 text-sm text-subtle">{ACCOUNT_EMAILS_HINT}</p>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={on === true}
        aria-label={ACCOUNT_EMAILS_LABEL}
        className="switch mt-1"
        disabled={on === null || saving}
        onClick={toggle}
      />
    </section>
  );
}
```

In `frontend-react/src/pages/Dashboard.tsx`, add `import AccountEmails from '../components/AccountEmails';` after the `SubscriptionCard` import, and after the `<PairedServers />` wrapper:

```tsx
      <div className="mt-4">
        <AccountEmails />
      </div>
```

- [ ] **Step 6: Run the tests and the build**

Run: `cd frontend-react && npm test 2>&1 | tail -8 && npm run build 2>&1 | tail -5`
Expected: `# fail 0`, and the build finishes without TypeScript errors.

- [ ] **Step 7: Commit**

Run the `verify` skill first, then:

```bash
git add frontend-react/src/lib/leads.ts frontend-react/src/lib/accountEmails.ts frontend-react/src/lib/accountEmailsApi.ts frontend-react/src/components/AccountEmails.tsx frontend-react/src/pages/EmailUpdates.tsx frontend-react/src/pages/Dashboard.tsx frontend-react/tests/leads.test.mjs frontend-react/tests/accountEmails.test.mjs
git commit -F - <<'EOF'
feat(web): the account emails' stop link and the Account switch

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
```

---

### Task 7: Privacy Policy

**Files:**
- Modify: `frontend-react/src/pages/Legal.tsx` (privacy `version` line 44; sections at lines 52–54)
- Modify: `backend/tests/test_lifecycle_emails.py`

**Interfaces:**
- Consumes: the constants from Task 1; `test_leads.legal_section(heading)`.

- [ ] **Step 1: Write the failing test**

Add to `backend/tests/test_lifecycle_emails.py`:

```python
# ─── The Privacy Policy ───────────────────────────────────────────────────────

class PolicyCopyTest(unittest.TestCase):
    def test_privacy_policy_describes_the_account_emails_as_coded(self):
        from test_leads import legal_section
        text = legal_section("Emails about your account")
        self.assertTrue(text, "the Privacy Policy has an Emails about your account section")
        self.assertEqual(le.FIRST_SCRIPT_AFTER, timedelta(days=2))
        self.assertIn("two days after your first script", text)
        self.assertEqual(le.CREDITS_OUT_AFTER, timedelta(days=1))
        self.assertIn("a day after you have used all the credits you bought", text)
        self.assertEqual(le.PLAN_WARN_BEFORE, timedelta(days=3))
        self.assertIn("three days before the credits from your monthly plan expire", text)
        self.assertEqual((le.INACTIVE_AFTER, le.INACTIVE_REPEAT), (timedelta(days=21), timedelta(days=60)))
        self.assertIn("after 21 days without using RPForge", text)
        self.assertIn("at most once every 60 days", text)
        self.assertEqual(le.GAP, timedelta(hours=72))
        self.assertIn("more than one of these every 72 hours", text)
        for phrase in ("unsubscribe link", "turn them off and on again in your account",
                       "also stops our email updates", "Closing your account deletes"):
            self.assertIn(phrase, text)
        self.assertIn("Emails about your own account", legal_section("Purposes and legal bases"))
        self.assertIn("marks the contact unsubscribed", legal_section("Providers and sharing"))
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py -k PolicyCopyTest`
Expected: FAIL "the Privacy Policy has an Emails about your account section".

- [ ] **Step 3: Edit the Privacy Policy**

In `frontend-react/src/pages/Legal.tsx`, under `privacy:`:

1. `title: 'Privacy Policy', version: '2026-10-18',` → `title: 'Privacy Policy', version: '2026-10-25',`
2. Right after the `['Email updates', …],` line, add (one line, no apostrophes, so `legal_section` reads it whole):

```ts
      ['Emails about your account', 'Once your email address is verified, we may send you a few automatic emails about your own account: two days after your first script, a one-time question about how it went, with a link to our feedback form; a day after you have used all the credits you bought, our current prices, unless you have a monthly plan that renews; three days before the credits from your monthly plan expire, how many are left and how many carry over; and after 21 days without using RPForge, how many credits you still have, only if you have some and at most once every 60 days. We never send more than one of these every 72 hours, counting our email updates to the same address, and none to admins or to addresses that are not verified. To decide which one is due we use your credit balance, your purchases and monthly plan, when you made scripts and when you last opened the site while signed in, and we record which of these emails we sent you and when. Every one has an unsubscribe link, mail apps can unsubscribe you with one click, and you can turn them off and on again in your account. Unsubscribing also stops our email updates to that address and our announcements sent to it through our email provider. Emails about signing in, your password and your payments are not affected. Closing your account deletes the record of these emails. They are sent through our email provider (Resend or SendGrid).'],
```

3. In `['Purposes and legal bases', …]`, after `…you can object at any time and we will delete it.` (before `'],`), append: ` Emails about your own account (your first script, your credits and your monthly plan) are sent on the basis of our legitimate interest in telling customers about their own credits, plan and scripts; you can object at any time with the unsubscribe link in each of them or in your account.`
4. In `['Providers and sharing', …]`, replace `every such email has an unsubscribe link, and deleting your account deletes the contact.` with `every such email has an unsubscribe link, unsubscribing from our account emails marks the contact unsubscribed too, and deleting your account deletes the contact.`

Then check nothing else pins the old wording or version: `grep -rn "every such email has an unsubscribe link, and deleting\|version: '2026-10-18'" backend/tests frontend-react/tests` — expected: no hits (fix any test that does, so it checks the new text).

- [ ] **Step 4: Run the policy tests (backend and frontend)**

Run: `cd backend && .venv/bin/python tests/test_lifecycle_emails.py -k PolicyCopyTest && .venv/bin/python tests/test_leads.py -k PolicyCopyTest && .venv/bin/python tests/test_fix_input.py -k PrivacyPolicyTest && .venv/bin/python tests/test_image_upload.py -k PrivacyPolicyTest && cd ../frontend-react && npm test 2>&1 | tail -4`
Expected: all pass, `# fail 0`.

- [ ] **Step 5: Commit**

Run the `verify` skill first, then:

```bash
git add frontend-react/src/pages/Legal.tsx backend/tests/test_lifecycle_emails.py
git commit -F - <<'EOF'
docs(privacy): the automatic emails about your account, as the code sends them

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
```

---

### Task 8: Docs, the full suites and the owner's walkthrough

**Files:**
- Modify: `CLAUDE.md`, `backend/.env.example`

- [ ] **Step 1: CLAUDE.md**

In the Backend architecture list, right after the `- **Email leads** (2026-10-18, …)` bullet, add:

```markdown
- **Account emails** (2026-10-25, `lifecycle_emails.py`; spec `docs/superpowers/specs/2026-10-25-lifecycle-emails-design.md`). Automatic plain-text emails to verified, non-admin users who haven't opted out (`users.email_opt_out_at`), only with `LIFECYCLE_EMAILS_ENABLED=1`: `plan_expiring` (3 days to 12 h before `sub_expires_at` while plan credits are left, none while a payment has failed; what carries over is `subscriptions.carry_over`'s figure), `credits_out` (a paying customer at balance 0, 1–14 days after the charge that emptied it, no plan that renews; prices from pricing.py and, while the launch promo runs, its last day), `first_script` (2–14 days after the first usable script: the one-time survey — a `product_surveys` row with `sent_by` NULL, so the admin's manual send never repeats it — plus Fix and Convert), `inactive` (21 days without a generation, a signed-in visit or signup, while credits are left; 60 days apart, once per stretch). Each is a `user_emails` row (unique user, kind, key) committed before the send and deleted if it fails; `due` keeps each kind from repeating by the time of its last one; ≤ 1 per user per 72 h counting lead emails to the address; ≤ 50 per 10-min pass, 0.5 s apart (`main._lifecycle_email_loop`). Unsubscribe: an HMAC token (`leads.sign`, never expires) → `/email-updates?stop=` (`POST /emails/unsubscribe`) or the RFC 8058 `POST /emails/unsubscribe/one-click`; opting out also unsubscribes the address's lead and marks the Resend contact unsubscribed (`resend_contacts.unsubscribe_contact`; the contact sync skips opted-out users), and a lead's unsubscribe opts the account out. Account's switch (`components/AccountEmails.tsx`, `GET`/`PATCH /user/email-preferences`) turns them back on without touching the lead or Resend. `EMAIL_DRY_RUN` counts a send as done, so look at production with `backend/tools/preview_lifecycle_emails.py [--at ISO]` (who is due what, the full text, writes nothing). The Privacy Policy's "Emails about your account" section is tied to the constants (`test_lifecycle_emails.PolicyCopyTest`).
```

In the Tests list, after the `test_leads.py (…)` entry, add: `` `test_lifecycle_emails.py` (account emails: each kind's window edges and recipients, once per key incl. four passes racing on a file SQLite, the 72 h gap with lead emails, a failed or raising send given back, the copy from pricing.py incl. the launch prices' last day and the renewal's carry-over, unsubscribe by link/one-click/Account switch both ways with leads and the Resend contact, the job off unless enabled, user deletion, the preview tool writes nothing, the Privacy Policy tied to the constants), ``

In the frontend `npm test` sentence, replace ``and the email form's consent text, unticked box, lead key storage and `/email-updates` links (`src/lib/leads.ts`, `tests/leads.test.mjs`))`` with ``the email form's consent text, unticked box, lead key storage and `/email-updates` links incl. the account emails' `stop` (`src/lib/leads.ts`, `tests/leads.test.mjs`) and the Account email switch's copy against `lifecycle_emails.py` (`src/lib/accountEmails.ts`, `tests/accountEmails.test.mjs`))``.

In the Config section, after the "Subscriptions and leads (2026-10-18; …)" paragraph, add: `Account emails (2026-10-25): \`LIFECYCLE_EMAILS_ENABLED\` (off unless 1; preview first with \`backend/tools/preview_lifecycle_emails.py\`).`

- [ ] **Step 2: .env.example**

In `backend/.env.example`, after the lead emails' `# EMAIL_DRY_RUN=1` line (~line 63), add (commented, like the lead switch):

```bash
# Automatic emails to registered users (lifecycle_emails.py): monthly credits
# about to expire, credits used up, a question after the first script, unused
# credits after 21 days away. Off unless 1. EMAIL_DRY_RUN would count them as
# sent, so preview production first: python3 tools/preview_lifecycle_emails.py
# LIFECYCLE_EMAILS_ENABLED=1
```

- [ ] **Step 3: Run every suite**

Run:

```bash
cd backend && export JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))") \
  && for t in tests/test_*.py; do .venv/bin/python "$t" > /dev/null 2>&1 || echo "FAILED $t"; done; echo done
cd ../frontend-react && npm test 2>&1 | tail -4 && npm run build 2>&1 | tail -3
cd .. && python3 tools/check_claims.py
```

Expected: only `done` (no `FAILED` line), `# fail 0`, a finished build, check_claims OK. Re-run any failing suite on its own with output to see why, and fix it before going on.

- [ ] **Step 4: Commit the docs**

```bash
git add CLAUDE.md backend/.env.example
git commit -F - <<'EOF'
docs: CLAUDE.md and .env.example describe the account emails

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
```

- [ ] **Step 5: Show the owner the changes, one tab each (before any PR)**

Per the owner's rule: run the stack locally and open one Chrome tab per change, scrolled to it, with a green outline and a short Bulgarian label injected by JS (never in the code).

1. Backend on the fake AI server with a throwaway DB (scratchpad `demo.db`) on port 8010, frontend `VITE_API_URL=http://localhost:8010 npx vite --port 5173`.
2. Register a user through the API, verify it and give it credits with `sqlite3`.
3. Tab 1: `http://localhost:5173/dashboard#emails` — the "Emails about my account" switch (label "Ново: автоматични имейли — вкл./изкл."). Toggle it off and on.
4. Tab 2: `http://localhost:5173/email-updates?stop=<token>` with a token from `.venv/bin/python -c "import lifecycle_emails as le; from models import SessionLocal, User; db = SessionLocal(); print(le.make_token(db.query(User).first()))"` (same `DATABASE_URL` and `JWT_SECRET` as the server) — the "You won't get emails about your account" page.
5. Tab 3: `http://localhost:5173/privacy`, scrolled to "Emails about your account".
6. Paste the output of `tools/preview_lifecycle_emails.py --at <a time when the demo user is due>` into the chat, so the owner reads the actual email text.
7. Check the Account page at 375 px wide (headless) — no horizontal scroll.

Then stop: no push and no PR until the owner says so.
