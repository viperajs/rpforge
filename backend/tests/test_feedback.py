"""Tests for customer feedback (2026-10-03).

Covers feedback_store (ratings, survey tokens, eligibility), the rating
endpoint and the `feedback` field it adds to GET /chat/conversations/{id} and
GET /user/generations, the one-time product survey (admin send, the public
/survey/lookup + /survey/answer), the admin views, the survey email, and user
deletion. The survey email is always mocked — nothing here sends mail — and no
credits are read or written anywhere in this feature.

Run directly:  python3 tests/test_feedback.py
"""
import asyncio
import json
import os
import sys
import typing
import unittest
from datetime import datetime, timedelta
from unittest import mock
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
from admin_session import trust_admin_session  # noqa: E402  (tests/ is on sys.path when run directly)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import (
    Base, User, Generation, Conversation, Purchase, AdminAction, GenerationFeedback, ProductSurvey, get_db,
)
from auth import get_current_user
import chat_store
import email_sender
import feedback_store
import main
import rate_limit

PLAN = chat_store.PLAN_GENERATION_TYPE


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_user(db, email="player@test.io", verified=True, credits=0, **kw):
    user = User(email=email, password_hash="x", credits=credits, generations_used=0,
                email_verified=verified, **kw)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def make_gen(db, user_id, ok=True, type="script", model="claude-sonnet-5-5", title="Drug lab",
             created_at=None, output=None):
    """A generation: usable (`ok`, a files result) or failed (no output, as
    _save_generation records a failure). `output` overrides the stored JSON."""
    if output is None and ok:
        output = json.dumps({"title": title, "files": [
            {"name": "fxmanifest.lua", "language": "lua", "content": "fx_version 'cerulean'"}]})
    gen = Generation(user_id=user_id, type=type, input_params="{}", output=output, model=model,
                     credits_charged=1 if output else 0, created_at=created_at or datetime.utcnow())
    db.add(gen)
    db.commit()
    db.refresh(gen)
    return gen


def make_survey(db, user_id, token=None, sent_at=None, **kw):
    token = token or feedback_store.new_survey_token()[0]
    row = ProductSurvey(user_id=user_id, token_hash=feedback_store.hash_survey_token(token),
                        sent_at=sent_at or datetime.utcnow(), **kw)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def literal_values(model, field):
    """The allowed values of a request model's Literal (or Optional[Literal]) field."""
    ann = model.model_fields[field].annotation
    if typing.get_origin(ann) is typing.Union:
        ann = next(a for a in typing.get_args(ann) if a is not type(None))
    return typing.get_args(ann)


# ─── feedback_store: text, tokens, request enums ──────────────────────────────

class TextAndTokenTest(unittest.TestCase):
    def test_new_token_is_random_and_only_its_hash_is_kept(self):
        token, token_hash = feedback_store.new_survey_token()
        self.assertGreaterEqual(len(token), 43)                   # 32 random bytes, urlsafe
        self.assertRegex(token_hash, r"^[0-9a-f]{64}$")
        self.assertEqual(token_hash, feedback_store.hash_survey_token(token))
        self.assertNotEqual(token, token_hash)
        self.assertNotEqual(feedback_store.new_survey_token()[0], token)

    def test_clean_text(self):
        self.assertEqual(feedback_store.clean_text("  crashes on start \n"), "crashes on start")
        self.assertIsNone(feedback_store.clean_text("  \n\t "))
        self.assertIsNone(feedback_store.clean_text(""))
        self.assertIsNone(feedback_store.clean_text(None))
        self.assertEqual(feedback_store.clean_text("a\x00b"), "ab")   # Postgres text can't hold NUL

    def test_request_enums_match_the_store(self):
        """main.py's Literal fields and feedback_store's constants must not drift."""
        self.assertEqual(literal_values(main.FeedbackRequest, "rating"), feedback_store.RATINGS)
        self.assertEqual(literal_values(main.FeedbackRequest, "ran_on_server"), feedback_store.RAN_ON_SERVER)
        self.assertEqual(literal_values(main.SurveyAnswerRequest, "purchase_status"),
                         feedback_store.PURCHASE_STATUSES)
        self.assertEqual(literal_values(main.SurveyAnswerRequest, "blocker"), feedback_store.BLOCKERS)


# ─── feedback_store: ratings ──────────────────────────────────────────────────

class RatingStoreTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db)
        self.gen = make_gen(self.db, self.user.id)

    def save(self, rating="up", ran=None, comment=None, gen_id=None):
        fb = feedback_store.save_feedback(self.db, self.user.id, gen_id or self.gen.id, rating, ran, comment)
        self.db.commit()
        return fb

    def test_rateable_only_own_usable_non_plan_generations(self):
        other = make_user(self.db, email="other@test.io")
        failed = make_gen(self.db, self.user.id, ok=False)
        plan = make_gen(self.db, self.user.id, type=PLAN, output=json.dumps({"prompt": "PLAN"}))
        rateable = feedback_store.rateable_generation
        self.assertEqual(rateable(self.db, self.user.id, self.gen.id).id, self.gen.id)
        self.assertIsNone(rateable(self.db, other.id, self.gen.id))
        self.assertIsNone(rateable(self.db, self.user.id, failed.id))
        self.assertIsNone(rateable(self.db, self.user.id, plan.id))
        self.assertIsNone(rateable(self.db, self.user.id, 999999))

    def test_save_inserts_then_replaces_in_place(self):
        first = self.save("down", "no", "  crashes on start ")
        self.assertEqual((first.rating, first.ran_on_server, first.comment), ("down", "no", "crashes on start"))
        created = first.created_at
        old = datetime.utcnow() - timedelta(days=1)
        first.updated_at = old
        self.db.commit()
        second = self.save("up", None, None)
        self.assertEqual(self.db.query(GenerationFeedback).count(), 1)
        self.assertEqual(second.id, first.id)
        # A full replacement: what was left out is cleared, not kept.
        self.assertEqual((second.rating, second.ran_on_server, second.comment), ("up", None, None))
        self.assertEqual(second.created_at, created)
        self.assertGreater(second.updated_at, old)

    def test_double_insert_race_updates_the_row_the_first_click_wrote(self):
        """Both clicks look before either inserts; the second insert hits the
        unique index, rolls back and updates that row instead of failing."""
        self.save("up")
        real_lookup = feedback_store._feedback_row
        lookups = []

        def stale_first_lookup(db, user_id, generation_id):
            lookups.append(generation_id)
            return None if len(lookups) == 1 else real_lookup(db, user_id, generation_id)

        with mock.patch.object(feedback_store, "_feedback_row", side_effect=stale_first_lookup):
            self.save("down", "yes", "late click")
        self.assertEqual(len(lookups), 2)
        row = self.db.query(GenerationFeedback).one()
        self.assertEqual((row.rating, row.ran_on_server, row.comment), ("down", "yes", "late click"))

    def test_feedback_for_returns_only_that_users_rows(self):
        other = make_user(self.db, email="other@test.io")
        second = make_gen(self.db, self.user.id)
        self.save("up", "yes", gen_id=self.gen.id)
        # Another user's row on this user's generation id must never show.
        self.db.add(GenerationFeedback(user_id=other.id, generation_id=second.id, rating="down"))
        self.db.commit()
        got = feedback_store.feedback_for(self.db, self.user.id, [self.gen.id, second.id, None])
        self.assertEqual(set(got), {self.gen.id})
        self.assertEqual(got[self.gen.id]["rating"], "up")
        self.assertEqual(feedback_store.feedback_for(self.db, self.user.id, []), {})

    def test_serialized_shape(self):
        d = feedback_store.serialize_feedback(self.save("down", "not_tried", "x"))
        self.assertEqual(set(d), {"rating", "ran_on_server", "comment", "updated_at"})
        self.assertEqual((d["rating"], d["ran_on_server"], d["comment"]), ("down", "not_tried", "x"))
        self.assertTrue(d["updated_at"].endswith("Z"))


# ─── feedback_store: survey status + eligibility ──────────────────────────────

class SurveyStoreTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()

    def test_status(self):
        now = datetime.utcnow()
        ttl = feedback_store.SURVEY_TOKEN_TTL
        row = ProductSurvey(user_id=1, token_hash="h", sent_at=now)
        self.assertEqual(feedback_store.survey_status(row, now), "open")
        self.assertEqual(feedback_store.survey_status(row, now + ttl), "open")
        self.assertEqual(feedback_store.survey_status(row, now + ttl + timedelta(seconds=1)), "expired")
        row.answered_at = now
        self.assertEqual(feedback_store.survey_status(row, now + ttl * 10), "answered")   # wins over expired

    def test_each_ineligibility_reason(self):
        admin = make_user(self.db, "admin@test.io", is_admin=True)
        unverified = make_user(self.db, "new@test.io", verified=False)
        idle = make_user(self.db, "idle@test.io")
        asked = make_user(self.db, "asked@test.io")
        ok = make_user(self.db, "ok@test.io")
        for u in (admin, unverified, asked, ok):
            make_gen(self.db, u.id)
        make_gen(self.db, idle.id, ok=False)                                  # a failed build and
        make_gen(self.db, idle.id, type=PLAN, output=json.dumps({"prompt": "P"}))   # a free plan don't count
        make_survey(self.db, asked.id)
        reason = feedback_store.survey_ineligibility
        self.assertEqual(reason(self.db, admin), "admin")
        self.assertEqual(reason(self.db, unverified), "unverified")
        self.assertEqual(reason(self.db, idle), "no_generation")
        self.assertEqual(reason(self.db, asked), "already_asked")
        self.assertIsNone(reason(self.db, ok))

    def test_a_user_who_stopped_the_account_emails_is_never_asked(self):
        """The survey is one of the account emails the opt-out stops (Privacy Policy)."""
        stopped = make_user(self.db, "stopped@test.io", email_opt_out_at=datetime.utcnow())
        kept = make_user(self.db, "kept@test.io")
        for u in (stopped, kept):
            make_gen(self.db, u.id)
        self.assertEqual(feedback_store.survey_ineligibility(self.db, stopped), "opted_out")
        self.assertEqual([r["user_id"] for r in feedback_store.eligible_survey_users(self.db)], [kept.id])
        make_survey(self.db, stopped.id)
        self.assertEqual(feedback_store.survey_ineligibility(self.db, stopped), "opted_out",
                         "said before already_asked")

    def test_eligible_users_newest_activity_first_with_counts_and_flags(self):
        now = datetime.utcnow()
        earlier = make_user(self.db, "earlier@test.io")
        recent = make_user(self.db, "recent@test.io", trial_granted_at=now)
        make_gen(self.db, earlier.id, created_at=now - timedelta(days=3))
        make_gen(self.db, earlier.id, created_at=now - timedelta(days=1))
        make_gen(self.db, earlier.id, ok=False, created_at=now)              # failed: not activity
        make_gen(self.db, earlier.id, type=PLAN, output=json.dumps({"prompt": "P"}), created_at=now)
        make_gen(self.db, recent.id, created_at=now - timedelta(hours=1))
        self.db.add_all([
            Purchase(id="p1", user_id=earlier.id, pack="starter", credits_purchased=10, amount=349,
                     currency="eur", payment_status="paid"),
            Purchase(id="p2", user_id=recent.id, pack="starter", credits_purchased=10, amount=349,
                     currency="eur", payment_status="pending"),
        ])
        # Never listed: an admin, an unverified user, one already asked, one with nothing usable.
        for email, kw in (("admin@test.io", {"is_admin": True}), ("new@test.io", {"verified": False}),
                          ("asked@test.io", {})):
            u = make_user(self.db, email, **kw)
            make_gen(self.db, u.id)
            if email == "asked@test.io":
                make_survey(self.db, u.id)
        make_gen(self.db, make_user(self.db, "idle@test.io").id, ok=False)
        self.db.commit()

        rows = feedback_store.eligible_survey_users(self.db)
        self.assertEqual([r["email"] for r in rows], ["recent@test.io", "earlier@test.io"])
        by_email = {r["email"]: r for r in rows}
        self.assertEqual(set(rows[0]), {"user_id", "email", "generations", "last_generation_at", "purchased",
                                        "trial_granted_at", "created_at"})
        self.assertEqual(by_email["earlier@test.io"]["generations"], 2)
        self.assertTrue(by_email["earlier@test.io"]["purchased"])
        self.assertFalse(by_email["recent@test.io"]["purchased"])            # only paid purchases count
        self.assertIsNone(by_email["earlier@test.io"]["trial_granted_at"])
        self.assertTrue(by_email["recent@test.io"]["trial_granted_at"].endswith("Z"))
        self.assertEqual(by_email["earlier@test.io"]["last_generation_at"],
                         (now - timedelta(days=1)).isoformat() + "Z")

    def test_null_is_admin_counts_as_not_admin(self):
        u = make_user(self.db, "legacy@test.io")
        make_gen(self.db, u.id)
        self.db.query(User).filter(User.id == u.id).update({User.is_admin: None})
        self.db.commit()
        self.assertEqual([r["user_id"] for r in feedback_store.eligible_survey_users(self.db)], [u.id])
        self.assertIsNone(feedback_store.survey_ineligibility(self.db, self.db.get(User, u.id)))


# ─── API harness ──────────────────────────────────────────────────────────────

class FeedbackApiBase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.admin_id = make_user(self.db, email="admin@test.io", is_admin=True).id
        self.user_id = make_user(self.db, email="player@test.io", credits=3).id
        self.acting_id = self.user_id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.acting_id)
        trust_admin_session(main)
        self.client = TestClient(main.app)
        rate_limit.survey_limiter.reset()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def credits(self, user_id):
        u = self.db.get(User, user_id)
        self.db.refresh(u)
        return u.credits, u.trial_credits


# ─── POST /generations/{id}/feedback ──────────────────────────────────────────

