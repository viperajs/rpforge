"""Tests for request limits and sign-in lockouts (2026-10-06).

Covers:
  - security.client_ip: the socket peer by default; an edge header
    (CLIENT_IP_HEADER, e.g. Cloudflare's cf-connecting-ip) or N trusted proxy
    hops counted from the RIGHT of X-Forwarded-For — a client-written
    X-Forwarded-For entry is never trusted
  - /auth/login lockout: 5 wrong passwords per email+IP or 20 per email in 15
    minutes lock it for 15 minutes — even the right password; unknown emails
    lock the same way (no account enumeration); a success clears the IP's
    count; a password reset clears the lock; a burst sent at once gets no
    more guesses than one at a time
  - the global per-IP API limit: 429 with Retry-After and CORS headers, never
    for /health, the Stripe webhook or CORS preflights
  - generate, plan, convert (chat and the direct endpoints) share the
    per-user generation limit
  - password-reset emails: at most a few per address per hour, answer unchanged
  - Admin → Security connection check (admin only)

Run directly:  python3 tests/test_abuse_limits.py
"""
import asyncio
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import lockout
import rate_limit
import security
from auth import create_password_reset_token, get_current_user, hash_password
from models import AuthFailure, Base, User, get_db
from rate_limit import RateLimiter
import main

PASSWORD = "right-pass-1"


def fake_request(headers=None, peer="10.0.0.9"):
    return SimpleNamespace(headers={k.lower(): v for k, v in (headers or {}).items()},
                           client=SimpleNamespace(host=peer))


