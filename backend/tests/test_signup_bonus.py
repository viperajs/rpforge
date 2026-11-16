"""Signup bonus: SIGNUP_FREE_CREDITS granted once, when the email is verified.

Not at signup — an unverified account gets nothing — and never twice: not on a
second click of the link, not on a resend, not when Google later verifies the
same account. Every grant is a `signup_bonus` row in the credit ledger. The
launch bonus ("first N paying customers") is unaffected.

Run directly:  python3 tests/test_signup_bonus.py
"""
import os
import sys
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from sqlalchemy.exc import IntegrityError

from auth import create_email_token
from models import CreditLedger, LaunchBonus, User
from rate_limit import login_limiter
import main
from test_credits import checkout_event, make_session, make_user
from test_google_login import _client


class SignupBonusEndpointTest(unittest.TestCase):
    def setUp(self):
        self.client, self.Session, self.main = _client()
        self.main.app.dependency_overrides[self.main.limit_register] = lambda: None
        trust_admin_session(self.main)
        self.main.verification_resend_limiter.reset()
        login_limiter.reset()
        self._old = self.main.SIGNUP_FREE_CREDITS
        self.main.SIGNUP_FREE_CREDITS = 1

    def tearDown(self):
        self.main.SIGNUP_FREE_CREDITS = self._old
        self.main.app.dependency_overrides.clear()

    def _register(self, email="fresh@gmail.com"):
        with patch.object(self.main, "send_verification_email", new_callable=AsyncMock, return_value=True):
            res = self.client.post("/auth/register", json={"email": email, "password": "secret123"})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["user"]["id"]

    def _state(self, uid):
        with self.Session() as db:
            user = db.get(User, uid)
            rows = db.query(CreditLedger).filter(CreditLedger.user_id == uid).all()
            return user.credits, bool(user.email_verified), [(r.reason, r.delta) for r in rows]

    def test_config_value(self):
        self.assertEqual(self._old, 1)

    def test_no_grant_at_signup_or_while_unverified(self):
        uid = self._register()
        self.assertEqual(self._state(uid), (0, False, []))
        headers = {"Authorization": "Bearer " + self.main.create_access_token({"sub": uid})}
        with patch.object(self.main, "send_verification_email", new_callable=AsyncMock, return_value=True):
            self.assertEqual(self.client.post("/auth/resend-verification", headers=headers).status_code, 200)
        self.assertEqual(self._state(uid), (0, False, []))
        # A bad link verifies nothing and grants nothing.
        self.assertEqual(self.client.post("/auth/verify", params={"token": "garbage"}).status_code, 400)
        self.assertEqual(self._state(uid), (0, False, []))

    def test_grant_on_verify_with_ledger_entry(self):
        uid = self._register()
        res = self.client.post("/auth/verify", params={"token": create_email_token(uid)})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self._state(uid), (1, True, [("signup_bonus", 1)]))

    def test_email_link_page_grants_and_says_so(self):
        uid = self._register()
        res = self.client.post("/auth/verify/confirm", data={"token": create_email_token(uid)})
        self.assertEqual(res.status_code, 200)
        self.assertIn("free credit", res.text)
        self.assertEqual(self._state(uid), (1, True, [("signup_bonus", 1)]))
        # The second click still confirms the email, without promising a credit.
        again = self.client.post("/auth/verify/confirm", data={"token": create_email_token(uid)})
        self.assertEqual(again.status_code, 200)
        self.assertNotIn("free credit", again.text)

    def test_opening_the_link_verifies_nothing_until_the_button_is_pressed(self):
        """A mail scanner opens every link in a message: the GET shows the
        confirm button and changes nothing."""
        uid = self._register()
        token = create_email_token(uid)
        for _ in range(3):
            page = self.client.get("/auth/verify", params={"token": token})
            self.assertEqual(page.status_code, 200)
            self.assertIn('action="/auth/verify/confirm"', page.text)
            self.assertIn(token, page.text)
            self.assertIn("form-action 'self'", page.headers["content-security-policy"])
        self.assertEqual(self._state(uid), (0, False, []))
        self.assertEqual(self.client.get("/auth/verify", params={"token": "garbage"}).status_code, 400)
        # The button's POST comes from the API's own origin, whatever APP_BASE_URL says.
        done = self.client.post("/auth/verify/confirm", data={"token": token},
                                headers={"Origin": "http://testserver"})
        self.assertEqual(done.status_code, 200, done.text)
        self.assertEqual(self._state(uid), (1, True, [("signup_bonus", 1)]))
        self.assertEqual(self.client.post("/auth/verify/confirm", data={"token": "garbage"}).status_code, 400)

    def test_no_double_grant(self):
        uid = self._register()
        token = create_email_token(uid)
        for _ in range(3):  # same link clicked repeatedly
            self.assertEqual(self.client.post("/auth/verify", params={"token": token}).status_code, 200)
        self.client.post("/auth/verify/confirm", data={"token": create_email_token(uid)})  # a fresh link
        headers = {"Authorization": "Bearer " + self.main.create_access_token({"sub": uid})}
        with patch.object(self.main, "send_verification_email", new_callable=AsyncMock) as send:
            self.assertTrue(self.client.post("/auth/resend-verification", headers=headers).json()["email_verified"])
            send.assert_not_called()
        self.assertEqual(self._state(uid), (1, True, [("signup_bonus", 1)]))

    def test_no_grant_when_unverified_again_and_reverified(self):
        """The ledger, not the verified flag, is what makes it once per user."""
        uid = self._register()
        self.client.post("/auth/verify", params={"token": create_email_token(uid)})
        with self.Session() as db:
            db.get(User, uid).email_verified = False
            db.commit()
        self.client.post("/auth/verify", params={"token": create_email_token(uid)})
        self.assertEqual(self._state(uid), (1, True, [("signup_bonus", 1)]))

    def test_already_verified_account_gets_nothing(self):
        """Accounts verified before the bonus existed (grandfathered) don't get
        one by opening an old link — there is no unverified→verified step."""
        with self.Session() as db:
            user = User(email="old@example.com", password_hash="x", credits=4, email_verified=True)
            db.add(user)
            db.commit()
            uid = user.id
        self.client.post("/auth/verify", params={"token": create_email_token(uid)})
        self.assertEqual(self._state(uid), (4, True, []))

    def test_new_google_account_gets_bonus_once(self):
        claims = {"sub": "G1", "email": "new@gmail.com", "email_verified": True}
        with patch.object(self.main, "verify_google_id_token", return_value=claims):
            first = self.client.post("/auth/google", json={"credential": "tok"})
            second = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(first.json()["user"]["credits"], 1)
        self.assertEqual(second.json()["user"]["credits"], 1)
        self.assertEqual(self._state(first.json()["user"]["id"]), (1, True, [("signup_bonus", 1)]))

    def test_google_verifying_an_unverified_account_grants_once(self):
        uid = self._register("bob@gmail.com")
        claims = {"sub": "G2", "email": "bob@gmail.com", "email_verified": True}
        with patch.object(self.main, "verify_google_id_token", return_value=claims):
            res = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(res.json()["user"]["credits"], 1)
        self.client.post("/auth/verify", params={"token": create_email_token(uid)})
        self.assertEqual(self._state(uid), (1, True, [("signup_bonus", 1)]))

    def test_deleting_the_user_deletes_their_ledger_rows(self):
        """SQLite reuses a deleted user's id; a leftover signup_bonus row would
        deny the next account with that id its bonus."""
        from auth import get_current_user
        uid = self._register()
        self.client.post("/auth/verify", params={"token": create_email_token(uid)})
        with self.Session() as db:
            admin = User(email="admin@test.io", password_hash="x", is_admin=True, email_verified=True)
            db.add(admin)
            db.commit()
            db.refresh(admin)
            db.expunge(admin)
        self.main.app.dependency_overrides[get_current_user] = lambda: admin
        self.assertEqual(self.client.delete(f"/admin/users/{uid}").status_code, 200)
        with self.Session() as db:
            self.assertEqual(db.query(CreditLedger).count(), 0)

    def test_zero_config_grants_nothing(self):
        self.main.SIGNUP_FREE_CREDITS = 0
        uid = self._register()
        self.client.post("/auth/verify", params={"token": create_email_token(uid)})
        self.assertEqual(self._state(uid), (0, True, []))

    # ── One free credit per signup IP ────────────────────────────────────────

    def _set_ip(self, uid, ip):
        with self.Session() as db:
            db.get(User, uid).signup_ip = ip
            db.commit()

    def test_second_account_from_same_ip_gets_no_bonus(self):
        first = self._register("first@gmail.com")
        second = self._register("second@gmail.com")
        self._set_ip(first, "78.154.15.11")
        self._set_ip(second, "78.154.15.11")
        self.client.post("/auth/verify", params={"token": create_email_token(first)})
        res = self.client.post("/auth/verify", params={"token": create_email_token(second)})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["signup_bonus"], 0)
        self.assertEqual(self._state(first), (1, True, [("signup_bonus", 1)]))
        self.assertEqual(self._state(second), (0, True, []))  # verified, just no free credit

    def test_email_link_page_does_not_promise_a_credit_on_a_claimed_ip(self):
        first = self._register("first@gmail.com")
        second = self._register("second@gmail.com")
        self._set_ip(first, "78.154.15.11")
        self._set_ip(second, "78.154.15.11")
        self.client.post("/auth/verify/confirm", data={"token": create_email_token(first)})
        res = self.client.post("/auth/verify/confirm", data={"token": create_email_token(second)})
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("credit added", res.text)
        self.assertEqual(self._state(second), (0, True, []))

    def test_different_ips_each_get_the_bonus(self):
        """Each verifies from its own network too: since 2026-11-16 the network
        an account verifies from counts like its signup network
        (tests/test_anti_farming.py)."""
        first = self._register("first@gmail.com")
        second = self._register("second@gmail.com")
        self._set_ip(first, "78.154.15.11")
        self._set_ip(second, "93.123.4.5")
        for uid, ip in ((first, "78.154.15.11"), (second, "93.123.4.5")):
            with patch.object(self.main, "client_ip", return_value=ip):
                self.client.post("/auth/verify", params={"token": create_email_token(uid)})
            self.assertEqual(self._state(uid), (1, True, [("signup_bonus", 1)]))

    def test_unknown_or_missing_ip_never_blocks(self):
        """'unknown' (no peer address) and NULL (accounts from before the
        column existed) are not a network — they must not share one bonus.
        (Verified with no address either: the verify network counts too.)"""
        for ip in ("unknown", None):
            a = self._register(f"a-{ip}@gmail.com")
            b = self._register(f"b-{ip}@gmail.com")
            self._set_ip(a, ip)
            self._set_ip(b, ip)
            for uid in (a, b):
                with patch.object(self.main, "client_ip", return_value="unknown"):
                    self.client.post("/auth/verify", params={"token": create_email_token(uid)})
                self.assertEqual(self._state(uid), (1, True, [("signup_bonus", 1)]))

    def test_unverified_account_on_the_ip_does_not_block_the_first_to_verify(self):
        """The bonus goes to whichever account on the IP verifies first."""
        early = self._register("early@gmail.com")
        late = self._register("late@gmail.com")
        self._set_ip(early, "78.154.15.11")
        self._set_ip(late, "78.154.15.11")
        self.client.post("/auth/verify", params={"token": create_email_token(late)})
        self.client.post("/auth/verify", params={"token": create_email_token(early)})
        self.assertEqual(self._state(late), (1, True, [("signup_bonus", 1)]))
        self.assertEqual(self._state(early), (0, True, []))

    def test_new_google_account_from_a_claimed_ip_gets_no_bonus(self):
        first = self._register("first@gmail.com")
        self.client.post("/auth/verify", params={"token": create_email_token(first)})
        with self.Session() as db:
            ip = db.get(User, first).signup_ip  # the TestClient's own address
        self.assertTrue(ip and ip != "unknown")
        claims = {"sub": "G9", "email": "other@gmail.com", "email_verified": True}
        with patch.object(self.main, "verify_google_id_token", return_value=claims):
            res = self.client.post("/auth/google", json={"credential": "tok"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["user"]["credits"], 0)
        self.assertEqual(self._state(res.json()["user"]["id"]), (0, True, []))

    def test_deleting_the_rewarded_account_frees_the_ip(self):
        from auth import get_current_user
        first = self._register("first@gmail.com")
        second = self._register("second@gmail.com")
        self._set_ip(first, "78.154.15.11")
        self._set_ip(second, "78.154.15.11")
        self.client.post("/auth/verify", params={"token": create_email_token(first)})
        with self.Session() as db:
            admin = User(email="admin@test.io", password_hash="x", is_admin=True, email_verified=True)
            db.add(admin)
            db.commit()
            db.refresh(admin)
            db.expunge(admin)
        self.main.app.dependency_overrides[get_current_user] = lambda: admin
        self.assertEqual(self.client.delete(f"/admin/users/{first}").status_code, 200)
        self.client.post("/auth/verify", params={"token": create_email_token(second)})
        self.assertEqual(self._state(second), (1, True, [("signup_bonus", 1)]))


class SignupBonusGateTest(unittest.TestCase):
    def setUp(self):
        self._old = main.SIGNUP_FREE_CREDITS
        main.SIGNUP_FREE_CREDITS = 1

    def tearDown(self):
        main.SIGNUP_FREE_CREDITS = self._old

    def test_stale_unverified_object_cannot_grant_twice(self):
        """Two requests that both loaded the user while unverified (the link
        clicked twice at once): the conditional UPDATE lets only one through."""
        db, _ = make_session()
        user = make_user(db, credits=0, email_verified=False)
        self.assertEqual(main._verify_and_grant(db, user), 1)
        db.commit()
        stale = User(id=user.id, email=user.email, email_verified=False)
        self.assertEqual(main._verify_and_grant(db, stale), 0)
        db.commit()
        db.refresh(user)
        self.assertEqual(user.credits, 1)
        self.assertEqual(db.query(CreditLedger).count(), 1)

    def test_database_refuses_a_second_signup_bonus_row(self):
        db, _ = make_session()
        user = make_user(db)
        db.add(CreditLedger(user_id=user.id, delta=1, reason="signup_bonus"))
        db.commit()
        db.add(CreditLedger(user_id=user.id, delta=1, reason="signup_bonus"))
        with self.assertRaises(IntegrityError):
            db.commit()
        db.rollback()
        # Other reasons are not limited to one row per user.
        db.add(CreditLedger(user_id=user.id, delta=2, reason="other"))
        db.add(CreditLedger(user_id=user.id, delta=2, reason="other"))
        db.commit()

    def test_launch_bonus_still_counts_paying_customers_only(self):
        old_limit, old_bonus = main.LAUNCH_BONUS_LIMIT, main.LAUNCH_BONUS_CREDITS
        main.LAUNCH_BONUS_LIMIT, main.LAUNCH_BONUS_CREDITS = 10, 3
        try:
            db, _ = make_session()
            free = make_user(db, email="free@test.io", email_verified=False)
            payer = make_user(db, email="payer@test.io", email_verified=False)
            for u in (free, payer):
                main._verify_and_grant(db, u)
            db.commit()
            self.assertEqual(db.query(LaunchBonus).count(), 0)  # verifying is not paying
            main._apply_credit_purchase(db, checkout_event(payer.id, 10))
            db.refresh(free)
            db.refresh(payer)
            self.assertEqual(free.credits, 1)
            self.assertEqual(payer.credits, 1 + 10 + 3)          # bonus, pack, launch bonus
            self.assertEqual(db.query(LaunchBonus).count(), 1)
        finally:
            main.LAUNCH_BONUS_LIMIT, main.LAUNCH_BONUS_CREDITS = old_limit, old_bonus


if __name__ == "__main__":
    unittest.main()
