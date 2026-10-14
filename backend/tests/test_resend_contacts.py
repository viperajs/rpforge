"""Verified users → Resend contacts (resend_contacts.py).

A faked Resend API (httpx.MockTransport) stands in for the real one; nothing
leaves the machine. Covers: off unless configured, the backfill of verified
users only, never `unsubscribed`, the segment, an existing contact, a rate
limit or outage leaving the rest for the next pass, a bad key stopping the
pass, an address Resend refuses, the migration, and a deleted user's contact.

Run directly:  python3 tests/test_resend_contacts.py
"""
import asyncio
import json
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

import httpx
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
import resend_contacts
from models import Base, User

ON = {"RESEND_SYNC_CONTACTS": "1", "RESEND_API_KEY": "re_test"}


class FakeResend:
    """Records every request; `contacts` is what Resend holds."""

    def __init__(self, create_status=200):
        self.requests = []
        self.contacts = set()
        self.create_status = create_status   # int, or a list consumed per create
        self.segments = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, request.url.path, body))
        path = request.url.path
        if request.method == "POST" and path == "/contacts":
            status = (self.create_status.pop(0) if isinstance(self.create_status, list)
                      else self.create_status)
            if status < 300:
                if body["email"] in self.contacts:
                    return httpx.Response(409, json={"name": "conflict"})
                self.contacts.add(body["email"])
                for seg in body.get("segments", []):
                    self.segments.setdefault(seg["id"], set()).add(body["email"])
                return httpx.Response(200, json={"object": "contact", "id": "c1"})
            return httpx.Response(status, json={"name": "error"})
        parts = path.split("/")
        if request.method == "GET" and len(parts) == 3:
            return httpx.Response(200 if parts[2] in self.contacts else 404, json={})
        if request.method == "POST" and len(parts) == 5 and parts[3] == "segments":
            self.segments.setdefault(parts[4], set()).add(parts[2])
            return httpx.Response(200, json={"id": parts[4]})
        if request.method == "DELETE" and len(parts) == 3:
            if parts[2] in self.contacts:
                self.contacts.discard(parts[2])
                return httpx.Response(200, json={"deleted": True})
            return httpx.Response(404, json={"name": "not_found"})
        return httpx.Response(405)

    def calls(self, method):
        return [r for r in self.requests if r[0] == method]


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine), engine


def _user(Session, email, verified=True, **kw):
    with Session() as db:
        u = User(email=email, password_hash="x", credits=0, email_verified=verified, **kw)
        db.add(u)
        db.commit()
        return u.id


