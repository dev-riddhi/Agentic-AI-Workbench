"""Disposable first-run, member invitation and account lifecycle checks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from pathlib import Path
import secrets
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, update

from app.features.user import codes, session
from database import database, seed
from database.models import AccountCode, RefreshToken, User
from main import app
from test.test_access_and_schedule import TemporaryDatabase, WorkspaceFixture

HEADERS = {"Origin": "http://localhost:3000", "X-Workbench": "console"}
BASE = "users/session/"
INVITES = "users/invitations"


class CodeMigration(TemporaryDatabase):
    def test_upgrade_and_remove_codes(self):
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            for fn, revision in [(command.upgrade, "head"), (command.downgrade, "reviewed_actions"),
                                 (command.upgrade, "head")]:
                fn(config, revision)
                self.assertEqual(inspect(conn).has_table("account_codes"), revision == "head")


class FirstRun(TemporaryDatabase):
    def setUp(self):
        super().setUp()
        database.init_db()
        self.enterContext(patch.object(session, "attempts", session.Attempts()))
        self.client = TestClient(app, base_url="http://testserver/api/v1/")
        self.addCleanup(self.client.close)
        with self.sessions.begin() as db:
            _, code = codes.issue(db, "setup")
        self.data = dict(name=" Local owner ", email="owner@example.org", password=secrets.token_urlsafe(24), code=code)

    def test_one_owner_under_contention_and_no_fallback_admin(self):
        self.assertTrue(self.client.get("users/setup").json()["needs_setup"])
        url = BASE + "setup"
        self.assertEqual(self.client.post(url, json=self.data).status_code, 403)
        self.assertEqual(self.client.post(url, headers=HEADERS, json=dict(self.data, code="X"*43)).status_code, 409)
        self.assertEqual(self.client.post(url, headers=HEADERS, json=dict(self.data, is_admin=True)).status_code, 422)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda i: self.client.post(url, headers=HEADERS,
                                     json=dict(self.data, email=f"owner{i}@example.org")), range(2)))
        self.assertEqual(sorted(r.status_code for r in results), [201, 409])
        winner = next(r.json() for r in results if r.status_code == 201)
        self.assertTrue(winner["is_admin"])
        self.assertEqual(winner["name"], "Local owner")
        self.assertNotIn("password_hash", winner)
        self.assertFalse(self.client.get("users/setup").json()["needs_setup"])
        with self.sessions.begin() as db, self.assertRaises(ValueError):
            codes.issue(db, "setup")
        self.assertIs(seed.database.SessionLocal, self.sessions)
        with patch.dict(os.environ, ADMIN_PASSWORD=self.data["password"]), self.assertRaises(RuntimeError):
            seed.seed_admin()
        with self.sessions() as db:
            self.assertEqual(db.query(User).count(), 1)

    def test_setup_expiry_reissue_and_throttle(self):
        with self.sessions.begin() as db:
            _, new = codes.issue(db, "setup")
            self.assertNotEqual(db.scalar(select(AccountCode.digest)), new)
        url = BASE + "setup"
        self.assertEqual(self.client.post(url, headers=HEADERS, json=self.data).status_code, 409)
        current = dict(self.data, code=new)
        with patch.object(codes, "now", return_value=codes.now() + timedelta(minutes=16)):
            self.assertEqual(self.client.post(url, headers=HEADERS, json=current).status_code, 409)
        for _ in range(4):
            self.assertEqual(self.client.post(url, headers=HEADERS, json=self.data).status_code, 409)
        self.assertEqual(self.client.post(url, headers=HEADERS, json=current).status_code, 429)

    def test_private_validation_errors(self):
        for data in [dict(self.data, password="short"), dict(self.data, name="  "), dict(self.data, role="admin")]:
            response = self.client.post(BASE + "setup", headers=HEADERS, json=data)
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(data["password"], response.text)
            self.assertNotIn(data["code"], response.text)
            self.assertEqual(response.headers["cache-control"], "no-store")


class Accounts(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(session, "attempts", session.Attempts()))
        self.login("owner")
        self.new = dict(name="Member", email="member@example.org", password=secrets.token_urlsafe(24))

    def invite(self):
        data = dict(email=self.new["email"], current_password=self.password)
        response = self.client.post(INVITES, json=data)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_invitation_is_member_only_email_bound_and_one_use(self):
        self.assertEqual(self.client.post(INVITES, json=dict(email=self.new["email"], current_password="x")).status_code, 403)
        invite = self.invite()
        self.assertNotIn(invite["code"], self.client.get(INVITES).text)
        data = dict(self.new, code=invite["code"])
        for changes, status in [({"email": "other@example.org"}, 409), ({"is_admin": True}, 422)]:
            result = self.client.post(BASE + "join", headers=HEADERS, json={**data, **changes})
            self.assertEqual(result.status_code, status)
        self.assertEqual(self.client.post(BASE + "setup", headers=HEADERS, json=data).status_code, 409)
        result = self.client.post(BASE + "join", headers=HEADERS, json=data)
        self.assertEqual(result.status_code, 201, result.text)
        self.assertFalse(result.json()["is_admin"])
        self.assertEqual(self.client.post(BASE + "join", headers=HEADERS, json=data).status_code, 409)
        self.assertEqual(self.client.get(INVITES).json(), [])

    def test_unicode_addresses_match_directory_comparisons(self):
        self.new["email"] = "straße@example.org"
        data = dict(self.new, code=self.invite()["code"])
        self.assertEqual(self.client.post(BASE + "join", headers=HEADERS,
                                          json=dict(data, email="strasse@example.org")).status_code, 409)
        self.client.post(BASE + "join", headers=HEADERS, json=data).raise_for_status()

    def test_invite_replacement_and_withdrawal(self):
        first = self.invite()
        second = self.invite()
        self.client.delete(INVITES + "/" + second["id"]).raise_for_status()
        for entry in (first, second):
            data = dict(self.new, code=entry["code"])
            self.assertEqual(self.client.post(BASE + "join", headers=HEADERS, json=data).status_code, 409)

    def test_invitation_expiry_and_issuer_role(self):
        invite = self.invite()
        data = dict(self.new, code=invite["code"])
        with patch.object(codes, "now", return_value=codes.now() + timedelta(hours=25)):
            self.assertEqual(self.client.post(BASE + "join", headers=HEADERS, json=data).status_code, 409)
        with self.sessions.begin() as db:
            db.get(User, self.owner).is_admin = False
        self.assertEqual(self.client.post(BASE + "join", headers=HEADERS, json=data).status_code, 409)
        self.assertEqual(self.client.get(INVITES).status_code, 403)

    def test_directory_changes_require_admin_password_and_retire_invites(self):
        invite = self.invite()
        provision = dict(self.new, current_password=self.password)
        self.assertEqual(self.client.post("users/", json=self.new).status_code, 422)
        self.assertEqual(self.client.post("users/", json=dict(self.new, current_password="bad")).status_code, 403)
        existing = self.client.post("users/", json=provision)
        self.assertEqual(existing.status_code, 201, existing.text)
        self.assertEqual(self.client.get(INVITES).json(), [])
        self.assertEqual(self.client.post(BASE + "join", headers=HEADERS,
                                          json=dict(self.new, code=invite["code"])).status_code, 409)
        self.assertEqual(self.client.post("users/", json=dict(provision, email="MEMBER@example.org")).status_code, 400)
        path = "users/" + existing.json()["id"]
        self.assertEqual(self.client.patch(path, json={"email": "other@example.org"}).status_code, 403)
        self.client.patch(path, json=dict(email="other@example.org", current_password=self.password)).raise_for_status()

    def test_remove_member_requires_password_and_preserves_administrator(self):
        path = f"users/{self.peer}"
        def remove(target, password):
            return self.client.request("DELETE", target, json=dict(current_password=password)).status_code
        self.assertEqual(remove(path, "bad"), 403)
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(remove(f"users/{self.owner}", self.password), 409)
        self.assertEqual(remove(path, self.password), 204)
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_role_enforcement_and_profile(self):
        self.assertEqual(self.client.patch(f"users/{self.owner}", json={"name": "New"}).status_code, 403)
        self.assertEqual(self.client.post("users/", json=dict(self.new, current_password=self.password, is_admin=True)).status_code, 422)
        self.login("peer")
        self.assertEqual(self.client.get(INVITES).status_code, 403)
        self.assertEqual(self.client.post(INVITES, json=dict(email=self.new["email"], current_password=self.password)).status_code, 403)
        self.assertEqual(self.client.post("users/", json=self.new).status_code, 403)
        self.assertEqual(self.client.patch("users/me", json=dict(name="New", is_admin=True)).status_code, 422)
        response = self.client.patch("users/me", json=dict(name="New"))
        self.assertEqual(response.json()["name"], "New")
        self.assertFalse(response.json()["is_admin"])
        self.assertEqual(self.client.get("settings").status_code, 403)

    def test_password_change_requires_password_and_revokes_sessions_and_codes(self):
        self.invite()
        first = self.login("owner")
        second = self.login("owner")
        path = "users/me/password"
        change = dict(password=self.new["password"], current_password="wrong")
        self.assertEqual(self.client.post(path, json=change).status_code, 403)
        change["current_password"] = self.password
        self.assertEqual(self.client.post(path, json=change).status_code, 204)
        self.assertEqual(self.client.get("users/me").status_code, 401)
        for token in (first, second):
            self.assertEqual(self.client.post("users/refresh", json=dict(refresh_token=token)).status_code, 401)
        with self.sessions() as db:
            self.assertEqual(db.query(AccountCode).count(), 0)

    def test_recovery_requires_host_code_and_never_logs_in(self):
        previous = self.login("peer")
        with self.sessions.begin() as db:
            _, code = codes.issue(db, "reset", "peer@example.com")
        data = dict(password=self.new["password"], code=code, email="peer@example.com")
        url = BASE + "reset"
        self.assertEqual(self.client.post(url, headers=HEADERS, json=dict(data, email="owner@example.com")).status_code, 409)
        result = self.client.post(url, headers=HEADERS, json=data)
        self.assertEqual(result.status_code, 204)
        self.assertNotIn("set-cookie", result.headers)
        self.assertEqual(self.client.post(url, headers=HEADERS, json=data).status_code, 409)
        self.assertEqual(self.client.get("users/me").status_code, 401)
        self.assertEqual(self.client.post("users/refresh", json=dict(refresh_token=previous)).status_code, 401)
        login = dict(email="peer@example.com", password=self.password)
        self.assertEqual(self.client.post("users/login", json=login).status_code, 401)
        self.client.post("users/login", json=dict(login, password=data["password"])).raise_for_status()

    def test_resume_preserves_consent_then_rotates_and_revokes(self):
        tokens = self.client.post(BASE+"login", headers=HEADERS,
                                  json=dict(email="owner@example.com", password=self.password)).json()
        url = BASE+"resume"
        self.assertEqual(self.client.post(url, headers=HEADERS).status_code, 401)
        headers = {**HEADERS, "X-Workbench-Session": tokens["session_marker"]}
        resumed = self.client.post(url, headers=headers).json()
        self.assertEqual(resumed["session_marker"], tokens["session_marker"])
        self.assertNotIn("refresh_token", resumed)
        with self.sessions.begin() as db:
            db.execute(update(RefreshToken).values(created_at=codes.now() - timedelta(minutes=31)))
        rotated = self.client.post(url, headers=headers).json()
        self.assertNotEqual(rotated["session_marker"], tokens["session_marker"])
        self.assertEqual(self.client.delete("users/me/sessions").status_code, 204)
        headers["X-Workbench-Session"] = rotated["session_marker"]
        self.assertEqual(self.client.post(url, headers=headers).status_code, 401)
        self.assertEqual(self.client.get("users/me").status_code, 401)
