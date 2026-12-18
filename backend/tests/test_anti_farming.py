"""Anti-farming and the admin ban (2026-11-16; spec
docs/superpowers/specs/2026-11-16-anti-farming-design.md).

One free credit per person: email aliases are one address, disposable domains
(and their subdomains) are refused, an IPv6 /64 is one network, a device id the
page keeps is one device — a second account on any of them still signs up and
can buy, it only gets no free credit, and says so. An admin can ban an account
(and the accounts linked to it), lift a ban, and take back an unspent bonus.

Run directly:  python3 tests/test_anti_farming.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import security  # noqa: E402


class CanonicalEmailTest(unittest.TestCase):
    def test_gmail_dots_and_tags_are_one_inbox(self):
        for alias in ("John.Doe@gmail.com", "johndoe+farm1@gmail.com", "j.o.h.n.d.o.e+x+y@GMAIL.com",
                      " johndoe@googlemail.com ", "john.doe+1@googlemail.com"):
            self.assertEqual(security.canonical_email(alias), "johndoe@gmail.com", alias)

    def test_tag_is_stripped_for_every_domain_but_dots_only_for_gmail(self):
        self.assertEqual(security.canonical_email("Bob.Smith+rpforge@abv.bg"), "bob.smith@abv.bg")
        self.assertEqual(security.canonical_email("bob.smith@outlook.com"), "bob.smith@outlook.com")
        self.assertEqual(security.canonical_email("a+b@company.co.uk"), "a@company.co.uk")

    def test_a_local_part_that_is_only_a_tag_keeps_its_text(self):
        self.assertEqual(security.canonical_email("+tag@example.com"), "+tag@example.com")

    def test_not_an_address_is_only_normalised(self):
        self.assertEqual(security.canonical_email("  Not-An-Email "), "not-an-email")
        self.assertEqual(security.canonical_email(""), "")


class DisposableDomainTest(unittest.TestCase):
    def test_the_vendored_list_is_loaded(self):
        self.assertGreater(len(security.disposable_domains()), 100_000)
        self.assertTrue(security.is_disposable_email("someone@mailinator.com"))
        self.assertTrue(security.is_disposable_email("someone@yopmail.com"))

    def test_subdomains_of_a_listed_domain_are_disposable(self):
        for addr in ("x@inbox.mailinator.com", "x@a.b.c.yopmail.com", "x@USER.33mail.com"):
            self.assertTrue(security.is_disposable_email(addr), addr)

    def test_a_domain_that_only_ends_like_a_listed_one_is_not(self):
        self.assertFalse(security.is_disposable_email("x@rpforgemailinator.com"))  # notmailinator.com is listed itself
        self.assertFalse(security.is_disposable_email("x@com"))

    def test_the_old_hardcoded_alias_services_stay_blocked(self):
        self.assertTrue(security.is_disposable_email("me@33mail.com"))
        self.assertTrue(security.is_disposable_email("me@burnermail.io"))

    def test_real_providers_are_never_disposable(self):
        for domain in security.disposable_allowlist():
            self.assertFalse(security.is_disposable_email(f"someone@{domain}"), domain)
        for domain in ("gmail.com", "abv.bg", "mail.bg", "outlook.com", "proton.me", "icloud.com"):
            self.assertIn(domain, security.disposable_allowlist())

    def test_the_most_specific_match_wins_and_the_allowlist_beats_a_list(self):
        blocked = frozenset({"gmail.com", "temp.example.org", "example.net"})
        allowed = frozenset({"gmail.com", "example.org", "safe.example.net"})
        verdict = security.domain_is_disposable
        self.assertFalse(verdict("gmail.com", blocked, allowed))         # listed and allowed: allowed
        self.assertFalse(verdict("sub.gmail.com", blocked, allowed))
        self.assertTrue(verdict("temp.example.org", blocked, allowed))   # a listed subdomain of an allowed one
        self.assertTrue(verdict("x.temp.example.org", blocked, allowed))
        self.assertFalse(verdict("other.example.org", blocked, allowed))
        self.assertTrue(verdict("example.net", blocked, allowed))
        self.assertFalse(verdict("safe.example.net", blocked, allowed))  # an allowed subdomain of a listed one
        self.assertFalse(verdict("", blocked, allowed))


class NetworkKeyTest(unittest.TestCase):
    def test_ipv4_is_exact(self):
        self.assertEqual(security.network_key("203.0.113.5"), "203.0.113.5")
        self.assertNotEqual(security.network_key("203.0.113.5"), security.network_key("203.0.113.6"))

    def test_ipv6_is_its_64(self):
        a = security.network_key("2001:db8:1:2::1")
        b = security.network_key("2001:0db8:0001:0002:ffff:eeee:dddd:cccc")
        self.assertEqual(a, "2001:db8:1:2::/64")
        self.assertEqual(a, b)
        self.assertNotEqual(a, security.network_key("2001:db8:1:3::1"))

    def test_ipv4_mapped_ipv6_is_the_ipv4(self):
        self.assertEqual(security.network_key("::ffff:203.0.113.5"), "203.0.113.5")

    def test_unknown_is_no_network(self):
        for value in (None, "", "  ", "unknown", "UNKNOWN"):
            self.assertIsNone(security.network_key(value), value)

    def test_a_host_that_is_not_an_ip_is_its_own_key(self):
        """The test client's peer is 'testclient': it keeps matching itself."""
        self.assertEqual(security.network_key("testclient"), "testclient")


class DeviceIdTest(unittest.TestCase):
    def test_accepts_what_the_page_makes(self):
        uid = "3f2b8a6e-1c4d-4e8f-9a7b-0c1d2e3f4a5b"
        self.assertEqual(security.clean_device_id(uid), uid)
        self.assertEqual(security.clean_device_id("  " + uid + " "), uid)

    def test_refuses_anything_else(self):
        for value in (None, "", "short", "x" * 65, "has space inside 1234567890", "<script>alert(1)</script>",
                      "éééééééééééééééééé"):
            self.assertIsNone(security.clean_device_id(value), value)


class UserColumnsTest(unittest.TestCase):
    """The derived columns follow the model's own fields on every path that
    sets them: the constructor and a later assignment."""

    def test_canonical_email_and_networks_follow_their_sources(self):
        from models import User
        user = User(email="John.Doe+x@gmail.com", signup_ip="2001:db8:1:2::9", verify_ip="203.0.113.5")
        self.assertEqual(user.email_canonical, "johndoe@gmail.com")
        self.assertEqual(user.signup_net, "2001:db8:1:2::/64")
        self.assertEqual(user.verify_net, "203.0.113.5")
        user.email = "bob@abv.bg"
        user.signup_ip = "unknown"
        user.verify_ip = None
        self.assertEqual(user.email_canonical, "bob@abv.bg")
        self.assertIsNone(user.signup_net)
        self.assertIsNone(user.verify_net)