class RatingApiTest(FeedbackApiBase):
    def setUp(self):
        super().setUp()
        self.gen_id = make_gen(self.db, self.user_id).id

    def rate(self, gen_id=None, **fields):
        body = {"rating": "up", "ran_on_server": None, "comment": None, **fields}
        return self.client.post(f"/generations/{gen_id or self.gen_id}/feedback", json=body)

    def test_create(self):
        r = self.rate(rating="down", ran_on_server="no", comment="Errors on start")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual({k: body[k] for k in ("generation_id", "rating", "ran_on_server", "comment")},
                         {"generation_id": self.gen_id, "rating": "down", "ran_on_server": "no",
                          "comment": "Errors on start"})
        self.assertTrue(body["updated_at"].endswith("Z"))
        row = self.db.query(GenerationFeedback).one()
        self.assertEqual((row.user_id, row.generation_id, row.rating), (self.user_id, self.gen_id, "down"))

    def test_second_rating_replaces_the_first(self):
        self.rate(rating="down", ran_on_server="no", comment="broken")
        r = self.rate(rating="up", ran_on_server="yes", comment=None)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["rating"], r.json()["ran_on_server"], r.json()["comment"]), ("up", "yes", None))
        self.assertEqual(self.db.query(GenerationFeedback).count(), 1)

    def test_only_own_usable_generations_can_be_rated(self):
        not_mine = make_gen(self.db, make_user(self.db, email="other@test.io").id).id
        failed = make_gen(self.db, self.user_id, ok=False).id
        plan = make_gen(self.db, self.user_id, type=PLAN, output=json.dumps({"prompt": "PLAN"})).id
        for gen_id in (not_mine, failed, plan, 999999):
            r = self.rate(gen_id=gen_id)
            self.assertEqual(r.status_code, 404, gen_id)
            self.assertEqual(r.json()["detail"]["error"], "not_found")
            self.assertTrue(r.json()["detail"]["message"])
        self.assertEqual(self.db.query(GenerationFeedback).count(), 0)

    def test_validation(self):
        self.assertEqual(self.rate(rating="meh").status_code, 422)
        self.assertEqual(self.rate(rating=None).status_code, 422)
        self.assertEqual(self.rate(ran_on_server="maybe").status_code, 422)
        self.assertEqual(self.rate(comment="x" * 1001).status_code, 422)
        self.assertEqual(self.db.query(GenerationFeedback).count(), 0)
        self.assertEqual(self.rate(comment="x" * 1000).status_code, 200)

    def test_only_rating_is_required(self):
        r = self.client.post(f"/generations/{self.gen_id}/feedback", json={"rating": "up"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["ran_on_server"], r.json()["comment"]), (None, None))

    def test_blank_comment_is_stored_as_null(self):
        r = self.rate(comment="   \n ")
        self.assertIsNone(r.json()["comment"])
        self.assertIsNone(self.db.query(GenerationFeedback).one().comment)

    def test_signed_out_is_refused(self):
        main.app.dependency_overrides.pop(get_current_user)
        self.assertIn(self.rate().status_code, (401, 403))
        self.assertEqual(self.db.query(GenerationFeedback).count(), 0)

    def test_credits_are_not_touched(self):
        self.rate(rating="down", comment="broken")
        self.assertEqual(self.credits(self.user_id), (3, 0))


# ─── The `feedback` field on existing reads ───────────────────────────────────

class FeedbackOnReadsTest(FeedbackApiBase):
    def setUp(self):
        super().setUp()
        self.other_id = make_user(self.db, email="other@test.io").id
        self.rated = make_gen(self.db, self.user_id, title="Rated").id
        self.unrated = make_gen(self.db, self.user_id, title="Unrated").id
        r = self.client.post(f"/generations/{self.rated}/feedback",
                             json={"rating": "up", "ran_on_server": "yes", "comment": "nice"})
        self.assertEqual(r.status_code, 200, r.text)
        # Another user's row on one of this user's generation ids must never leak.
        self.db.add(GenerationFeedback(user_id=self.other_id, generation_id=self.unrated, rating="down"))
        self.db.commit()

    def test_chat_messages_with_files_carry_the_callers_rating(self):
        conv = Conversation(user_id=self.user_id)
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        chat_store.add_message(self.db, conv.id, "user", "text", "drug lab")
        chat_store.add_message(self.db, conv.id, "assistant", "build", "", generation_id=self.rated)
        chat_store.add_message(self.db, conv.id, "assistant", "convert", "", generation_id=self.unrated)
        r = self.client.get(f"/chat/conversations/{conv.id}")
        self.assertEqual(r.status_code, 200, r.text)
        text, build, convert = r.json()["messages"]
        self.assertNotIn("feedback", text)
        self.assertEqual(build["feedback"]["rating"], "up")
        self.assertEqual(build["feedback"]["ran_on_server"], "yes")
        self.assertEqual(build["feedback"]["comment"], "nice")
        self.assertIsNone(convert["feedback"])

    def test_generation_history_items_carry_the_callers_rating(self):
        failed = make_gen(self.db, self.user_id, ok=False).id
        r = self.client.get("/user/generations")
        self.assertEqual(r.status_code, 200, r.text)
        items = {i["id"]: i for i in r.json()}
        self.assertEqual(set(items), {self.rated, self.unrated, failed})
        self.assertEqual(items[self.rated]["feedback"]["comment"], "nice")
        self.assertIsNone(items[self.unrated]["feedback"])
        self.assertIsNone(items[failed]["feedback"])


# ─── POST /admin/survey/send ──────────────────────────────────────────────────

