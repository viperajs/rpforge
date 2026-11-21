"""Tests for the security-hardening pass (2026-07-29).

Covers, one section per fix:
  C2  JWT secret fail-closed (no fallback, weak values rejected)
  H1  email validation, disposable blocklist, verification token + gate;
      verification and reset tokens are never logins (2026-10-06)
  H2  rate limiting (login / register / generation)
  H3  input length caps on prompt fields
  M1  error responses do not leak internal exception text
  M2  admin audit trail written + role enforced server-side
      security-migration grandfathers existing users to verified

Run directly:  python3 tests/test_security.py
"""
import importlib
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import security
from security import is_valid_email, is_disposable_email, normalize_email
from rate_limit import RateLimiter
from models import Base, User, AdminAction, _migrate_security


# ─── C2: JWT secret fail-closed ───────────────────────────────────────────────

class JwtSecretTest(unittest.TestCase):
    def _reload_auth_with(self, secret):
        env = dict(os.environ)
        if secret is None:
            env.pop("JWT_SECRET", None)
        else:
            env["JWT_SECRET"] = secret
        # Neutralize load_dotenv so reloading auth cannot repopulate JWT_SECRET
        # from the on-disk .env — we want to test purely what's in the env.
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch("dotenv.load_dotenv", lambda *a, **k: None):
            import auth
            return importlib.reload(auth)

    def test_missing_secret_raises(self):
        with self.assertRaises(RuntimeError):
            self._reload_auth_with(None)

    def test_weak_placeholder_raises(self):
        for weak in ("supersecretkey", "change-me", "secret", "changeme"):
            with self.assertRaises(RuntimeError):
                self._reload_auth_with(weak)

    def test_short_secret_raises(self):
        with self.assertRaises(RuntimeError):
            self._reload_auth_with("tooshort")

    def test_strong_secret_ok(self):
        auth = self._reload_auth_with("x" * 48)
        self.assertEqual(len(auth.JWT_SECRET), 48)

    def tearDown(self):
        # Restore auth with the real env secret so other suites keep working.
        import auth
        importlib.reload(auth)


# ─── H1: email validation + disposable blocklist ──────────────────────────────

class EmailValidationTest(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(is_valid_email("a@b.com"))
        self.assertTrue(is_valid_email("First.Last+tag@sub.domain.io"))

    def test_invalid(self):
        for bad in ("", "no-at", "a@b", "a b@c.com", "a@@b.com", "@b.com", "a@.com"):
            self.assertFalse(is_valid_email(bad), bad)

    def test_normalize(self):
        self.assertEqual(normalize_email("  A@B.COM "), "a@b.com")

    def test_disposable_blocked(self):
        self.assertTrue(is_disposable_email("x@mailinator.com"))
        self.assertTrue(is_disposable_email("X@GUERRILLAMAIL.COM"))

    def test_real_domain_allowed(self):
        self.assertFalse(is_disposable_email("x@gmail.com"))


# ─── H2: rate limiter core ────────────────────────────────────────────────────

class RateLimiterTest(unittest.TestCase):
    def test_allows_up_to_limit_then_blocks(self):
        rl = RateLimiter(limit=3, window_seconds=100)
        self.assertEqual([rl.check("k")[0] for _ in range(3)], [True, True, True])
        allowed, retry = rl.check("k")
        self.assertFalse(allowed)
        self.assertGreater(retry, 0)

    def test_separate_keys_independent(self):
        rl = RateLimiter(limit=1, window_seconds=100)
        self.assertTrue(rl.check("a")[0])
        self.assertTrue(rl.check("b")[0])
        self.assertFalse(rl.check("a")[0])

    def test_window_resets(self):
        rl = RateLimiter(limit=1, window_seconds=100)
        self.assertTrue(rl.check("k")[0])
        with mock.patch("rate_limit.time.monotonic", return_value=1e9):
            self.assertTrue(rl.check("k")[0])


# ─── M2: security migration grandfathers existing users ───────────────────────

class SecurityMigrationTest(unittest.TestCase):
    def test_existing_users_grandfathered_verified(self):
        engine = create_engine("sqlite:///:memory:")
        # Simulate a pre-hardening users table without the new columns.
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, "
                "password_hash TEXT, credits INTEGER DEFAULT 0)"
            ))
            conn.execute(text(
                "INSERT INTO users (email, password_hash, credits) "
                "VALUES ('old@user.io', 'x', 5)"
            ))
        _migrate_security(engine)
        cols = [c["name"] for c in inspect(engine).get_columns("users")]
        self.assertIn("email_verified", cols)
        self.assertIn("signup_ip", cols)
        with engine.begin() as conn:
            verified = conn.execute(text("SELECT email_verified FROM users")).scalar()
        self.assertEqual(verified, 1)  # grandfathered