class MigrationTest(unittest.TestCase):
    """_migrate_anti_farming on a database from before it: the columns and
    indexes appear, old rows get their canonical email and signup network, and
    a second run changes nothing."""

    OLD_USERS = ("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR NOT NULL UNIQUE, "
                 "password_hash VARCHAR, credits INTEGER NOT NULL DEFAULT 0, "
                 "email_verified BOOLEAN NOT NULL DEFAULT 0, signup_ip VARCHAR, created_at DATETIME)")
    OLD_LEDGER = ("CREATE TABLE credit_ledger (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
                  "delta INTEGER NOT NULL, reason VARCHAR NOT NULL, created_at DATETIME)")

    def _old_db(self):
        from sqlalchemy import create_engine, text
        from sqlalchemy.pool import StaticPool
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        with engine.begin() as conn:
            conn.execute(text(self.OLD_USERS))
            conn.execute(text(self.OLD_LEDGER))
            conn.execute(text("INSERT INTO users (id, email, signup_ip) VALUES "
                              "(1, 'john.doe+a@gmail.com', '2001:db8:1:2::1'), "
                              "(2, 'johndoe@googlemail.com', '2001:db8:1:2::ffff'), "
                              "(3, 'bob+x@abv.bg', '203.0.113.5'), "
                              "(4, 'old@example.com', NULL), "
                              "(5, 'nobody@example.com', 'unknown')"))
        return engine

    def _rows(self, engine):
        from sqlalchemy import text
        with engine.connect() as conn:
            return {r.id: (r.email, r.email_canonical, r.signup_net) for r in conn.execute(
                text("SELECT id, email, email_canonical, signup_net FROM users ORDER BY id"))}

    def test_columns_indexes_and_backfill(self):
        from sqlalchemy import inspect
        import models
        engine = self._old_db()
        models._migrate_anti_farming(engine)
        inspector = inspect(engine)
        columns = {c["name"] for c in inspector.get_columns("users")}
        for name in ("email_canonical", "signup_net", "verify_ip", "verify_net", "signup_device", "last_device",
                     "last_device_at", "bonus_withheld_at", "bonus_withheld_reason", "signup_flagged_at",
                     "signup_flag_reason", "banned_at", "ban_reason"):
            self.assertIn(name, columns)
        indexes = {i["name"] for i in inspector.get_indexes("users")}
        for name in ("ix_users_email_canonical", "ix_users_signup_net", "ix_users_verify_net",
                     "ix_users_signup_device", "ix_users_last_device"):
            self.assertIn(name, indexes)
        self.assertIn("uq_credit_ledger_bonus_revoked", {i["name"] for i in inspector.get_indexes("credit_ledger")})
        self.assertEqual(self._rows(engine), {
            1: ("john.doe+a@gmail.com", "johndoe@gmail.com", "2001:db8:1:2::/64"),   # the email is kept as typed
            2: ("johndoe@googlemail.com", "johndoe@gmail.com", "2001:db8:1:2::/64"),
            3: ("bob+x@abv.bg", "bob@abv.bg", "203.0.113.5"),
            4: ("old@example.com", "old@example.com", None),
            5: ("nobody@example.com", "nobody@example.com", None),
        })
        before = self._rows(engine)
        models._migrate_anti_farming(engine)     # every startup runs it: a second run is a no-op
        self.assertEqual(self._rows(engine), before)

    def test_bonus_revoked_is_once_per_user_in_the_database(self):
        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError
        import models
        engine = self._old_db()
        models._migrate_anti_farming(engine)
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO credit_ledger (user_id, delta, reason) VALUES (1, -1, 'bonus_revoked')"))
        with self.assertRaises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO credit_ledger (user_id, delta, reason) VALUES (1, -1, 'bonus_revoked')"))

    def test_a_fresh_database_gets_the_same_indexes_from_create_all(self):
        from sqlalchemy import create_engine, inspect
        import models
        engine = create_engine("sqlite://")
        models.Base.metadata.create_all(engine)
        models._migrate_anti_farming(engine)
        inspector = inspect(engine)
        self.assertIn("ix_users_email_canonical", {i["name"] for i in inspector.get_indexes("users")})
        self.assertIn("uq_credit_ledger_bonus_revoked", {i["name"] for i in inspector.get_indexes("credit_ledger")})


# ─── Endpoints ────────────────────────────────────────────────────────────────

DEVICE_A = "aaaaaaaa-1111-4aaa-8aaa-aaaaaaaaaaaa"
DEVICE_B = "bbbbbbbb-2222-4bbb-8bbb-bbbbbbbbbbbb"
DEVICE_C = "cccccccc-3333-4ccc-8ccc-cccccccccccc"


class _Api(unittest.TestCase):
    """A fresh database behind the real app. The client IP comes from the
    header production trusts (CLIENT_IP_HEADER = cf-connecting-ip), so each
    request says which network it is from."""

    def setUp(self):
        from unittest.mock import AsyncMock, patch
        from test_google_login import _client
        from rate_limit import api_limiter, login_limiter, register_limiter
        self.client, self.Session, self.main = _client()
        self.main.app.dependency_overrides[self.main.limit_register] = lambda: None
        for limiter in (api_limiter, login_limiter, register_limiter, self.main.verification_resend_limiter):
            limiter.reset()
        self._old_free = self.main.SIGNUP_FREE_CREDITS
        self.main.SIGNUP_FREE_CREDITS = 1
        self._old_header = os.environ.get("CLIENT_IP_HEADER")
        os.environ["CLIENT_IP_HEADER"] = "cf-connecting-ip"
        self._mail = patch.object(self.main, "send_verification_email", new_callable=AsyncMock, return_value=True)
        self._mail.start()

    def tearDown(self):
        self._mail.stop()
        self.main.SIGNUP_FREE_CREDITS = self._old_free
        if self._old_header is None:
            os.environ.pop("CLIENT_IP_HEADER", None)
        else:
            os.environ["CLIENT_IP_HEADER"] = self._old_header
        self.main.app.dependency_overrides.clear()

    @staticmethod
    def headers(ip, device=None, token=None):
        h = {"cf-connecting-ip": ip}
        if device:
            h["X-Device-Id"] = device
        if token:
            h["Authorization"] = f"Bearer {token}"
        return h

    def register(self, email, ip="198.51.100.1", device=None, expect=200):
        res = self.client.post("/auth/register", json={"email": email, "password": "secret123"},
                               headers=self.headers(ip, device))
        self.assertEqual(res.status_code, expect, res.text)
        return res.json()["user"]["id"] if expect == 200 else res

    def verify(self, uid, ip="198.51.100.1", device=None):
        from auth import create_email_token
        res = self.client.post("/auth/verify", json={"token": create_email_token(uid)},
                               headers=self.headers(ip, device))
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def google(self, sub, email, ip="198.51.100.1", device=None):
        from unittest.mock import patch
        claims = {"sub": sub, "email": email, "email_verified": True}
        with patch.object(self.main, "verify_google_id_token", return_value=claims):
            return self.client.post("/auth/google", json={"credential": "tok"}, headers=self.headers(ip, device))

    def row(self, uid):
        from models import User
        with self.Session() as db:
            user = db.get(User, uid)
            db.expunge(user)
            return user

    def bonus_rows(self, uid):
        from models import CreditLedger
        with self.Session() as db:
            return [(r.reason, r.delta) for r in db.query(CreditLedger).filter(CreditLedger.user_id == uid)
                    .order_by(CreditLedger.id)]

    def update(self, uid, **values):
        from models import User
        with self.Session() as db:
            user = db.get(User, uid)
            for k, v in values.items():
                setattr(user, k, v)
            db.commit()

    def make(self, email, **values):
        from models import User
        with self.Session() as db:
            user = User(email=email, password_hash=values.pop("password_hash", "x"), credits=values.pop("credits", 0),
                        email_verified=values.pop("email_verified", True), **values)
            db.add(user)
            db.commit()
            return user.id

    def token(self, uid):
        from auth import access_token_for
        return access_token_for(self.row(uid))


