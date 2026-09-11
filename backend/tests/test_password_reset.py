"""Password-reset flow: token helpers + /auth/forgot-password + /auth/reset-password.

Run directly:  python3 tests/test_password_reset.py
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User


class ResetTokenTest(unittest.TestCase):
    def test_roundtrip(self):
        import auth
        tok = auth.create_password_reset_token(42)
        self.assertEqual(auth.verify_password_reset_token(tok), 42)

    def test_wrong_purpose_rejected(self):
        import auth
        # An email-verify token must NOT validate as a reset token.
        tok = auth.create_email_token(42)
        self.assertIsNone(auth.verify_password_reset_token(tok))

    def test_garbage_rejected(self):
        import auth
        self.assertIsNone(auth.verify_password_reset_token("not-a-jwt"))


class ForgotLimiterTest(unittest.TestCase):
    def test_limiter_exists_and_denies_after_max(self):
        from rate_limit import forgot_limiter
        forgot_limiter.reset()
        # Default RL_FORGOT_MAX is 5 per window.
        for _ in range(5):
            ok, _ = forgot_limiter.check("ip:1.2.3.4")
            self.assertTrue(ok)
        ok, _ = forgot_limiter.check("ip:1.2.3.4")
        self.assertFalse(ok)


class ResetLinkTest(unittest.TestCase):
    def test_reset_link_points_at_frontend(self):
        import email_sender
        with mock.patch.dict(os.environ, {"APP_FRONTEND_URL": "http://localhost:5500"}):
            link = email_sender.reset_link("TOK123")
        self.assertEqual(link, "http://localhost:5500/reset-password?token=TOK123")

    def test_send_returns_false_when_no_provider(self):
        import asyncio, email_sender
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "none", "RPFORGE_ENV": "development"}):
            ok = asyncio.get_event_loop().run_until_complete(
                email_sender.send_password_reset_email("a@gmail.com", "TOK")
            )
        self.assertFalse(ok)


def _client():
    import main as main_mod
    from models import get_db
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Session = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    main_mod.app.dependency_overrides[get_db] = override_db
    return TestClient(main_mod.app), Session, main_mod


class ResetEndpointTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client()
        from rate_limit import forgot_limiter, login_limiter
        forgot_limiter.reset(); login_limiter.reset()
        self.sent = []

        async def _fake_send(to_email, token):
            self.sent.append((to_email, token))
            return True

        self._p = mock.patch.object(self.main, "send_password_reset_email", _fake_send)
        self._p.start()
        # Seed a user with a real password.
        import auth
        db = self.Session()
        u = User(email="bob@gmail.com", password_hash=auth.hash_password("oldpass1"),
                 credits=0, email_verified=True)
        db.add(u); db.commit(); db.close()

    def tearDown(self):
        self._p.stop()
        self.main.app.dependency_overrides.clear()

    def test_forgot_unknown_email_still_ok_and_sends_nothing(self):
        r = self.client.post("/auth/forgot-password", json={"email": "nobody@gmail.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": True})
        self.assertEqual(self.sent, [])

    def test_forgot_known_email_sends_and_still_ok(self):
        r = self.client.post("/auth/forgot-password", json={"email": "bob@gmail.com"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": True})
        self.assertEqual(len(self.sent), 1)

    def test_reset_with_valid_token_changes_password(self):
        self.client.post("/auth/forgot-password", json={"email": "bob@gmail.com"})
        _, token = self.sent[0]
        r = self.client.post("/auth/reset-password", json={"token": token, "new_password": "newpass2"})
        self.assertEqual(r.status_code, 200, r.text)
        # New password now logs in; old one no longer does.
        ok = self.client.post("/auth/login", json={"email": "bob@gmail.com", "password": "newpass2"})
        self.assertEqual(ok.status_code, 200, ok.text)
        bad = self.client.post("/auth/login", json={"email": "bob@gmail.com", "password": "oldpass1"})
        self.assertEqual(bad.status_code, 401)

    def test_reset_short_password_rejected(self):
        self.client.post("/auth/forgot-password", json={"email": "bob@gmail.com"})
        _, token = self.sent[0]
        r = self.client.post("/auth/reset-password", json={"token": token, "new_password": "x"})
        self.assertEqual(r.status_code, 400)
        # Reset must enforce the same policy as register.
        self.assertIn("at least 8 characters", r.json()["detail"])

    def test_legacy_short_password_can_still_log_in(self):
        # The strength policy is for register/reset only: accounts created
        # before it existed must keep signing in.
        r = self.client.post("/auth/login", json={"email": "bob@gmail.com", "password": "oldpass1"})
        self.assertEqual(r.status_code, 200, r.text)

    def test_reset_bad_token_rejected(self):
        r = self.client.post("/auth/reset-password", json={"token": "garbage", "new_password": "newpass2"})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