# ─── Endpoint-level tests (share one in-memory DB + TestClient) ───────────────

def _client_and_session():
    """Fresh in-memory DB bound to the real app (no module reloads — reloading
    Base would fork the metadata and desync it from the imported models)."""
    import main as main_mod
    from models import get_db

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # one shared in-memory DB across all connections
    )
    TestingSession = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    main_mod.app.dependency_overrides[get_db] = override_db
    return TestClient(main_mod.app), TestingSession, main_mod


class RegisterFlowTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client_and_session()
        # Fresh limiter state so other suites don't taint these counts.
        from rate_limit import register_limiter, login_limiter, generate_user_limiter, generate_ip_limiter
        for rl in (register_limiter, login_limiter, generate_user_limiter, generate_ip_limiter):
            rl.reset()
        # Capture the verification token from the (mocked) email send instead of
        # hitting a real provider — the token is no longer in the HTTP response.
        self.sent = []

        async def _fake_send(to_email, token):
            self.sent.append((to_email, token))
            return True

        self._patch = mock.patch.object(self.main, "send_verification_email", _fake_send)
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        self.main.app.dependency_overrides.clear()

    def test_disposable_email_rejected(self):
        r = self.client.post("/auth/register", json={"email": "a@mailinator.com", "password": "secret123"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Disposable", r.json()["detail"])

    def test_invalid_email_rejected(self):
        r = self.client.post("/auth/register", json={"email": "not-an-email", "password": "secret123"})
        self.assertEqual(r.status_code, 400)

    def test_short_password_rejected(self):
        r = self.client.post("/auth/register", json={"email": "new@gmail.com", "password": "secret1"})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("at least 8 characters", r.json()["detail"])

    def test_password_without_number_rejected(self):
        r = self.client.post("/auth/register", json={"email": "new@gmail.com", "password": "onlyletters"})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("number", r.json()["detail"])

    def test_password_without_letter_rejected(self):
        r = self.client.post("/auth/register", json={"email": "new@gmail.com", "password": "12345678"})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("letter", r.json()["detail"])

    def test_token_not_in_response(self):
        r = self.client.post("/auth/register", json={"email": "new@gmail.com", "password": "secret123"})
        self.assertEqual(r.status_code, 200, r.text)
        # The bypass fix: the token must NOT be readable from the HTTP body.
        self.assertNotIn("verification_token", r.json())

    def test_email_sent_with_token(self):
        self.client.post("/auth/register", json={"email": "new@gmail.com", "password": "secret123"})
        self.assertEqual(len(self.sent), 1)
        to_email, token = self.sent[0]
        self.assertEqual(to_email, "new@gmail.com")
        self.assertTrue(token)

    def test_register_unverified_then_verify(self):
        r = self.client.post("/auth/register", json={"email": "new@gmail.com", "password": "secret123"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["verification_required"])
        self.assertFalse(body["user"]["email_verified"])

        # Token comes from the email we "sent", not the response body.
        _, token = self.sent[0]
        v = self.client.post(f"/auth/verify?token={token}")
        self.assertEqual(v.status_code, 200)
        self.assertTrue(v.json()["email_verified"])

    def test_verify_get_link_returns_html(self):
        self.client.post("/auth/register", json={"email": "new@gmail.com", "password": "secret123"})
        _, token = self.sent[0]
        page = self.client.get(f"/auth/verify?token={token}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Confirm my email", page.text)
        v = self.client.post("/auth/verify/confirm", data={"token": token})
        self.assertEqual(v.status_code, 200)
        self.assertIn("verified", v.text.lower())

    def test_verify_rejects_garbage_token(self):
        self.assertEqual(self.client.post("/auth/verify?token=nope").status_code, 400)

    def test_signup_ip_recorded(self):
        self.client.post("/auth/register", json={"email": "ip@gmail.com", "password": "secret123"})
        db = self.Session()
        try:
            u = db.query(User).filter(User.email == "ip@gmail.com").first()
            self.assertIsNotNone(u.signup_ip)
        finally:
            db.close()

    def test_register_rate_limited(self):
        # register_limiter default is 5/hour per IP.
        codes = []
        for i in range(7):
            r = self.client.post("/auth/register", json={"email": f"u{i}@gmail.com", "password": "secret123"})
            codes.append(r.status_code)
        self.assertIn(429, codes)


class InputCapTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client_and_session()

        # Verified user, generous credits, and stub the model call.
        self.user = User(email="cap@gmail.com", password_hash="x", credits=50,
                         generations_used=0, email_verified=True)
        self.main.app.dependency_overrides[self.main.get_current_user] = lambda: self.user

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def test_description_over_cap_rejected_413(self):
        # The abuse guard's cap (abuse_config.CAP_MESSAGE_CHARS, at most 6000),
        # checked before the hold: it never reaches the model.
        huge = "a" * 6001
        r = self.client.post("/generate/script", json={"description": huge, "framework": "QBCore"})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["detail"]["error"], "input_too_large")


class ErrorHygieneTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client_and_session()
        # A real users row must exist: the credit gate is now an atomic UPDATE on
        # the users table, not an in-memory read. Seed the row, then hand the
        # endpoint a detached twin as current_user (its constructor-set attributes
        # never expire, so the gate can read user.id safely).
        seed = self.Session()
        seed.add(User(id=1, email="err@gmail.com", password_hash="x", credits=5,
                      generations_used=0, email_verified=True))
        seed.commit()
        seed.close()
        self.user = User(id=1, email="err@gmail.com", password_hash="x", credits=5,
                         generations_used=0, email_verified=True)
        self.main.app.dependency_overrides[self.main.get_current_user] = lambda: self.user
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def test_internal_exception_text_not_leaked(self):
        secret_detail = "postgres://user:pw@10.0.0.1/internal boom"
        with mock.patch.object(self.main, "generate_gang_lore",
                               side_effect=RuntimeError(secret_detail)):
            r = self.client.post("/generate/lore", json={
                "name": "x", "zone": "y", "style": "z", "tone": "w"})
        self.assertEqual(r.status_code, 500)
        detail = r.json()["detail"]
        self.assertNotIn(secret_detail, detail)
        self.assertNotIn("10.0.0.1", detail)
        self.assertIn("No credit was charged", detail)


class VerifiedGateTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client_and_session()
        self.user = User(email="unv@gmail.com", password_hash="x", credits=5,
                         generations_used=0, email_verified=False)
        self.main.app.dependency_overrides[self.main.get_current_user] = lambda: self.user
        from rate_limit import generate_user_limiter, generate_ip_limiter
        generate_user_limiter.reset()
        generate_ip_limiter.reset()

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def test_unverified_user_blocked_from_generation(self):
        r = self.client.post("/generate/lore", json={
            "name": "x", "zone": "y", "style": "z", "tone": "w"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"]["error"], "email_unverified")


class SingleUseTokenTest(unittest.TestCase):
    """Email-verification and password-reset links carry signed tokens too.
    Each opens its one page and is never a login: a verification link sits in
    a backend URL (access logs, mail scanners) for 24 hours."""

    def setUp(self):
        self.client, self.Session, self.main = _client_and_session()
        db = self.Session()
        user = User(email="links@gmail.com", password_hash="x", credits=0, email_verified=True)
        db.add(user)
        db.commit()
        self.uid = user.id
        db.close()

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def bearer(self, token):
        return self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code

    def test_link_tokens_are_not_logins(self):
        from auth import create_email_token, create_password_reset_token
        self.assertEqual(self.bearer(create_email_token(self.uid)), 401)
        self.assertEqual(self.bearer(create_password_reset_token(self.uid)), 401)

    def test_a_login_token_still_works(self):
        from auth import create_access_token
        self.assertEqual(self.bearer(create_access_token({"sub": self.uid})), 200)


class OptionalUserTest(unittest.TestCase):
    """auth.optional_user_id: who a signed-out-friendly endpoint (the visit
    heartbeat, the pricing-view ping) takes a request to be from. It trusted
    any validly signed access token — one for a deleted account, one from
    before a password reset, a banned account's — which get_current_user
    refuses (2026-11-18)."""

    def setUp(self):
        self.client, self.Session, self.main = _client_and_session()
        from rate_limit import heartbeat_limiter, api_limiter
        heartbeat_limiter.reset()
        api_limiter.reset()
        self.db = self.Session()
        self.user = User(email="visitor@gmail.com", password_hash="x", credits=0, email_verified=True, token_version=2)
        self.db.add(self.user)
        self.db.commit()
        self.uid = self.user.id

    def tearDown(self):
        self.db.close()
        self.main.app.dependency_overrides.clear()

    def who(self, token):
        import auth
        return auth.optional_user_id(f"Bearer {token}" if token is not None else None, self.db)

    def test_a_live_token_names_its_account(self):
        import auth
        self.assertEqual(self.who(auth.access_token_for(self.user)), self.uid)
        self.assertEqual(auth.optional_user_id("bearer " + auth.access_token_for(self.user), self.db), self.uid)

    def test_what_get_current_user_refuses_is_nobody(self):
        import auth
        live = auth.access_token_for(self.user)
        cases = {
            "an account that does not exist": auth.create_access_token({"sub": self.uid + 500}),
            "a token from before a password reset": auth.create_access_token({"sub": self.uid, "tv": 1}),
            "a token with no version on an account that has one": auth.create_access_token({"sub": self.uid}),
            "a verification link": auth.create_email_token(self.uid),
            "a reset link": auth.create_password_reset_token(self.uid),
            "a version that is not a number": auth.create_access_token({"sub": self.uid, "tv": "two"}),
            "no subject": auth.jwt.encode({"tv": 2}, auth.JWT_SECRET, algorithm=auth.ALGORITHM),
            "a subject that is not an id": auth.jwt.encode({"sub": "me", "tv": 2}, auth.JWT_SECRET, algorithm=auth.ALGORITHM),
            "garbage": "not.a.token",
        }
        for label, token in cases.items():
            self.assertIsNone(self.who(token), label)
            self.assertEqual(self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code, 401, label)
        self.assertIsNone(self.who(None))
        self.assertIsNone(auth.optional_user_id("Basic abc", self.db))
        # A banned account's own live token.
        from datetime import datetime
        self.user.banned_at = datetime.utcnow()
        self.db.commit()
        self.assertIsNone(self.who(live))
        self.assertEqual(self.client.get("/auth/me", headers={"Authorization": f"Bearer {live}"}).status_code, 403)

    def test_a_dead_token_links_no_visit_and_marks_no_lead(self):
        import auth
        from models import Lead, SiteSession
        self.db.add(Lead(email="visitor@gmail.com", status="subscribed", user_id=self.uid))
        self.db.commit()
        dead = auth.create_access_token({"sub": self.uid, "tv": 1})     # reset since
        headers = {"Authorization": f"Bearer {dead}"}
        r = self.client.post("/analytics/heartbeat", json={"session_id": "s" * 24, "path": "/pricing"}, headers=headers)
        self.assertEqual(r.status_code, 204, r.text)
        self.assertEqual(self.client.post("/leads/seen-pricing", json={}, headers=headers).status_code, 204)
        self.db.expire_all()
        self.assertIsNone(self.db.query(SiteSession).one().user_id)
        self.assertIsNone(self.db.query(Lead).one().viewed_pricing_at)
        # The account's live token does both.
        live = {"Authorization": f"Bearer {auth.access_token_for(self.user)}"}
        self.client.post("/analytics/heartbeat", json={"session_id": "s" * 24, "path": "/pricing"}, headers=live)
        self.client.post("/leads/seen-pricing", json={}, headers=live)
        self.db.expire_all()
        self.assertEqual(self.db.query(SiteSession).one().user_id, self.uid)
        self.assertIsNotNone(self.db.query(Lead).one().viewed_pricing_at)


class AdminAuditTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client_and_session()
        db = self.Session()
        self.admin = User(email="admin@gmail.com", password_hash="x", credits=0,
                          is_admin=True, email_verified=True)
        self.target = User(email="target@gmail.com", password_hash="x", credits=0,
                           is_admin=False, email_verified=True)
        db.add(self.admin)
        db.add(self.target)
        db.commit()
        self.admin_id, self.target_id = self.admin.id, self.target.id
        db.close()
        trust_admin_session(self.main)

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def _as(self, user_id, is_admin):
        u = User(id=user_id, email="x@gmail.com", password_hash="x",
                 is_admin=is_admin, email_verified=True)
        self.main.app.dependency_overrides[self.main.get_current_user] = lambda: u

    def test_non_admin_forbidden(self):
        self._as(self.target_id, is_admin=False)
        r = self.client.post(f"/admin/users/{self.target_id}/adjust-credits",
                             json={"delta": 10, "reason": "goodwill"})
        self.assertEqual(r.status_code, 403)

    def test_add_credits_writes_audit(self):
        self._as(self.admin_id, is_admin=True)
        r = self.client.post(f"/admin/users/{self.target_id}/adjust-credits",
                             json={"delta": 10, "reason": "goodwill"})
        self.assertEqual(r.status_code, 200)
        db = self.Session()
        try:
            row = db.query(AdminAction).filter(AdminAction.action == "add_credits").first()
            self.assertIsNotNone(row)
            self.assertEqual(row.actor_id, self.admin_id)
            self.assertEqual(row.target_user_id, self.target_id)
            self.assertEqual(row.amount, 10)
            self.assertEqual(row.reason, "goodwill")
        finally:
            db.close()

    def test_actions_endpoint_lists_audit(self):
        self._as(self.admin_id, is_admin=True)
        self.client.post(f"/admin/users/{self.target_id}/adjust-credits",
                         json={"delta": 5, "reason": "why"})
        r = self.client.get("/admin/actions")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(a["action"] == "add_credits" for a in r.json()))


# ─── Email sender (provider dispatch + HTTP layer, mocked) ────────────────────

class _FakeResp:
    def __init__(self, status=200):
        self._status = status

    def raise_for_status(self):
        if self._status >= 400:
            raise RuntimeError(f"HTTP {self._status}")


class _FakeClient:
    """Stand-in for httpx.AsyncClient as an async context manager."""
    last = {}

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        _FakeClient.last = {"url": url, "headers": headers, "json": json}
        return _FakeResp(200)


class EmailSenderTest(unittest.TestCase):
    def setUp(self):
        import email_sender
        self.es = email_sender
        _FakeClient.last = {}

    def _run(self, coro):
        import asyncio
        return asyncio.run(coro)

    def test_link_format(self):
        with mock.patch.dict(os.environ, {"APP_BASE_URL": "https://api.rpforge.gg"}, clear=False):
            self.assertEqual(
                self.es.verification_link("abc"),
                "https://api.rpforge.gg/auth/verify?token=abc",
            )

    def test_none_provider_sends_nothing(self):
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "none"}, clear=False), \
             mock.patch.object(self.es.httpx, "AsyncClient", _FakeClient):
            sent = self._run(self.es.send_verification_email("a@b.com", "tok"))
        self.assertFalse(sent)
        self.assertEqual(_FakeClient.last, {})  # no HTTP call

    def test_resend_success_calls_api(self):
        env = {"EMAIL_PROVIDER": "resend", "RESEND_API_KEY": "re_123", "EMAIL_FROM": "RP <x@y.io>"}
        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch.object(self.es.httpx, "AsyncClient", _FakeClient):
            sent = self._run(self.es.send_verification_email("a@b.com", "tok"))
        self.assertTrue(sent)
        self.assertEqual(_FakeClient.last["url"], "https://api.resend.com/emails")
        self.assertEqual(_FakeClient.last["headers"]["Authorization"], "Bearer re_123")
        self.assertIn("a@b.com", _FakeClient.last["json"]["to"])

    def test_resend_missing_key_returns_false(self):
        env = {"EMAIL_PROVIDER": "resend", "RESEND_API_KEY": ""}
        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch.object(self.es.httpx, "AsyncClient", _FakeClient):
            sent = self._run(self.es.send_verification_email("a@b.com", "tok"))
        self.assertFalse(sent)
        self.assertEqual(_FakeClient.last, {})

    def test_sendgrid_strips_from_name(self):
        env = {"EMAIL_PROVIDER": "sendgrid", "SENDGRID_API_KEY": "SG.1", "EMAIL_FROM": "RP Forge <no-reply@rpforge.gg>"}
        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch.object(self.es.httpx, "AsyncClient", _FakeClient):
            sent = self._run(self.es.send_verification_email("a@b.com", "tok"))
        self.assertTrue(sent)
        self.assertEqual(_FakeClient.last["url"], "https://api.sendgrid.com/v3/mail/send")
        self.assertEqual(_FakeClient.last["json"]["from"]["email"], "no-reply@rpforge.gg")

    def test_unknown_provider_returns_false(self):
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "mailgun"}, clear=False), \
             mock.patch.object(self.es.httpx, "AsyncClient", _FakeClient):
            self.assertFalse(self._run(self.es.send_verification_email("a@b.com", "tok")))

    def test_link_logged_only_in_dev_when_no_provider(self):
        # Dev: the clickable link is logged (warning) so you can verify locally.
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "none", "RPFORGE_ENV": "development"}, clear=False), \
             mock.patch.object(self.es.httpx, "AsyncClient", _FakeClient):
            with self.assertLogs("rpforge", level="WARNING") as cm:
                sent = self._run(self.es.send_verification_email("a@b.com", "tok"))
        self.assertFalse(sent)
        self.assertTrue(any("tok" in line for line in cm.output), cm.output)

    def test_link_not_logged_in_prod_when_no_provider(self):
        # Prod: the link is a bearer credential — it must NOT appear in logs; a
        # loud misconfiguration error is emitted instead (without the token).
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "none", "RPFORGE_ENV": "production"}, clear=False), \
             mock.patch.object(self.es.httpx, "AsyncClient", _FakeClient):
            with self.assertLogs("rpforge", level="ERROR") as cm:
                sent = self._run(self.es.send_verification_email("a@b.com", "tok"))
        self.assertFalse(sent)
        self.assertFalse(any("tok" in line for line in cm.output), cm.output)
        self.assertTrue(any("not configured in production" in line.lower() for line in cm.output), cm.output)

    def test_provider_error_swallowed(self):
        class _Boom(_FakeClient):
            async def post(self, *a, **k):
                raise RuntimeError("network down")

        env = {"EMAIL_PROVIDER": "resend", "RESEND_API_KEY": "re_1"}
        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch.object(self.es.httpx, "AsyncClient", _Boom):
            # Must never raise — signup should survive a mail outage.
            self.assertFalse(self._run(self.es.send_verification_email("a@b.com", "tok")))