class AliasSignupTest(_Api):
    def test_a_gmail_alias_of_a_verified_account_is_refused(self):
        self.verify(self.register("John.Doe@gmail.com"))
        for alias in ("johndoe@gmail.com", "j.o.h.n.doe+farm@gmail.com", "johndoe+2@googlemail.com"):
            res = self.register(alias, expect=400)
            self.assertEqual(res.json()["detail"], "An account with this email already exists")
        # The exact address keeps the answer it always had.
        res = self.register("john.doe@gmail.com", expect=400)
        self.assertEqual(res.json()["detail"], "Email already registered")

    def test_a_tag_alias_is_refused_for_any_domain(self):
        self.verify(self.register("bob@abv.bg"))
        self.assertEqual(self.register("bob+rpforge@abv.bg", expect=400).json()["detail"],
                         "An account with this email already exists")
        self.register("bob.b@abv.bg")   # dots matter outside Gmail

    def test_an_unverified_alias_never_locks_the_inbox_owner_out(self):
        """Anyone can register v.ictim+x@gmail.com; only the inbox's owner can
        verify it. Until it is verified it blocks nobody: not a password
        signup, not a Google sign-in."""
        squat = self.register("v.ictim+x@gmail.com", ip="203.0.113.66")
        owner = self.register("victim@gmail.com", ip="198.51.100.66")
        self.assertNotEqual(owner, squat)
        google = self.google("G-victim", "victim2@gmail.com")      # an unrelated account
        self.assertEqual(google.status_code, 200)
        self.register("v.ictim+y@gmail.com", ip="192.0.2.66")       # still nobody verified
        self.verify(owner, ip="198.51.100.66")
        self.assertEqual(self.register("vic.tim@gmail.com", ip="192.0.2.67", expect=400).json()["detail"],
                         "An account with this email already exists")

    def test_a_google_sign_in_is_not_blocked_by_an_unverified_alias(self):
        squat = self.register("v.ictim+x@gmail.com", ip="203.0.113.66")
        res = self.google("G-victim", "victim@gmail.com", ip="198.51.100.66")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertNotEqual(res.json()["user"]["id"], squat)        # a fresh account, nothing of the squatter's
        self.assertEqual(res.json()["user"]["email"], "victim@gmail.com")

    def test_the_address_is_kept_as_typed_for_mail(self):
        uid = self.register("Bob.Smith+RP@Outlook.com")
        user = self.row(uid)
        self.assertEqual(user.email, "bob.smith+rp@outlook.com")
        self.assertEqual(user.email_canonical, "bob.smith@outlook.com")
        self.main.send_verification_email.assert_awaited()
        self.assertEqual(self.main.send_verification_email.await_args.args[0], "bob.smith+rp@outlook.com")

    def test_google_signs_in_to_the_gmail_account_spelt_another_way(self):
        """Gmail delivers john.doe@ and johndoe@ to one inbox and Google has just
        proved the inbox: that is the account, not a new one."""
        uid = self.register("john.doe@gmail.com")
        self.verify(uid)
        res = self.google("G-new", "johndoe@googlemail.com")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["user"]["id"], uid)
        self.assertEqual(self.row(uid).google_sub, "G-new")
        self.assertEqual(self.row(uid).email, "john.doe@gmail.com")
        from models import User
        with self.Session() as db:
            self.assertEqual(db.query(User).count(), 1)

    def test_a_new_google_account_with_a_verified_non_gmail_alias_is_refused(self):
        """Outside Gmail a +tag may be part of another mailbox: never linked."""
        self.verify(self.register("bob@company.io"))
        res = self.google("G-bob", "bob+x@company.io")
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual(res.json()["detail"], "An account with this email already exists")
        from models import User
        with self.Session() as db:
            self.assertEqual(db.query(User).count(), 1)

    def test_google_refuses_a_banned_gmail_account_spelt_another_way(self):
        uid = self.register("john.doe@gmail.com")
        self.verify(uid)
        self.update(uid, banned_at=self.main.datetime.utcnow())
        res = self.google("G-new", "johndoe@gmail.com")
        self.assertEqual(res.status_code, 403, res.text)
        self.assertIsNone(self.row(uid).google_sub)

    def test_google_still_links_the_exact_address_and_signs_in_its_own_account(self):
        uid = self.register("john.doe@gmail.com")
        res = self.google("G-1", "john.doe@gmail.com")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["user"]["id"], uid)
        again = self.google("G-1", "john.doe@gmail.com")
        self.assertEqual(again.json()["user"]["id"], uid)

    def test_disposable_subdomains_are_refused_at_signup(self):
        res = self.register("x@inbox.mailinator.com", expect=400)
        self.assertIn("Disposable", res.json()["detail"])


class AnySpellingTest(_Api):
    """An account is known by its inbox: signing in and a password reset work
    with another spelling of it (the reset still goes to the stored address),
    and wrong passwords count against the inbox however it is spelt."""

    def login(self, email, password="secret123", ip="198.51.100.1"):
        return self.client.post("/auth/login", json={"email": email, "password": password},
                                headers=self.headers(ip))

    def test_sign_in_with_another_spelling(self):
        uid = self.register("john.doe@gmail.com")
        res = self.login("JohnDoe+rpforge@googlemail.com")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["user"]["id"], uid)
        self.assertEqual(self.login("johndoe@gmail.com", "wrong-pass1").status_code, 401)

    def test_wrong_passwords_count_against_the_inbox_however_it_is_spelt(self):
        self.register("john.doe@gmail.com")
        for spelling in ("johndoe@gmail.com", "j.ohndoe@gmail.com", "jo.hndoe@gmail.com", "johndoe+1@gmail.com",
                         "johndoe+2@googlemail.com"):
            self.assertEqual(self.login(spelling, "wrong-pass1").status_code, 401)
        locked = self.login("john.doe@gmail.com")      # the right password, the stored spelling
        self.assertEqual(locked.status_code, 429, locked.text)

    def test_two_accounts_on_one_inbox_sign_in_only_by_their_own_address(self):
        a = self.make("johndoe@gmail.com", password_hash=self.main.hash_password("secret123"))
        self.make("john.doe@gmail.com", password_hash=self.main.hash_password("secret123"))
        self.assertEqual(self.login("j.ohn.doe@gmail.com").status_code, 401)   # which one? neither
        self.assertEqual(self.login("johndoe@gmail.com").json()["user"]["id"], a)

    def test_password_reset_with_another_spelling_goes_to_the_stored_address(self):
        from unittest.mock import AsyncMock, patch
        from rate_limit import forgot_email_limiter, forgot_limiter
        forgot_limiter.reset()
        forgot_email_limiter.reset()
        uid = self.register("john.doe@gmail.com")
        with patch.object(self.main, "send_password_reset_email", new_callable=AsyncMock, return_value=True) as send:
            res = self.client.post("/auth/forgot-password", json={"email": "JohnDoe@googlemail.com"},
                                   headers=self.headers("198.51.100.1"))
        self.assertEqual(res.json(), {"ok": True})
        send.assert_awaited_once()
        self.assertEqual(send.await_args.args[0], "john.doe@gmail.com")
        from auth import verify_password_reset_token
        self.assertEqual(verify_password_reset_token(send.await_args.args[1]), uid)


