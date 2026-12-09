"""Google login: model migration, ID-token verify wrapper, /auth/google.

Run directly:  python3 tests/test_google_login.py
"""
import asyncio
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


    def test_googles_keys_are_fetched_with_a_bounded_timeout(self):
        """Audit 2026-12-09 (M3): the check fetches Google's public keys over
        HTTPS; google-auth waits up to 120 s by default."""
        import auth
        captured = {}

        def verify(credential, request, audience):
            captured["request"] = request
            return {"sub": "G1"}
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}), \
             mock.patch("google.oauth2.id_token.verify_oauth2_token", side_effect=verify), \
             mock.patch("google.auth.transport.requests.Request.__call__", return_value="response") as call:
            auth.verify_google_id_token("tok")
            captured["request"]("https://www.googleapis.com/oauth2/v1/certs", method="GET")
        self.assertEqual(call.call_args.kwargs["timeout"], auth.GOOGLE_CERTS_TIMEOUT_SECONDS)
        self.assertLessEqual(auth.GOOGLE_CERTS_TIMEOUT_SECONDS, 15)


def _running_on_the_loop() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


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

    def test_the_google_check_runs_off_the_event_loop(self):
        """Audit 2026-12-09 (M3): the check is an HTTPS request; on the loop it
        stopped every other request and stream of the one process meanwhile."""
        seen = []

        def verify(credential):
            seen.append(_running_on_the_loop())
            return {"sub": "G9", "email": "thread@gmail.com", "email_verified": True}
        with mock.patch.object(self.main, "verify_google_id_token", side_effect=verify):
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(seen, [False])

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

    def test_the_first_google_link_of_a_verified_account_resets_its_password_and_sessions(self):
        """Security review 2026-11-18: an attacker registers the victim's
        address with a password of their own; the victim presses the link in
        the verification email, so the row is verified, and later signs in
        with Google. Linked as it was — only a never-verified row was reset —
        the attacker's password and 7-day login token kept working."""
        import auth
        db = self.Session()
        row = User(email="victim2@gmail.com", password_hash=auth.hash_password("attacker1"),
                   credits=4, email_verified=True)
        db.add(row); db.commit()
        attacker_token = auth.access_token_for(row)
        db.close()
        me = lambda t: self.client.get("/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code
        login = lambda: self.client.post("/auth/login", json={"email": "victim2@gmail.com",
                                                              "password": "attacker1"}).status_code
        self.assertEqual((me(attacker_token), login()), (200, 200))

        claims = {"sub": "G7", "email": "victim2@gmail.com", "email_verified": True}
        with self._patch_verify(claims), self.assertLogs("rpforge", "INFO") as logs:
            r = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(r.status_code, 200, r.text)
        owner_token = r.json()["access_token"]
        self.assertTrue(any("google sign-in linked" in line and "user=1" in line for line in logs.output), logs.output)

        self.assertEqual(me(attacker_token), 401)     # the earlier login token is dead
        self.assertEqual(login(), 401)                # and so is the earlier password
        self.assertEqual(me(owner_token), 200)
        db = self.Session()
        u = db.query(User).filter(User.email == "victim2@gmail.com").one()
        self.assertEqual((u.google_sub, u.token_version, u.credits, u.email_verified), ("G7", 1, 4, True))
        self.assertFalse(auth.verify_password("attacker1", u.password_hash))
        first_hash = u.password_hash
        db.close()

        # A second Google sign-in changes nothing: same password hash, same
        # token version, and the token from the first one still works.
        with self._patch_verify(claims):
            again = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(again.status_code, 200, again.text)
        db = self.Session()
        u = db.query(User).filter(User.email == "victim2@gmail.com").one()
        self.assertEqual((u.password_hash, u.token_version, u.google_sub), (first_hash, 1, "G7"))
        db.close()
        self.assertEqual((me(owner_token), me(again.json()["access_token"])), (200, 200))

    def test_the_owner_of_a_linked_account_sets_a_password_again_with_forgot_password(self):
        import auth
        db = self.Session()
        db.add(User(email="mine@gmail.com", password_hash=auth.hash_password("pw123456"), credits=0,
                    email_verified=True))
        db.commit(); db.close()
        with self._patch_verify({"sub": "G9", "email": "mine@gmail.com", "email_verified": True}):
            self.client.post("/auth/google", json={"credential": "tok"})
        db = self.Session()
        u = db.query(User).filter(User.email == "mine@gmail.com").one()
        link = auth.create_password_reset_token(u.id, u.password_hash)
        db.close()
        r = self.client.post("/auth/reset-password", json={"token": link, "new_password": "A-new-passw0rd!"})
        self.assertEqual(r.status_code, 200, r.text)
        ok = self.client.post("/auth/login", json={"email": "mine@gmail.com", "password": "A-new-passw0rd!"})
        self.assertEqual(ok.status_code, 200, ok.text)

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
