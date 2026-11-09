"""Google login: model migration, ID-token verify wrapper, /auth/google.

Run directly:  python3 tests/test_google_login.py
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, _migrate_google


class MigrationTest(unittest.TestCase):
    def test_adds_google_sub_to_preexisting_table(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        # Simulate an old users table WITHOUT google_sub.
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR, "
                "password_hash VARCHAR, credits INTEGER DEFAULT 0, "
                "email_verified BOOLEAN DEFAULT 0)"
            ))
        _migrate_google(engine)
        cols = [c["name"] for c in inspect(engine).get_columns("users")]
        self.assertIn("google_sub", cols)

    def test_migration_idempotent(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=engine)  # already has google_sub
        _migrate_google(engine)  # must not raise
        cols = [c["name"] for c in inspect(engine).get_columns("users")]
        self.assertIn("google_sub", cols)


class VerifyTokenTest(unittest.TestCase):
    def test_valid_token_returns_claims(self):
        import auth
        claims = {"sub": "G123", "email": "x@gmail.com", "email_verified": True}
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}), \
             mock.patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims):
            out = auth.verify_google_id_token("any-credential")
        self.assertEqual(out["sub"], "G123")

    def test_invalid_token_returns_none(self):
        import auth
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}), \
             mock.patch("google.oauth2.id_token.verify_oauth2_token", side_effect=ValueError("bad")):
            self.assertIsNone(auth.verify_google_id_token("bad"))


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


class GoogleEndpointTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client()
        from rate_limit import login_limiter
        login_limiter.reset()

    def tearDown(self):
        self.main.app.dependency_overrides.clear()

    def _patch_verify(self, claims):
        return mock.patch.object(self.main, "verify_google_id_token", return_value=claims)

    def test_new_google_account_created_verified_with_signup_bonus(self):
        claims = {"sub": "G1", "email": "new@gmail.com", "email_verified": True}
        with self._patch_verify(claims):
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("access_token", r.json())
        db = self.Session()
        u = db.query(User).filter(User.email == "new@gmail.com").first()
        self.assertTrue(u.email_verified)
        # Google already verified the address, so the signup bonus comes at once.
        self.assertEqual(u.credits, self.main.SIGNUP_FREE_CREDITS)
        self.assertEqual(u.google_sub, "G1")
        # The sentinel password can never be logged in with.
        import auth
        self.assertFalse(auth.verify_password("", u.password_hash))
        db.close()

    def test_existing_password_account_is_linked(self):
        import auth
        db = self.Session()
        db.add(User(email="bob@gmail.com", password_hash=auth.hash_password("pw123456"),
                    credits=5, email_verified=True))
        db.commit(); db.close()
        claims = {"sub": "G2", "email": "bob@gmail.com", "email_verified": True}
        with self._patch_verify(claims):
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 200, r.text)
        db = self.Session()
        rows = db.query(User).filter(User.email == "bob@gmail.com").all()
        self.assertEqual(len(rows), 1)          # linked, not duplicated
        self.assertEqual(rows[0].google_sub, "G2")
        self.assertEqual(rows[0].credits, 5)    # existing credits untouched
        db.close()

    def test_a_verified_accounts_password_survives_the_link(self):
        import auth
        db = self.Session()
        db.add(User(email="kept@gmail.com", password_hash=auth.hash_password("pw123456"),
                    credits=0, email_verified=True))
        db.commit(); db.close()
        with self._patch_verify({"sub": "G7", "email": "kept@gmail.com", "email_verified": True}):
            self.client.post("/auth/google", json={"credential": "tok"})
        db = self.Session()
        u = db.query(User).filter(User.email == "kept@gmail.com").first()
        self.assertTrue(auth.verify_password("pw123456", u.password_hash))
        self.assertEqual(u.token_version, 0)
        db.close()

    def test_a_never_verified_account_is_taken_over_not_shared(self):
        """Someone registers a stranger's address with a password and never
        confirms it; the owner later signs in with Google. The squatter's
        password and login token must both stop working (2026-11-09: they
        kept working, on the account the owner then used)."""
        import auth
        db = self.Session()
        squat = User(email="victim@gmail.com", password_hash=auth.hash_password("squatter1"),
                     credits=0, email_verified=False)
        db.add(squat); db.commit()
        old_token = auth.access_token_for(squat)
        db.close()
        me = lambda t: self.client.get("/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code
        self.assertEqual(me(old_token), 200)

        with self._patch_verify({"sub": "G8", "email": "victim@gmail.com", "email_verified": True}):
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 200, r.text)

        db = self.Session()
        rows = db.query(User).filter(User.email == "victim@gmail.com").all()
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].email_verified)
        self.assertEqual(rows[0].google_sub, "G8")
        self.assertFalse(auth.verify_password("squatter1", rows[0].password_hash))
        db.close()
        self.assertEqual(me(old_token), 401)
        self.assertEqual(me(r.json()["access_token"]), 200)
        login = self.client.post("/auth/login", json={"email": "victim@gmail.com", "password": "squatter1"})
        self.assertEqual(login.status_code, 401)

    def test_invalid_token_rejected(self):
        with self._patch_verify(None):
            r = self.client.post("/auth/google", json={"credential": "bad"})
        self.assertEqual(r.status_code, 401)

    def test_unverified_google_email_rejected(self):
        claims = {"sub": "G3", "email": "x@gmail.com", "email_verified": False}
        with self._patch_verify(claims):
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