class NetworkBonusTest(_Api):
    def test_an_ipv6_64_is_one_network(self):
        first = self.register("first@gmail.com", ip="2001:db8:1:2::1")
        self.assertEqual(self.verify(first, ip="2001:db8:1:2::1")["signup_bonus"], 1)
        second = self.register("second@gmail.com", ip="2001:db8:1:2:aaaa:bbbb:cccc:dddd")
        out = self.verify(second, ip="2001:db8:1:2:aaaa:bbbb:cccc:dddd")
        self.assertEqual((out["signup_bonus"], out["bonus_withheld"]), (0, True))
        self.assertEqual(self.row(second).bonus_withheld_reason, "network")
        self.assertEqual(self.bonus_rows(second), [])
        third = self.register("third@gmail.com", ip="2001:db8:1:3::1")    # the next /64
        self.assertEqual(self.verify(third, ip="2001:db8:1:3::1")["signup_bonus"], 1)

    def test_ipv4_is_exact(self):
        a = self.register("a@gmail.com", ip="203.0.113.5")
        b = self.register("b@gmail.com", ip="203.0.113.6")
        self.assertEqual(self.verify(a, ip="203.0.113.5")["signup_bonus"], 1)
        self.assertEqual(self.verify(b, ip="203.0.113.6")["signup_bonus"], 1)

    def test_verifying_from_a_rewarded_network_withholds_the_bonus(self):
        rewarded = self.register("home@gmail.com", ip="203.0.113.5")
        self.verify(rewarded, ip="203.0.113.5")
        other = self.register("phone@gmail.com", ip="198.51.100.77")
        out = self.verify(other, ip="203.0.113.5")      # signed up elsewhere, verified at home
        self.assertTrue(out["bonus_withheld"])
        self.assertEqual(self.row(other).verify_ip, "203.0.113.5")

    def test_a_rewarded_accounts_verify_network_counts_too(self):
        rewarded = self.register("one@gmail.com", ip="198.51.100.10")
        self.verify(rewarded, ip="2001:db8:9:9::1")     # verified on another network
        other = self.register("two@gmail.com", ip="2001:db8:9:9::77")
        self.assertTrue(self.verify(other, ip="192.0.2.200")["bonus_withheld"])

    def test_a_shared_network_still_signs_up_logs_in_and_keeps_the_account(self):
        self.verify(self.register("a@gmail.com", ip="203.0.113.5"), ip="203.0.113.5")
        uid = self.register("b@gmail.com", ip="203.0.113.5")
        self.verify(uid, ip="203.0.113.5")
        res = self.client.post("/auth/login", json={"email": "b@gmail.com", "password": "secret123"},
                               headers=self.headers("203.0.113.5"))
        self.assertEqual(res.status_code, 200, res.text)
        me = self.client.get("/auth/me", headers={"Authorization": f"Bearer {res.json()['access_token']}"})
        self.assertEqual(me.status_code, 200)
        self.assertTrue(me.json()["email_verified"])
        self.assertTrue(me.json()["signup_bonus_withheld"])

    def test_unknown_networks_never_match(self):
        from unittest.mock import patch
        from auth import create_email_token
        a = self.make("a@gmail.com", email_verified=False, signup_ip="unknown")
        b = self.make("b@gmail.com", email_verified=False, signup_ip="unknown")
        with patch.object(self.main, "client_ip", return_value="unknown"):
            for uid, device in ((a, DEVICE_C), (b, DEVICE_B)):
                res = self.client.post("/auth/verify", json={"token": create_email_token(uid)},
                                       headers={"X-Device-Id": device})
                self.assertEqual(res.json()["signup_bonus"], 1, uid)
        self.assertEqual((self.row(a).verify_net, self.row(b).verify_net), (None, None))


