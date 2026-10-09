"""Unit tests for the ScriptForge Prompt Builder endpoint (TASK 3).

/generate/expand-prompt must follow the standard generation rules:
1 credit on success, none on failure, 402 gate when out of credits —
using the existing helpers, no bespoke credit logic.

Run directly:  python3 tests/test_prompt_builder.py
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient

from models import Base, User, Generation, get_db
from auth import get_current_user
import main


def make_session():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


EXPANDED = {
    "prompt": (
        "Framework: QBCore. A drug-selling script where players approach NPCs... "
        "- Item: weed_baggy x1 per sale - Reward: $80-140 black_money - "
        "Cooldown: 30 seconds per NPC - Police alert: 25% chance, min 2 cops"
    ),
    "framework": "QBCore",
    "idea": "a drug script",
}


class ExpandPromptEndpointTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = User(email="pb@test.io", password_hash="x",
                         credits=5, generations_used=0, email_verified=True)
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _post(self, idea="a drug script", framework="QBCore"):
        return self.client.post(
            "/generate/expand-prompt",
            json={"idea": idea, "framework": framework},
        )

    def test_success_returns_prompt_and_deducts_one_credit(self):
        with mock.patch.object(main, "expand_script_prompt",
                               mock.AsyncMock(return_value=EXPANDED)):
            res = self._post()
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertIn("generation_id", body)
        self.assertIn("weed_baggy", body["result"]["prompt"])
        self.assertEqual(body["result"]["framework"], "QBCore")
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 4)
        gen = self.db.query(Generation).one()
        self.assertEqual(gen.type, "script_prompt")
        self.assertIsNotNone(gen.output)

    def test_failure_returns_500_and_never_deducts(self):
        with mock.patch.object(main, "expand_script_prompt",
                               mock.AsyncMock(side_effect=RuntimeError("ollama down"))):
            res = self._post()
        self.assertEqual(res.status_code, 500)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)
        # failure still recorded for admin stats, with no output
        gen = self.db.query(Generation).one()
        self.assertEqual(gen.type, "script_prompt")
        self.assertIsNone(gen.output)

    def test_zero_credits_gets_402_without_model_call(self):
        self.user.credits = 0
        self.db.commit()
        called = mock.AsyncMock(return_value=EXPANDED)
        with mock.patch.object(main, "expand_script_prompt", called):
            res = self._post()
        self.assertEqual(res.status_code, 402)
        self.assertEqual(res.json()["detail"]["error"], "insufficient_credits")
        called.assert_not_awaited()
        self.assertEqual(self.db.query(Generation).count(), 0)

    def test_too_short_idea_rejected_without_charge(self):
        res = self._post(idea="a")
        self.assertEqual(res.status_code, 400)
        self.db.refresh(self.user)
        self.assertEqual(self.user.credits, 5)
        self.assertEqual(self.db.query(Generation).count(), 0)


class PlannerSystemPromptTest(unittest.TestCase):
    """The chat planner (ai_generator._plan_request) shapes the plan a HUD is
    built from. The ESX HUD whose /hudsettings showed only a cursor came
    through it: the plan never named the message that opens the panel or the
    callback that closes it."""

    def test_hud_plan_asks_for_layout_focus_contract_and_esx_sources(self):
        import ai_generator
        kwargs, _, rtype, _ = ai_generator._plan_request(
            "premium ESX HUD with a /hudsettings settings menu", "ESX")
        self.assertEqual(rtype, "DISPLAY_ONLY")
        system = kwargs["system"]
        self.assertIn("A screen layout", system)
        self.assertIn("the exact NUI message type that shows it", system)
        self.assertIn("posts on Escape/close to release focus", system)
        self.assertIn("esx_status:onTick", system)


if __name__ == "__main__":
    unittest.main(verbosity=2)
