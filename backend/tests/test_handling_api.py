"""Handling Tuner — the endpoints (main.py, 2026-11-26): the free checks
(POST /handling/check: public, no model, nothing kept), the paid tune (POST
/handling/tune: one credit on Standard, held first, charged only when the
tuned file is delivered), the delivered tunes (GET /handling/tunes[/{id}]) and
what the admin panel shows for them ("Handling · Standard").

The Anthropic client is faked: the real tuner (ai_generator.stream_tune_handling)
runs through the real endpoint on scripted answers. Nothing here calls the API.

Run directly:  python3 tests/test_handling_api.py
"""
import base64
import json
import os
import re
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
from admin_session import trust_admin_session  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import abuse_config  # noqa: E402
import admin_metrics  # noqa: E402
import ai_generator  # noqa: E402
import handling_meta as hm  # noqa: E402
import main  # noqa: E402
import model_tiers  # noqa: E402
import rate_limit  # noqa: E402
from auth import get_current_user  # noqa: E402
from handling_files import car, changed_values, expected_changes, fixture, wrap  # noqa: E402
from models import AbuseStrike, Base, CreditHold, Generation, ModelCall, User, get_db  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SONNET = "claude-sonnet-5-5"


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def answer(*changes, notes=()) -> str:
    return json.dumps({"changes": [{"field": f, "old": 0, "new": new, "reason": reason}
                                   for f, new, reason in changes], "notes": list(notes)})


GOOD = answer(("fInitialDriveForce", 0.31, "More pull out of slow corners."),
              ("fBrakeForce", 0.9, "Shorter stops to match the power."),
              notes=["Raise fTractionCurveMin if slides are hard to catch."])
GOOD_WRITTEN = {"fInitialDriveForce": ("0.260000", "0.310000"), "fBrakeForce": ("0.700000", "0.900000")}


def response(text, stop_reason="end_turn", **usage):
    base = {"input_tokens": 900, "output_tokens": 600, "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 2600}
    base.update(usage)
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=stop_reason,
                           usage=SimpleNamespace(**base))


class FakeStream:
    def __init__(self, resp):
        self.resp = resp

    async def __aenter__(self):
        if isinstance(self.resp, BaseException):
            raise self.resp
        return self

    async def __aexit__(self, *args):
        return False

    async def get_final_message(self):
        return self.resp


