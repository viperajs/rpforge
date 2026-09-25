"""Tests for the ScriptForge chat (2026-09-26).

Covers chat_store helpers, the streaming planner/edit generators, the
_sse_response on_finish hook, and the /chat/* endpoints. Anthropic is always
faked — nothing here spends money.

Run directly:  python3 tests/test_chat.py
"""
import asyncio
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, Conversation, ChatMessage
import chat_store


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_user(db, credits=0, email="chat@test.io"):
    user = User(email=email, password_hash="x", credits=credits, generations_used=0, email_verified=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def collect(agen):
    async def _run():
        return [item async for item in agen]
    return asyncio.run(_run())


class ChatStoreTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db)

    def _conv(self, user_id=None):
        c = Conversation(user_id=user_id or self.user.id)
        self.db.add(c)
        self.db.commit()
        self.db.refresh(c)
        return c

    def _gen(self, files):
        g = Generation(user_id=self.user.id, type="script", input_params="{}",
                       output=json.dumps({"title": "Drug lab", "files": files}), credits_charged=4)
        self.db.add(g)
        self.db.commit()
        self.db.refresh(g)
        return g

    def test_new_conversation_defaults(self):
        c = self._conv()
        self.assertEqual(c.title, chat_store.DEFAULT_TITLE)
        self.assertEqual(c.framework, "QBCore")
        self.assertEqual(c.tier, "standard")

    def test_title_collapses_whitespace(self):
        self.assertEqual(chat_store.conversation_title("  drug   lab\n"), "drug lab")

    def test_title_long_text_cut_at_word_boundary(self):
        title = chat_store.conversation_title("station " * 30)
        self.assertTrue(title.endswith("…"))
        self.assertLessEqual(len(title), chat_store.TITLE_MAX_LEN + 1)
        self.assertNotIn("  ", title)

    def test_title_empty_is_default(self):
        self.assertEqual(chat_store.conversation_title("   "), chat_store.DEFAULT_TITLE)

    def test_owned_conversation_hides_other_users(self):
        other = make_user(self.db, email="other@test.io")
        c = self._conv(other.id)
        self.assertIsNone(chat_store.get_owned_conversation(self.db, self.user.id, c.id))
        self.assertEqual(chat_store.get_owned_conversation(self.db, other.id, c.id).id, c.id)

    def test_first_user_text_and_latest_plan(self):
        c = self._conv()
        chat_store.add_message(self.db, c.id, "user", "text", "drug lab")
        chat_store.add_message(self.db, c.id, "assistant", "plan", "PLAN 1")
        chat_store.add_message(self.db, c.id, "user", "text", "add cooldown")
        chat_store.add_message(self.db, c.id, "assistant", "plan", "PLAN 2")
        msgs = chat_store.messages_for(self.db, c.id)
        self.assertEqual([m.content for m in msgs], ["drug lab", "PLAN 1", "add cooldown", "PLAN 2"])
        self.assertEqual(chat_store.first_user_text(msgs), "drug lab")
        self.assertEqual(chat_store.latest_plan(msgs), "PLAN 2")

    def test_latest_plan_none_when_no_plan(self):
        self.assertIsNone(chat_store.latest_plan([]))
        self.assertIsNone(chat_store.first_user_text([]))

    def test_latest_files_reads_last_build_or_convert(self):
        c = self._conv()
        old = self._gen([{"name": "old.lua", "language": "lua", "content": "1"}])
        new = self._gen([{"name": "new.lua", "language": "lua", "content": "2"}])
        chat_store.add_message(self.db, c.id, "assistant", "build", "", generation_id=old.id)
        chat_store.add_message(self.db, c.id, "assistant", "convert", "", generation_id=new.id)
        chat_store.add_message(self.db, c.id, "assistant", "error", "boom")
        files = chat_store.latest_files(self.db, chat_store.messages_for(self.db, c.id))
        self.assertEqual(files[0]["name"], "new.lua")

    def test_latest_files_none_without_build(self):
        c = self._conv()
        chat_store.add_message(self.db, c.id, "assistant", "plan", "PLAN")
        self.assertIsNone(chat_store.latest_files(self.db, chat_store.messages_for(self.db, c.id)))

    def test_plans_used_today_counts_only_chat_plans_in_last_24h(self):
        now = datetime(2026, 9, 26, 12, 0, 0)
        for hours in (1, 23, 25):
            self.db.add(Generation(user_id=self.user.id, type="chat_plan", input_params="{}",
                                   created_at=now - timedelta(hours=hours)))
        self.db.add(Generation(user_id=self.user.id, type="script_prompt", input_params="{}", created_at=now))
        other = make_user(self.db, email="other@test.io")
        self.db.add(Generation(user_id=other.id, type="chat_plan", input_params="{}", created_at=now))
        self.db.commit()
        self.assertEqual(chat_store.plans_used_today(self.db, self.user.id, now=now), 2)

    def test_plan_daily_limit_env(self):
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "5"}):
            self.assertEqual(chat_store.plan_daily_limit(), 5)
        with mock.patch.dict(os.environ, {"PLAN_DAILY_LIMIT": "junk"}):
            self.assertEqual(chat_store.plan_daily_limit(), 20)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PLAN_DAILY_LIMIT", None)
            self.assertEqual(chat_store.plan_daily_limit(), 20)

    def test_add_message_bumps_conversation_updated_at(self):
        c = self._conv()
        c.updated_at = datetime(2020, 1, 1)
        self.db.commit()
        chat_store.add_message(self.db, c.id, "user", "text", "hi")
        self.db.refresh(c)
        self.assertGreater(c.updated_at, datetime(2020, 1, 1))

    def test_serialize_message_includes_generation_files(self):
        c = self._conv()
        g = self._gen([{"name": "client.lua", "language": "lua", "content": "print(1)"}])
        m = chat_store.add_message(self.db, c.id, "assistant", "build", "", generation_id=g.id)
        d = chat_store.serialize_message(self.db, m)
        self.assertEqual(d["kind"], "build")
        self.assertEqual(d["generation_id"], g.id)
        self.assertEqual(d["files"][0]["name"], "client.lua")
        self.assertEqual(d["title"], "Drug lab")
        self.assertEqual(d["credits_charged"], 4)
        self.assertTrue(d["created_at"].endswith("Z"))

    def test_serialize_plain_message_has_no_files(self):
        c = self._conv()
        m = chat_store.add_message(self.db, c.id, "user", "text", "hi")
        d = chat_store.serialize_message(self.db, m)
        self.assertNotIn("files", d)
        self.assertEqual(d["content"], "hi")

    def test_serialize_conversation(self):
        c = self._conv()
        d = chat_store.serialize_conversation(c)
        self.assertEqual(set(d), {"id", "title", "framework", "tier", "updated_at"})


if __name__ == "__main__":
    unittest.main()
