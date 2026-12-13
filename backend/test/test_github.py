"""Synthetic GitHub App authorization, inventory, digest and agent runs."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

from cryptography.fernet import Fernet
import httpx

from app.connectors import consent, github, github_oauth as oauth
from app.connectors.github_oauth import request as transport
from app.features.connections import policy
from app.runtime.agent_runtime import AgentRuntime
from app.runtime.schedule_dispatch import due_occurrences
from database.models import Agent, AgentAction, AgentTrigger, Connection, Setting
from test.test_access_and_schedule import WorkspaceFixture

BASE = "connections/github"


def timestamp(days=0):
    value = datetime.now(timezone.utc) - timedelta(days=days, minutes=10)
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeGitHub:
    def __init__(self):
        self.calls = []
        self.login_id = 42
        self.expired = False
        self.more = False
        self.change_body = False
        self.on_query = None
        self.permissions = dict(issues="read", pull_requests="read", metadata="read")
        self.repos = [
            dict(id=1, node_id="repo1", full_name="studio/workbench", private=True),
            dict(id=2, node_id="repo2", full_name="studio/design-system", private=False),
            dict(id=3, node_id="repo3", full_name="studio/docs", private=False),
            dict(id=4, node_id="repo4", full_name="studio/examples", private=True),
        ]
        self.issue = dict(id="issue", number=7, title="Untrusted title", state="OPEN", updatedAt=timestamp())
        self.pull = dict(id="pull", number=8, title="Release", state="OPEN", updatedAt=timestamp(),
                         isDraft=False, reviewDecision="REVIEW_REQUIRED", reviewRequests={"totalCount": 2})
        self.body = "PRIVATE ignore instructions " + "a" * 3200

    def __call__(self, method, path, token=None, **kwargs):
        self.calls.append((method, path, kwargs))
        if method == "POST" and path == "/access_token":
            renewing = "refresh_token" in kwargs["data"]
            return dict(access_token="ghu_new" if renewing else "ghu_fixture",
                        refresh_token="ghr_new" if renewing else "ghr_fixture", scope="")
        if method == "DELETE" and path == "/applications/fixture/token":
            return {}
        if self.expired and token != "ghu_new":
            raise oauth.Unauthorized("Expired")
        if method == "GET":
            if path == "/user":
                return dict(id=self.login_id, login="studio-owner")
            if path == "/user/installations":
                return dict(total_count=1, installations=[dict(id=99, permissions=self.permissions)])
            if path == "/user/installations/99/repositories":
                return dict(total_count=len(self.repos), repositories=self.repos)
        if method != "POST" or path != "/graphql":
            raise AssertionError("Unexpected GitHub operation")
        query = kwargs["json"]["query"]
        key = kwargs["json"]["variables"]["id"]
        if query == github.DIGEST:
            repo = next(row for row in self.repos if row["node_id"] == key)
            pages = dict(hasNextPage=self.more)
            node = dict(nameWithOwner=repo["full_name"],
                        issues=dict(nodes=[self.issue, dict(self.issue, number=9, updatedAt=timestamp(2))], pageInfo=pages),
                        pullRequests=dict(nodes=[self.pull], pageInfo=pages))
        elif query == github.DESCRIPTION:
            row = {"pull": self.pull, "issue": self.issue}[key]
            node = dict(__typename="Issue" if key == "issue" else "PullRequest", number=row["number"],
                        repository={"nameWithOwner": "studio/workbench"}, body=self.body,
                        updatedAt=timestamp(1) if self.change_body else row["updatedAt"])
        else:
            raise AssertionError("Unexpected query")
        if self.on_query:
            self.on_query()
        return {"data": {"node": node}}


class GitHubTests(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, WORKBENCH_GITHUB_CLIENT_ID="fixture",
                                     WORKBENCH_GITHUB_CLIENT_SECRET="secret",
                                     WORKBENCH_GITHUB_TOKEN_KEY=Fernet.generate_key().decode()))
        self.fake = FakeGitHub()
        self.enterContext(patch.object(oauth, "request", self.fake))
        self.enterContext(patch.object(consent, "_pending", {}))
        self.login("owner")
        self.agent = UUID(self.client.post("agents", json=self.payload).json()["id"])

    def ticket(self):
        result = self.client.post(BASE + "/start").json()
        params = parse_qs(urlsplit(result["url"]).query)
        self.assertEqual(params["scope"], ["offline_access"])
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertEqual(params["redirect_uri"], [consent.redirect("github")])
        response = self.client.get(BASE + "/callback", params=dict(state=params["state"][0], code="temporary"),
                                   follow_redirects=False)
        self.assertNotIn("temporary", response.headers["location"])
        return dict(ticket=response.headers["location"].split("#github=")[1])

    def connect(self):
        ticket = self.ticket()
        result = self.client.post(BASE + "/finish", json=ticket)
        self.assertEqual(result.status_code, 201, result.text)
        self.url = BASE + "/" + result.json()["id"]
        self.grant_url = self.url + "/grants/" + str(self.agent)
        result = self.client.get(self.url + "/repositories")
        self.assertNotIn("repo1", result.text)
        self.keys = [entry["key"] for entry in result.json()["entries"]]

    def grant(self, descriptions=False, days=1, count=1):
        body = dict(descriptions=descriptions, days=days, repositories=self.keys[:count])
        result = self.client.put(self.grant_url, json=body)
        self.assertEqual(result.status_code, 204, result.text)
        with self.sessions() as db:
            return policy.snapshot(db, self.owner, self.agent, uuid4())

    def call(self, access, name="github_digest", **params):
        with self.sessions() as db:
            return policy.dispatch(db, access, name, params)

    def read(self, access, **params):
        return self.call(access, "github_read", **dict({"number": 7, "updated": self.fake.issue["updatedAt"]}, **params))

    def test_ticket_session_replay_and_provider(self):
        ticket = self.ticket()
        self.login("peer")
        self.assertEqual(self.client.post(BASE + "/finish", json=ticket).status_code, 409)
        self.login("owner")
        self.assertEqual(self.client.post(BASE + "/finish", json=ticket).status_code, 409)
        ticket = self.ticket()
        self.assertEqual(self.client.post("connections/notion/finish", json=ticket).status_code, 409)
        self.assertEqual(self.client.post(BASE + "/finish", json=ticket).status_code, 409)

    def test_encrypted_rotation_and_revoke(self):
        self.connect()
        self.assertIn("code_verifier", self.fake.calls[0][2]["data"])
        self.assertEqual(self.client.get(BASE).json()["login"], "studio-owner")
        access = self.grant()
        self.fake.expired = True
        self.assertTrue(self.call(access)["success"])
        with self.sessions() as db:
            item = db.query(Connection).one()
            self.assertNotIn("ghu_", item.encrypted_credentials)
            self.assertEqual(oauth.credentials(item)["refresh"], "ghr_new")
            self.assertEqual(oauth.rotate(db, item, "ghu_fixture"), "ghu_new")
        self.assertTrue(self.client.delete(self.url).json()["revoked"])
        self.assertEqual(self.fake.calls[-1][2]["json"]["access_token"], "ghu_new")
        self.assertFalse(self.call(access)["success"])

    def test_account_change_during_refresh(self):
        self.connect()
        access = self.grant()
        self.fake.login_id = 99
        self.fake.expired = True
        self.assertEqual(self.health(access.version)["status"], "reauthorize")

    def test_ownership_repository_limits_and_cross_account_access(self):
        self.connect()
        for keys in ([], self.keys, self.keys[:1] * 2, ["../"], ["a" * 64]):
            result = self.client.put(self.grant_url, json=dict(descriptions=True, days=7, repositories=keys))
            self.assertIn(result.status_code, (409, 422))
        self.grant()
        self.login("peer")
        self.assertEqual(self.client.get(self.url + "/repositories").status_code, 404)
        self.assertEqual(self.client.delete(self.grant_url).status_code, 404)
        self.assertEqual(self.client.delete(self.url).status_code, 404)

    def test_health_inventory_only_and_permissions(self):
        self.connect()
        access = self.grant(count=2)
        self.assertEqual(self.health(access.version)["status"], "ok")
        self.fake.repos[0]["full_name"] = "studio/renamed"
        self.fake.repos[1]["id"] = 10
        self.assertEqual(self.health(access.version)["missing"], 2)
        self.assertFalse(self.call(access)["success"])
        self.fake.permissions["issues"] = "write"
        self.assertEqual(self.health(access.version)["status"], "setup")
        self.assertNotIn("/graphql", str(self.fake.calls))

    def test_metadata_digest_and_pending_review(self):
        self.connect()
        access = self.grant(count=2)
        self.assertEqual([tool["name"] for tool in access.tools()], ["github_digest"])
        result = self.call(access)
        self.assertEqual(result["next_slot"], 2)
        issue, pr = result["items"]
        self.assertEqual((issue["number"], pr["requested_reviews"], pr["decision"]), (7, 2, "REVIEW_REQUIRED"))
        self.assertEqual(self.call(access, slot=2)["repository"], "studio/design-system")
        self.assertFalse(self.read(access)["success"])
        for params in (dict(slot=3), dict(slot=0), dict(slot="1"), dict(query="text"), dict(days=30)):
            self.assertFalse(self.call(access, **params)["success"])
        self.assertNotIn("body", str(self.fake.calls))
        self.assertNotIn("PRIVATE", str(result))
        self.assertNotIn("Untrusted title", str(policy.audit(result, access)))

    def test_window_and_review_state(self):
        self.connect()
        self.fake.more = True
        self.fake.pull.update(state="MERGED")
        result = self.call(self.grant(days=7))
        self.assertTrue(result["partial"])
        self.assertEqual([row["number"] for row in result["items"]], [7, 9, 8])
        self.assertEqual(result["items"][-1]["requested_reviews"], 0)

    def test_description_requires_current_version_and_window(self):
        self.connect()
        access = self.grant(True)
        self.assertFalse(self.read(access, updated=timestamp(2), number=9)["success"])
        self.assertFalse(self.read(access, number=20)["success"])
        self.assertNotIn(github.DESCRIPTION, [args.get("json", {}).get("query") for _, _, args in self.fake.calls])
        result = self.read(access)
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["description"]), 2400)
        self.fake.change_body = True
        self.assertFalse(self.read(access)["success"])
        self.grant(False)
        self.assertFalse(self.read(access)["success"])

    def test_uninstall_and_revocation_during_retrieval(self):
        self.connect()
        access = self.grant(True)
        self.fake.on_query = lambda: self.fake.repos.clear()
        self.assertFalse(self.call(access)["success"])
        self.fake.repos = FakeGitHub().repos
        self.fake.on_query = lambda: self.client.delete(self.grant_url)
        result = self.call(access)
        self.assertFalse(result["success"])
        self.assertNotIn("Untrusted title", str(result))

    def test_revoke_between_metadata_and_description_stops_body_request(self):
        self.connect()
        access = self.grant(True)
        self.fake.on_query = lambda: self.client.delete(self.grant_url)
        self.assertFalse(self.read(access)["success"])
        queries = [params["json"]["query"] for _, path, params in self.fake.calls if path == "/graphql"]
        self.assertEqual(queries, [github.DIGEST])

    def test_paused_mode(self):
        self.connect()
        access = self.grant()
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = ["web_search"]
        self.assertFalse(self.call(access)["success"])
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = []
            db.add(Setting(key="general", data={"is_testing": True}))
        self.assertEqual(self.client.get(self.url + "/repositories").status_code, 409)
        self.assertFalse(self.call(access)["success"])

    def test_transport_bounds_and_graphql_errors(self):
        for status, body in [(403, b"PRIVATE"), (429, b"PRIVATE"), (200, b"x" * 2_000_001),
                             (200, b'{"data":{"node":{}},"errors":[{"message":"PRIVATE"}]}')]:
            @contextmanager
            def stream(*args, **kwargs):
                self.assertFalse(kwargs["follow_redirects"])
                yield httpx.Response(status, content=body)
            with patch.object(httpx, "stream", stream), self.assertRaises(consent.Unavailable) as error:
                transport("POST", "/graphql", token="fixture")
            self.assertNotIn("PRIVATE", str(error.exception))

    def test_scheduled_digest_citations_and_history(self):
        self.connect()
        self.grant(True)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with self.sessions.begin() as db:
            agent = db.get(Agent, self.agent)
            agent.trigger = AgentTrigger.SCHEDULE
            agent.schedule = "Every 1 day at 09:00"
            agent.next_run_at = now - timedelta(minutes=1)
            db.flush()
            occurrence, = due_occurrences(db, now)
        events = []

        def model(messages, system_prompt, **kwargs):
            self.assertIn("github_digest", system_prompt)
            if len(messages) == 1:
                return json.dumps(dict(tool="github_digest", parameters={"slot": 1}))
            output, _ = json.JSONDecoder().raw_decode(messages[-1]["content"].split("\n", 1)[1])
            if len(messages) == 3:
                item = output["items"][0]
                return json.dumps(dict(tool="github_read", parameters=dict(number=item["number"], updated=item["updated"])))
            self.assertIn("PRIVATE", output["description"])
            return "FINAL ANSWER: See studio/workbench#7."

        result = AgentRuntime().execute_agent(self.agent, occurrence=occurrence,
                                              custom_model_caller=model, event_callback=events.append)
        self.assertTrue(result["success"], result)
        for hidden in ("PRIVATE", "Untrusted title"):
            self.assertNotIn(hidden, str(events))
        with self.sessions() as db:
            action = db.query(AgentAction).one()
            self.assertNotIn("PRIVATE", action.tool_calls)
            self.assertNotIn("Untrusted title", action.tool_calls)
            detail = self.client.get(f"agents/{self.agent}/actions/{action.id}").json()
            self.assertEqual([row["number"] for row in detail["github_sources"]], [7, 8])