class PasswordResetTest(unittest.TestCase):
    """A reset link works once, ends every login token issued before it, and
    its email goes out after the answer (2026-11-09: the link worked for its
    whole 30 minutes, a stolen token outlived the reset, and waiting for the
    mail provider told a registered address from an unknown one)."""

    def setUp(self):
        self.client, self.Session, self.main = _client_and_session()
        import auth
        from rate_limit import forgot_email_limiter
        forgot_email_limiter.reset()
        self.auth = auth
        db = self.Session()
        user = User(email="reset@gmail.com", password_hash=auth.hash_password("oldpass123"),
                    credits=0, email_verified=True)
        db.add(user)
        db.commit()
        self.uid = user.id
        self.old_login = auth.access_token_for(user)
        self.link = auth.create_password_reset_token(user.id, user.password_hash)
        db.close()

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def me(self, token):
        return self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code

    def reset(self, password):
        return self.client.post("/auth/reset-password", json={"token": self.link, "new_password": password})

    def test_the_link_works_once(self):
        self.assertEqual(self.reset("newpass123").status_code, 200)
        again = self.reset("another123")
        self.assertEqual(again.status_code, 400)
        db = self.Session()
        user = db.query(User).filter(User.id == self.uid).first()
        self.assertTrue(self.auth.verify_password("newpass123", user.password_hash))
        db.close()

    def test_a_reset_ends_the_tokens_issued_before_it(self):
        self.assertEqual(self.me(self.old_login), 200)
        self.assertEqual(self.reset("newpass123").status_code, 200)
        self.assertEqual(self.me(self.old_login), 401)
        login = self.client.post("/auth/login", json={"email": "reset@gmail.com", "password": "newpass123"})
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(self.me(login.json()["access_token"]), 200)

    def test_a_token_of_another_version_is_refused(self):
        forged_version = self.auth.create_access_token({"sub": self.uid, "tv": 3})
        self.assertEqual(self.me(forged_version), 401)

    def test_the_email_is_sent_after_the_answer_and_the_link_is_single_use(self):
        from unittest.mock import patch, AsyncMock
        sent = AsyncMock(return_value=True)
        with patch.object(self.main, "send_password_reset_email", sent):
            known = self.client.post("/auth/forgot-password", json={"email": "reset@gmail.com"})
            unknown = self.client.post("/auth/forgot-password", json={"email": "nobody@gmail.com"})
        self.assertEqual(known.json(), {"ok": True})
        self.assertEqual(unknown.json(), {"ok": True})
        sent.assert_awaited_once()
        token = sent.await_args.args[1]
        self.assertEqual(self.client.post("/auth/reset-password",
                                          json={"token": token, "new_password": "fresh12345"}).status_code, 200)
        self.assertEqual(self.client.post("/auth/reset-password",
                                          json={"token": token, "new_password": "fresh67890"}).status_code, 400)

    def test_the_handler_does_not_wait_for_the_mail_provider(self):
        import inspect
        source = inspect.getsource(self.main.forgot_password)
        self.assertNotIn("await send_password_reset_email", source)
        self.assertIn("background.add_task", source)


class LimiterMemoryTest(unittest.TestCase):
    def test_ended_windows_are_dropped(self):
        from rate_limit import RateLimiter
        limiter = RateLimiter(5, 60, "t")
        limiter.SWEEP_ABOVE = 10
        for i in range(50):
            limiter.check(f"ip:{i}")
        self.assertEqual(len(limiter._hits), 50)           # all still inside their window
        limiter._hits = {k: (start - 120, n) for k, (start, n) in limiter._hits.items()}
        limiter._swept_at -= 120
        self.assertEqual(limiter.check("ip:new"), (True, 0))
        self.assertEqual(list(limiter._hits), ["ip:new"])

    def test_a_live_window_keeps_counting(self):
        from rate_limit import RateLimiter
        limiter = RateLimiter(2, 60, "t")
        limiter.SWEEP_ABOVE = 0
        self.assertTrue(limiter.check("a")[0]); self.assertTrue(limiter.check("a")[0])
        self.assertFalse(limiter.check("a")[0])

if __name__ == "__main__":
    unittest.main(verbosity=2)
