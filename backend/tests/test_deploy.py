"""Tests for the Deploy-to-Server subsystem.

Covers:
  - pure helpers: resource slugging + name safety, pair-code create/consume,
    token hashing (deploy.py)
  - pairing flow: /deploy/pair (JWT) → /deploy/exchange (code → token), including
    single-use codes, expiry, and server_id ownership conflicts
  - deploy-token auth: companion endpoints reject a bad/revoked token (401) and a
    token can only touch deployments queued to ITS OWN server (isolation)
  - queue ownership invariants (must own both the generation and the server)
  - the full happy path: queue → pending → files (→ installing) → status

Path-traversal / extension / size enforcement on the WRITE side lives in the Lua
companion (companion/rpforge_deploy/server.lua); the backend-side name guard
(is_safe_resource_name / slugify_resource) is unit-tested here.

Run directly:  python3 tests/test_deploy.py
"""
import io
import json
import os
import re
import sys
import unittest
import zipfile
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User, Generation, DeployServer, DeployPairCode, Deployment, get_db
from auth import get_current_user
import deploy
import main


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def make_user(db, email="u@test.io", credits=0):
    u = User(email=email, password_hash="x", credits=credits,
             generations_used=0, email_verified=True)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def make_script_generation(db, user, title="Police Job", with_files=True):
    output = {
        "title": title,
        "framework": "QBCore",
        "files": [
            {"name": "fxmanifest.lua", "language": "lua", "content": "games { 'gta5' }"},
            {"name": "server.lua", "language": "lua", "content": "print('hi')"},
        ] if with_files else [],
    }
    gen = Generation(
        user_id=user.id, type="script",
        input_params=json.dumps({"description": title}),
        output=json.dumps(output), credits_charged=1,
    )
    db.add(gen)
    db.commit()
    db.refresh(gen)
    return gen


def make_paired_server(db, user, server_id="srv_" + "a" * 32, name="Test Server"):
    """Create a paired server directly and return (server, plaintext_token)."""
    token = deploy.generate_deploy_token()
    srv = DeployServer(user_id=user.id, server_id=server_id,
                       token_hash=deploy.hash_deploy_token(token), name=name)
    db.add(srv)
    db.commit()
    db.refresh(srv)
    return srv, token


def reset_limiters():
    from rate_limit import deploy_token_limiter, deploy_exchange_limiter
    deploy_token_limiter.reset()
    deploy_exchange_limiter.reset()


# ─── Pure helpers ─────────────────────────────────────────────────────────────

class SlugAndNameTest(unittest.TestCase):
    def test_slugify_basic(self):
        # No "rpforge_" prefix — the resource already lives under
        # rpforge_deploy/deployed/<slug>/, so a prefix here is wasted path budget.
        self.assertEqual(deploy.slugify_resource("Police Job"), "police-job")

    def test_slugify_strips_symbols_and_traversal(self):
        # A hostile title can never produce path separators or traversal.
        s = deploy.slugify_resource("../../etc/passwd & rm -rf")
        self.assertTrue(deploy.is_safe_resource_name(s))
        self.assertNotIn("/", s)
        self.assertNotIn("..", s)

    def test_slugify_empty_falls_back(self):
        self.assertEqual(deploy.slugify_resource("!!!"), "resource")

    def test_slugify_caps_length_at_word_boundary(self):
        # The real-world failure: a long generation title (here mirroring
        # "ESX Custom Chat System (replaces the default...)") must not produce
        # a slug anywhere near the old 55+ char rpforge_<title> length — and the
        # cut should land on a '-' rather than mid-word.
        title = "ESX Custom Chat System Replaces The Default Five Alarm Edition"
        slug = deploy.slugify_resource(title)
        self.assertLessEqual(len(slug), deploy._SLUG_MAX_LEN)
        self.assertFalse(slug.startswith("rpforge_"))
        full = re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9]+", "-", title.lower())).strip("-")
        self.assertTrue(full.startswith(slug), f"{slug!r} not a prefix of {full!r}")
        if len(slug) < len(full):
            self.assertEqual(full[len(slug)], "-", "truncation cut mid-word")

    def test_slugify_hard_truncates_when_no_boundary_available(self):
        # A single word longer than the cap has no '-' to land on — must still
        # produce a valid, capped, non-empty slug rather than erroring out.
        slug = deploy.slugify_resource("a" * 100)
        self.assertEqual(len(slug), deploy._SLUG_MAX_LEN)
        self.assertTrue(deploy.is_safe_resource_name(slug))

    def test_unique_slug_returns_base_when_free(self):
        self.assertEqual(deploy.unique_slug("Police Job", taken=set()), "police-job")

    def test_unique_slug_appends_suffix_on_collision(self):
        taken = {"police-job"}
        self.assertEqual(deploy.unique_slug("Police Job", taken), "police-job-2")
        taken.add("police-job-2")
        self.assertEqual(deploy.unique_slug("Police Job", taken), "police-job-3")

    def test_unique_slug_stays_within_max_len_when_suffixing(self):
        title = "ESX Custom Chat System Replaces The Default Five Alarm Edition"
        base = deploy.slugify_resource(title)
        result = deploy.unique_slug(title, taken={base})
        self.assertLessEqual(len(result), deploy._SLUG_MAX_LEN)
        self.assertTrue(result.endswith("-2"))
        self.assertTrue(deploy.is_safe_resource_name(result))

    def test_is_safe_resource_name_accepts_slug(self):
        self.assertTrue(deploy.is_safe_resource_name("police_job-2"))

    def test_is_safe_resource_name_rejects_traversal_and_seps(self):
        for bad in ("..", ".", "a/b", "a\\b", "", "UPPER", "has space", "x" * 200):
            self.assertFalse(deploy.is_safe_resource_name(bad), bad)


class PairCodeTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db)

    def test_create_then_consume_returns_user(self):
        code = deploy.create_pair_code(self.db, self.user.id)
        self.assertEqual(deploy.consume_pair_code(self.db, code), self.user.id)

    def test_code_is_single_use(self):
        code = deploy.create_pair_code(self.db, self.user.id)
        self.assertEqual(deploy.consume_pair_code(self.db, code), self.user.id)
        self.assertIsNone(deploy.consume_pair_code(self.db, code))  # second use fails

    def test_code_normalization_ignores_dash_and_case(self):
        code = deploy.create_pair_code(self.db, self.user.id)
        messy = " " + code.lower().replace("-", "") + " "
        self.assertEqual(deploy.consume_pair_code(self.db, messy), self.user.id)

    def test_expired_code_rejected(self):
        code = deploy.create_pair_code(self.db, self.user.id)
        row = self.db.query(DeployPairCode).one()
        row.expires_at = datetime.utcnow() - timedelta(minutes=1)
        self.db.commit()
        self.assertIsNone(deploy.consume_pair_code(self.db, code))

    def test_unknown_code_rejected(self):
        self.assertIsNone(deploy.consume_pair_code(self.db, "ZZZZ-2222"))

    def test_token_hash_is_not_plaintext(self):
        token = deploy.generate_deploy_token()
        h = deploy.hash_deploy_token(token)
        self.assertNotEqual(token, h)
        self.assertEqual(h, deploy.hash_deploy_token(token))  # deterministic


# ─── Web-UI (JWT) flow: pair, exchange, queue, list, revoke ───────────────────

class DeployWebFlowTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db, email="owner@test.io", credits=5)

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)
        reset_limiters()

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def test_pair_then_exchange_issues_token(self):
        code = self.client.post("/deploy/pair").json()["code"]
        r = self.client.post("/deploy/exchange", json={
            "code": code, "server_id": "srv_" + "b" * 32, "name": "My Box"})
        self.assertEqual(r.status_code, 200, r.text)
        token = r.json()["deploy_token"]
        # Token is stored only as a hash.
        srv = self.db.query(DeployServer).one()
        self.assertEqual(srv.token_hash, deploy.hash_deploy_token(token))
        self.assertNotEqual(srv.token_hash, token)

    def test_the_companion_never_prints_or_logs_its_deploy_token(self):
        # After pairing it printed `set rpforge_deploy_token "<the token>"` to
        # the server console, which txAdmin shows live and keeps in its logs —
        # the one credential that reaches this account's deployments
        # (2026-11-18). Nothing here runs server.lua (only a FiveM server
        # can), so this reads it: no call that writes to the console or the
        # log file is handed the token.
        import lua_ast
        from lua_ast import walk
        path = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, "companion", "rpforge_deploy", "server.lua")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        tree = lua_ast.parse(source)
        secret = {"Token", "deploy_token", "fromConvar", "cached"}
        writers = {"print", "log", "Trace", "error", "warn"}

        def mentions(node):
            # Whether it is set (`Token ~= nil`, `not Token`) says nothing of what it is.
            if node.kind == "BinOp" and node.op in ("==", "~="):
                return None
            if node.kind == "UnOp" and node.op == "not":
                return None
            if node.kind == "Name" and node.name in secret:
                return node.name
            if node.kind == "Index" and getattr(node.key, "kind", "") == "String" and node.key.value in secret:
                return node.key.value
            for child in lua_ast.iter_children(node):
                found = mentions(child)
                if found:
                    return found
            return None

        calls = [n for n in walk(tree) if n.kind == "Call" and lua_ast.final_name(n) in writers]
        self.assertGreater(len(calls), 10)                       # the reader finds the file's prints and logs
        for call in calls:
            for arg in call.args:
                self.assertIsNone(mentions(arg), f"server.lua:{call.line} writes the deploy token out")
        # What it says instead: where the token is, and how to move it.
        pairing = source[source.index("local function pair("):source.index("-- ── commands")]
        self.assertIn(".rpforge_token", pairing)
        self.assertIn("rpforge_deploy_token", pairing)
        zf = zipfile.ZipFile(io.BytesIO(self.client.get("/deploy/companion.zip").content))
        self.assertEqual(zf.read("rpforge_deploy/server.lua").decode(), source)   # what a server owner downloads

    def test_companion_zip_bakes_in_public_url(self):
        os.environ["APP_BASE_URL"] = "https://api.example.com"
        try:
            r = self.client.get("/deploy/companion.zip")
        finally:
            os.environ.pop("APP_BASE_URL", None)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/zip")
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()
        for expected in ("fxmanifest.lua", "config.lua", "server.lua", "README.md"):
            self.assertIn(f"rpforge_deploy/{expected}", names)
        config = zf.read("rpforge_deploy/config.lua").decode()
        self.assertIn("https://api.example.com", config)
        self.assertNotIn("http://localhost:8000", config)

    def test_companion_zip_falls_back_to_request_origin_when_unconfigured(self):
        # Without APP_BASE_URL, the endpoint must not silently keep the
        # localhost literal — it should bake in the URL the request actually
        # came in on (here, TestClient's default "http://testserver").
        os.environ.pop("APP_BASE_URL", None)
        r = self.client.get("/deploy/companion.zip")
        self.assertEqual(r.status_code, 200)
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        config = zf.read("rpforge_deploy/config.lua").decode()
        self.assertIn("http://testserver", config)

    def test_exchange_bad_code_rejected(self):
        r = self.client.post("/deploy/exchange", json={
            "code": "NOPE-0000", "server_id": "srv_" + "c" * 32})
        self.assertEqual(r.status_code, 400)

    def test_repair_same_owner_rotates_token(self):
        sid = "srv_" + "d" * 32
        code1 = self.client.post("/deploy/pair").json()["code"]
        t1 = self.client.post("/deploy/exchange", json={"code": code1, "server_id": sid}).json()["deploy_token"]
        code2 = self.client.post("/deploy/pair").json()["code"]
        t2 = self.client.post("/deploy/exchange", json={"code": code2, "server_id": sid}).json()["deploy_token"]
        self.assertNotEqual(t1, t2)
        self.assertEqual(self.db.query(DeployServer).count(), 1)  # same row, rotated
        srv = self.db.query(DeployServer).one()
        self.assertEqual(srv.token_hash, deploy.hash_deploy_token(t2))

    def test_exchange_server_id_owned_by_other_user_conflicts(self):
        other = make_user(self.db, email="other@test.io")
        make_paired_server(self.db, other, server_id="srv_" + "e" * 32)
        code = self.client.post("/deploy/pair").json()["code"]
        r = self.client.post("/deploy/exchange", json={"code": code, "server_id": "srv_" + "e" * 32})
        self.assertEqual(r.status_code, 409)

    def test_list_and_revoke(self):
        srv, _ = make_paired_server(self.db, self.user, server_id="srv_" + "f" * 32)
        listed = self.client.get("/deploy/servers").json()
        self.assertEqual(len(listed), 1)
        r = self.client.delete(f"/deploy/servers/{srv.server_id}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.db.query(DeployServer).count(), 0)

    def test_revoke_ends_in_flight_deployments(self):
        # A revoked server's token can never pick up or report a deployment
        # again, so one still queued or installing would poll as such forever.
        srv, _ = make_paired_server(self.db, self.user, server_id="srv_" + "f" * 32)
        queued = self.client.post("/deploy/queue", json={
            "generation_id": make_script_generation(self.db, self.user).id,
            "server_id": srv.server_id}).json()["deployment_id"]
        installing = self.client.post("/deploy/queue", json={
            "generation_id": make_script_generation(self.db, self.user, title="Shop").id,
            "server_id": srv.server_id}).json()["deployment_id"]
        staged = self.client.post("/deploy/queue", json={
            "generation_id": make_script_generation(self.db, self.user, title="Garage").id,
            "server_id": srv.server_id}).json()["deployment_id"]
        self.db.query(Deployment).filter(Deployment.id == installing).update({"status": "installing"})
        self.db.query(Deployment).filter(Deployment.id == staged).update(
            {"status": "action_required", "error": "move deployed/garage/ and run `ensure garage`"})
        self.db.commit()

        self.assertEqual(self.client.delete(f"/deploy/servers/{srv.server_id}").status_code, 200)

        for dep_id in (queued, installing):
            st = self.client.get(f"/deploy/status/{dep_id}").json()
            self.assertEqual(st["status"], "failed")
            self.assertIn("revoked", st["error"])
        st = self.client.get(f"/deploy/status/{staged}").json()
        self.assertEqual(st["status"], "action_required")  # a finished one keeps its outcome
        self.assertIn("ensure garage", st["error"])

    def test_queue_requires_owned_generation(self):
        srv, _ = make_paired_server(self.db, self.user, server_id="srv_" + "g" * 32)
        other = make_user(self.db, email="thief@test.io")
        foreign_gen = make_script_generation(self.db, other)
        r = self.client.post("/deploy/queue", json={
            "generation_id": foreign_gen.id, "server_id": srv.server_id})
        self.assertEqual(r.status_code, 404)  # not the caller's generation

    def test_queue_requires_owned_server(self):
        other = make_user(self.db, email="stranger@test.io")
        foreign_srv, _ = make_paired_server(self.db, other, server_id="srv_" + "h" * 32)
        gen = make_script_generation(self.db, self.user)
        r = self.client.post("/deploy/queue", json={
            "generation_id": gen.id, "server_id": foreign_srv.server_id})
        self.assertEqual(r.status_code, 404)  # not the caller's server

    def test_queue_rejects_generation_without_files(self):
        srv, _ = make_paired_server(self.db, self.user, server_id="srv_" + "i" * 32)
        gen = make_script_generation(self.db, self.user, with_files=False)
        r = self.client.post("/deploy/queue", json={
            "generation_id": gen.id, "server_id": srv.server_id})
        self.assertEqual(r.status_code, 400)

    def test_queue_dedupes_double_click(self):
        srv, _ = make_paired_server(self.db, self.user, server_id="srv_" + "j" * 32)
        gen = make_script_generation(self.db, self.user)
        body = {"generation_id": gen.id, "server_id": srv.server_id}
        d1 = self.client.post("/deploy/queue", json=body).json()["deployment_id"]
        d2 = self.client.post("/deploy/queue", json=body).json()["deployment_id"]
        self.assertEqual(d1, d2)
        self.assertEqual(self.db.query(Deployment).count(), 1)


# ─── Companion (deploy-token) flow: auth, isolation, happy path ───────────────

class DeployTokenFlowTest(unittest.TestCase):
    def setUp(self):
        self.db = make_session()
        self.user = make_user(self.db, email="srvowner@test.io")

        def override_db():
            yield self.db
        main.app.dependency_overrides[get_db] = override_db
        # Companion endpoints don't use get_current_user; queue does. Override it
        # to the owner so we can seed queued deployments through the API.
        main.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(main.app)
        reset_limiters()

        self.srv, self.token = make_paired_server(self.db, self.user, server_id="srv_" + "a" * 32)
        self.gen = make_script_generation(self.db, self.user)
        self.dep = Deployment(user_id=self.user.id, server_id=self.srv.server_id,
                              generation_id=self.gen.id, status="queued")
        self.db.add(self.dep)
        self.db.commit()
        self.db.refresh(self.dep)

    def tearDown(self):
        main.app.dependency_overrides.pop(get_db, None)
        main.app.dependency_overrides.pop(get_current_user, None)

    def _auth(self, token):
        return {"Authorization": f"Bearer {token}"}

    def test_a_token_never_reaches_another_users_deployment(self):
        """A server_id belongs to one user at a time, but a deployment outlives
        its server row (a revoke before 2026-10-10 left queued ones behind).
        When another account pairs that server_id later, its token must not get
        the previous owner's deployments: they are that user's own code."""
        other = make_user(self.db, email="previous-owner@test.io")
        stale = Deployment(user_id=other.id, server_id=self.srv.server_id,
                           generation_id=make_script_generation(self.db, other, title="Bank Heist").id,
                           status="queued")
        self.db.add(stale)
        self.db.commit()
        self.db.refresh(stale)
        r = self.client.get("/deploy/pending", headers=self._auth(self.token))
        self.assertEqual([p["deployment_id"] for p in r.json()["pending"]], [self.dep.id])
        self.assertEqual(self.client.get(f"/deploy/files/{stale.id}", headers=self._auth(self.token)).status_code, 404)
        r = self.client.post(f"/deploy/status/{stale.id}", headers=self._auth(self.token),
                             json={"status": "installed"})
        self.assertEqual(r.status_code, 404)
        self.db.refresh(stale)
        self.assertEqual(stale.status, "queued")

    def test_pending_lists_queued(self):
        r = self.client.get("/deploy/pending", headers=self._auth(self.token))
        self.assertEqual(r.status_code, 200, r.text)
        pending = r.json()["pending"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["deployment_id"], self.dep.id)
        self.assertEqual(pending[0]["resource"], "police-job")

    def test_deploy_folder_is_the_readme_and_zip_name(self):
        # The README's `ensure` line and the chat zip folder come from
        # resource_name() too — a declared manifest name wins for all three.
        import json
        from readme_generator import build_readme
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\nname 'pd-job'"},
                 {"name": "server.lua", "content": "print('x')"}]
        self.gen.output = json.dumps({"title": "Police Job", "files": files})
        self.db.commit()
        pending = self.client.get("/deploy/pending", headers=self._auth(self.token)).json()["pending"]
        self.assertEqual(pending[0]["resource"], "pd-job")
        self.assertIn("ensure pd-job`", build_readme(files, "QBCore", "Police Job"))

    def test_pending_updates_last_seen(self):
        self.assertIsNone(self.db.query(DeployServer).one().last_seen)
        self.client.get("/deploy/pending", headers=self._auth(self.token))
        self.assertIsNotNone(self.db.query(DeployServer).one().last_seen)

    def test_bad_token_rejected(self):
        r = self.client.get("/deploy/pending", headers=self._auth("garbage"))
        self.assertEqual(r.status_code, 401)

    def test_revoked_token_stops_working_immediately(self):
        self.db.delete(self.srv)
        self.db.commit()
        r = self.client.get("/deploy/pending", headers=self._auth(self.token))
        self.assertEqual(r.status_code, 401)

    def test_repair_after_revoke_gets_no_stale_deployment(self):
        # The companion keeps its server_id, so pairing it again after a revoke
        # must not install a deployment the owner gave up on by revoking.
        sid = self.srv.server_id
        self.client.delete(f"/deploy/servers/{sid}")
        _, token = make_paired_server(self.db, self.user, server_id=sid)
        r = self.client.get("/deploy/pending", headers=self._auth(token))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["pending"], [])

    def test_server_id_query_mismatch_forbidden(self):
        r = self.client.get("/deploy/pending?server_id=srv_" + "z" * 32,
                            headers=self._auth(self.token))
        self.assertEqual(r.status_code, 403)

    def test_files_returns_payload_and_marks_installing(self):
        r = self.client.get(f"/deploy/files/{self.dep.id}", headers=self._auth(self.token))
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["resource"], "police-job")
        self.assertEqual({f["name"] for f in data["files"]}, {"fxmanifest.lua", "server.lua"})
        self.db.refresh(self.dep)
        self.assertEqual(self.dep.status, "installing")

    def test_files_gives_colliding_titles_distinct_slugs(self):
        # Two different generations whose titles slugify to the same base name,
        # both queued to the same server: the second must not silently overwrite
        # the first's staged files under deployed/<slug>/.
        gen2 = make_script_generation(self.db, self.user, title="Police Job")
        dep2 = Deployment(user_id=self.user.id, server_id=self.srv.server_id,
                          generation_id=gen2.id, status="queued")
        self.db.add(dep2)
        self.db.commit()
        self.db.refresh(dep2)

        r1 = self.client.get(f"/deploy/files/{self.dep.id}", headers=self._auth(self.token))
        r2 = self.client.get(f"/deploy/files/{dep2.id}", headers=self._auth(self.token))
        self.assertEqual(r1.json()["resource"], "police-job")
        self.assertEqual(r2.json()["resource"], "police-job-2")

    def test_files_redeploy_of_same_generation_reuses_its_own_slug(self):
        # "Deploy again" on the SAME generation/server should not grow a fresh
        # suffix every time — only a genuinely different generation collides.
        dep2 = Deployment(user_id=self.user.id, server_id=self.srv.server_id,
                          generation_id=self.gen.id, status="queued")
        self.db.add(dep2)
        self.db.commit()
        self.db.refresh(dep2)

        r1 = self.client.get(f"/deploy/files/{self.dep.id}", headers=self._auth(self.token))
        r2 = self.client.get(f"/deploy/files/{dep2.id}", headers=self._auth(self.token))
        self.assertEqual(r1.json()["resource"], "police-job")
        self.assertEqual(r2.json()["resource"], "police-job")

    def test_token_cannot_read_other_servers_deployment(self):
        # A second server (same or different owner) must not fetch this deployment.
        other_srv, other_token = make_paired_server(self.db, self.user, server_id="srv_" + "b" * 32)
        r = self.client.get(f"/deploy/files/{self.dep.id}", headers=self._auth(other_token))
        self.assertEqual(r.status_code, 404)

    def test_status_report_updates_deployment(self):
        r = self.client.post(f"/deploy/status/{self.dep.id}",
                             headers=self._auth(self.token),
                             json={"status": "failed", "error": "ensure failed: missing dependency"})
        self.assertEqual(r.status_code, 200, r.text)
        self.db.refresh(self.dep)
        self.assertEqual(self.dep.status, "failed")
        self.assertIn("ensure failed", self.dep.error)

    def test_status_rejects_unknown_status(self):
        r = self.client.post(f"/deploy/status/{self.dep.id}",
                             headers=self._auth(self.token),
                             json={"status": "hacked"})
        self.assertEqual(r.status_code, 400)

    def test_status_report_accepts_action_required_with_instructions(self):
        r = self.client.post(f"/deploy/status/{self.dep.id}",
                             headers=self._auth(self.token),
                             json={"status": "action_required",
                                   "error": "move deployed/myscript/ to resources/myscript/ and run `ensure myscript`"})
        self.assertEqual(r.status_code, 200, r.text)
        self.db.refresh(self.dep)
        self.assertEqual(self.dep.status, "action_required")
        self.assertIn("ensure myscript", self.dep.error)

    def test_status_isolation_other_server_cannot_report(self):
        _, other_token = make_paired_server(self.db, self.user, server_id="srv_" + "c" * 32)
        r = self.client.post(f"/deploy/status/{self.dep.id}",
                             headers=self._auth(other_token),
                             json={"status": "installed"})
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
