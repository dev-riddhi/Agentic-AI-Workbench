"""Team isolation and role changes against disposable SQLite databases."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
import httpx
from sqlalchemy import inspect, update

from app.features.teams import agents, policy
from app.features.user import session
from database.models import Membership, Permission, RefreshToken, TeamEvent
from test.test_access_and_schedule import TemporaryDatabase, WorkspaceFixture

CONFIG = dict(name="Release editor", instructions="Private team instructions")
RUN = dict(prompt="Private prompt", revision=1)


class Migration(TemporaryDatabase):
    def test_upgrade_and_downgrade(self):
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            for fn, target in [(command.upgrade, "head"), (command.downgrade, "account_codes"), (command.upgrade, "head")]:
                fn(config, target)
                self.assertTrue(inspect(conn).has_table("account_codes"))
                for table in ("teams", "team_members", "shared_agents", "shared_permissions", "team_events"):
                    self.assertEqual(inspect(conn).has_table(table), target == "head")


class Teams(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(session, "attempts", session.Attempts()))
        self.login("owner")
        self.auth = dict(current_password=self.password)
        self.base = "teams/" + self.post("teams", dict(name="Studio"))["id"]
        self.agent = self.base + "/agents/" + self.post(self.base + "/agents", CONFIG)["id"]

    def post(self, path, data):
        response = self.client.post(path, json=data)
        self.assertLess(response.status_code, 300, response.text)
        return response.json() if response.content else None

    def detail(self):
        response = self.client.get(self.base)
        response.raise_for_status()
        self.assertIn("no-store", response.headers["cache-control"])
        return response.json()

    def invite(self):
        self.post(self.base + "/invite", dict(self.auth, email="peer@example.com"))
        return next(m["id"] for m in self.detail()["members"] if m["role"] == "pending")

    def join(self):
        key = self.invite()
        self.login("peer")
        self.post(self.base + "/invitations/" + key, dict(accept=True))
        self.login("owner")
        return key

    def change(self, key, action):
        self.post(self.base + "/members/" + key, dict(self.auth, action=action))

    def grant(self, key, level):
        self.client.put(self.agent + "/access/" + key, json=dict(self.auth, access=level)).raise_for_status()

    def test_personal_and_team_isolation_even_for_installation_admins(self):
        personal = self.post("agents", self.payload)
        self.assertEqual(len(self.client.get("agents").json()), 1)
        self.assertNotIn(personal["id"], self.client.get(self.base).text)
        self.assertEqual(self.client.get("agents/" + self.agent.split("/")[-1]).status_code, 404)
        other = "teams/" + self.post("teams", dict(name="Another"))["id"]
        foreign = self.agent.replace(self.base, other)
        self.assertEqual(self.client.post(foreign + "/run", json=RUN).status_code, 404)
        self.assertEqual(self.client.put(foreign, json=dict(CONFIG, revision=1)).status_code, 404)
        self.login("peer")
        private = "teams/" + self.post("teams", dict(name="Private"))["id"]
        self.assertEqual(self.client.get(self.base).status_code, 404)
        self.login("owner")
        self.assertEqual(self.client.get(private).status_code, 404)
        self.assertEqual(self.client.get(private + "/activity").status_code, 404)
        self.assertNotIn("Private", self.client.get("teams").text)
        self.assertEqual(self.client.request("DELETE", f"users/{self.peer}", json=self.auth).status_code, 409)
        self.assertEqual(self.client.patch(f"users/{self.peer}", json=dict(self.auth, email="change@example.org")).status_code, 409)

    def test_pending_acceptance_and_replay(self):
        key = self.invite()
        self.assertNotIn(str(self.peer), self.client.get(self.base).text)
        self.assertNotIn(str(self.peer), self.client.get(self.base + "/activity").text)
        url = self.base + "/invitations/" + key
        self.assertEqual(self.client.post(url, json=dict(accept=True)).status_code, 404)
        self.login("peer")
        self.assertEqual(self.client.get(self.base).status_code, 404)
        self.assertEqual(self.client.post(url, json=dict(accept=True, role="owner")).status_code, 422)
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda _: self.client.post(url, json=dict(accept=True)).status_code, range(2)))
        self.assertEqual(sorted(codes), [204, 404])
        self.assertEqual(self.detail()["role"], "member")
        self.assertNotIn("@example.com", self.client.get(self.base).text)
        self.assertEqual(self.detail()["agents"], [])
        self.assertEqual(self.client.get(self.base + "/activity").status_code, 403)
        self.assertEqual(self.client.post(self.base + "/agents", json=CONFIG).status_code, 403)
        self.assertEqual(self.client.post(self.agent + "/run", json=RUN).status_code, 404)

    def test_membership_ids_cannot_be_reused_across_teams(self):
        key = self.join()
        other = "teams/" + self.post("teams", dict(name="Second"))["id"]
        other_agent = other + "/agents/" + self.post(other + "/agents", CONFIG)["id"]
        grant = self.client.put(other_agent + "/access/" + key, json=dict(self.auth, access="edit"))
        self.assertEqual(grant.status_code, 404)
        remove = self.client.post(other + "/members/" + key, json=dict(self.auth, action="remove"))
        self.assertEqual(remove.status_code, 404)
        self.assertIn(key, self.client.get(self.base).text)
        self.login("peer")
        self.assertEqual(self.client.get(other).status_code, 404)
        self.assertEqual(self.detail()["agents"], [])

    def test_withdrawal_and_deletion_clear_grants(self):
        withdrawn = self.invite()
        self.change(withdrawn, "remove")
        self.login("peer")
        self.assertEqual(self.client.post(self.base + "/invitations/" + withdrawn, json=dict(accept=True)).status_code, 404)
        self.login("owner")
        key = self.join()
        self.grant(key, "edit")
        self.assertEqual(self.client.request("DELETE", self.agent, json=dict(current_password="no")).status_code, 403)
        self.assertEqual(self.client.request("DELETE", self.agent, json=self.auth).status_code, 204)
        self.assertEqual(self.detail()["agents"], [])
        with self.sessions() as db:
            self.assertEqual(db.query(Permission).count(), 0)

    def test_expiry_decline_and_invalid_fields(self):
        url = self.base + "/invite"
        self.assertEqual(self.client.post(url, json=dict(email="peer@example.com", current_password="bad")).status_code, 403)
        bad = self.client.post(url, json=dict(self.auth, role="owner"))
        self.assertEqual(bad.status_code, 422)
        self.assertNotIn(self.password, bad.text)
        self.assertEqual(self.client.post(self.base + "/agents", json=dict(CONFIG, tools=["read"])).status_code, 422)
        key = self.invite()
        self.login("peer")
        path = self.base + "/invitations/" + key
        with self.sessions.begin() as db:
            db.get(Membership, UUID(key)).expires_at = policy.now() - timedelta(seconds=1)
        self.assertEqual(self.client.get("teams").json(), [])
        self.assertEqual(self.client.post(path, json=dict(accept=True)).status_code, 404)
        self.login("owner")
        replacement = self.invite()
        self.assertNotEqual(key, replacement)
        self.login("peer")
        self.post(self.base + "/invitations/" + replacement, dict(accept=False))
        self.assertEqual(self.client.get("teams").json(), [])

    def test_view_run_edit_revoke_and_audit(self):
        key = self.join()
        denied = self.client.put(self.agent + "/access/" + key, json=dict(access="edit", current_password="wrong"))
        self.assertEqual(denied.status_code, 403)
        for level in ("view", "run", "edit", "none"):
            self.grant(key, level)
            self.login("peer")
            self.assertEqual(len(self.detail()["agents"]), int(level != "none"))
            with patch.object(agents, "infer", return_value="Private answer") as infer:
                result = self.client.post(self.agent + "/run", json=RUN)
                if level in ("run", "edit"):
                    self.assertEqual(result.json(), {"answer": "Private answer"})
                    infer.assert_called_once_with(CONFIG["instructions"], RUN["prompt"])
                else:
                    self.assertIn(result.status_code, (403, 404))
                    infer.assert_not_called()
            changed = self.client.put(self.agent, json=dict(CONFIG, revision=1))
            self.assertEqual(changed.status_code, {"edit": 204, "none": 404}.get(level, 403))
            self.assertEqual(self.client.put(self.agent + "/access/" + key, json=dict(self.auth, access="edit")).status_code, 403)
            self.login("owner")
        result = self.client.get(self.base + "/activity")
        self.assertNotIn("Private", result.text)
        self.assertIn("Completed run", result.text)
        self.assertEqual(self.client.post(self.agent + "/run", json=RUN).status_code, 409)
        self.assertEqual(self.client.put(self.agent, json=dict(CONFIG, revision=1)).status_code, 409)

    def test_transfer_protects_owner_and_demotions_reset_access(self):
        key = self.join()
        original = next(m["id"] for m in self.detail()["members"] if m["mine"])
        self.grant(key, "edit")
        self.change(key, "admin")
        self.login("peer")
        self.assertEqual(self.detail()["agents"][0]["access"], "manage")
        self.assertEqual(self.client.post(self.base + "/members/" + original, json=dict(self.auth, action="remove")).status_code, 409)
        self.login("owner")
        self.change(key, "member")
        self.login("peer")
        self.assertEqual(self.detail()["agents"], [])
        self.login("owner")
        self.change(key, "transfer")
        self.assertEqual(self.detail()["role"], "admin")
        self.login("peer")
        self.assertEqual(self.detail()["role"], "owner")
        self.change(original, "remove")
        self.login("owner")
        self.assertEqual(self.client.get(self.base).status_code, 404)

    def test_removal_and_rejoin_never_restore_permissions(self):
        key = self.join()
        self.grant(key, "run")
        self.change(key, "remove")
        self.assertNotEqual(key, self.join())
        self.login("peer")
        self.assertEqual(self.detail()["agents"], [])
        self.login("owner")
        self.client.request("DELETE", f"users/{self.peer}", json=self.auth).raise_for_status()
        self.assertEqual(len(self.detail()["members"]), 1)

    def test_late_result_discarded_after_revocation(self):
        key = self.join()
        self.grant(key, "run")
        self.login("peer")

        def revoke(*args):
            with self.sessions.begin() as db:
                db.execute(update(Membership).where(Membership.id == UUID(key)).values(stamp=uuid4()))
            return "discard this answer"

        with patch.object(agents, "infer", side_effect=revoke):
            result = self.client.post(self.agent + "/run", json=RUN)
        self.assertEqual(result.status_code, 409)
        self.assertNotIn("discard this answer", result.text)
        self.login("owner")
        self.assertIn("Discarded result", self.client.get(self.base + "/activity").text)

    def test_sign_out_during_inference_discards_answer(self):
        def expire(*args):
            with self.sessions.begin() as db:
                db.execute(update(RefreshToken).where(RefreshToken.user_id == self.owner).values(revoked=True))
            return "sensitive output"

        with patch.object(agents, "infer", side_effect=expire):
            result = self.client.post(self.agent + "/run", json=RUN)
        self.assertEqual(result.status_code, 409)
        self.assertNotIn("sensitive output", result.text)
        self.assertEqual(self.client.get(self.base).status_code, 401)

    def test_loopback_only_without_tools(self):
        def send(request):
            self.assertEqual(str(request.url), "http://127.0.0.1:18990/v1/chat/completions")
            payload = json.loads(request.content)
            self.assertNotIn("tools", payload)
            self.assertEqual([m["content"] for m in payload["messages"]], [CONFIG["instructions"], RUN["prompt"]])
            return httpx.Response(200, json={"choices": [{"message": {"content": "Local reply"}}]})

        def client(**kwargs):
            self.assertFalse(kwargs["trust_env"] or kwargs["follow_redirects"])
            return httpx.Client(transport=httpx.MockTransport(send), **kwargs)

        with patch.object(agents, "model_runtime", port=18990) as runtime, patch.object(agents, "Client", client):
            self.assertEqual(self.post(self.agent + "/run", RUN), dict(answer="Local reply"))
            runtime.is_running.return_value = False
            self.assertEqual(self.client.post(self.agent + "/run", json=RUN).status_code, 409)
        self.assertIn("Run failed", self.client.get(self.base + "/activity").text)

    def test_close_and_paged_history(self):
        key = self.join()
        self.assertEqual(self.client.request("DELETE", self.base, json=self.auth).status_code, 409)
        for i in range(31):
            self.client.put(self.agent, json=dict(CONFIG, revision=i + 1)).raise_for_status()
        first = self.client.get(self.base + "/activity").json()
        tail = self.client.get(self.base + "/activity", params={"before": first["next"]}).json()
        self.assertEqual(len(first["items"]), 30)
        self.assertLess(tail["items"][0]["id"], first["next"])
        self.change(key, "remove")
        self.client.request("DELETE", self.base, json=self.auth).raise_for_status()
        self.assertEqual(self.client.get("teams").json(), [])
        with self.sessions() as db:
            for table in (Permission, Membership, TeamEvent):
                self.assertEqual(db.query(table).count(), 0)