class ClientIpTest(unittest.TestCase):
    def ip(self, env, headers, peer="10.0.0.9"):
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("CLIENT_IP_HEADER", "TRUSTED_PROXY_HOPS", "TRUST_PROXY")}
        with mock.patch.dict(os.environ, {**clean, **env}, clear=True):
            return security.client_ip(fake_request(headers, peer))

    def test_default_is_the_socket_peer(self):
        self.assertEqual(self.ip({}, {"X-Forwarded-For": "6.6.6.6"}), "10.0.0.9")

    def test_edge_header(self):
        env = {"CLIENT_IP_HEADER": "cf-connecting-ip"}
        self.assertEqual(self.ip(env, {"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "6.6.6.6"}), "203.0.113.7")
        self.assertEqual(self.ip(env, {"CF-Connecting-IP": "2001:db8::5"}), "2001:db8::5")

    def test_edge_header_garbage_or_missing_falls_back_to_the_peer(self):
        env = {"CLIENT_IP_HEADER": "cf-connecting-ip"}
        self.assertEqual(self.ip(env, {"CF-Connecting-IP": "not-an-ip"}), "10.0.0.9")
        self.assertEqual(self.ip(env, {}), "10.0.0.9")

    def test_trusted_hops_count_from_the_right(self):
        # The client wrote 6.6.6.6 itself; the one proxy appended the address it saw.
        self.assertEqual(self.ip({"TRUSTED_PROXY_HOPS": "1"}, {"X-Forwarded-For": "6.6.6.6, 203.0.113.7"}), "203.0.113.7")
        self.assertEqual(self.ip({"TRUSTED_PROXY_HOPS": "2"},
                                 {"X-Forwarded-For": "6.6.6.6, 203.0.113.7, 10.1.1.1"}), "203.0.113.7")

    def test_fewer_entries_than_hops_is_not_trusted(self):
        self.assertEqual(self.ip({"TRUSTED_PROXY_HOPS": "2"}, {"X-Forwarded-For": "6.6.6.6"}), "10.0.0.9")

    def test_legacy_trust_proxy_means_one_hop_not_the_first_entry(self):
        self.assertEqual(self.ip({"TRUST_PROXY": "1"}, {"X-Forwarded-For": "6.6.6.6, 203.0.113.7"}), "203.0.113.7")


class _ApiCase(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine)
        self.db = self.Session()

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()
        main.app.dependency_overrides[get_db] = override_db
        self.client = TestClient(main.app)
        for rl in (rate_limit.login_limiter, rate_limit.register_limiter, rate_limit.forgot_limiter,
                   rate_limit.forgot_email_limiter, rate_limit.generate_user_limiter,
                   rate_limit.generate_ip_limiter, rate_limit.api_limiter):
            rl.reset()
        self.env = mock.patch.dict(os.environ, {"CLIENT_IP_HEADER": "cf-connecting-ip"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        main.app.dependency_overrides.clear()
        self.db.close()

    def user(self, email, **kw):
        u = User(email=email, password_hash=hash_password(PASSWORD), credits=kw.pop("credits", 0),
                 email_verified=True, **kw)
        self.db.add(u)
        self.db.commit()
        self.db.refresh(u)
        return u


class LoginLockoutTest(_ApiCase):
    def setUp(self):
        super().setUp()
        self.user("player@gmail.com")
        self.now = datetime(2026, 10, 6, 12, 0, 0)
        self.clock = mock.patch.object(lockout, "now", lambda: self.now)
        self.clock.start()

    def tearDown(self):
        self.clock.stop()
        super().tearDown()

    def login(self, password, ip="203.0.113.7", email="player@gmail.com"):
        return self.client.post("/auth/login", json={"email": email, "password": password},
                                headers={"CF-Connecting-IP": ip})

    def test_five_wrong_passwords_lock_even_the_right_one(self):
        for _ in range(5):
            self.assertEqual(self.login("nope-nope-1").status_code, 401)
        r = self.login(PASSWORD)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"]["error"], "locked")
        self.assertGreater(int(r.headers["retry-after"]), 800)

    def test_lock_lifts_after_the_window(self):
        for _ in range(5):
            self.login("nope-nope-1")
        self.now += timedelta(minutes=15, seconds=1)
        self.assertEqual(self.login(PASSWORD).status_code, 200)

    def test_another_network_is_not_locked_out_by_a_few_failures(self):
        for _ in range(5):
            self.login("nope-nope-1", ip="198.51.100.1")
        self.assertEqual(self.login(PASSWORD, ip="203.0.113.7").status_code, 200)

    def test_many_networks_lock_the_email_everywhere(self):
        for i in range(20):
            self.login("nope-nope-1", ip=f"198.51.100.{i + 1}")
        self.assertEqual(self.login(PASSWORD, ip="203.0.113.99").status_code, 429)

    def test_success_clears_this_networks_count(self):
        for _ in range(4):
            self.login("nope-nope-1")
        self.assertEqual(self.login(PASSWORD).status_code, 200)
        for _ in range(4):
            self.assertEqual(self.login("nope-nope-1").status_code, 401)
        self.assertEqual(self.login(PASSWORD).status_code, 200)

    def test_unknown_email_locks_the_same_way(self):
        for _ in range(5):
            self.assertEqual(self.login("nope-nope-1", email="ghost@gmail.com").status_code, 401)
        self.assertEqual(self.login("nope-nope-1", email="ghost@gmail.com").status_code, 429)

    def test_password_reset_clears_the_lock(self):
        for _ in range(5):
            self.login("nope-nope-1")
        uid = self.db.query(User).filter_by(email="player@gmail.com").one().id
        r = self.client.post("/auth/reset-password", json={"token": create_password_reset_token(uid),
                                                           "new_password": "brand-new-pass-2"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.login("brand-new-pass-2").status_code, 200)


class ParallelLoginTest(_ApiCase):
    """Sign-ins sent at once, on one event loop like the single uvicorn worker.
    The password check is slow (bcrypt off-thread), so the lock has to count
    an attempt before it, or a burst gets every guess in before the first
    failure lands. A file database: separate connections, like production."""

    def setUp(self):
        super().setUp()
        self.db.close()
        self.dir = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{self.dir.name}/login.db",
                                    connect_args={"check_same_thread": False, "timeout": 30})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()
        main.app.dependency_overrides[get_db] = override_db
        self.user("player@gmail.com")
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

    def burst(self, n, password):
        async def send_all():
            transport = httpx.ASGITransport(app=main.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await asyncio.gather(*(
                    client.post("/auth/login", json={"email": "player@gmail.com", "password": password},
                                headers={"CF-Connecting-IP": "203.0.113.7"})
                    for _ in range(n)))
        return sorted(r.status_code for r in asyncio.run(send_all()))

    def failures(self):
        with self.Session() as db:
            return {kind: db.query(AuthFailure).filter_by(kind=kind).count() for kind in ("login_ip", "login")}

    def test_a_burst_of_wrong_passwords_gets_five_guesses(self):
        self.assertEqual(self.burst(10, "nope-nope-1"), [401] * 5 + [429] * 5)
        self.assertEqual(self.failures(), {"login_ip": 5, "login": 5})

    def test_right_passwords_sent_at_once_leave_no_failure_behind(self):
        self.assertEqual(self.burst(3, PASSWORD), [200] * 3)
        self.assertEqual(self.failures(), {"login_ip": 0, "login": 0})


class ApiRateLimitTest(_ApiCase):
    def setUp(self):
        super().setUp()
        self._real = rate_limit.api_limiter
        rate_limit.api_limiter = RateLimiter(3, 60, "api")

    def tearDown(self):
        rate_limit.api_limiter = self._real
        super().tearDown()

    def get(self, path, ip="203.0.113.7", **headers):
        return self.client.get(path, headers={"CF-Connecting-IP": ip, **headers})

    def test_over_the_limit_is_429_with_retry_after_and_cors(self):
        for _ in range(3):
            self.assertEqual(self.get("/credits/packs").status_code, 200)
        r = self.get("/credits/packs", Origin="http://localhost:5173")
        self.assertEqual(r.status_code, 429)
        self.assertIn("retry-after", r.headers)
        self.assertEqual(r.headers.get("access-control-allow-origin"), "http://localhost:5173")

    def test_each_network_has_its_own_budget(self):
        for _ in range(3):
            self.get("/credits/packs")
        self.assertEqual(self.get("/credits/packs", ip="198.51.100.4").status_code, 200)

    def test_a_forged_host_header_cannot_dress_a_request_up_as_health(self):
        # Starlette rebuilds request.url from the Host header (the "BadHost"
        # advisory); the exemption must follow the path the request was routed by.
        for host in ("testserver/health?", "testserver/health#", "x/stripe/webhook?"):
            rate_limit.api_limiter.reset()
            codes = [self.client.get("/credits/packs", headers={"CF-Connecting-IP": "203.0.113.7", "Host": host}).status_code
                     for _ in range(4)]
            self.assertEqual(codes[3], 429, (host, codes))

    def test_health_webhook_and_preflight_are_never_limited(self):
        for _ in range(6):
            self.assertEqual(self.get("/health").status_code, 200)
            r = self.client.post("/stripe/webhook", content=b"{}", headers={"CF-Connecting-IP": "203.0.113.7"})
            self.assertNotEqual(r.status_code, 429)
            r = self.client.options("/credits/packs", headers={
                "CF-Connecting-IP": "203.0.113.7", "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET"})
            self.assertEqual(r.status_code, 200)
        self.assertEqual(self.get("/credits/packs").status_code, 200)


class Ipv6NetworkTest(_ApiCase):
    """A home line or a phone is handed a whole IPv6 /64 and can send every
    request from another address in it. Limits keyed on the address gave each
    of those a budget of its own (security review 2026-11-18): the limiters,
    the login lockout and the abuse guard count a /64 as one network now
    (security.network_key, as the signup rules already did). What is stored
    as a record of who did something stays the whole address."""

    NET = "2001:db8:aa:1"          # one /64
    OTHER = "2001:db8:aa:2"        # another

    def addr(self, n, net=None):
        return f"{net or self.NET}::{n:x}"

    def test_the_key_of_a_request(self):
        key = lambda ip: rate_limit.ip_key(fake_request({"CF-Connecting-IP": ip}))   # noqa: E731
        self.assertEqual(key(self.addr(1)), key(self.addr(0xffff)))
        self.assertEqual(key(self.NET + ":dead:beef:1:2"), key(self.addr(1)))
        self.assertNotEqual(key(self.addr(1)), key(self.addr(1, self.OTHER)))
        self.assertEqual(key("203.0.113.7"), "ip:203.0.113.7")                        # an IPv4 address is itself
        self.assertEqual(key("::ffff:203.0.113.7"), key("203.0.113.7"))
        self.assertNotEqual(key("203.0.113.7"), key("203.0.113.8"))
        self.assertEqual(rate_limit.ip_key(SimpleNamespace(headers={}, client=None)), "ip:unknown")

    def test_every_per_ip_limiter_is_keyed_on_the_network(self):
        import ast
        import inspect
        tree = ast.parse(inspect.getsource(rate_limit))
        raw = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "client_ip"]
        home = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "ip_key")
        self.assertTrue(all(home.lineno <= line <= home.end_lineno for line in raw),
                        f"rate_limit.py reads client_ip outside ip_key (lines {raw}): key limits with ip_key(request)")
        # Each one, driven: its limit is reached across addresses of one /64.
        deps = {
            "login": rate_limit.limit_login, "register": rate_limit.limit_register,
            "forgot": rate_limit.limit_forgot_password, "deploy_exchange": rate_limit.limit_deploy_exchange,
            "deploy_companion": rate_limit.limit_deploy_companion, "heartbeat": rate_limit.limit_heartbeat,
            "survey": rate_limit.limit_survey, "leads": rate_limit.limit_leads,
            "lead_links": rate_limit.limit_lead_links, "checker": rate_limit.limit_checker,
            "admin_2fa": rate_limit.limit_admin_2fa,
        }
        limiters = {"login": "login_limiter", "register": "register_limiter", "forgot": "forgot_limiter",
                    "deploy_exchange": "deploy_exchange_limiter", "deploy_companion": "deploy_companion_limiter",
                    "heartbeat": "heartbeat_limiter", "survey": "survey_limiter", "leads": "lead_limiter",
                    "lead_links": "lead_link_limiter", "checker": "checker_limiter", "admin_2fa": "admin_2fa_limiter"}
        for name, dep in deps.items():
            with self.subTest(limiter=name):
                limiter = getattr(rate_limit, limiters[name])
                limiter.reset()
                for i in range(limiter.limit):
                    dep(fake_request({"CF-Connecting-IP": self.addr(i + 1)}))
                with self.assertRaises(main.HTTPException) as refused:
                    dep(fake_request({"CF-Connecting-IP": self.addr(0xabcd)}))
                self.assertEqual(refused.exception.status_code, 429)
                dep(fake_request({"CF-Connecting-IP": self.addr(1, self.OTHER)}))    # another network: its own budget
                limiter.reset()
        user = self.user("gen@gmail.com", credits=5)
        for make, limiter in ((rate_limit.make_generation_limiter, rate_limit.generate_ip_limiter),
                              (rate_limit.make_image_upload_limiter, rate_limit.image_upload_ip_limiter)):
            dep = make()
            limiter.reset()
            for i in range(limiter.limit):
                # a user of its own each time: only the network's count can refuse
                dep(fake_request({"CF-Connecting-IP": self.addr(i + 1)}), SimpleNamespace(id=10_000 + i))
            with self.assertRaises(main.HTTPException):
                dep(fake_request({"CF-Connecting-IP": self.addr(0xabcd)}), SimpleNamespace(id=99_999))
            limiter.reset()
        self.assertIsNotNone(user)

    def test_the_api_ceiling(self):
        real = rate_limit.api_limiter
        rate_limit.api_limiter = RateLimiter(3, 60, "api")
        try:
            get = lambda ip: self.client.get("/credits/packs", headers={"CF-Connecting-IP": ip}).status_code   # noqa: E731
            self.assertEqual([get(self.addr(i)) for i in (1, 2, 3)], [200, 200, 200])
            self.assertEqual(get(self.addr(4)), 429)                    # a fresh address, the same network
            self.assertEqual(get(self.addr(1, self.OTHER)), 200)
        finally:
            rate_limit.api_limiter = real

    def test_the_login_lockout(self):
        self.user("player@gmail.com")
        login = lambda ip, pw: self.client.post("/auth/login", json={"email": "player@gmail.com", "password": pw},   # noqa: E731
                                                headers={"CF-Connecting-IP": ip})
        for i in range(5):
            self.assertEqual(login(self.addr(i + 1), "nope-nope-1").status_code, 401)
        r = login(self.addr(0x99), PASSWORD)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "locked"))
        self.assertEqual(login(self.addr(1, self.OTHER), PASSWORD).status_code, 200)
        # The failure rows keep the address they came from; only the lock's subject is the network.
        rows = self.db.query(AuthFailure).filter_by(kind="login_ip").all()
        self.assertEqual(sorted(r.ip for r in rows)[:2], sorted(self.addr(i + 1) for i in range(5))[:2])
        self.assertEqual({r.subject for r in rows}, {lockout.login_subject("player@gmail.com", self.addr(77))})

    def test_the_abuse_guards_network_window_and_what_it_stores(self):
        import abuse_config
        import abuse_guard
        from models import AbuseStrike, ModelCall
        limit = abuse_config.RL_MODEL_MAX.value
        users = [self.user(f"u{i}@gmail.com") for i in range(limit + 2)]
        for i in range(limit):
            adm = abuse_guard.Admission(self.db, fake_request({"CF-Connecting-IP": self.addr(i + 1)}), users[i])
            adm.admit("test", "free")
            adm.finish("ok")
        with self.assertRaises(main.HTTPException) as refused:
            abuse_guard.Admission(self.db, fake_request({"CF-Connecting-IP": self.addr(0x500)}), users[limit]).admit("test", "free")
        self.assertEqual((refused.exception.status_code, refused.exception.detail["error"]), (429, "rate_limited"))
        self.assertIn("network", refused.exception.detail["message"])
        other = abuse_guard.Admission(self.db, fake_request({"CF-Connecting-IP": self.addr(1, self.OTHER)}), users[limit + 1])
        other.admit("test", "free")
        other.finish("ok")
        # The rate record holds the network it is counted by …
        self.assertEqual({c.ip for c in self.db.query(ModelCall).filter(ModelCall.user_id == users[0].id)},
                         {security.network_key(self.addr(1))})
        # … a strike, which is evidence, the address itself.
        adm = abuse_guard.Admission(self.db, fake_request({"CF-Connecting-IP": self.addr(0x42)}), users[0])
        with self.assertRaises(main.HTTPException):
            adm.check_inputs("test", {"message": 3 * abuse_config.CAP_MESSAGE_CHARS.value})
        self.assertEqual([s.ip for s in self.db.query(AbuseStrike).all()], [self.addr(0x42)])


class GenerationRouteLimitTest(_ApiCase):
    """plan, build, convert and the direct generate/convert endpoints all share
    the per-user generation limit, checked before any credit is held."""

    def setUp(self):
        super().setUp()
        self.u = self.user("builder@gmail.com", credits=0)
        main.app.dependency_overrides[get_current_user] = lambda: self.u
        self._real = rate_limit.generate_user_limiter
        rate_limit.generate_user_limiter = RateLimiter(2, 60, "generate-user")
        conv = self.client.post("/chat/conversations", json={"framework": "QBCore"}).json()
        self.conv_id = conv["id"]

    def tearDown(self):
        rate_limit.generate_user_limiter = self._real
        super().tearDown()

    def assert_third_is_429(self, call):
        first, second, third = call(), call(), call()
        self.assertNotEqual(first.status_code, 429)
        self.assertNotEqual(second.status_code, 429)
        self.assertEqual(third.status_code, 429, third.text)
        self.assertIn("retry-after", third.headers)

    def test_chat_plan(self):
        url = f"/chat/conversations/{self.conv_id}/message"
        self.assert_third_is_429(lambda: self.client.post(url, json={"action": "plan", "text": "x"}))

    def test_chat_build(self):
        url = f"/chat/conversations/{self.conv_id}/message"
        self.assert_third_is_429(lambda: self.client.post(url, json={"action": "build", "text": ""}))

    def test_chat_convert(self):
        url = f"/chat/conversations/{self.conv_id}/message"
        self.assert_third_is_429(lambda: self.client.post(url, json={"action": "convert", "code": ""}))

    def test_direct_generate_and_convert(self):
        self.assert_third_is_429(lambda: self.client.post(
            "/generate/script", json={"description": "a drug lab", "framework": "QBCore"}))
        rate_limit.generate_user_limiter.reset()
        self.assert_third_is_429(lambda: self.client.post(
            "/generate/convert", json={"code": "print(1)", "from_framework": "ESX", "to_framework": "QBCore"}))


class ForgotPasswordEmailLimitTest(_ApiCase):
    def test_a_few_emails_per_address_then_silence(self):
        self.user("victim@gmail.com")
        sent = []

        async def fake_send(to, token):
            sent.append(to)
            return True
        with mock.patch.object(main, "send_password_reset_email", fake_send):
            for i in range(5):
                r = self.client.post("/auth/forgot-password", json={"email": "victim@gmail.com"},
                                     headers={"CF-Connecting-IP": f"198.51.100.{i + 1}"})
                self.assertEqual(r.json(), {"ok": True})
        self.assertEqual(len(sent), rate_limit.forgot_email_limiter.limit)


class ProbeHeaderCorsTest(unittest.TestCase):
    """Admin → Security checks whether a visitor can set the client-IP header:
    the page sends one request with a made-up address in it, cross-origin, so
    the header's name has to be among the ones the browser may send."""

    BASE = ["Authorization", "Content-Type", "Stripe-Signature", "X-Admin-Session", "X-Device-Id"]

    def test_the_configured_header_may_be_sent_by_the_page(self):
        self.assertEqual(main._cors_allowed_headers("cf-connecting-ip"), self.BASE + ["cf-connecting-ip"])
        self.assertEqual(main._cors_allowed_headers(" True-Client-IP "), self.BASE + ["true-client-ip"])

    def test_nothing_is_added_without_one(self):
        for unset in ("", "   ", None):
            self.assertEqual(main._cors_allowed_headers(unset), self.BASE)

    def test_a_value_that_is_not_a_header_name_is_ignored(self):
        for junk in ("x y", "cf-connecting-ip, x-evil", "näme", "*"):
            self.assertEqual(main._cors_allowed_headers(junk), self.BASE, junk)

    def test_the_app_is_built_with_it(self):
        import inspect
        self.assertIn("allow_headers=_cors_allowed_headers(os.getenv(\"CLIENT_IP_HEADER\"))", inspect.getsource(main))


class ConnectionCheckTest(_ApiCase):
    def test_admin_sees_what_the_server_sees(self):
        admin = self.user("owner@rpforge.co", is_admin=True)
        main.app.dependency_overrides[get_current_user] = lambda: admin
        trust_admin_session(main)
        r = self.client.get("/admin/security/connection", headers={
            "CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "6.6.6.6, 203.0.113.7"})
        body = r.json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(body["ip"], "203.0.113.7")
        self.assertEqual(body["headers"]["cf-connecting-ip"], "203.0.113.7")
        self.assertEqual(body["headers"]["x-forwarded-for"], "6.6.6.6, 203.0.113.7")
        self.assertEqual(body["config"]["client_ip_header"], "cf-connecting-ip")

    def test_not_for_users(self):
        u = self.user("player@gmail.com")
        main.app.dependency_overrides[get_current_user] = lambda: u
        trust_admin_session(main)
        self.assertEqual(self.client.get("/admin/security/connection").status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