class FakeClient:
    """Answers each call with the next scripted response; a call it has no
    answer for fails the test (a request that must be refused makes none)."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        client = self

        class Messages:
            def stream(self, **kwargs):
                client.calls.append(kwargs)
                if not client.responses:
                    raise AssertionError("a model was called")
                return FakeStream(client.responses.pop(0))

        self.messages = Messages()


def parse_sse(text):
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class ApiBase(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        user = User(email="tuner@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        self.current = self.user_id

        def override_db():
            try:
                yield self.db
            finally:
                self.db.close()

        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.db.get(User, self.current)
        self.client = TestClient(main.app)
        for limiter in (rate_limit.generate_user_limiter, rate_limit.generate_ip_limiter, rate_limit.api_limiter,
                        rate_limit.handling_limiter):
            limiter.reset()

    def tearDown(self):
        for dep in (get_db, get_current_user, main.admin_session):
            main.app.dependency_overrides.pop(dep, None)

    def user(self, uid=None):
        self.db.expire_all()
        return self.db.get(User, uid or self.user_id)

    def body(self, **over):
        body = {"handling_b64": b64(fixture("single.meta")), "file_name": "handling.meta",
                "handling_name": "RPFSEDAN", "preset": "sport", "expected_credits": 1}
        body.update(over)
        return body

    def tune(self, client=None, **over):
        self.fake = client or FakeClient()
        with mock.patch.object(ai_generator, "_get_anthropic_client", return_value=self.fake):
            return self.client.post("/handling/tune", json=self.body(**over))

    def gens(self):
        self.db.expire_all()
        return self.db.query(Generation).order_by(Generation.id).all()

    def assert_nothing_happened(self, credits=5):
        """A refused request: no model call, no hold, no generation, every credit where it was."""
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.user().credits, credits)
        self.assertEqual(self.gens(), [])
        self.assertEqual(self.db.query(CreditHold).count(), 0)


# ── the free checks ───────────────────────────────────────────────────────────

class CheckEndpointTest(ApiBase):
    def check(self, handling: bytes, vehicles: bytes = None):
        body = {"handling_b64": b64(handling)}
        if vehicles is not None:
            body["vehicles_b64"] = b64(vehicles)
        return self.client.post("/handling/check", json=body)

    def test_signed_out_no_model_and_nothing_kept(self):
        main.app.dependency_overrides.pop(get_current_user, None)         # a visitor with no account
        data = fixture("pack.meta")
        with mock.patch.object(ai_generator, "_get_anthropic_client", side_effect=AssertionError("a model was called")):
            r = self.check(data, fixture("vehicles.meta"))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), hm.check(data, fixture("vehicles.meta")))
        self.assertEqual([i["name"] for i in r.json()["items"]], ["PACKCOUPE", "packtruck", "PACKBIKE", "PACKBOAT"])
        # Not a row anywhere holds anything of the upload.
        for table in Base.metadata.sorted_tables:
            rows = self.db.execute(table.select()).fetchall()
            self.assertNotIn("PACKCOUPE", repr(rows), table.name)
        self.assertEqual(self.db.query(Generation).count(), 0)
        self.assertEqual(self.db.query(ModelCall).count(), 0)

    def test_the_checks_module_cannot_reach_a_model(self):
        source = (ROOT / "backend" / "handling_meta.py").read_text(encoding="utf-8")
        for name in ("ai_generator", "anthropic", "httpx", "requests", "handling_tune"):
            self.assertNotRegex(source, rf"^\s*(import|from)\s+{name}\b", name)

    def test_a_file_that_is_not_xml_is_an_answer_not_an_error(self):
        r = self.check(fixture("malformed.meta"))
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual((body["ok"], body["errors"], body["items"]), (False, 1, []))
        self.assertEqual(body["findings"][0]["rule"], "xml-error")
        self.assertIn("<fBrakeForce> on line", body["findings"][0]["message"])

    def test_uploads_that_cannot_be_read_are_refused_in_one_sentence(self):
        cases = (
            (self.check(b"x" * (hm.MAX_HANDLING_BYTES + 1)), 413, "too_large",
             "This handling.meta is 301 KB; the limit is 300 KB."),
            (self.check(fixture("single.meta"), b"x" * (hm.MAX_VEHICLES_BYTES + 1)), 413, "too_large",
             "This vehicles.meta is 1,001 KB; the limit is 1,000 KB."),
            (self.check(b"PSIN\x00\x01binary"), 400, "binary", None),
            (self.check(b"   "), 400, "empty", "This handling.meta is empty."),
            (self.client.post("/handling/check", json={"handling_b64": "not base64 !!"}), 400, "bad_file",
             "The handling.meta did not arrive whole. Choose the file again."),
            (self.client.post("/handling/check", json={"handling_b64": b64(fixture("single.meta")),
                                                       "vehicles_b64": "@@@"}), 400, "bad_file",
             "The vehicles.meta did not arrive whole. Choose the file again."),
        )
        for r, status, code, message in cases:
            self.assertEqual(r.status_code, status, r.text)
            self.assertEqual(r.json()["detail"]["error"], code)
            if message:
                self.assertEqual(r.json()["detail"]["message"], message)
        self.assertEqual(self.client.post("/handling/check", json={}).status_code, 422)

    def test_the_largest_pair_of_files_fits_in_one_request(self):
        handling = wrap(car()) + b"<!-- " + b"x" * (hm.MAX_HANDLING_BYTES - len(wrap(car())) - 9) + b" -->"
        vehicles = (b"<CVehicleModelInfo__InitDataList><InitDatas><Item><modelName>car</modelName>"
                    b"<handlingId>CAR</handlingId></Item></InitDatas></CVehicleModelInfo__InitDataList>")
        vehicles += b"<!-- " + b"y" * (hm.MAX_VEHICLES_BYTES - len(vehicles) - 9) + b" -->"
        self.assertEqual((len(handling), len(vehicles)), (hm.MAX_HANDLING_BYTES, hm.MAX_VEHICLES_BYTES))
        r = self.check(handling, vehicles)
        self.assertEqual(r.status_code, 200, r.text[:300])                # under the API's body cap
        self.assertEqual(r.json()["vehicles"], {"models": 1, "matched": 1})

    def test_the_per_network_limit_says_when_to_come_back(self):
        self.assertEqual((rate_limit.handling_limiter.limit, rate_limit.handling_limiter.window), (30, 3600))
        with mock.patch.object(rate_limit, "handling_limiter", rate_limit.RateLimiter(2, 3600, "handling")):
            self.assertEqual([self.check(fixture("single.meta")).status_code for _ in range(3)], [200, 200, 429])
            r = self.check(fixture("single.meta"))
        self.assertEqual(r.json()["detail"], {"error": "rate_limited", "message": "You've run 2 checks in the last "
                                              "hour. Try again in 60 minutes."})
        self.assertTrue(r.headers["Retry-After"].isdigit())
        # The Script Checker's own bucket is another one.
        self.assertIsNot(rate_limit.handling_limiter, rate_limit.checker_limiter)


# ── the paid tune ─────────────────────────────────────────────────────────────

class TuneEndpointTest(ApiBase):
    def test_a_tune_is_one_credit_charged_when_the_file_is_delivered(self):
        r = self.tune(FakeClient(response(GOOD)), note="quick but safe", sliders={"acceleration": "more"},
                      file_name="handling.meta")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.headers["content-type"].startswith("text/event-stream"))
        events = parse_sse(r.text)
        self.assertEqual([e["type"] for e in events], ["committed", "done"])
        done = events[-1]
        self.assertEqual((done["credits_charged"], done["tier"]), (1, "standard"))
        result = done["result"]
        self.assertEqual((result["kind"], result["handling_name"], result["file_name"]),
                         ("handling", "RPFSEDAN", "handling.meta"))
        self.assertEqual([(c["field"], c["old"], c["new"]) for c in result["changes"]],
                         [("fInitialDriveForce", "0.260000", "0.310000"), ("fBrakeForce", "0.700000", "0.900000")])
        self.assertEqual(result["changes"][0]["reason"], "More pull out of slow corners.")
        before, after = fixture("single.meta"), base64.b64decode(result["file_b64"])
        self.assertEqual(changed_values(before, after), expected_changes(before, "RPFSEDAN", GOOD_WRITTEN))

        self.assertEqual(self.user().credits, 4)
        [gen] = self.gens()
        self.assertEqual((gen.id, gen.type, gen.credits_charged, gen.model, gen.failure),
                         (done["generation_id"], "handling", 1, SONNET, None))
        self.assertEqual(json.loads(gen.token_usage)["output_tokens"], 600)       # what it cost is on record
        self.assertEqual(json.loads(gen.input_params), {
            "handling_name": "RPFSEDAN", "vehicle_class": "car", "file_name": "handling.meta",
            "bytes": len(before), "items": 1, "preset": "sport",
            "sliders": {"acceleration": "more", "grip": "same", "braking": "same", "stiffness": "same",
                        "ride_height": "same"},
            "drivetrain": "keep", "note": "quick but safe", "top_speed": None, "top_speed_unit": "kmh"})
        [hold] = self.db.query(CreditHold).all()
        self.assertEqual((hold.status, hold.cost, hold.paid, hold.generation_id), ("kept", 1, 1, gen.id))
        [call] = self.db.query(ModelCall).all()
        self.assertEqual((call.endpoint, call.kind), ("handling:tune", "paid"))
        self.assertIsNotNone(call.ended_at)                               # the abuse guard's call ended with the run
        # The model got the vehicle's values, never the file.
        [sent] = self.fake.calls
        self.assertEqual(sent["model"], SONNET)
        self.assertIn("- Acceleration: more", sent["messages"][0]["content"])
        self.assertNotIn("CHandlingData", json.dumps(sent, default=str))

    def test_invalid_json_twice_is_a_failed_generation_and_free(self):
        r = self.tune(FakeClient(response("not json", output_tokens=200), response("still not json", output_tokens=250)))
        self.assertEqual(r.status_code, 200)
        events = parse_sse(r.text)
        self.assertEqual([e["type"] for e in events], ["committed", "error"])
        self.assertEqual(events[-1]["message"], "AI generation failed: the AI's answer could not be used — your "
                                                "answer could not be read: it was not JSON. No credit was charged.")
        self.assertEqual(events[-1]["category"], "handling_answer")
        self.assertEqual(len(self.fake.calls), 2)                         # one retry, no more
        self.assertEqual(self.user().credits, 5)                          # the hold came back
        [gen] = self.gens()
        self.assertEqual((gen.type, gen.credits_charged, gen.output), ("handling", 0, None))
        self.assertTrue(gen.failure.startswith("handling_answer: the AI's answer could not be used"))
        self.assertEqual(json.loads(gen.token_usage)["output_tokens"], 450)       # both calls' cost is logged
        [hold] = self.db.query(CreditHold).all()
        self.assertEqual((hold.status, hold.reason), ("released", "refund"))

    def test_invalid_json_once_is_asked_again_and_charged_once(self):
        r = self.tune(FakeClient(response("Sure! Here are my thoughts."), response(GOOD)))
        done = parse_sse(r.text)[-1]
        self.assertEqual((done["type"], done["credits_charged"], done["result"]["retried"]), ("done", 1, True))
        self.assertEqual(self.user().credits, 4)
        self.assertEqual(len(self.gens()), 1)

    def test_nothing_to_change_is_never_charged(self):
        r = self.tune(FakeClient(response(answer(notes=["It already drives like that."]))))
        error = parse_sse(r.text)[-1]
        self.assertEqual((error["type"], error["category"]), ("error", "handling_no_change"))
        self.assertIn("found nothing to change for this request (It already drives like that.)", error["message"])
        self.assertEqual(self.user().credits, 5)
        self.assertEqual(len(self.fake.calls), 1)

    def test_a_model_error_is_never_charged(self):
        r = self.tune(FakeClient(RuntimeError("upstream is down")))
        events = parse_sse(r.text)
        self.assertEqual(events[-1], {"type": "error", "message": "AI generation failed. No credit was charged."})
        self.assertEqual(self.user().credits, 5)
        [gen] = self.gens()
        self.assertTrue(gen.failure.startswith("error:RuntimeError"))
        self.assertEqual(self.db.query(CreditHold).one().status, "released")

    def test_what_the_model_may_not_touch_never_reaches_the_file(self):
        raw = answer(("strHandlingFlags", 20000, "x"), ("nInitialDriveGears", 7, "x"), ("fSteeringLock", 500, "Lock."),
                     ("fTractionCurveMin", 3.9, "Forgiving."))
        before = fixture("subhandling.meta")
        r = self.tune(FakeClient(response(raw)), handling_b64=b64(before), handling_name="SUBCAR")
        result = parse_sse(r.text)[-1]["result"]
        self.assertEqual([d["field"] for d in result["dropped"]], ["strHandlingFlags", "nInitialDriveGears"])
        self.assertEqual([(a["field"], a["proposed"], a["applied"]) for a in result["adjusted"]],
                         [("fSteeringLock", "500", "85"), ("fTractionCurveMin", "3.9", "2.35")])   # every clamp shown
        after = base64.b64decode(result["file_b64"])
        self.assertEqual(changed_values(before, after), expected_changes(before, "SUBCAR", {
            "fSteeringLock": ("38.000000", "85.000000"), "fTractionCurveMin": ("2.100000", "2.350000")}))

    def test_the_vehicle_is_found_without_case_and_the_file_name_is_made_safe(self):
        r = self.tune(FakeClient(response(GOOD)), handling_name=" rpfsedan ", file_name="C:\\mods\\my:car\x07.meta")
        result = parse_sse(r.text)[-1]["result"]
        self.assertEqual((result["handling_name"], result["file_name"]), ("RPFSEDAN", "my_car_.meta"))
        for name, safe in (("../../etc/passwd", "passwd"), ("", "handling.meta"), ("...", "handling.meta"),
                           ("a/b/handling (2).meta", "handling (2).meta"), ("x" * 300, "x" * 120)):
            self.assertEqual(main._handling_file_name(name), safe, name)

    def test_one_vehicle_of_a_pack(self):
        before = fixture("pack.meta")
        r = self.tune(FakeClient(response(answer(("fMass", 9000, "Lighter.")))), handling_b64=b64(before),
                      handling_name="packtruck", preset="heavy", drivetrain="awd", top_speed=120, top_speed_unit="kmh")
        result = parse_sse(r.text)[-1]["result"]
        self.assertEqual({c["field"]: c["new"] for c in result["changes"]},
                         {"fMass": "9000.000000", "fDriveBiasFront": "0.400000"})
        after = base64.b64decode(result["file_b64"])
        cut = lambda data: re.split(rb'(?=<Item type="CHandlingData">)', data)  # noqa: E731
        self.assertEqual([b == a for b, a in zip(cut(before), cut(after))], [True, True, False, True, True])
        self.assertEqual(json.loads(self.gens()[0].input_params)["items"], 4)

    # ── refused before anything is held ──────────────────────────────────────

    def refused(self, status, code, **over):
        r = self.tune(**over)
        self.assertEqual(r.status_code, status, r.text[:300])
        detail = r.json()["detail"]
        self.assertEqual(detail["error"], code, detail)
        self.assert_nothing_happened()
        return detail

    def test_a_file_that_cannot_be_tuned_is_refused_before_the_hold(self):
        d = self.refused(400, "not_readable", handling_b64=b64(fixture("malformed.meta")))
        self.assertRegex(d["message"], r"^This file is not valid XML: <fBrakeForce> on line \d+ is never closed "
                                       r"\(the parser noticed at line 65\)\. Fix the file first\. Nothing was charged\.$")
        d = self.refused(404, "no_such_vehicle", handling_name="ADDER")
        self.assertEqual(d["message"], "This handling.meta has no item named ADDER. Nothing was charged.")
        d = self.refused(400, "not_tunable", handling_b64=b64(fixture("pack.meta")), handling_name="PACKBOAT")
        self.assertEqual(d["message"], "PACKBOAT cannot be tuned. It is a boat. The tuner works on cars and bikes. "
                                       "Nothing was charged.")
        d = self.refused(400, "not_tunable", handling_b64=b64(wrap(car("TWIN"), car("twin"))), handling_name="TWIN")
        self.assertIn("used by more than one item", d["message"])
        self.refused(400, "binary", handling_b64=b64(b"PSIN\x00binary"))
        self.refused(400, "empty", handling_b64=b64(b"\n"))
        self.refused(400, "not_readable", handling_b64=b64(fixture("vehicles.meta")))
        r = self.tune(handling_b64="%%%")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (400, "bad_file"))
        self.assert_nothing_happened()

    def test_a_form_the_page_never_sends(self):
        self.refused(400, "bad_preset", preset="ludicrous")
        d = self.refused(400, "bad_top_speed", top_speed=5)
        self.assertEqual(d["message"], "A top speed target is between 40 and 400 km/h. Nothing was charged.")
        for over in ({"sliders": {"grip": "lots"}}, {"drivetrain": "6wd"}, {"top_speed_unit": "knots"},
                     {"handling_name": ""}, {"top_speed": -1}):
            r = self.tune(**over)
            self.assertEqual(r.status_code, 422, over)
            self.assertNotIn("handling_b64", r.text[:2000].replace('"handling_b64"', ""))   # a 422 never echoes the file
        self.assert_nothing_happened()

    def test_the_price_the_button_showed(self):
        d = self.refused(409, "price_changed", expected_credits=2)
        self.assertEqual((d["credits"], d["message"]), (1, "A tune now costs 1 credit. Nothing was charged."))
        with mock.patch.object(main, "HANDLING_CREDITS", 3):
            d = self.refused(409, "price_changed", expected_credits=1)
            self.assertEqual(d["credits"], 3)

    def test_input_caps_are_the_abuse_guards(self):
        over_file = wrap(car()) + b" " * hm.MAX_HANDLING_BYTES
        d = self.refused(413, "input_too_large", handling_b64=b64(over_file))
        self.assertEqual((d["field"], d["limit"]), ("handling_meta", 300_000))
        self.assertTrue(d["message"].startswith("This handling.meta is 301 KB — the tuner takes at most 300 KB."))
        d = self.refused(413, "input_too_large", note="n" * 501)
        self.assertEqual((d["field"], d["size"], d["limit"]), ("handling_note", 501, 500))
        self.assertEqual(self.db.query(AbuseStrike).count(), 0)           # under twice the cap: no strike
        self.tune(note="n" * 1001)
        [strike] = self.db.query(AbuseStrike).all()
        self.assertEqual((strike.endpoint, strike.field), ("handling:tune", "handling_note"))
        with mock.patch.dict(os.environ, {"CAP_HANDLING_NOTE_CHARS": "100"}):
            self.assertEqual(self.tune(note="n" * 101).json()["detail"]["limit"], 100)
            self.assertEqual(self.client.get("/limits").json()["handling_note_chars"], 100)
        limits = self.client.get("/limits").json()
        self.assertEqual((limits["handling_meta_bytes"], limits["handling_note_chars"]), (300_000, 500))

    def test_who_may_tune(self):
        self.user().credits = 0
        self.db.commit()
        r = self.tune()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (402, "insufficient_credits"))
        self.assert_nothing_happened(credits=0)
        self.user().email_verified = False
        self.db.commit()
        r = self.tune()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (403, "email_unverified"))
        main.app.dependency_overrides.pop(get_current_user, None)
        self.assertEqual(self.tune().status_code, 401)                    # signed out
        self.assertEqual(self.fake.calls, [])

    def test_a_trial_credit_pays_and_a_failure_goes_back_to_the_trial(self):
        user = self.user()
        user.credits, user.trial_credits = 0, 2
        user.trial_expires_at = user.trial_granted_at = datetime.utcnow() + timedelta(days=3)
        self.db.commit()
        done = parse_sse(self.tune(FakeClient(response(GOOD))).text)[-1]
        self.assertEqual((done["type"], done["credits_charged"]), ("done", 1))
        self.assertEqual((self.user().trial_credits, self.user().credits), (1, 0))
        self.tune(FakeClient(response("no"), response("no")))
        self.assertEqual((self.user().trial_credits, self.user().credits), (1, 0))   # refunded where it came from

    def test_one_paid_run_at_a_time(self):
        self.db.add(ModelCall(user_id=self.user_id, ip="testclient", endpoint="chat:build", kind="paid",
                              status="admitted", started_at=datetime.utcnow(), seen_at=datetime.utcnow()))
        self.db.commit()
        r = self.tune()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (429, "one_at_a_time"))
        self.assertEqual((self.fake.calls, self.user().credits, self.gens()), ([], 5, []))


class RecentTunesTest(ApiBase):
    def test_a_delivered_tune_can_be_opened_again_by_its_owner_only(self):
        done = parse_sse(self.tune(FakeClient(response(GOOD)), file_name="sedan.meta").text)[-1]
        self.tune(FakeClient(response("no"), response("no")))              # a failed one is not a tune
        rows = self.client.get("/handling/tunes").json()
        self.assertEqual([(t["id"], t["handling_name"], t["file_name"], t["preset"], t["preset_label"]) for t in rows],
                         [(done["generation_id"], "RPFSEDAN", "sedan.meta", "sport", "Sport")])
        self.assertNotIn("file_b64", json.dumps(rows))                    # a row each, never the files
        self.assertTrue(rows[0]["created_at"])

        opened = self.client.get(f"/handling/tunes/{done['generation_id']}").json()
        self.assertEqual(opened["result"], done["result"])               # the same file, the same changes
        self.assertEqual((opened["credits_charged"], opened["handling_name"]), (1, "RPFSEDAN"))

        failed_id = self.gens()[1].id
        script = Generation(user_id=self.user_id, type="script", input_params="{}", output='{"files": []}')
        self.db.add(script)
        other = User(email="other@test.io", password_hash="x", credits=5, generations_used=0, email_verified=True)
        self.db.add(other)
        self.db.commit()
        script_id, other_id = script.id, other.id
        for missing in (failed_id, script_id, 99999):
            self.assertEqual(self.client.get(f"/handling/tunes/{missing}").status_code, 404, missing)
        self.current = other_id
        self.assertEqual(self.client.get(f"/handling/tunes/{done['generation_id']}").status_code, 404)
        self.assertEqual(self.client.get("/handling/tunes").json(), [])
        main.app.dependency_overrides.pop(get_current_user, None)
        self.assertEqual(self.client.get("/handling/tunes").status_code, 401)
        self.assertEqual(self.client.get(f"/handling/tunes/{done['generation_id']}").status_code, 401)

    def test_the_account_history_lists_it_without_its_file(self):
        done = parse_sse(self.tune(FakeClient(response(GOOD))).text)[-1]
        [row] = self.client.get("/user/generations").json()
        self.assertEqual((row["id"], row["type"], row["tier"]), (done["generation_id"], "handling", "standard"))
        self.assertEqual(row["output"]["title"], "RPFSEDAN · Sport")
        self.assertEqual(len(row["output"]["changes"]), 2)
        self.assertNotIn("file_b64", row["output"])
        self.assertNotIn("raw", row["output"])
        self.assertNotIn("resource_name", row)


class AdminTest(ApiBase):
    def setUp(self):
        super().setUp()
        self.tune(FakeClient(response(GOOD)))
        self.tune(FakeClient(response("no", output_tokens=100), response("no", output_tokens=100)))
        user = self.user()
        user.is_admin = True
        self.db.commit()
        trust_admin_session(main)

    def test_costs_are_logged_under_handling_standard(self):
        rows = self.client.get("/admin/costs").json()["tiers"]
        [row] = [r for r in rows if r["kind"] == "handling"]
        self.assertEqual((row["label"], row["tier"], row["base_tier"], row["model"]),
                         ("Handling · Standard", "handling:standard", "standard", SONNET))
        self.assertEqual((row["generations"], row["successes"], row["failures"], row["credits_charged"]), (2, 1, 1, 1))
        self.assertEqual(row["output_tokens"], 800)                       # the delivered run and the failed one
        self.assertGreater(row["usd_cost"], 0)
        self.assertFalse(row["over_floor"])
        # Never mixed into Standard's own row of builds.
        self.assertNotIn("standard", [r["tier"] for r in rows if r["kind"] == "build" and r["generations"]])

    def test_the_overview_has_its_row_with_the_per_request_cap(self):
        tiers = self.client.get("/admin/overview").json()["tiers"]
        [row] = [t for t in tiers if t["kind"] == "handling"]
        self.assertEqual((row["label"], row["tier"], row["credits_label"], row["generations"], row["failed"]),
                         ("Handling · Standard", "handling:standard", "1 credit", 1, 1))
        self.assertEqual((row["limit_eur"], row["limit_basis"], row["over_limit"]),
                         (model_tiers.HANDLING_COST_CAP_EUR, "per_generation", False))
        self.assertAlmostEqual(row["ceiling_eur"], 8000 * 10 / 1_000_000 * admin_metrics.USD_TO_EUR, places=4)

    def test_the_generations_list_names_it(self):
        items = self.client.get("/admin/generations").json()["items"]
        self.assertEqual([(i["type"], i["kind"], i["title"], i["status"], i["tier_label"]) for i in items], [
            ("handling", "Handling", "Handling: RPFSEDAN · Sport", "failed", "Standard"),
            ("handling", "Handling", "Handling: RPFSEDAN · Sport", "ok", "Standard")])
        self.assertTrue(items[0]["failure"].startswith("handling_answer:"))
        only = self.client.get("/admin/generations?type=handling&status=ok").json()["items"]
        self.assertEqual(len(only), 1)


class PrivacyPolicyTest(ApiBase):
    """The Privacy Policy's Handling Tuner section says what a check and a
    tune send, where, and what is kept. What is kept is read off a real tune
    here, then the copy is held to it: a new stored field fails this test
    until the policy says it."""

    PARAMS = {"handling_name": "the vehicle\\'s name", "vehicle_class": "kind (car or bike)",
              "file_name": "the file name", "bytes": "the size of the file", "items": "how many vehicles it holds",
              "preset": "the preset", "sliders": "the less, same or more choices", "drivetrain": "the drivetrain",
              "note": "your note", "top_speed": "the top speed target", "top_speed_unit": "the top speed target"}
    OUTPUT = {"file_b64": "the whole tuned file", "bytes": "the whole tuned file", "file_name": "the file name",
              "changes": "the list of changed values with their reasons",
              "adjusted": "held to a limit or not used", "dropped": "held to a limit or not used",
              "raw": "the answer the AI wrote", "notes": "the answer the AI wrote",
              "request": "with the form", "handling_name": "the vehicle\\'s name", "vehicle_class": "kind (car or bike)",
              # derived from the above, or covered by "Prompts, generated content and usage"
              "kind": None, "title": None, "top_speed": None, "retried": None, "model": None, "usage": None}

    def test_the_policy_says_what_a_check_and_a_tune_send_and_keep(self):
        from test_fix_input import privacy_section
        text = privacy_section("Handling Tuner")
        self.assertTrue(text, "the Privacy Policy has no Handling Tuner section")
        for fact in ("without any AI model", "Nothing of a check is stored", "sent to Anthropic",
                     "only that vehicle\\'s handling name and the numbers of the fields the tuner edits",
                     "its comments and its other vehicles are not sent to Anthropic", "a vehicles.meta never is",
                     "so that you can download it again", "kept like your other generations"):
            self.assertIn(fact, text)

        self.tune(FakeClient(response(GOOD)), handling_b64=b64(fixture("comments.meta")), handling_name="CMTCAR",
                  note="quick but safe", top_speed=200, drivetrain="awd")
        [gen] = self.gens()
        params, output = json.loads(gen.input_params), json.loads(gen.output)
        self.assertEqual(set(params), set(self.PARAMS))
        self.assertEqual(set(output), set(self.OUTPUT))
        for phrase in filter(None, list(self.PARAMS.values()) + list(self.OUTPUT.values())):
            self.assertIn(phrase, text)
        # What went to Anthropic: the name, the numbers, the form and the note. Not the file.
        sent = json.dumps(self.fake.calls[0], default=str)
        for there in ("CMTCAR", "quick but safe", "fMass = 1650", "all-wheel drive"):
            self.assertIn(there, sent)
        for absent in ("CMTCAR2", "Handling pack by someone", "DISABLED", "stock was", "strHandlingFlags",
                       "fBackEndPopUpCarImpulseMult", "comments.meta"):
            self.assertNotIn(absent, sent)
        # And a check keeps nothing (CheckEndpointTest scans every table for the upload).
        self.assertEqual(self.db.query(Generation).count(), 1)
        self.client.post("/handling/check", json={"handling_b64": b64(fixture("pack.meta")),
                                                  "vehicles_b64": b64(fixture("vehicles.meta"))})
        self.assertEqual(self.db.query(Generation).count(), 1)


class CostKindTest(unittest.TestCase):
    def test_a_handling_tune_is_its_own_kind(self):
        self.assertEqual(admin_metrics.HANDLING_TYPE, "handling")
        self.assertEqual(main.HANDLING_TYPE, "handling")
        self.assertEqual(admin_metrics.generation_kind("handling", 0), "handling")
        usage = {"input_tokens": 900, "output_tokens": 600}
        [row] = admin_metrics.cost_table([(1, "handling", SONNET, usage, 1, False, 0)], price_per_credit_eur=0.35)
        self.assertEqual((row["label"], row["kind"], row["tier"]), ("Handling · Standard", "handling", "handling:standard"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