class SurveySendApiTest(FeedbackApiBase):
    def setUp(self):
        super().setUp()
        self.acting_id = self.admin_id
        make_gen(self.db, self.user_id)
        self.mail = mock.AsyncMock(return_value=True)
        patcher = mock.patch.object(main, "send_survey_email", new=self.mail)
        patcher.start()
        self.addCleanup(patcher.stop)

    def send(self, *user_ids):
        return self.client.post("/admin/survey/send", json={"user_ids": list(user_ids)})

    def test_send_stores_the_row_emails_and_audits(self):
        r = self.send(self.user_id)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"sent": [self.user_id], "skipped": [], "failed": []})
        row = self.db.query(ProductSurvey).one()
        self.assertEqual((row.user_id, row.sent_by), (self.user_id, self.admin_id))
        self.assertIsNotNone(row.sent_at)
        self.assertIsNone(row.answered_at)
        self.mail.assert_awaited_once()
        to_email, token = self.mail.await_args.args
        self.assertEqual(to_email, "player@test.io")
        # The token in the emailed link hashes to the stored row; only the hash is stored.
        link_token = parse_qs(urlparse(email_sender.survey_link(token)).query)["t"][0]
        self.assertEqual(feedback_store.hash_survey_token(link_token), row.token_hash)
        self.assertNotEqual(row.token_hash, token)
        audit = self.db.query(AdminAction).one()
        self.assertEqual((audit.actor_id, audit.target_user_id, audit.action),
                         (self.admin_id, self.user_id, "send_survey"))

    def test_second_send_is_skipped(self):
        self.send(self.user_id)
        r = self.send(self.user_id)
        self.assertEqual(r.json(), {"sent": [], "failed": [],
                                    "skipped": [{"user_id": self.user_id, "reason": "already_asked"}]})
        self.assertEqual(self.mail.await_count, 1)
        self.assertEqual(self.db.query(ProductSurvey).count(), 1)
        self.assertEqual(self.db.query(AdminAction).count(), 1)

    def test_ineligible_and_unknown_users_are_skipped_with_the_reason(self):
        unverified = make_user(self.db, email="new@test.io", verified=False).id
        make_gen(self.db, unverified)
        idle = make_user(self.db, email="idle@test.io").id
        make_gen(self.db, idle, ok=False)
        r = self.send(self.admin_id, unverified, idle, 424242)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["skipped"], [
            {"user_id": self.admin_id, "reason": "admin"},
            {"user_id": unverified, "reason": "unverified"},
            {"user_id": idle, "reason": "no_generation"},
            {"user_id": 424242, "reason": "not_found"},
        ])
        self.assertEqual((r.json()["sent"], r.json()["failed"]), ([], []))
        self.mail.assert_not_awaited()
        self.assertEqual(self.db.query(ProductSurvey).count(), 0)

    def test_a_user_who_stopped_the_account_emails_is_skipped(self):
        self.db.query(User).filter(User.id == self.user_id).update({User.email_opt_out_at: datetime.utcnow()})
        self.db.commit()
        self.assertEqual(self.client.get("/admin/survey").json()["eligible"], [])
        r = self.send(self.user_id)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"sent": [], "failed": [],
                                    "skipped": [{"user_id": self.user_id, "reason": "opted_out"}]})
        self.mail.assert_not_awaited()
        self.assertEqual(self.db.query(ProductSurvey).count(), 0)

    def test_email_failure_deletes_the_row_and_keeps_the_user_eligible(self):
        self.mail.return_value = False
        r = self.send(self.user_id)
        self.assertEqual(r.json(), {"sent": [], "skipped": [], "failed": [self.user_id]})
        self.assertEqual(self.db.query(ProductSurvey).count(), 0)
        self.assertEqual(self.db.query(AdminAction).count(), 0)
        eligible = self.client.get("/admin/survey").json()["eligible"]
        self.assertEqual([e["user_id"] for e in eligible], [self.user_id])

    def test_duplicates_are_ignored_and_order_is_kept(self):
        second = make_user(self.db, email="second@test.io").id
        make_gen(self.db, second)
        r = self.send(second, self.user_id, second)
        # Ignored, not reported: the repeat isn't "skipped: already_asked".
        self.assertEqual(r.json(), {"sent": [second, self.user_id], "skipped": [], "failed": []})
        self.assertEqual([c.args[0] for c in self.mail.await_args_list], ["second@test.io", "player@test.io"])

    def test_a_concurrent_send_loses_to_the_unique_user_id(self):
        """Two admins both pass the eligibility check; the database lets one row in."""
        make_survey(self.db, self.user_id, sent_by=self.admin_id)
        with mock.patch.object(feedback_store, "survey_ineligibility", return_value=None):
            r = self.send(self.user_id)
        self.assertEqual(r.json()["skipped"], [{"user_id": self.user_id, "reason": "already_asked"}])
        self.mail.assert_not_awaited()
        self.assertEqual(self.db.query(ProductSurvey).count(), 1)

    def test_id_list_bounds(self):
        too_many = list(range(1000, 1000 + feedback_store.SURVEY_SEND_MAX + 1))
        self.assertEqual(self.send(*too_many).status_code, 422)
        self.assertEqual(self.send().status_code, 422)
        r = self.send(*too_many[:feedback_store.SURVEY_SEND_MAX])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(r.json()["skipped"]), feedback_store.SURVEY_SEND_MAX)   # all unknown ids
        self.mail.assert_not_awaited()

    def test_non_admin_is_forbidden(self):
        self.acting_id = self.user_id
        self.assertEqual(self.send(self.user_id).status_code, 403)
        self.mail.assert_not_awaited()
        self.assertEqual(self.db.query(ProductSurvey).count(), 0)

    def test_credits_are_not_touched(self):
        self.send(self.user_id)
        self.assertEqual(self.credits(self.user_id), (3, 0))


