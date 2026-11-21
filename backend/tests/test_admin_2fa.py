"""Tests for admin two-factor authentication, admin sessions, re-auth before
money actions, and the admin audit log (2026-10-06).

Covers:
  - admin_security: TOTP against the RFC 6238 vectors, the ±1 step window,
    replay protection, backup codes (one use each), the secret encrypted at
    rest, session idle/absolute expiry, the re-auth window
  - every /admin route needs a 2FA admin session bound to the same user
  - enrolment: password first, then a code; backup codes shown once; a burst
    of password guesses sent at once gets no more tries than one at a time
  - unlocking: wrong codes counted, lockout after repeated failures (even for
    the right code), a code can't be replayed, a backup code works once
  - sessions expire when idle and after the absolute limit; logout ends them
  - re-auth: credit grants, trial grants, admin rights, user deletion and
    2FA reset need a fresh code within the re-auth window
  - audit log: who, what, when and IP for every admin action and 2FA event
  - CORS lets the browser send the X-Admin-Session header
  - tools/admin_2fa_reset.py clears a lost authenticator

Run directly:  python3 tests/test_admin_2fa.py
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import admin_security as sec
from auth import create_access_token, hash_password
from models import Base, User, AdminAction, AdminMfa, AdminSession, get_db
import rate_limit
import main

# RFC 6238 appendix B: the SHA-1 seed is the ASCII string "12345678901234567890".
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()
RFC_VECTORS = {  # unix time → the last 6 digits of the 8-digit RFC value
    59: "287082", 1111111109: "081804", 1111111111: "050471",
    1234567890: "005924", 2000000000: "279037", 20000000000: "353130",
}


class TotpTest(unittest.TestCase):
    def test_rfc6238_vectors(self):
        for t, code in RFC_VECTORS.items():
            self.assertEqual(sec.totp_at(RFC_SECRET, t // 30), code, t)

    def test_accepts_the_neighbouring_steps_only(self):
        step = 1234567890 // 30
        now = 1234567890
        for d in (-1, 0, 1):
            self.assertEqual(sec.verify_totp(RFC_SECRET, sec.totp_at(RFC_SECRET, step + d), now, None), step + d)
        for d in (-3, -2, 2, 3):
            self.assertIsNone(sec.verify_totp(RFC_SECRET, sec.totp_at(RFC_SECRET, step + d), now, None))

    def test_digits_that_are_not_ascii_are_a_wrong_code_not_a_crash(self):
        # '²'.isdigit() is true, and hmac.compare_digest refuses a non-ASCII string.
        for code in ("²²²²²²", "١٢٣٤٥٦", "１２３４５６", "12345²"):
            self.assertIsNone(sec.verify_totp(RFC_SECRET, code, 1234567890, None), code)

    def test_a_used_step_cannot_be_replayed(self):
        now = 1234567890
        step = now // 30
        code = sec.totp_at(RFC_SECRET, step)
        self.assertIsNone(sec.verify_totp(RFC_SECRET, code, now, last_step=step))
        # An older code inside the window is refused too once a newer one was used.
        self.assertIsNone(sec.verify_totp(RFC_SECRET, sec.totp_at(RFC_SECRET, step - 1), now, last_step=step))

    def test_garbage_codes(self):
        for bad in ("", "12345", "1234567", "abcdef", None):
            self.assertIsNone(sec.verify_totp(RFC_SECRET, bad, 1234567890, None))

    def test_spaces_in_a_typed_code_are_fine(self):
        code = sec.totp_at(RFC_SECRET, 1234567890 // 30)
        self.assertIsNotNone(sec.verify_totp(RFC_SECRET, f"{code[:3]} {code[3:]}", 1234567890, None))

    def test_new_secrets_are_random_base32_of_160_bits(self):
        a, b = sec.new_totp_secret(), sec.new_totp_secret()
        self.assertNotEqual(a, b)
        self.assertEqual(len(base64.b32decode(a)), 20)

    def test_otpauth_uri_names_the_issuer_and_account(self):
        uri = sec.otpauth_uri("ABCDEF", "owner@rpforge.co")
        self.assertTrue(uri.startswith("otpauth://totp/RP%20Forge:owner%40rpforge.co?"))
        self.assertIn("secret=ABCDEF", uri)
        self.assertIn("issuer=RP%20Forge", uri)


class SecretAtRestTest(unittest.TestCase):
    def test_round_trip_and_not_plaintext(self):
        secret = sec.new_totp_secret()
        stored = sec.encrypt_secret(secret)
        self.assertNotIn(secret, stored)
        self.assertEqual(sec.decrypt_secret(stored), secret)

    def test_unreadable_secret_is_none(self):
        self.assertIsNone(sec.decrypt_secret("not-a-fernet-token"))

    def test_any_long_random_admin_mfa_key_works_and_is_its_own_key(self):
        secret = sec.new_totp_secret()
        with mock.patch.dict(os.environ, {"ADMIN_MFA_KEY": "Kq3v" * 10}):   # e.g. Render's generateValue
            stored = sec.encrypt_secret(secret)
            self.assertEqual(sec.decrypt_secret(stored), secret)
        with mock.patch.dict(os.environ, {"ADMIN_MFA_KEY": "Zt9w" * 10}):
            self.assertIsNone(sec.decrypt_secret(stored))                   # another key can't read it
        self.assertIsNone(sec.decrypt_secret(stored))                       # nor the JWT_SECRET-derived one

    def test_short_admin_mfa_key_is_refused(self):
        with mock.patch.dict(os.environ, {"ADMIN_MFA_KEY": "too-short"}):
            with self.assertRaises(RuntimeError):
                sec.encrypt_secret(sec.new_totp_secret())


class BackupCodeTest(unittest.TestCase):
    def test_each_code_works_once(self):
        codes, hashes = sec.new_backup_codes()
        self.assertEqual(len(codes), 10)
        self.assertEqual(len(set(codes)), 10)
        left = sec.use_backup_code(hashes, codes[3].upper())   # any case, dash optional
        self.assertIsNotNone(left)
        self.assertEqual(len(left), 9)
        self.assertIsNone(sec.use_backup_code(left, codes[3]))
        self.assertIsNone(sec.use_backup_code(hashes, "0000-00000"))

    def test_stored_hashes_are_not_the_codes(self):
        codes, hashes = sec.new_backup_codes()
        joined = json.dumps(hashes)
        for c in codes:
            self.assertNotIn(c.replace("-", ""), joined)


class SessionClockTest(unittest.TestCase):
    t0 = datetime(2026, 10, 6, 12, 0, 0)

    def test_active_session_is_ok(self):
        self.assertEqual(sec.session_state(self.t0, self.t0, self.t0 + timedelta(minutes=14)), "ok")

    def test_idle_session_expires(self):
        last = self.t0 + timedelta(minutes=10)
        self.assertEqual(sec.session_state(self.t0, last, last + timedelta(minutes=sec.IDLE_MINUTES, seconds=1)), "idle")

    def test_absolute_limit_even_when_active(self):
        now = self.t0 + timedelta(hours=sec.MAX_HOURS, seconds=1)
        self.assertEqual(sec.session_state(self.t0, now - timedelta(minutes=1), now), "expired")

    def test_reauth_window(self):
        self.assertTrue(sec.reauth_fresh(self.t0, self.t0 + timedelta(minutes=sec.REAUTH_MINUTES) - timedelta(seconds=1)))
        self.assertFalse(sec.reauth_fresh(self.t0, self.t0 + timedelta(minutes=sec.REAUTH_MINUTES, seconds=1)))
        self.assertFalse(sec.reauth_fresh(None, self.t0))


# ─── Endpoints ────────────────────────────────────────────────────────────────

PASSWORD = "admin-pass-1"


class AdminTwoFactorTestCase(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine)
        self.db = self.Session()
        self.admin = self._user("owner@rpforge.co", is_admin=True)
        self.admin2 = self._user("second@rpforge.co", is_admin=True)
        self.user = self._user("player@gmail.com")

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()
        main.app.dependency_overrides[get_db] = override_db
        self.client = TestClient(main.app)
        self.now = 1_800_000_000          # a fixed clock the tests move by hand
        self._real_clock = sec.unix_now
        sec.unix_now = lambda: self.now
        rate_limit.admin_2fa_limiter.reset()

    def tearDown(self):
        sec.unix_now = self._real_clock
        main.app.dependency_overrides.clear()
        self.db.close()

    def _user(self, email, is_admin=False):
        u = User(email=email, password_hash=hash_password(PASSWORD), credits=0, email_verified=True, is_admin=is_admin)
        self.db.add(u)
        self.db.commit()
        self.db.refresh(u)
        return u

    def auth(self, user, admin_token=None):
        h = {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}
        if admin_token:
            h["X-Admin-Session"] = admin_token
        return h

    def code(self, secret, offset_steps=0):
        return sec.totp_at(secret, self.now // 30 + offset_steps)

    def enroll(self, user=None):
        """Set up 2FA for `user`; returns (secret, admin_token, backup_codes)."""
        user = user or self.admin
        r = self.client.post("/admin/2fa/setup", json={"password": PASSWORD}, headers=self.auth(user))
        self.assertEqual(r.status_code, 200, r.text)
        secret = r.json()["secret"]
        r = self.client.post("/admin/2fa/confirm", json={"code": self.code(secret)}, headers=self.auth(user))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        return secret, body["admin_token"], body["backup_codes"]

    def advance(self, seconds):
        self.now += seconds

    def actions(self, action=None):
        db = self.Session()
        try:
            q = db.query(AdminAction)
            if action:
                q = q.filter(AdminAction.action == action)
            return q.order_by(AdminAction.id).all()
        finally:
            db.close()


class GateTest(AdminTwoFactorTestCase):
    def test_admin_routes_need_a_2fa_session(self):
        r = self.client.get("/admin/overview", headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"]["error"], "admin_2fa_required")

    def test_non_admin_still_forbidden(self):
        self.assertEqual(self.client.get("/admin/overview", headers=self.auth(self.user)).status_code, 403)
        self.assertEqual(self.client.post("/admin/2fa/setup", json={"password": PASSWORD},
                                          headers=self.auth(self.user)).status_code, 403)

    def test_enrolled_session_opens_admin_routes(self):
        _, token, _ = self.enroll()
        self.assertEqual(self.client.get("/admin/overview", headers=self.auth(self.admin, token)).status_code, 200)

    def test_a_session_belongs_to_one_admin(self):
        _, token, _ = self.enroll(self.admin)
        r = self.client.get("/admin/overview", headers=self.auth(self.admin2, token))
        self.assertEqual(r.status_code, 401)

    def test_made_up_token_refused(self):
        self.enroll()
        r = self.client.get("/admin/overview", headers=self.auth(self.admin, "x" * 43))
        self.assertEqual(r.status_code, 401)

    def test_cors_allows_the_admin_session_header(self):
        r = self.client.options("/admin/overview", headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,x-admin-session",
        })
        self.assertEqual(r.status_code, 200)
        self.assertIn("x-admin-session", r.headers.get("access-control-allow-headers", "").lower())


class EnrolmentTest(AdminTwoFactorTestCase):
    def test_setup_needs_the_account_password(self):
        r = self.client.post("/admin/2fa/setup", json={"password": "wrong-pass-1"}, headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(len(self.actions("2fa_password_failed")), 1)

    def test_setup_returns_a_qr_and_the_secret_is_stored_encrypted(self):
        r = self.client.post("/admin/2fa/setup", json={"password": PASSWORD}, headers=self.auth(self.admin))
        body = r.json()
        self.assertTrue(body["otpauth_uri"].startswith("otpauth://totp/"))
        self.assertTrue(body["qr_svg"].startswith("data:image/svg+xml;base64,"))
        row = self.db.query(AdminMfa).filter_by(user_id=self.admin.id).one()
        self.assertNotIn(body["secret"], row.secret_enc)
        self.assertIsNone(row.confirmed_at)

    def test_confirm_with_a_wrong_code_does_not_enrol(self):
        self.client.post("/admin/2fa/setup", json={"password": PASSWORD}, headers=self.auth(self.admin))
        r = self.client.post("/admin/2fa/confirm", json={"code": "000000"}, headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(self.client.get("/admin/2fa/status", headers=self.auth(self.admin)).json()["enrolled"], False)

    def test_confirm_gives_ten_backup_codes_once(self):
        _, token, codes = self.enroll()
        self.assertEqual(len(codes), 10)
        status = self.client.get("/admin/2fa/status", headers=self.auth(self.admin, token)).json()
        self.assertTrue(status["enrolled"])
        self.assertEqual(status["backup_codes_left"], 10)
        self.assertNotIn("backup_codes", status)

    def test_enrolled_admin_cannot_set_up_again(self):
        self.enroll()
        r = self.client.post("/admin/2fa/setup", json={"password": PASSWORD}, headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 409)


class ParallelSetupPasswordTest(AdminTwoFactorTestCase):
    """Setup's password check is slow (bcrypt off-thread): a burst of guesses
    sent with a stolen login token gets no more tries than one at a time. One
    event loop like the single uvicorn worker; a file database like production."""

    def setUp(self):
        super().setUp()
        self.db.close()
        self.dir = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{self.dir.name}/setup.db",
                                    connect_args={"check_same_thread": False, "timeout": 30})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.admin = self._user("owner@rpforge.co", is_admin=True)

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()
        main.app.dependency_overrides[get_db] = override_db
        real_verify = main.verify_password

        def slow_verify(plain, hashed):
            time.sleep(0.3)  # a busy server's bcrypt: the rest of the burst arrives meanwhile
            return real_verify(plain, hashed)
        self.slow = mock.patch.object(main, "verify_password", slow_verify)
        self.slow.start()

    def tearDown(self):
        self.slow.stop()
        super().tearDown()
        self.engine.dispose()
        self.dir.cleanup()

    def test_a_burst_of_wrong_passwords_gets_five_guesses(self):
        headers = self.auth(self.admin)

        async def send_all():
            transport = httpx.ASGITransport(app=main.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await asyncio.gather(*(
                    client.post("/admin/2fa/setup", json={"password": "wrong-pass-1"}, headers=headers)
                    for _ in range(8)))
        codes = sorted(r.status_code for r in asyncio.run(send_all()))
        self.assertEqual(codes, [401] * 5 + [429] * 3)
        self.assertEqual(len(self.actions("2fa_password_failed")), 5)


class UnlockTest(AdminTwoFactorTestCase):
    def test_code_unlocks(self):
        secret, _, _ = self.enroll()
        self.advance(60)
        r = self.client.post("/admin/2fa/verify", json={"code": self.code(secret)}, headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 200)
        token = r.json()["admin_token"]
        self.assertEqual(self.client.get("/admin/overview", headers=self.auth(self.admin, token)).status_code, 200)

    def test_same_code_cannot_be_used_twice(self):
        secret, _, _ = self.enroll()
        self.advance(60)
        code = self.code(secret)
        self.assertEqual(self.client.post("/admin/2fa/verify", json={"code": code}, headers=self.auth(self.admin)).status_code, 200)
        self.assertEqual(self.client.post("/admin/2fa/verify", json={"code": code}, headers=self.auth(self.admin)).status_code, 401)

    def test_lockout_after_repeated_wrong_codes_blocks_the_right_one(self):
        secret, _, _ = self.enroll()
        self.advance(60)
        for _ in range(sec.MAX_FAILURES):
            self.assertEqual(self.client.post("/admin/2fa/verify", json={"code": "000000"},
                                              headers=self.auth(self.admin)).status_code, 401)
        r = self.client.post("/admin/2fa/verify", json={"code": self.code(secret)}, headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"]["error"], "locked")
        self.assertIn("retry-after", r.headers)
        self.assertEqual(len(self.actions("2fa_failed")), sec.MAX_FAILURES)
        # The lock lifts once the window has passed.
        self.advance(sec.LOCK_MINUTES * 60 + 31)
        r = self.client.post("/admin/2fa/verify", json={"code": self.code(secret)}, headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 200)

    def test_backup_code_works_once(self):
        _, _, codes = self.enroll()
        r = self.client.post("/admin/2fa/verify", json={"backup_code": codes[0]}, headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 200)
        r = self.client.post("/admin/2fa/verify", json={"backup_code": codes[0]}, headers=self.auth(self.admin))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(len(self.actions("2fa_backup_code_used")), 1)

    def test_one_admins_code_does_not_unlock_another(self):
        secret, _, _ = self.enroll(self.admin)
        self.enroll(self.admin2)
        self.advance(60)
        r = self.client.post("/admin/2fa/verify", json={"code": self.code(secret)}, headers=self.auth(self.admin2))
        self.assertEqual(r.status_code, 401)


class SessionTimeoutTest(AdminTwoFactorTestCase):
    def test_idle_session_expires(self):
        _, token, _ = self.enroll()
        self.advance(sec.IDLE_MINUTES * 60 + 1)
        r = self.client.get("/admin/overview", headers=self.auth(self.admin, token))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"]["error"], "admin_session_expired")
        self.assertEqual(self.db.query(AdminSession).count(), 0)

    def test_activity_keeps_it_alive_until_the_absolute_limit(self):
        _, token, _ = self.enroll()
        for _ in range(int(sec.MAX_HOURS * 60 // 10)):
            self.advance(10 * 60)
            r = self.client.get("/admin/2fa/status", headers=self.auth(self.admin, token))
            if r.json()["session"] is None:
                break
            self.assertEqual(self.client.get("/admin/users", headers=self.auth(self.admin, token)).status_code, 200)
        self.advance(10 * 60)
        self.assertEqual(self.client.get("/admin/users", headers=self.auth(self.admin, token)).status_code, 401)

    def test_logout_ends_the_session(self):
        _, token, _ = self.enroll()
        self.assertEqual(self.client.post("/admin/2fa/logout", headers=self.auth(self.admin, token)).status_code, 200)
        self.assertEqual(self.client.get("/admin/users", headers=self.auth(self.admin, token)).status_code, 401)


class ReauthTest(AdminTwoFactorTestCase):
    def setUp(self):
        super().setUp()
        self.secret, self.token, _ = self.enroll()
        # Enrolling counts as a fresh 2FA check; let that window pass first.
        self.advance(sec.REAUTH_MINUTES * 60 + 1)
        self.client.get("/admin/users", headers=self.h())   # keep the session alive

    def h(self):
        return self.auth(self.admin, self.token)

    def reauth(self):
        r = self.client.post("/admin/2fa/reauth", json={"code": self.code(self.secret)}, headers=self.h())
        self.assertEqual(r.status_code, 200, r.text)

    def test_credit_grant_needs_a_fresh_code(self):
        url, body = f"/admin/users/{self.user.id}/adjust-credits", {"delta": 5, "reason": "refund for #12"}
        r = self.client.post(url, json=body, headers=self.h())
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"]["error"], "reauth_required")
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 0)
        self.reauth()
        self.assertEqual(self.client.post(url, json=body, headers=self.h()).status_code, 200)

    def test_window_closes_again(self):
        self.reauth()
        self.advance(sec.REAUTH_MINUTES * 60 + 1)
        self.client.get("/admin/users", headers=self.h())
        r = self.client.post(f"/admin/users/{self.user.id}/adjust-credits", json={"delta": 1, "reason": "test"},
                             headers=self.h())
        self.assertEqual(r.status_code, 401)

    def test_every_sensitive_action_asks(self):
        calls = [
            ("post", "/admin/grant-trial", {"email": self.user.email}),
            ("post", "/admin/toggle-admin", {"user_id": self.user.id}),
            ("delete", f"/admin/users/{self.user.id}", None),
            ("post", "/admin/2fa/reset", {"user_id": self.admin2.id}),
        ]
        for method, url, body in calls:
            kw = {"headers": self.h()}
            if body is not None:
                kw["json"] = body
            r = getattr(self.client, method)(url, **kw)
            self.assertEqual(r.status_code, 401, url)
            self.assertEqual(r.json()["detail"]["error"], "reauth_required", url)

    def test_wrong_reauth_code_is_logged_and_counted(self):
        r = self.client.post("/admin/2fa/reauth", json={"code": "000000"}, headers=self.h())
        self.assertEqual(r.status_code, 401)
        self.assertEqual(len(self.actions("reauth_failed")), 1)


class AuditTest(AdminTwoFactorTestCase):
    def test_actions_record_who_what_and_ip(self):
        secret, token, _ = self.enroll()
        self.client.post("/admin/2fa/reauth", json={"code": self.code(secret, 1)}, headers=self.auth(self.admin, token))
        self.advance(30)
        self.client.post(f"/admin/users/{self.user.id}/adjust-credits", json={"delta": 3, "reason": "goodwill"},
                         headers=self.auth(self.admin, token))
        row = self.actions("add_credits")[-1]
        self.assertEqual((row.actor_id, row.target_user_id, row.amount, row.reason), (self.admin.id, self.user.id, 3, "goodwill"))
        self.assertEqual(row.ip, "testclient")
        self.assertIsNotNone(row.created_at)
        kinds = [a.action for a in self.actions()]
        for k in ("2fa_setup_started", "2fa_enrolled", "reauth", "add_credits"):
            self.assertIn(k, kinds)

    def test_views_are_logged_too(self):
        _, token, _ = self.enroll()
        session = self.auth(self.admin, token)
        self.client.get("/admin/payments?q=bob", headers=session)
        views = self.actions("view")
        # The page and its filters, never what was typed into its search box
        # (2026-11-18: emails searched for stayed in the audit log for good,
        # a deleted account's included).
        self.assertEqual(views[-1].reason, "GET /admin/payments?q=…")
        r = self.client.get("/admin/generations?q=alice%40shop.io&status=failed&limit=20&offset=0", headers=session)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.actions("view")[-1].reason, "GET /admin/generations?q=…&status=failed&limit=20&offset=0")
        self.client.get("/admin/generations?q=user:42&note=alice@shop.io&type=fix", headers=session)
        self.assertEqual(self.actions("view")[-1].reason, "GET /admin/generations?q=…&note=…&type=fix")
        self.assertEqual(self.client.get("/admin/overview?days=7", headers=session).status_code, 200)
        self.assertEqual(self.actions("view")[-1].reason, "GET /admin/overview?days=7")
        self.client.get("/admin/generations?q=" + "x" * 150 + "&status=ok&limit=5", headers=session)
        self.assertEqual(self.actions("view")[-1].reason, "GET /admin/generations?q=…&status=ok&limit=5")
        for row in self.actions("view"):
            self.assertNotIn("alice", row.reason)
            self.assertNotIn("bob", row.reason)

    def test_audit_list_shows_ip_and_actor_email(self):
        _, token, _ = self.enroll()
        rows = self.client.get("/admin/actions", headers=self.auth(self.admin, token)).json()
        enrolled = next(a for a in rows if a["action"] == "2fa_enrolled")
        self.assertEqual((enrolled["actor_email"], enrolled["ip"]), ("owner@rpforge.co", "testclient"))

    def test_reset_by_another_admin(self):
        self.enroll(self.admin2)
        secret, token, _ = self.enroll(self.admin)
        self.client.post("/admin/2fa/reauth", json={"code": self.code(secret, 1)}, headers=self.auth(self.admin, token))
        r = self.client.post("/admin/2fa/reset", json={"user_id": self.admin2.id}, headers=self.auth(self.admin, token))
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(self.db.query(AdminMfa).filter_by(user_id=self.admin2.id).first())
        self.assertEqual(self.actions("2fa_reset")[-1].target_user_id, self.admin2.id)


class ResetToolTest(unittest.TestCase):
    def test_cli_clears_the_authenticator_and_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{tmp}/t.db"
            engine = create_engine(url)
            Base.metadata.create_all(engine)
            S = sessionmaker(bind=engine)
            db = S()
            u = User(email="owner@rpforge.co", password_hash="x", is_admin=True, email_verified=True)
            db.add(u)
            db.commit()
            db.add(AdminMfa(user_id=u.id, secret_enc=sec.encrypt_secret(sec.new_totp_secret()),
                            confirmed_at=datetime.utcnow()))
            db.add(AdminSession(user_id=u.id, token_hash="h", last_seen_at=datetime.utcnow()))
            db.commit()
            uid = u.id
            db.close()
            backend = os.path.join(os.path.dirname(__file__), os.pardir)
            out = subprocess.run([sys.executable, "tools/admin_2fa_reset.py", "--email", "OWNER@rpforge.co"],
                                 cwd=backend, env={**os.environ, "DATABASE_URL": url},
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            db = S()
            self.assertIsNone(db.query(AdminMfa).filter_by(user_id=uid).first())
            self.assertEqual(db.query(AdminSession).count(), 0)
            self.assertEqual(db.query(AdminAction).filter_by(action="2fa_reset_cli").count(), 1)
            db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