class DeviceBonusTest(_Api):
    def test_a_device_that_got_the_bonus_gets_no_second_one(self):
        first = self.register("first@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        self.verify(first, ip="203.0.113.5", device=DEVICE_A)
        second = self.register("second@gmail.com", ip="198.51.100.9", device=DEVICE_A)   # other network
        out = self.verify(second, ip="198.51.100.9", device=DEVICE_A)
        self.assertTrue(out["bonus_withheld"])
        self.assertEqual(self.row(second).bonus_withheld_reason, "device")
        self.assertEqual(self.row(second).signup_device, DEVICE_A)

    def test_the_verifying_device_counts(self):
        first = self.register("first@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        self.verify(first, ip="203.0.113.5", device=DEVICE_A)
        second = self.register("second@gmail.com", ip="198.51.100.9", device=DEVICE_B)
        self.assertTrue(self.verify(second, ip="198.51.100.9", device=DEVICE_A)["bonus_withheld"])

    def test_the_last_device_seen_at_sign_in_counts(self):
        first = self.register("first@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        self.verify(first, ip="203.0.113.5", device=DEVICE_A)
        second = self.register("second@gmail.com", ip="198.51.100.9", device=DEVICE_B)
        res = self.client.post("/auth/login", json={"email": "second@gmail.com", "password": "secret123"},
                               headers=self.headers("198.51.100.9", DEVICE_A))
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.row(second).last_device, DEVICE_A)
        self.assertTrue(self.verify(second, ip="198.51.100.9")["bonus_withheld"])

    def test_a_rewarded_accounts_last_device_counts(self):
        first = self.register("first@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        self.verify(first, ip="203.0.113.5", device=DEVICE_A)
        self.client.post("/auth/login", json={"email": "first@gmail.com", "password": "secret123"},
                         headers=self.headers("203.0.113.5", DEVICE_C))
        second = self.register("second@gmail.com", ip="198.51.100.9", device=DEVICE_C)
        self.assertTrue(self.verify(second, ip="198.51.100.9", device=DEVICE_C)["bonus_withheld"])

    def test_different_devices_on_different_networks_each_get_the_bonus(self):
        a = self.register("a@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        b = self.register("b@gmail.com", ip="198.51.100.9", device=DEVICE_B)
        self.assertEqual(self.verify(a, ip="203.0.113.5", device=DEVICE_A)["signup_bonus"], 1)
        self.assertEqual(self.verify(b, ip="198.51.100.9", device=DEVICE_B)["signup_bonus"], 1)

    def test_a_malformed_device_id_is_ignored(self):
        uid = self.register("a@gmail.com", device="<script>")
        self.assertIsNone(self.row(uid).signup_device)

    def test_a_banned_accounts_device_flags_the_signup_and_withholds_the_bonus(self):
        self.make("banned@gmail.com", signup_device=DEVICE_A, banned_at=self.main.datetime.utcnow(),
                  ban_reason="farm")
        uid = self.register("fresh@gmail.com", ip="198.51.100.9", device=DEVICE_A)
        user = self.row(uid)
        self.assertIsNotNone(user.signup_flagged_at)
        self.assertEqual(user.signup_flag_reason, "banned_device")
        self.assertTrue(self.verify(uid, ip="198.51.100.9", device=DEVICE_A)["bonus_withheld"])
        self.assertEqual(self.row(uid).bonus_withheld_reason, "flagged")

    def test_a_signup_on_a_banned_accounts_inbox_is_flagged(self):
        """A banned account that never verified doesn't block the address
        (nobody proved the inbox), but a new account on it is flagged at once
        and gets no credit."""
        self.make("farm+1@gmail.com", email_verified=False, banned_at=self.main.datetime.utcnow())
        uid = self.register("f.arm+2@googlemail.com", ip="198.51.100.9")
        user = self.row(uid)
        self.assertEqual(user.signup_flag_reason, "banned_email")
        self.assertIsNotNone(user.signup_flagged_at)
        self.assertTrue(self.verify(uid, ip="198.51.100.9")["bonus_withheld"])
        self.assertEqual(self.row(uid).bonus_withheld_reason, "flagged")

    def test_verifying_from_a_banned_device_flags_the_account(self):
        self.make("banned@gmail.com", last_device=DEVICE_A, banned_at=self.main.datetime.utcnow())
        uid = self.register("fresh@gmail.com", ip="198.51.100.9", device=DEVICE_B)
        self.assertIsNone(self.row(uid).signup_flagged_at)
        self.assertTrue(self.verify(uid, ip="198.51.100.9", device=DEVICE_A)["bonus_withheld"])
        user = self.row(uid)
        self.assertEqual((user.bonus_withheld_reason, user.signup_flag_reason), ("banned_device", "banned_device"))

    def test_an_account_on_an_inbox_that_already_got_the_credit_gets_none(self):
        """Two accounts on one inbox can exist (made before this rule, or the
        first one unverified when the second signed up): one credit for both."""
        first = self.register("john.doe+a@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        second = self.register("johndoe@googlemail.com", ip="198.51.100.9", device=DEVICE_B)
        self.assertEqual(self.verify(first, ip="203.0.113.5", device=DEVICE_A)["signup_bonus"], 1)
        out = self.verify(second, ip="198.51.100.9", device=DEVICE_B)
        self.assertTrue(out["bonus_withheld"])
        self.assertEqual(self.row(second).bonus_withheld_reason, "email")

    def test_a_banned_account_with_the_same_canonical_email_withholds_it(self):
        """Two aliases can both exist from before the canonical column; a ban
        on one keeps the other from the free credit."""
        self.make("johndoe@gmail.com", banned_at=self.main.datetime.utcnow())
        uid = self.make("john.doe@gmail.com", email_verified=False, signup_ip="198.51.100.9")
        from auth import create_email_token
        res = self.client.post("/auth/verify", json={"token": create_email_token(uid)},
                               headers=self.headers("198.51.100.9"))
        self.assertTrue(res.json()["bonus_withheld"])
        self.assertEqual(self.row(uid).bonus_withheld_reason, "banned_email")

    def test_a_new_google_account_on_a_rewarded_device_gets_no_bonus(self):
        first = self.register("first@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        self.verify(first, ip="203.0.113.5", device=DEVICE_A)
        res = self.google("G-2", "other@gmail.com", ip="198.51.100.9", device=DEVICE_A)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["user"]["credits"], 0)
        self.assertTrue(res.json()["user"]["signup_bonus_withheld"])
        user = self.row(res.json()["user"]["id"])
        self.assertEqual((user.signup_device, user.verify_ip), (DEVICE_A, "198.51.100.9"))


class SignupVelocityTest(_Api):
    def test_the_fourth_account_from_one_network_in_a_day_is_429(self):
        for i in range(3):
            self.register(f"u{i}@gmail.com", ip="203.0.113.5")
        res = self.register("u3@gmail.com", ip="203.0.113.5", expect=429)
        detail = res.json()["detail"]
        self.assertEqual(detail["error"], "signup_network_limit")
        self.assertIn("Too many new accounts from this network", detail["message"])
        wait = int(res.headers["Retry-After"])
        self.assertTrue(23 * 3600 < wait <= 24 * 3600, wait)
        self.register("other@gmail.com", ip="198.51.100.9")            # another network is free

    def test_an_ipv6_64_shares_one_cap(self):
        for i in range(3):
            self.register(f"u{i}@gmail.com", ip=f"2001:db8:5:5::{i + 1}")
        self.register("u3@gmail.com", ip="2001:db8:5:5:ffff::1", expect=429)
        self.register("u4@gmail.com", ip="2001:db8:5:6::1")

    def test_accounts_older_than_the_window_do_not_count(self):
        ids = [self.register(f"u{i}@gmail.com", ip="203.0.113.5") for i in range(3)]
        self.update(ids[0], created_at=self.main.datetime.utcnow() - self.main.timedelta(hours=25))
        self.register("u3@gmail.com", ip="203.0.113.5")
        self.register("u4@gmail.com", ip="203.0.113.5", expect=429)

    def test_the_wait_is_until_the_oldest_ages_out(self):
        ids = [self.register(f"u{i}@gmail.com", ip="203.0.113.5") for i in range(3)]
        self.update(ids[0], created_at=self.main.datetime.utcnow() - self.main.timedelta(hours=23))
        wait = int(self.register("u3@gmail.com", ip="203.0.113.5", expect=429).headers["Retry-After"])
        self.assertTrue(3500 < wait <= 3601, wait)

    def test_new_google_accounts_count_and_are_capped(self):
        for i in range(3):
            self.assertEqual(self.google(f"G{i}", f"g{i}@gmail.com", ip="203.0.113.5").status_code, 200)
        res = self.google("G3", "g3@gmail.com", ip="203.0.113.5")
        self.assertEqual(res.status_code, 429, res.text)
        # Signing in to an existing account is never capped.
        self.assertEqual(self.google("G0", "g0@gmail.com", ip="203.0.113.5").status_code, 200)

    def test_an_unknown_network_is_never_capped(self):
        os.environ.pop("CLIENT_IP_HEADER")
        from unittest.mock import patch
        with patch.object(self.main, "client_ip", return_value="unknown"):
            for i in range(5):
                self.register(f"u{i}@gmail.com")

    def test_the_cap_comes_from_the_settings(self):
        from unittest.mock import patch
        with patch.object(self.main, "SIGNUP_NETWORK_MAX", 1):
            self.register("a@gmail.com", ip="203.0.113.5")
            self.register("b@gmail.com", ip="203.0.113.5", expect=429)


class SignupRaceTest(_Api):
    """Requests sent at once: the checks and the insert run with no await
    between them, so the cap and the alias rule hold."""

    def _burst(self, bodies, ip):
        import asyncio
        import httpx

        async def run():
            transport = httpx.ASGITransport(app=self.main.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await asyncio.gather(*[client.post("/auth/register", json=body, headers=self.headers(ip))
                                              for body in bodies])
        return [r.status_code for r in asyncio.run(run())]

    def test_a_burst_from_one_network_gets_three_accounts(self):
        codes = self._burst([{"email": f"burst{i}@gmail.com", "password": "secret123"} for i in range(6)],
                            "203.0.113.77")
        self.assertEqual(sorted(codes), [200, 200, 200, 429, 429, 429])

    def test_a_burst_of_one_address_makes_one_account(self):
        codes = self._burst([{"email": "same@gmail.com", "password": "secret123"}] * 3, "203.0.113.78")
        self.assertEqual(sorted(codes), [200, 400, 400])


class HonestMessageTest(_Api):
    MESSAGE = "The free credit was already claimed from this network or device. You can still buy credits."

    def test_the_constant_is_the_brief_and_the_page_says_the_same(self):
        self.assertEqual(self.main.BONUS_WITHHELD_MESSAGE, self.MESSAGE)
        page = os.path.join(os.path.dirname(__file__), "..", "..", "frontend-react", "src", "lib", "antiFarming.ts")
        with open(page, encoding="utf-8") as f:
            self.assertIn(f"'{self.MESSAGE}'", f.read())

    def test_verify_and_me_say_it_when_withheld(self):
        self.verify(self.register("a@gmail.com", ip="203.0.113.5"), ip="203.0.113.5")
        uid = self.register("b@gmail.com", ip="203.0.113.5")
        out = self.verify(uid, ip="203.0.113.5")
        self.assertEqual(out, {"ok": True, "email_verified": True, "signup_bonus": 0, "bonus_withheld": True,
                               "message": self.MESSAGE, "newly_verified": True})
        me = self.client.get("/auth/me", headers={"Authorization": f"Bearer {self.token(uid)}"}).json()
        self.assertTrue(me["signup_bonus_withheld"])
        # A second click of the link still says it.
        self.assertTrue(self.verify(uid, ip="203.0.113.5")["bonus_withheld"])

    def test_nothing_is_said_when_the_bonus_is_granted(self):
        uid = self.register("a@gmail.com", ip="203.0.113.5")
        out = self.verify(uid, ip="203.0.113.5")
        self.assertEqual((out["signup_bonus"], out["bonus_withheld"], out["message"]), (1, False, None))
        me = self.client.get("/auth/me", headers={"Authorization": f"Bearer {self.token(uid)}"}).json()
        self.assertFalse(me["signup_bonus_withheld"])

    def test_the_old_backend_page_says_it_too(self):
        from auth import create_email_token
        self.verify(self.register("a@gmail.com", ip="203.0.113.5"), ip="203.0.113.5")
        uid = self.register("b@gmail.com", ip="203.0.113.5")
        page = self.client.post("/auth/verify/confirm", data={"token": create_email_token(uid)},
                                headers=self.headers("203.0.113.5"))
        self.assertEqual(page.status_code, 200)
        self.assertIn(self.MESSAGE, page.text)
        self.assertEqual(self.row(uid).verify_ip, "203.0.113.5")

    def test_the_query_string_form_still_works(self):
        from auth import create_email_token
        uid = self.register("a@gmail.com", ip="203.0.113.5")
        res = self.client.post("/auth/verify", params={"token": create_email_token(uid)},
                               headers=self.headers("203.0.113.5"))
        self.assertEqual(res.json()["signup_bonus"], 1)
        self.assertEqual(self.client.post("/auth/verify", json={"token": "garbage"}).status_code, 400)
        self.assertEqual(self.client.post("/auth/verify").status_code, 400)


class VerificationLinkTest(unittest.TestCase):
    def test_the_email_links_to_the_frontend_page_when_it_is_configured(self):
        import email_sender
        from unittest.mock import patch
        with patch.dict(os.environ, {"APP_FRONTEND_URL": "https://www.rpforge.co/"}):
            self.assertEqual(email_sender.verification_link("tok"), "https://www.rpforge.co/verify-email?token=tok")
        env = {k: v for k, v in os.environ.items() if k != "APP_FRONTEND_URL"}
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(email_sender.verification_link("tok").endswith("/auth/verify?token=tok"))


class _AdminApi(_Api):
    """_Api plus a signed-in admin with a live, just-re-authenticated 2FA
    session (tests/admin_session.py)."""

    def setUp(self):
        super().setUp()
        from admin_session import trust_admin_session
        trust_admin_session(self.main)
        self.admin = self.make("admin@rpforge.co", is_admin=True)
        self.admin_token = self.token(self.admin)

    def admin_post(self, path, body=None):
        return self.client.post(path, json=body or {}, headers={"Authorization": f"Bearer {self.admin_token}"})

    def admin_get(self, path):
        return self.client.get(path, headers={"Authorization": f"Bearer {self.admin_token}"})

    def assert_banned(self, res):
        self.assertEqual(res.status_code, 403, res.text)
        self.assertEqual(res.json()["detail"], {"error": "banned", "message": "Account suspended"})

    def row_id(self, email):
        from models import User
        with self.Session() as db:
            return db.query(User.id).filter(User.email == email).scalar()


class BanTest(_AdminApi):

    # ── The ban itself ──

    def test_every_signed_in_route_refuses_a_banned_account(self):
        """Walks the app: every route whose dependencies reach
        auth.get_current_user (or a deploy token) answers 403 for a banned
        account, before it reads anything else."""
        import re
        import deploy
        from auth import get_current_user
        from fastapi.routing import APIRoute
        from models import DeployServer

        uid = self.make("farm@gmail.com", credits=3, banned_at=self.main.datetime.utcnow(), ban_reason="farm")
        token = self.token(uid)
        with self.Session() as db:
            db.add(DeployServer(user_id=uid, server_id="srv_banned_000000", token_hash=deploy.hash_deploy_token("dtok")))
            db.commit()

        def reaches(dependant, target):
            return any(d.call is target or reaches(d, target) for d in dependant.dependencies)

        checked = {"user": 0, "deploy": 0}
        for route in self.main.app.routes:
            if not isinstance(route, APIRoute):
                continue
            kind = ("user" if reaches(route.dependant, get_current_user)
                    else "deploy" if reaches(route.dependant, deploy.get_deploy_server) else None)
            if kind is None:
                continue
            path = re.sub(r"\{[^}]+\}", "1", route.path)
            method = sorted(route.methods - {"HEAD", "OPTIONS"})[0]
            bearer = token if kind == "user" else "dtok"
            res = self.client.request(method, path, headers={"Authorization": f"Bearer {bearer}"})
            with self.subTest(route=f"{method} {route.path}"):
                self.assert_banned(res)
            checked[kind] += 1
        self.assertGreater(checked["user"], 60)
        self.assertGreaterEqual(checked["deploy"], 3)

    def test_sign_in_is_refused_only_with_the_right_password(self):
        self.register("farm@gmail.com")
        uid = self.row_id("farm@gmail.com")
        self.update(uid, banned_at=self.main.datetime.utcnow())
        wrong = self.client.post("/auth/login", json={"email": "farm@gmail.com", "password": "wrong-pass1"},
                                 headers=self.headers("198.51.100.1"))
        self.assertEqual(wrong.status_code, 401)
        self.assert_banned(self.client.post("/auth/login", json={"email": "farm@gmail.com", "password": "secret123"},
                                            headers=self.headers("198.51.100.1")))

    def test_google_sign_in_is_refused(self):
        uid = self.google("G-farm", "farm@gmail.com").json()["user"]["id"]
        self.update(uid, banned_at=self.main.datetime.utcnow())
        self.assert_banned(self.google("G-farm", "farm@gmail.com"))
        # Nor by a Google account with the same address that would link to it.
        self.assert_banned(self.google("G-other", "farm@gmail.com"))

    # ── Admin endpoints ──

    def test_ban_and_unban_are_logged_and_take_effect_at_once(self):
        uid = self.register("farm@gmail.com")
        token = self.token(uid)
        self.assertEqual(self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code, 200)
        res = self.admin_post(f"/admin/users/{uid}/ban", {"reason": "bonus farm"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["banned"], [uid])
        self.assertEqual(self.row(uid).ban_reason, "bonus farm")
        self.assert_banned(self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}))
        self.assertEqual(self.admin_post(f"/admin/users/{uid}/unban", {"reason": "appeal"}).status_code, 200)
        self.assertIsNone(self.row(uid).banned_at)
        self.assertEqual(self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code, 200)
        from models import AdminAction
        with self.Session() as db:
            actions = [(a.action, a.target_user_id, a.reason) for a in db.query(AdminAction)
                       .filter(AdminAction.action != "view").order_by(AdminAction.id)]
        self.assertEqual(actions, [("ban_user", uid, "bonus farm"), ("unban_user", uid, "appeal")])

    def test_ban_needs_a_reason_and_refuses_admins_and_yourself(self):
        uid = self.register("farm@gmail.com")
        self.assertEqual(self.admin_post(f"/admin/users/{uid}/ban", {"reason": ""}).status_code, 422)
        other_admin = self.make("ops@rpforge.co", is_admin=True)
        self.assertEqual(self.admin_post(f"/admin/users/{other_admin}/ban", {"reason": "x" * 5}).status_code, 400)
        self.assertEqual(self.admin_post(f"/admin/users/{self.admin}/ban", {"reason": "x" * 5}).status_code, 400)
        self.assertEqual(self.admin_post("/admin/users/999/ban", {"reason": "x" * 5}).status_code, 404)
        self.assertEqual(self.admin_post(f"/admin/users/{uid}/unban", {}).status_code, 409)   # not banned

    def test_ban_needs_a_fresh_code(self):
        from types import SimpleNamespace
        uid = self.register("farm@gmail.com")

        def stale(user=__import__("fastapi").Depends(self.main.get_current_user)):
            now = self.main.admin_security.utcnow()
            return SimpleNamespace(id=None, user_id=user.id, created_at=now, last_seen_at=now,
                                   reauth_at=now - self.main.timedelta(hours=1))
        self.main.app.dependency_overrides[self.main.admin_session] = stale
        res = self.admin_post(f"/admin/users/{uid}/ban", {"reason": "bonus farm"})
        self.assertEqual(res.status_code, 401, res.text)
        self.assertEqual(res.json()["detail"]["error"], "reauth_required")
        self.assertIsNone(self.row(uid).banned_at)

    def test_non_admins_cannot_ban(self):
        uid = self.register("farm@gmail.com")
        other = self.register("other@gmail.com", ip="203.0.113.99")
        res = self.client.post(f"/admin/users/{uid}/ban", json={"reason": "x" * 5},
                               headers={"Authorization": f"Bearer {self.token(other)}"})
        self.assertEqual(res.status_code, 403)
        self.assertIsNone(self.row(uid).banned_at)

    def test_linked_accounts_by_email_network_and_device(self):
        main_id = self.register("john.doe@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        self.verify(main_id, ip="203.0.113.5", device=DEVICE_A)
        same_net = self.register("net@gmail.com", ip="203.0.113.5", device=DEVICE_B)
        same_dev = self.register("dev@gmail.com", ip="198.51.100.9", device=DEVICE_A)
        alias = self.make("johndoe@gmail.com", signup_ip="192.0.2.1")      # an alias from before the column
        self.register("stranger@gmail.com", ip="192.0.2.99", device=DEVICE_C)
        self.verify(same_net, ip="203.0.113.5")
        res = self.admin_get(f"/admin/users/{main_id}/linked")
        self.assertEqual(res.status_code, 200, res.text)
        out = res.json()
        self.assertEqual(out["user"]["id"], main_id)
        self.assertEqual(out["user"]["bonus"], "granted")
        linked = {a["id"]: a for a in out["linked"]}
        self.assertEqual(set(linked), {same_net, same_dev, alias})
        self.assertEqual(linked[same_net]["reasons"], ["network"])
        self.assertEqual(linked[same_dev]["reasons"], ["device"])
        self.assertEqual(linked[alias]["reasons"], ["email"])
        self.assertEqual(linked[same_net]["bonus"], "withheld")
        self.assertEqual(linked[same_dev]["bonus"], "none")
        for field in ("email", "created_at", "credits_used", "paid", "banned_at", "is_admin", "flagged"):
            self.assertIn(field, linked[same_net])

    def test_ban_plus_linked_bans_exactly_the_listed_linked_accounts(self):
        main_id = self.register("farm@gmail.com", ip="203.0.113.5", device=DEVICE_A)
        net = self.register("farm2@gmail.com", ip="203.0.113.5")
        dev = self.register("farm3@gmail.com", ip="198.51.100.9", device=DEVICE_A)
        stranger = self.register("stranger@gmail.com", ip="192.0.2.99")
        bad = self.admin_post(f"/admin/users/{main_id}/ban", {"reason": "farm", "linked_ids": [net, stranger]})
        self.assertEqual(bad.status_code, 400, bad.text)
        self.assertEqual(bad.json()["detail"]["error"], "not_linked")
        self.assertIsNone(self.row(main_id).banned_at)              # nothing happens on a refusal
        ok = self.admin_post(f"/admin/users/{main_id}/ban", {"reason": "farm", "linked_ids": [net, dev]})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(sorted(ok.json()["banned"]), sorted([main_id, net, dev]))
        for uid in (main_id, net, dev):
            self.assertIsNotNone(self.row(uid).banned_at)
        self.assertIsNone(self.row(stranger).banned_at)

    def test_ban_plus_linked_never_bans_an_admin(self):
        main_id = self.register("farm@gmail.com", ip="203.0.113.5")
        self.update(self.admin, signup_ip="203.0.113.5")
        res = self.admin_post(f"/admin/users/{main_id}/ban", {"reason": "farm", "linked_ids": [self.admin]})
        self.assertEqual(res.status_code, 400, res.text)
        self.assertIsNone(self.row(main_id).banned_at)

    def test_a_live_plan_is_set_to_end_and_a_stripe_failure_never_stops_the_ban(self):
        from unittest.mock import patch
        from models import Subscription
        uid = self.register("payer@gmail.com")
        with self.Session() as db:
            db.add(Subscription(id="sub-row-1", user_id=uid, stripe_subscription_id="sub_123", status="active",
                                credits_per_month=50, amount_cents=1600, currency="eur",
                                allowed_plans="[[50, 1600]]"))
            db.commit()
        with patch.object(self.main.stripe_handler, "set_cancel_at_period_end") as cancel:
            res = self.admin_post(f"/admin/users/{uid}/ban", {"reason": "chargeback fraud"})
        self.assertEqual(res.status_code, 200, res.text)
        cancel.assert_called_once_with("sub_123", True)
        self.assertEqual(res.json()["plans_cancelled"], [uid])
        with self.Session() as db:
            self.assertTrue(db.get(Subscription, "sub-row-1").cancel_at_period_end)
        other = self.register("payer2@gmail.com", ip="203.0.113.77")
        with self.Session() as db:
            db.add(Subscription(id="sub-row-2", user_id=other, stripe_subscription_id="sub_456", status="active",
                                credits_per_month=50, amount_cents=1600, currency="eur",
                                allowed_plans="[[50, 1600]]"))
            db.commit()
        with patch.object(self.main.stripe_handler, "set_cancel_at_period_end", side_effect=RuntimeError("down")):
            res = self.admin_post(f"/admin/users/{other}/ban", {"reason": "fraud"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["plans_not_cancelled"], [other])
        self.assertIsNotNone(self.row(other).banned_at)

    def test_open_checkouts_are_closed(self):
        """A plan or pack checkout opened before the ban must not be payable
        after it: the account could not use or cancel what it bought."""
        from unittest.mock import patch
        from models import Purchase, Subscription
        uid = self.register("payer@gmail.com")
        with self.Session() as db:
            db.add(Subscription(id="sub-pending", user_id=uid, status="pending", credits_per_month=50,
                                amount_cents=1600, currency="eur", allowed_plans="[[50, 1600]]",
                                stripe_checkout_session_id="cs_plan"))
            db.add(Purchase(id="p-pending", user_id=uid, pack="starter", credits_purchased=10, amount=349,
                            currency="eur", payment_status="pending", stripe_session_id="cs_pack"))
            db.add(Purchase(id="p-paid", user_id=uid, pack="starter", credits_purchased=10, amount=349,
                            currency="eur", payment_status="paid", stripe_session_id="cs_done"))
            db.commit()
        with patch.object(self.main.stripe_handler, "expire_checkout", return_value=True) as expire:
            res = self.admin_post(f"/admin/users/{uid}/ban", {"reason": "fraud"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(sorted(c.args[0] for c in expire.call_args_list), ["cs_pack", "cs_plan"])
        with patch.object(self.main.stripe_handler, "expire_checkout", side_effect=RuntimeError("down")):
            other = self.register("payer2@gmail.com", ip="203.0.113.79")
            with self.Session() as db:
                db.add(Purchase(id="p2", user_id=other, pack="starter", credits_purchased=10, amount=349,
                                currency="eur", payment_status="pending", stripe_session_id="cs_2"))
                db.commit()
            self.assertEqual(self.admin_post(f"/admin/users/{other}/ban", {"reason": "fraud"}).status_code, 200)
        self.assertIsNotNone(self.row(other).banned_at)

    def test_the_user_list_shows_bans_flags_and_the_bonus(self):
        rewarded = self.register("a@gmail.com", ip="203.0.113.5")
        self.verify(rewarded, ip="203.0.113.5")
        withheld = self.register("b@gmail.com", ip="203.0.113.5")
        self.verify(withheld, ip="203.0.113.5")
        banned = self.make("c@gmail.com", banned_at=self.main.datetime.utcnow(), ban_reason="farm",
                           signup_flagged_at=self.main.datetime.utcnow(), signup_flag_reason="banned_device")
        rows = {u["id"]: u for u in self.admin_get("/admin/users").json()}
        self.assertEqual(rows[rewarded]["bonus"], "granted")
        self.assertEqual((rows[withheld]["bonus"], rows[withheld]["bonus_withheld_reason"]), ("withheld", "network"))
        self.assertEqual(rows[banned]["ban_reason"], "farm")
        self.assertIsNotNone(rows[banned]["banned_at"])
        self.assertEqual(rows[banned]["signup_flag_reason"], "banned_device")
        self.assertFalse(rows[rewarded]["paid"])
        self.assertTrue(rows[rewarded]["email_verified"])
        unverified = self.register("d@gmail.com", ip="192.0.2.31")
        self.assertFalse({u["id"]: u for u in self.admin_get("/admin/users").json()}[unverified]["email_verified"])


class RemoveBonusTest(_AdminApi):
    def _rewarded(self, email="farm@gmail.com", ip="203.0.113.5"):
        uid = self.register(email, ip=ip)
        self.verify(uid, ip=ip)
        return uid

    def test_takes_back_an_unspent_bonus_once(self):
        uid = self._rewarded()
        res = self.admin_post(f"/admin/users/{uid}/remove-bonus", {"reason": "farm"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual((res.json()["removed"], res.json()["credits"]), (1, 0))
        self.assertEqual(self.bonus_rows(uid), [("signup_bonus", 1), ("bonus_revoked", -1)])
        again = self.admin_post(f"/admin/users/{uid}/remove-bonus", {"reason": "farm"})
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.json()["detail"]["error"], "already_revoked")
        rows = {u["id"]: u for u in self.admin_get("/admin/users").json()}
        self.assertEqual(rows[uid]["bonus"], "revoked")
        from models import AdminAction
        with self.Session() as db:
            self.assertEqual(db.query(AdminAction).filter(AdminAction.action == "remove_bonus").count(), 1)

    def test_a_revoked_bonus_still_counts_for_the_network(self):
        uid = self._rewarded()
        self.admin_post(f"/admin/users/{uid}/remove-bonus", {"reason": "farm"})
        other = self.register("again@gmail.com", ip="203.0.113.5")
        self.assertTrue(self.verify(other, ip="203.0.113.5")["bonus_withheld"])

    def test_refused_for_paying_accounts(self):
        from models import Purchase
        uid = self._rewarded()
        with self.Session() as db:
            db.add(Purchase(id="p1", user_id=uid, pack="starter", credits_purchased=10, amount=349, currency="eur",
                            payment_status="paid", credits_granted=10))
            db.commit()
        res = self.admin_post(f"/admin/users/{uid}/remove-bonus", {"reason": "farm"})
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()["detail"]["error"], "paid")
        self.assertEqual(self.row(uid).credits, 1)

    def test_refused_when_an_admin_gave_it_credits(self):
        """The balance can't tell the bonus from an admin's grant: an account an
        admin gave credits to is corrected with a credit correction instead."""
        uid = self._rewarded()
        res = self.client.post(f"/admin/users/{uid}/adjust-credits", json={"delta": 3, "reason": "goodwill"},
                               headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res.status_code, 200, res.text)
        res = self.admin_post(f"/admin/users/{uid}/remove-bonus", {"reason": "farm"})
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()["detail"]["error"], "admin_credits")
        self.assertEqual(self.row(uid).credits, 4)

    def test_refused_without_a_bonus_or_once_it_is_spent(self):
        none = self.register("none@gmail.com", ip="198.51.100.30")
        self.assertEqual(self.admin_post(f"/admin/users/{none}/remove-bonus", {}).json()["detail"]["error"], "no_bonus")
        spent = self._rewarded("spent@gmail.com", ip="198.51.100.31")
        self.update(spent, credits=0)
        res = self.admin_post(f"/admin/users/{spent}/remove-bonus", {})
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()["detail"]["error"], "bonus_spent")
        self.assertEqual(self.bonus_rows(spent), [("signup_bonus", 1)])


class ProductionSessionTest(_Api):
    """The app's sessions don't autoflush (models.SessionLocal): a flag set on
    a new Google account after its row was flushed must still reach the
    credit check, which reads the database."""

    def setUp(self):
        super().setUp()
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool
        from fastapi.testclient import TestClient
        from models import Base, get_db
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine, autoflush=False)

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()
        self.main.app.dependency_overrides[get_db] = override_db
        self.client = TestClient(self.main.app)

    def test_the_abuse_guards_flag_on_a_new_google_account_withholds_its_credit(self):
        self.register("one@test.io", ip="198.51.100.4")
        self.register("two@test.io", ip="198.51.100.4")         # neither verified: no network rule
        res = self.google("G-third", "third@test.io", ip="198.51.100.4")
        self.assertEqual(res.status_code, 200, res.text)
        user = self.row(res.json()["user"]["id"])
        self.assertIsNotNone(user.signup_flagged_at)            # abuse_guard.flag_signup: the 3rd from one IP
        self.assertEqual(user.credits, 0)
        self.assertEqual(user.bonus_withheld_reason, "flagged")
        self.assertTrue(res.json()["user"]["signup_bonus_withheld"])


class BannedAccountEmailsTest(unittest.TestCase):
    """A banned account gets none of the automatic account emails and is never
    offered the product survey — "your credits are waiting" to an account
    that can't sign in."""

    def setUp(self):
        from datetime import datetime, timedelta
        from test_credits import make_session
        self.db, _ = make_session()
        self.now = datetime(2026, 11, 16, 12, 0)
        self.old = self.now - timedelta(days=40)

    def _user(self, email, **kw):
        from models import User
        user = User(email=email, password_hash="x", credits=5, email_verified=True, created_at=self.old, **kw)
        self.db.add(user)
        self.db.commit()
        return user

    def test_no_account_emails(self):
        import lifecycle_emails
        active = self._user("active@gmail.com")
        banned = self._user("banned@gmail.com", banned_at=self.now)
        due = {d.user_id for d in lifecycle_emails.due(self.db, self.now)}
        self.assertIn(active.id, due)
        self.assertNotIn(banned.id, due)

    def test_no_survey(self):
        import feedback_store
        from models import Generation
        active = self._user("active@gmail.com")
        banned = self._user("banned@gmail.com", banned_at=self.now)
        for user in (active, banned):
            self.db.add(Generation(user_id=user.id, type="script", input_params="{}", output='{"files": []}'))
        self.db.commit()
        listed = {r["user_id"] for r in feedback_store.eligible_survey_users(self.db)}
        self.assertEqual(listed, {active.id})
        self.assertEqual(feedback_store.survey_ineligibility(self.db, banned), "banned")
        self.assertIsNone(feedback_store.survey_ineligibility(self.db, active))


if __name__ == "__main__":
    unittest.main()