# ─── POST /survey/lookup + /survey/answer ─────────────────────────────────────

class SurveyAnswerApiTest(FeedbackApiBase):
    def setUp(self):
        super().setUp()
        # Public endpoints: nobody is signed in.
        main.app.dependency_overrides.pop(get_current_user, None)
        self.token = feedback_store.new_survey_token()[0]
        make_survey(self.db, self.user_id, token=self.token, sent_by=self.admin_id)

    def lookup(self, token=None):
        return self.client.post("/survey/lookup", json={"token": token or self.token})

    def answer(self, **fields):
        body = {"token": self.token, "usefulness": 4, "purchase_status": "plan_to",
                "blocker": "price", "improve": None, **fields}
        return self.client.post("/survey/answer", json=body)

    def row(self):
        self.db.expire_all()
        return self.db.query(ProductSurvey).one()

    def age(self, days):
        self.db.query(ProductSurvey).update({ProductSurvey.sent_at: datetime.utcnow() - timedelta(days=days)})
        self.db.commit()

    def test_lookup_open(self):
        r = self.lookup()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"status": "open"})

    def test_lookup_unknown_token(self):
        r = self.lookup("not-a-real-token")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["detail"]["error"], "invalid_link")

    def test_lookup_expired(self):
        self.age(31)
        self.assertEqual(self.lookup().json(), {"status": "expired"})

    def test_answer_is_saved_once(self):
        r = self.answer(usefulness=5, purchase_status="no", blocker="script_quality",
                        improve="  More ESX examples  ")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"ok": True})
        row = self.row()
        self.assertIsNotNone(row.answered_at)
        self.assertEqual((row.usefulness, row.purchase_status, row.blocker, row.improve),
                         (5, "no", "script_quality", "More ESX examples"))
        self.assertEqual(self.lookup().json(), {"status": "answered"})
        again = self.answer(usefulness=1, purchase_status="bought", blocker=None)
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.json()["detail"]["error"], "already_answered")
        self.assertEqual(self.row().usefulness, 5)                               # first answers stand

    def test_expired_link_is_410(self):
        self.age(31)
        r = self.answer()
        self.assertEqual(r.status_code, 410)
        self.assertEqual(r.json()["detail"]["error"], "expired")
        self.assertIsNone(self.row().answered_at)

    def test_answered_wins_over_expired(self):
        self.answer()
        self.age(31)
        self.assertEqual(self.answer().status_code, 409)
        self.assertEqual(self.lookup().json(), {"status": "answered"})

    def test_unknown_token_answer_is_404(self):
        r = self.answer(token="not-a-real-token")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["detail"]["error"], "invalid_link")

    def test_blocker_is_cleared_for_buyers(self):
        self.answer(purchase_status="bought", blocker="price")
        self.assertEqual((self.row().purchase_status, self.row().blocker), ("bought", None))

    def test_blocker_and_improve_are_optional(self):
        r = self.client.post("/survey/answer", json={"token": self.token, "usefulness": 3,
                                                     "purchase_status": "plan_to"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((self.row().blocker, self.row().improve), (None, None))

    def test_blank_improve_is_stored_as_null(self):
        self.answer(improve="  \n ")
        self.assertIsNone(self.row().improve)

    def test_validation(self):
        for bad in ({"usefulness": 0}, {"usefulness": 6}, {"usefulness": None}, {"purchase_status": "maybe"},
                    {"blocker": "nope"}, {"improve": "x" * 1001}, {"token": ""}, {"token": "x" * 201}):
            self.assertEqual(self.answer(**bad).status_code, 422, bad)
        self.assertEqual(self.client.post("/survey/lookup", json={"token": ""}).status_code, 422)
        self.assertIsNone(self.row().answered_at)
        self.assertEqual(self.answer(improve="x" * 1000).status_code, 200)

    def test_double_submit_race_is_409(self):
        """A second submit that read the survey as open before the first one
        committed matches no row in the conditional UPDATE."""
        self.answer(usefulness=5)
        with mock.patch.object(feedback_store, "survey_status", return_value="open"):
            r = self.answer(usefulness=1)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "already_answered")
        self.assertEqual(self.row().usefulness, 5)

    def test_rate_limited_per_ip(self):
        with mock.patch.object(rate_limit.survey_limiter, "limit", 2):
            self.assertEqual(self.lookup().status_code, 200)
            self.assertEqual(self.answer().status_code, 200)
            self.assertEqual(self.lookup().status_code, 429)

    def test_survey_token_is_not_a_login(self):
        r = self.client.get("/auth/me", headers={"Authorization": f"Bearer {self.token}"})
        self.assertEqual(r.status_code, 401)

    def test_credits_are_not_touched(self):
        self.answer()
        self.assertEqual(self.credits(self.user_id), (3, 0))


# ─── GET /admin/feedback + GET /admin/survey ──────────────────────────────────

class AdminFeedbackApiTest(FeedbackApiBase):
    def rate(self, gen_id, rating, ran=None, comment=None, updated_at=None):
        fb = feedback_store.save_feedback(self.db, self.user_id, gen_id, rating, ran, comment)
        self.db.commit()
        if updated_at is not None:
            fb.updated_at = updated_at
            self.db.commit()
        return fb

    def test_summary_and_items(self):
        now = datetime.utcnow()
        standard = make_gen(self.db, self.user_id, title="Drug lab").id
        advanced = make_gen(self.db, self.user_id, model="claude-opus-4-8", title="Heist").id
        legacy = make_gen(self.db, self.user_id, model="claude-sonnet-4-6", title="Garage").id
        lore = make_gen(self.db, self.user_id, type="lore", model=None,
                        output=json.dumps({"sections": [{"content": "story"}]})).id
        self.rate(standard, "up", "yes", updated_at=now - timedelta(hours=4))
        self.rate(advanced, "down", "no", "crashes", updated_at=now - timedelta(hours=1))
        self.rate(legacy, "down", None, updated_at=now - timedelta(hours=3))
        self.rate(lore, "up", "not_tried", updated_at=now - timedelta(hours=2))
        self.acting_id = self.admin_id

        r = self.client.get("/admin/feedback")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["summary"], {
            "total": 4, "up": 2, "down": 2, "ran_yes": 1, "ran_no": 1, "ran_not_tried": 1,
            "by_tier": {"standard": {"up": 1, "down": 1}, "plus": {"up": 0, "down": 0},
                        "pro": {"up": 0, "down": 0}, "advanced": {"up": 0, "down": 1}, "other": {"up": 1, "down": 0}},
        })
        items = body["items"]
        self.assertEqual([i["generation_id"] for i in items], [advanced, lore, legacy, standard])
        first = items[0]
        self.assertEqual(set(first), {"id", "generation_id", "user_id", "user_email", "type", "title", "tier",
                                      "model", "rating", "ran_on_server", "comment", "created_at",
                                      "updated_at"})
        self.assertEqual((first["user_id"], first["user_email"], first["type"], first["title"], first["tier"],
                          first["model"], first["rating"], first["ran_on_server"], first["comment"]),
                         (self.user_id, "player@test.io", "script", "Heist", "advanced", "claude-opus-4-8",
                          "down", "no", "crashes"))
        self.assertTrue(first["updated_at"].endswith("Z"))
        lore_item = items[1]
        self.assertEqual((lore_item["tier"], lore_item["model"], lore_item["title"]), (None, None, None))

    def test_empty_summary_lists_every_tier_at_zero(self):
        self.acting_id = self.admin_id
        body = self.client.get("/admin/feedback").json()
        self.assertEqual(body["items"], [])
        self.assertEqual(body["summary"]["total"], 0)
        self.assertEqual(body["summary"]["by_tier"],
                         {key: {"up": 0, "down": 0} for key in ("standard", "plus", "pro", "advanced", "other")})

    def test_title_is_none_when_the_output_is_unreadable(self):
        broken = make_gen(self.db, self.user_id, output="{not json").id
        self.rate(broken, "down")
        self.acting_id = self.admin_id
        self.assertIsNone(self.client.get("/admin/feedback").json()["items"][0]["title"])

    def test_paging_and_limit_clamp(self):
        now = datetime.utcnow()
        older = make_gen(self.db, self.user_id).id
        newer = make_gen(self.db, self.user_id).id
        self.rate(older, "up", updated_at=now - timedelta(hours=2))
        self.rate(newer, "down", updated_at=now - timedelta(hours=1))
        self.acting_id = self.admin_id
        page = self.client.get("/admin/feedback?limit=0").json()
        self.assertEqual([i["generation_id"] for i in page["items"]], [newer])     # clamped up to 1
        self.assertEqual(page["summary"]["total"], 2)                              # summary covers all rows
        page = self.client.get("/admin/feedback?limit=1&offset=1").json()
        self.assertEqual([i["generation_id"] for i in page["items"]], [older])
        self.assertEqual(len(self.client.get("/admin/feedback?limit=100000").json()["items"]), 2)

    def test_admin_only(self):
        self.assertEqual(self.client.get("/admin/feedback").status_code, 403)
        self.assertEqual(self.client.get("/admin/survey").status_code, 403)


