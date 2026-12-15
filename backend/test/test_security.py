from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from unittest.mock import patch

from cryptography.fernet import Fernet
import pyotp

from app.features.user import codes, session, security
from database.models import Authenticator
from test.test_access_and_schedule import WorkspaceFixture

BASE = "users/me/security"
HEADERS = {"Origin": "http://localhost:3000", "X-Workbench": "console"}


class AccountSecurity(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, WORKBENCH_MFA_KEY=Fernet.generate_key().decode()))
        self.enterContext(patch.object(session, "attempts", session.Attempts()))
        self.clock = self.enterContext(patch.object(security, "time", return_value=1800000000))
        self.auth = dict(current_password=self.password)
        self.creds = dict(email="owner@example.com", password=self.password)
        self.first = self.login("owner")

    def start(self):
        result = self.client.post(BASE + "/setup", json=self.auth)
        result.raise_for_status()
        self.assertIn("no-store", result.headers["cache-control"])
        self.assertTrue(result.json()["qr"].startswith("data:image/png"))
        return pyotp.TOTP(result.json()["secret"])

    def enable(self):
        otp = self.start()
        result = self.client.post(BASE + "/factor/enable", json=dict(self.auth, code=otp.at(self.clock())))
        result.raise_for_status()
        self.clock.return_value += 30
        return otp, result.json()["codes"]

    def test_enrollment_and_shared_browser_json_replay_protection(self):
        previous = self.first
        self.login("owner")
        otp, backup = self.enable()
        self.assertEqual(len(set(backup)), 8)
        self.assertEqual(self.client.post("users/refresh", json={"refresh_token": previous}).status_code, 401)
        with self.sessions() as db:
            factor = db.get(Authenticator, self.owner)
            self.assertNotIn(otp.secret.encode(), factor.secret)
            self.assertFalse(any(c.replace("-", "") in str(factor.recovery) for c in backup))
        self.assertEqual(self.client.post("users/login", json=self.creds).status_code, 401)
        data = dict(self.creds, verification_code=otp.at(self.clock()))
        result = self.client.post("users/session/login", headers=HEADERS, json=data)
        self.assertEqual(result.status_code, 200)
        self.assertNotIn("refresh_token", result.json())
        self.assertEqual(self.client.post("users/login", json=data).status_code, 403)
        status = self.client.get(BASE)
        self.assertNotIn(otp.secret, status.text)
        self.assertNotIn(backup[0], status.text)
        self.assertIn("Second factor failed", status.text)

    def test_one_recovery_claim_and_rotation(self):
        otp, backup = self.enable()
        data = dict(self.creds, verification_code=backup[0])
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: self.client.post("users/login", json=data).status_code, range(2)))
        self.assertEqual(sorted(results), [200, 403])
        self.assertEqual(self.client.get(BASE).json()["remaining"], 7)
        replaced = self.client.post(BASE + "/factor/replace", json=dict(self.auth, code=otp.at(self.clock())))
        replaced.raise_for_status()
        self.assertEqual(self.client.post("users/login", json=dict(data, verification_code=backup[1])).status_code, 403)
        new = replaced.json()["codes"][0]
        self.client.post(BASE + "/factor/disable", json=dict(self.auth, code=new)).raise_for_status()
        self.assertFalse(self.client.get(BASE).json()["enabled"])
        self.client.post("users/login", json=self.creds).raise_for_status()

    def test_session_binding_and_expiry(self):
        otp = self.start()
        self.login("owner")
        url = BASE + "/factor/enable"
        self.assertEqual(self.client.post(url, json=dict(self.auth, code=otp.at(self.clock()))).status_code, 409)
        otp = self.start()
        with self.sessions.begin() as db:
            db.get(Authenticator, self.owner).expires_at = codes.now() - timedelta(minutes=1)
        self.assertEqual(self.client.post(url, json=dict(self.auth, code=otp.at(self.clock()))).status_code, 409)

    def test_missing_key_password_reset_and_backup_access(self):
        otp, backup = self.enable()
        with self.sessions.begin() as db:
            _, raw = codes.issue(db, "reset", self.creds["email"])
        data = dict(self.creds, code=raw, password=self.password + "2")
        self.client.post("users/session/reset", headers=HEADERS, json=data).raise_for_status()
        data.pop("code")
        self.assertEqual(self.client.post("users/login", json=data).status_code, 401)
        del os.environ["WORKBENCH_MFA_KEY"]
        self.assertEqual(self.client.post("users/login", json=dict(data, verification_code=otp.at(self.clock()))).status_code, 503)
        self.client.post("users/login", json=dict(data, verification_code=backup[0])).raise_for_status()

    def test_session_revoke_after_rotation_and_account_boundaries(self):
        family = self.client.get(BASE).json()["sessions"][0]["id"]
        self.assertIsNotNone(family)
        path = BASE + "/sessions/" + family
        self.assertEqual(self.client.delete(path).status_code, 409)
        self.login("peer")
        self.assertEqual(self.client.delete(path).status_code, 404)
        result = self.client.post("users/refresh", json=dict(refresh_token=self.first)).json()
        self.login("owner")
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.client.post("users/refresh", json=dict(refresh_token=result["refresh_token"])).status_code, 401)
        self.assertEqual(self.client.get(BASE, headers={"Authorization": "Bearer " + result["access_token"]}).status_code, 401)
        self.assertEqual(len(self.client.get(BASE).json()["sessions"]), 1)

    def test_password_screen_and_validation_redaction(self):
        for weak in ("1234567890123456", "a" * 20, "Agentic AI Workbench"):
            result = self.client.post("users/me/password", json=dict(self.auth, password=weak))
            self.assertEqual(result.status_code, 422)
            self.assertNotIn(self.password, result.text)
            self.assertNotIn(weak, result.text)
        self.client.get(BASE).raise_for_status()