def _synced(Session, uid):
    with Session() as db:
        return db.get(User, uid).resend_synced_at is not None


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.Session, _ = _db()
        resend_contacts._refused.clear()
        self.fake = FakeResend()

    def run_sync(self, env=ON, **kw):
        transport = httpx.MockTransport(self.fake)
        with patch.dict(os.environ, env, clear=False), \
             patch.object(resend_contacts, "_client",
                          lambda: httpx.AsyncClient(transport=transport)):
            return asyncio.run(resend_contacts.sync_once(self.Session, spacing=0, **kw))

    def test_off_unless_flag_and_key(self):
        uid = _user(self.Session, "a@test.io")
        for env in ({"RESEND_SYNC_CONTACTS": "", "RESEND_API_KEY": "re_test"},
                    {"RESEND_SYNC_CONTACTS": "1", "RESEND_API_KEY": ""}):
            self.run_sync(env)
        self.assertEqual(self.fake.requests, [])
        self.assertFalse(_synced(self.Session, uid))

    def test_backfill_sends_verified_users_once_and_never_unsubscribed(self):
        a = _user(self.Session, "a@test.io")
        b = _user(self.Session, "b@test.io")
        unverified = _user(self.Session, "c@test.io", verified=False)
        counts = self.run_sync()
        self.assertEqual(counts["added"], 2)
        self.assertEqual(self.fake.contacts, {"a@test.io", "b@test.io"})
        for _, _, body in self.fake.calls("POST"):
            self.assertEqual(body, {"email": body["email"]})  # no `unsubscribed`, no segment
        self.assertTrue(_synced(self.Session, a) and _synced(self.Session, b))
        self.assertFalse(_synced(self.Session, unverified))
        # A second pass has nothing to send.
        self.fake.requests.clear()
        self.run_sync()
        self.assertEqual(self.fake.requests, [])

    def test_newly_verified_user_is_picked_up_on_the_next_pass(self):
        uid = _user(self.Session, "late@test.io", verified=False)
        self.run_sync()
        self.assertEqual(self.fake.contacts, set())
        with self.Session() as db:
            db.get(User, uid).email_verified = True
            db.commit()
        self.run_sync()
        self.assertEqual(self.fake.contacts, {"late@test.io"})

    def test_segment_is_set_on_create(self):
        _user(self.Session, "a@test.io")
        self.run_sync({**ON, "RESEND_SEGMENT_ID": "seg-1"})
        self.assertEqual(self.fake.calls("POST")[0][2],
                         {"email": "a@test.io", "segments": [{"id": "seg-1"}]})
        self.assertEqual(self.fake.segments, {"seg-1": {"a@test.io"}})

    def test_existing_contact_counts_and_joins_the_segment(self):
        uid = _user(self.Session, "old+tag@test.io")
        self.fake.contacts.add("old+tag@test.io")  # from an earlier CSV upload
        self.run_sync({**ON, "RESEND_SEGMENT_ID": "seg-1"})
        self.assertTrue(_synced(self.Session, uid))
        self.assertEqual(self.fake.segments, {"seg-1": {"old+tag@test.io"}})
        self.assertEqual(self.fake.calls("DELETE"), [])

    def test_rate_limit_stops_the_pass_and_the_rest_wait(self):
        a = _user(self.Session, "a@test.io")
        b = _user(self.Session, "b@test.io")
        self.fake.create_status = [200, 429]
        counts = self.run_sync()
        self.assertEqual((counts["added"], counts["retry"]), (1, 1))
        self.assertTrue(_synced(self.Session, a))
        self.assertFalse(_synced(self.Session, b))
        self.fake.create_status = 200
        self.run_sync()
        self.assertTrue(_synced(self.Session, b))

    def test_outage_and_network_error_leave_users_unmarked(self):
        uid = _user(self.Session, "a@test.io")
        self.fake.create_status = 503
        self.run_sync()
        self.assertFalse(_synced(self.Session, uid))

        def broken(request):
            raise httpx.ConnectError("down")
        self.fake = broken
        self.run_sync()
        self.assertFalse(_synced(self.Session, uid))

    def test_bad_key_stops_the_pass(self):
        _user(self.Session, "a@test.io")
        _user(self.Session, "b@test.io")
        self.fake.create_status = 401
        with self.assertLogs("rpforge", "ERROR"):
            self.run_sync()
        self.assertEqual(len(self.fake.calls("POST")), 1)

    def test_refused_address_is_not_retried_in_this_process(self):
        bad = _user(self.Session, "bad@test.io")
        good = _user(self.Session, "good@test.io")
        self.fake.create_status = [422, 200]
        counts = self.run_sync()
        self.assertEqual((counts["refused"], counts["added"]), (1, 1))
        self.assertFalse(_synced(self.Session, bad))
        self.assertTrue(_synced(self.Session, good))
        self.fake.requests.clear()
        self.run_sync()
        self.assertEqual(self.fake.requests, [])

    def test_batch_size(self):
        for i in range(5):
            _user(self.Session, f"u{i}@test.io")
        self.run_sync(limit=3)
        self.assertEqual(len(self.fake.contacts), 3)

    def test_remove_contact(self):
        self.fake.contacts.add("gone@test.io")
        transport = httpx.MockTransport(self.fake)
        with patch.dict(os.environ, ON), \
             patch.object(resend_contacts, "_client",
                          lambda: httpx.AsyncClient(transport=transport)):
            self.assertTrue(asyncio.run(resend_contacts.remove_contact("gone@test.io")))
            self.assertTrue(asyncio.run(resend_contacts.remove_contact("never@test.io")))  # 404
        self.assertEqual(self.fake.contacts, set())
        with patch.dict(os.environ, {"RESEND_SYNC_CONTACTS": ""}):
            self.assertFalse(asyncio.run(resend_contacts.remove_contact("x@test.io")))


class MigrationTest(unittest.TestCase):
    def test_adds_the_column_to_an_old_users_table(self):
        engine = create_engine("sqlite://")
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR)"))
            conn.execute(text("INSERT INTO users (id, email) VALUES (1, 'a@test.io')"))
        models._migrate_resend_contacts(engine)
        models._migrate_resend_contacts(engine)  # safe to re-run
        cols = [c["name"] for c in inspect(engine).get_columns("users")]
        self.assertIn("resend_synced_at", cols)
        with engine.connect() as conn:
            self.assertIsNone(conn.execute(text("SELECT resend_synced_at FROM users")).scalar())


class AdminDeleteTest(unittest.TestCase):
    def test_deleting_a_user_deletes_their_contact(self):
        from admin_session import trust_admin_session
        from test_google_login import _client
        from auth import get_current_user

        client, Session, main = _client()
        try:
            trust_admin_session(main)
            admin_id = _user(Session, "admin@test.io", is_admin=True)
            uid = _user(Session, "leaving@test.io")
            with Session() as db:
                admin = db.get(User, admin_id)
                db.expunge(admin)
            main.app.dependency_overrides[get_current_user] = lambda: admin
            fake = FakeResend()
            fake.contacts.add("leaving@test.io")
            transport = httpx.MockTransport(fake)
            with patch.dict(os.environ, ON), \
                 patch.object(resend_contacts, "_client",
                              lambda: httpx.AsyncClient(transport=transport)):
                self.assertEqual(client.delete(f"/admin/users/{uid}").status_code, 200)
            self.assertEqual(fake.contacts, set())
            self.assertEqual(fake.calls("DELETE")[0][1], "/contacts/leaving@test.io")
        finally:
            main.app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