class AdminSurveyApiTest(FeedbackApiBase):
    def test_lists_eligible_users_and_sent_surveys_without_the_token_hash(self):
        now = datetime.utcnow()
        make_gen(self.db, self.user_id)
        answered_id = make_user(self.db, email="answered@test.io").id
        make_gen(self.db, answered_id)
        answered = make_survey(self.db, answered_id, sent_by=self.admin_id, sent_at=now - timedelta(days=2),
                               answered_at=now - timedelta(days=1), usefulness=4, purchase_status="no",
                               blocker="price", improve="cheaper packs")
        expired_id = make_user(self.db, email="expired@test.io").id
        make_survey(self.db, expired_id, sent_at=now - timedelta(days=40))
        make_survey(self.db, 999999, sent_at=now)                 # its user was deleted: skipped
        self.acting_id = self.admin_id

        r = self.client.get("/admin/survey")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual([e["user_id"] for e in body["eligible"]], [self.user_id])
        self.assertEqual([(s["email"], s["status"]) for s in body["surveys"]],
                         [("answered@test.io", "answered"), ("expired@test.io", "expired")])
        s = body["surveys"][0]
        self.assertEqual(set(s), {"user_id", "email", "sent_at", "answered_at", "status", "usefulness",
                                  "purchase_status", "blocker", "improve"})
        self.assertEqual((s["user_id"], s["usefulness"], s["purchase_status"], s["blocker"], s["improve"]),
                         (answered_id, 4, "no", "price", "cheaper packs"))
        self.assertTrue(s["sent_at"].endswith("Z") and s["answered_at"].endswith("Z"))
        self.assertNotIn("token", r.text)
        self.assertNotIn(answered.token_hash, r.text)


