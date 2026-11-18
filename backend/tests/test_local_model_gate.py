"""The generators that run on the self-hosted model (2026-11-10).

/generate/lore, /mission, /npc, /business, /from-prompt, /classify and
/build-prompt call the local inference server (AI_SERVER_URL, default
http://localhost:8001). A production deployment without one — Render has none
— took a credit hold, failed to connect, answered 500 and gave the hold back,
on every call. They now answer 503 before anything is held.

Covers:
  - production without AI_SERVER_URL: 503 `local_model_unavailable`, the
    generator never called, no hold, no generation row, credits untouched
  - production with AI_SERVER_URL, and development without it: as before
  - ScriptForge (the Claude API) is not behind the gate

Run directly:  python3 tests/test_local_model_gate.py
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

import ai_generator
import main
import rate_limit
from auth import get_current_user
from models import Base, CreditHold, Generation, User, get_db

PAID = [
    ("/generate/lore", "generate_gang_lore", {"name": "Ballas", "zone": "Grove", "style": "street", "tone": "dark"}),
    ("/generate/mission", "generate_mission",
     {"mission_type": "heist", "difficulty": "hard", "players": "4", "setting": "docks"}),
    ("/generate/npc", "generate_npc", {"role": "dealer", "personality": "calm", "backstory_depth": "short"}),
    ("/generate/business", "generate_business", {"business_type": "bar", "is_front": False}),
    ("/generate/from-prompt", "generate_from_prompt",
     {"prompt": "a gang story", "content_type": "lore", "length": "short"}),
]
FREE = [
    ("/generate/classify", "classify_description", {"description": "a gang story"}),
    ("/generate/build-prompt", "build_optimized_prompt", {"description": "a gang story", "content_type": "lore"}),
]


def environment(env=None, server=None):
    """os.environ for the block: RPFORGE_ENV and AI_SERVER_URL as given, unset when None."""
    patch = mock.patch.dict(os.environ)
    patch.start()
    for name, value in (("RPFORGE_ENV", env), ("AI_SERVER_URL", server)):
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    return patch


class LocalModelGateTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        user = User(email="lore@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.uid = user.id
        main.app.dependency_overrides[get_db] = lambda: self.db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.uid)
        self.client = TestClient(main.app)
        for limiter in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter, rate_limit.api_limiter):
            limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def credits(self):
        self.db.expire_all()
        return self.db.get(User, self.uid).credits

    def call(self, path, generator, body, answer):
        fake = mock.AsyncMock(return_value=answer)
        with mock.patch.object(main, generator, fake):
            return self.client.post(path, json=body), fake

    def test_production_without_a_model_server_refuses_before_any_hold(self):
        patch = environment(env="production")
        self.addCleanup(patch.stop)
        for path, generator, body in PAID + FREE:
            with self.subTest(path=path):
                r, fake = self.call(path, generator, body, {"raw": "text", "sections": []})
                self.assertEqual(r.status_code, 503, r.text)
                detail = r.json()["detail"]
                self.assertEqual(detail["error"], "local_model_unavailable")
                self.assertIn("not available on this server", detail["message"])
                self.assertIn("Nothing was charged", detail["message"])
                fake.assert_not_called()
        self.assertEqual(self.credits(), 5)
        self.assertEqual(self.db.query(CreditHold).count(), 0, "nothing was ever held")
        self.assertEqual(self.db.query(Generation).count(), 0, "and no failed generation recorded")

    def test_production_with_a_model_server_runs(self):
        patch = environment(env="production", server="http://10.0.0.5:8001")
        self.addCleanup(patch.stop)
        for path, generator, body in PAID:
            with self.subTest(path=path):
                r, fake = self.call(path, generator, body, {"raw": "text", "sections": []})
                self.assertEqual(r.status_code, 200, r.text)
                fake.assert_called_once()
        self.assertEqual(self.credits(), 0)

    def test_development_uses_the_default_server_as_before(self):
        for env in ("development", None):
            with self.subTest(env=env):
                patch = environment(env=env)
                try:
                    r, fake = self.call(*PAID[0], {"raw": "text", "sections": []})
                    self.assertEqual(r.status_code, 200, r.text)
                    fake.assert_called_once()
                    r, fake = self.call(*FREE[0], {"content_type": "lore"})
                    self.assertEqual(r.status_code, 200, r.text)
                finally:
                    patch.stop()

    def test_a_blank_setting_is_not_a_server(self):
        patch = environment(env="production", server="   ")
        self.addCleanup(patch.stop)
        r, fake = self.call(*PAID[0], {"raw": "text", "sections": []})
        self.assertEqual(r.status_code, 503)
        fake.assert_not_called()

    def test_scriptforge_is_not_behind_the_gate(self):
        # ScriptForge runs on the Claude API, never the local model. Its
        # API-only endpoint is retired in production since 2026-11-18
        # (abuse_config.RETIRE_LEGACY_IN_PRODUCTION), so it is asked for here.
        patch = environment(env="production")
        self.addCleanup(patch.stop)
        os.environ["LEGACY_API"] = "on"
        result = {"title": "t", "framework": "QBCore", "model": "claude-sonnet-5-5", "usage": {},
                  "files": [{"name": "client.lua", "language": "lua", "content": "print(1)"}]}
        r, fake = self.call("/generate/script", "generate_script", {"description": "a hud", "framework": "QBCore"},
                            result)
        self.assertEqual(r.status_code, 200, r.text)
        fake.assert_called_once()

    def test_a_retired_scriptforge_endpoint_says_gone_not_that_the_local_model_is_missing(self):
        patch = environment(env="production")
        self.addCleanup(patch.stop)
        os.environ.pop("LEGACY_API", None)
        r, fake = self.call("/generate/script", "generate_script", {"description": "a hud", "framework": "QBCore"},
                            {})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (410, "gone"))
        fake.assert_not_called()

    def test_the_rule_itself(self):
        cases = [(("production", None), False), (("production", ""), False), (("production", "http://x:1"), True),
                 (("development", None), True), ((None, None), True), (("staging", None), False),
                 (("Development", None), True)]
        for (env, server), expected in cases:
            with self.subTest(env=env, server=server):
                patch = environment(env=env, server=server)
                try:
                    self.assertIs(ai_generator.local_model_configured(), expected)
                finally:
                    patch.stop()


if __name__ == "__main__":
    unittest.main()