# ─── DELETE /admin/users/{id} ─────────────────────────────────────────────────

class UserDeletionTest(FeedbackApiBase):
    def test_deleting_a_user_removes_their_ratings_and_survey(self):
        keep_id = make_user(self.db, email="keep@test.io").id
        mine = make_gen(self.db, self.user_id).id
        theirs = make_gen(self.db, keep_id).id
        feedback_store.save_feedback(self.db, self.user_id, mine, "up", None, None)
        feedback_store.save_feedback(self.db, keep_id, theirs, "down", None, None)
        self.db.commit()
        make_survey(self.db, self.user_id)
        make_survey(self.db, keep_id)
        self.acting_id = self.admin_id
        r = self.client.delete(f"/admin/users/{self.user_id}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([f.user_id for f in self.db.query(GenerationFeedback).all()], [keep_id])
        self.assertEqual([s.user_id for s in self.db.query(ProductSurvey).all()], [keep_id])


# ─── The survey email ─────────────────────────────────────────────────────────

class SurveyEmailTest(unittest.TestCase):
    TOKEN = "SURVEY-TOKEN-123"

    def send(self):
        return asyncio.run(email_sender.send_survey_email("player@test.io", self.TOKEN))

    def test_link_points_at_the_feedback_page_with_the_token_in_the_query(self):
        with mock.patch.dict(os.environ, {"APP_FRONTEND_URL": "https://www.rpforge.co/"}):
            self.assertEqual(email_sender.survey_link("TOK"), "https://www.rpforge.co/feedback?t=TOK")

    def test_sends_the_fixed_copy_and_the_link(self):
        provider = mock.AsyncMock(return_value=True)
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "resend", "APP_FRONTEND_URL": "https://www.rpforge.co"}), \
                mock.patch.object(email_sender, "_send_resend", new=provider):
            self.assertTrue(self.send())
        _sender, to_email, subject, html = provider.await_args.args
        link = f"https://www.rpforge.co/feedback?t={self.TOKEN}"
        self.assertEqual(to_email, "player@test.io")
        self.assertEqual(subject, "How is RP Forge working for you?")
        self.assertIn(f'href="{link}"', html)
        self.assertEqual(html.count(link), 2)                     # the button and the paste-able copy
        self.assertIn("Share your feedback", html)
        self.assertIn("We'll only ask this once.", html)

    def test_no_provider_in_development_logs_the_link(self):
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "none", "RPFORGE_ENV": "development"}), \
                self.assertLogs("rpforge", level="WARNING") as logs:
            self.assertFalse(self.send())
        self.assertIn(self.TOKEN, "\n".join(logs.output))

    def test_no_provider_in_production_never_logs_the_link(self):
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "none", "RPFORGE_ENV": "production"}), \
                self.assertLogs("rpforge", level="ERROR") as logs:
            self.assertFalse(self.send())
        self.assertNotIn(self.TOKEN, "\n".join(logs.output))

    def test_a_provider_error_never_raises(self):
        with mock.patch.dict(os.environ, {"EMAIL_PROVIDER": "resend"}), \
                mock.patch.object(email_sender, "_send_resend", new=mock.AsyncMock(side_effect=RuntimeError("down"))), \
                self.assertLogs("rpforge", level="ERROR"):
            self.assertFalse(self.send())


if __name__ == "__main__":
    unittest.main(verbosity=2)
