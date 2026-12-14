"""Synthetic work accounts. No provider credentials or external calls required."""
from datetime import datetime, timedelta, timezone
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

from cryptography.fernet import Fernet
import httpx

from app.connectors import consent, work_oauth as oauth, work_sources as work
from app.features.connections import policy
from app.runtime.agent_runtime import AgentRuntime
from database.models import AgentAction, Connection
from test.test_access_and_schedule import WorkspaceFixture

TEAM = "78127d5c-57d9-4bb9-ae1e-09562d640ccc"
CHANNEL = "19:launch@thread.tacv2"
LINK = f"https://teams.microsoft.com/l/channel/19%3Alaunch%40thread.tacv2/Launch?groupId={TEAM}"
INPUTS = {"slack": "C01234567", "teams": LINK, "jira": "REL", "onedrive": "Plans/Launch.md", "onenote": "page-1"}
SITE = "https://studio.atlassian.net"
WEB = "https://studio-my.sharepoint.com/personal/owner/"
DOWNLOAD = WEB + "_layouts/15/download.aspx?tempauth=TEMPORARY"


def settings():
    result = dict(WORKBENCH_JIRA_SITE=SITE,
                  WORKBENCH_SLACK_REDIRECT_URI="https://auth.example.test/api/v1/connections/slack/callback")
    for provider in oauth.LABELS:
        prefix = "WORKBENCH_" + provider.upper() + "_"
        result[prefix + "CLIENT_ID"] = provider
        result[prefix + "CLIENT_SECRET"] = "fixture"
        result[prefix + "TOKEN_KEY"] = Fernet.generate_key().decode()
    return result


class FakeWork:
    def __init__(self):
        self.calls = []
        self.now = datetime.now(timezone.utc) - timedelta(minutes=1)
        self.private = self.expired = False
        self.revision = "first"
        self.location = DOWNLOAD
        self.project = "127"
        self.channel = CHANNEL
        self.extra = ""
        self.on_read = None

    def __call__(self, method, url, token=None, **params):
        self.calls.append((method, url, params))
        if method == "POST":
            if url == oauth.SLACK + "/auth.test":
                return dict(url="https://studio.slack.com/", team_id="T1", user_id="U1")
            if url == oauth.SLACK + "/auth.revoke":
                return dict(revoked=True)
            assert url in (oauth.SLACK + "/oauth.v2.access", oauth.LOGIN + "/token", "https://auth.atlassian.com/oauth/token")
            data = params.get("data") or params["json"]
            provider = data["client_id"]
            pair = dict(access_token="new-token" if "refresh_token" in data else "private-token",
                        refresh_token="private-refresh", scope=oauth.SCOPES[provider] + self.extra)
            return dict(authed_user=dict(pair, token_type="user")) if provider == "slack" else pair
        assert method == "GET"
        if url == DOWNLOAD:
            assert token is None
            return "PRIVATE " + "x" * 2400 + "end"
        assert token
        if self.expired and token != "new-token":
            raise consent.Reauthorize("Expired")
        if url == oauth.ATLASSIAN + "/oauth/token/accessible-resources":
            return [dict(id="cloud", url=SITE, scopes=["read:jira-work"])]
        if url == oauth.GRAPH + "/me":
            return dict(id="user", userPrincipalName="owner@example.com")
        if url == oauth.SLACK + "/conversations.info":
            return dict(channel=dict(id="C01234567", name="release-updates", is_shared=False,
                                     is_channel=True, is_member=True, is_private=self.private, is_archived=False))
        if url == oauth.SLACK + "/conversations.history":
            assert params["params"]["limit"] == 10
            if self.on_read:
                self.on_read()
            return dict(messages=[dict(ts=f"{self.now.timestamp():.6f}", type="message", text="PRIVATE " + "x"*600)])
        jira = oauth.ATLASSIAN + "/ex/jira/cloud/rest/api/3"
        if url in (jira + "/project/REL", jira + "/project/127"):
            return dict(id="127", key="REL", name="Release planning")
        if url == jira + "/search/jql":
            assert params["params"]["jql"].startswith("project = 127 AND updated >= -7d")
            fields = dict(project=dict(id=self.project), status=dict(name="Open"), summary="PRIVATE",
                          updated=self.now.isoformat())
            return dict(issues=[dict(key="REL-3", fields=fields)])
        graph = oauth.GRAPH
        channel = graph + f"/teams/{TEAM}/channels/19%3Alaunch%40thread.tacv2"
        if url == channel:
            return dict(id=CHANNEL, displayName="Launch team", membershipType="standard")
        if url == channel + "/messages":
            return dict(value=[dict(channelIdentity=dict(teamId=TEAM, channelId=self.channel),
                                    messageType="message", createdDateTime=self.now.isoformat(),
                                    webUrl="https://teams.microsoft.com/l/message/19%3Alaunch/42",
                                    body=dict(contentType="html", content="<p>PRIVATE</p><script>hidden</script>"))])
        if url in (graph + "/me/drive/root:/Plans/Launch.md", graph + "/me/drive/items/file1"):
            return dict(id="file1", name="Launch.md", size=2500, file={}, webUrl=WEB + "Launch.md", eTag=self.revision)
        if url == graph + "/me/drive/items/file1/content":
            return self.location
        pages = graph + "/me/onenote/pages"
        page = dict(id="page-1", title="Launch checklist", lastModifiedDateTime=self.revision,
                    links=dict(oneNoteWebUrl=dict(href=WEB + "Notebook")))
        if url == pages:
            return dict(value=[page])
        if url == pages + "/page-1":
            return page
        if url == pages + "/page-1/content":
            if self.on_read:
                self.on_read()
            return "<head>hidden</head><p>PRIVATE</p><script>hidden</script>"
        raise AssertionError(url)


class WorkTests(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, settings()))
        self.fake = FakeWork()
        self.enterContext(patch.object(oauth, "request", self.fake))
        self.enterContext(patch.object(consent, "_pending", {}))
        self.login("owner")
        self.agent = UUID(self.client.post("agents", json=self.payload).json()["id"])

    def ticket(self, provider):
        self.base = "connections/" + provider
        result = self.client.post(self.base + "/start")
        self.assertEqual(result.status_code, 200, result.text)
        params = parse_qs(urlsplit(result.json()["url"]).query)
        self.assertEqual(params["user_scope" if provider == "slack" else "scope"], [oauth.SCOPES[provider]])
        if provider in {"onedrive", "onenote", "teams"}:
            self.assertEqual(params["code_challenge_method"], ["S256"])
        response = self.client.get(self.base + "/callback", params=dict(state=params["state"][0], code="temporary"),
                                   follow_redirects=False)
        self.assertNotIn("temporary", response.headers["location"])
        return dict(ticket=response.headers["location"].split(f"#{provider}=")[1])

    def connect(self, provider):
        ticket = self.ticket(provider)
        result = self.client.post(self.base + "/finish", json=ticket)
        self.assertEqual(result.status_code, 201, result.text)
        self.url = self.base + "/" + result.json()["id"]
        self.grant = self.url + "/grants/" + str(self.agent)
        lookup = self.client.post(self.url + "/lookup", json=dict(value=INPUTS[provider]))
        self.assertEqual(lookup.status_code, 200, lookup.text)
        self.assertEqual(set(lookup.json()), {"ref", "title"})
        self.body = dict(ref=lookup.json()["ref"])

    def allow(self, provider):
        self.connect(provider)
        result = self.client.put(self.grant, json=self.body)
        self.assertEqual(result.status_code, 204, result.text)
        with self.sessions() as db:
            return policy.snapshot(db, self.owner, self.agent, uuid4())

    def read(self, access, **kwargs):
        with self.sessions() as db:
            return policy.dispatch(db, access, work.ACTION[access.provider], kwargs)

    def test_all_accounts_consent_health_read_revoke(self):
        for provider in INPUTS:
            with self.subTest(provider=provider):
                access = self.allow(provider)
                self.assertEqual(access.actions, (provider + "_read",))
                self.fake.calls.clear()
                self.assertEqual(self.health(access.version)["status"], "ok")
                self.assertEqual(len(self.fake.calls), 1)
                if provider == "onenote":
                    self.assertEqual(self.client.get(self.url + "/pages").json()["entries"][0]["ref"], "page-1")
                before = len(self.fake.calls)
                self.assertFalse(self.read(access, url="unselected")["success"])
                self.assertEqual(len(self.fake.calls), before)
                result = self.read(access)
                self.assertTrue(result["success"], result)
                hit, = result["hits"]
                self.assertIn("PRIVATE", hit["text"])
                self.assertNotIn("hidden", hit["text"])
                self.assertLessEqual(len(hit["text"]), 2400 if provider in work.DOCUMENTS else 600)
                audit = policy.audit(result, access)
                self.assertEqual(audit["work_sources"][0]["citation"], hit["citation"])
                for hidden in ("PRIVATE", "TEMPORARY", "private-token"):
                    self.assertNotIn(hidden, str(audit))
                self.assertEqual(self.client.delete(self.grant).status_code, 204)
                self.assertFalse(self.read(access)["success"])
                self.assertEqual(self.client.delete(self.url).json(), dict(revoked=provider == "slack"))

    def test_owner_replay_version_and_exclusive_grant(self):
        ticket = self.ticket("teams")
        self.login("peer")
        self.assertEqual(self.client.post(self.base + "/finish", json=ticket).status_code, 409)
        self.login("owner")
        self.assertEqual(self.client.post(self.base + "/finish", json=ticket).status_code, 409)
        access = self.allow("jira")
        self.assertEqual(self.client.put(self.grant, json=self.body).status_code, 409)
        update = dict(self.body, version=str(access.version))
        self.assertEqual(self.client.put(self.grant, json=update).status_code, 204)
        self.assertEqual(self.client.put(self.grant, json=update).status_code, 409)
        self.assertFalse(self.read(access)["success"])
        self.connect("slack")
        self.assertEqual(self.client.put(self.grant, json=self.body).status_code, 409)
        self.login("peer")
        self.assertEqual(self.client.post(self.url + "/lookup", json=dict(value="C01234567")).status_code, 404)
        self.assertEqual(self.client.delete(self.url).status_code, 404)

    def test_offline_and_revocation_during_call(self):
        access = self.allow("slack")
        self.fake.calls.clear()
        with patch.dict(os.environ, WORKBENCH_NETWORK_MODE="local-only"):
            self.assertFalse(self.read(access)["success"])
            self.assertEqual(self.health(access.version)["status"], "offline")
            self.assertEqual(self.client.post(self.url + "/lookup", json=dict(value="C01234567")).status_code, 403)
            self.assertEqual(self.fake.calls, [])
        self.fake.private = True
        self.assertEqual(self.health(access.version)["status"], "missing")
        self.assertFalse(self.read(access)["success"])
        self.fake.private = False
        self.fake.on_read = lambda: self.client.delete(self.grant)
        self.assertFalse(self.read(access)["success"])

    def test_permissions_encryption_and_rotation(self):
        self.fake.extra = " Files.ReadWrite"
        ticket = self.ticket("onedrive")
        self.assertEqual(self.client.post(self.base + "/finish", json=ticket).status_code, 409)
        self.fake.extra = ""
        access = self.allow("onedrive")
        self.fake.expired = True
        self.assertTrue(self.read(access)["success"])
        with self.sessions() as db:
            item = db.get(Connection, access.connection)
            self.assertNotIn("private-refresh", item.encrypted_credentials)
            self.assertEqual(oauth.credentials(item)["access"], "new-token")
            item.owner_id = self.peer
            with self.assertRaises(consent.Configuration):
                oauth.credentials(item)

    def test_bounded_document_and_change_detection(self):
        access = self.allow("onedrive")
        first = self.read(access)
        self.assertEqual(first["next_offset"], 2400)
        self.assertFalse(self.read(access, offset=2400)["success"])
        page = dict(version=first["version"], offset=2400)
        self.assertTrue(self.read(access, **page)["hits"][0]["text"].endswith("end"))
        self.fake.revision = "changed"
        self.assertFalse(self.read(access, **page)["success"])
        self.fake.location = "https://example.org/download"
        self.assertFalse(self.read(access)["success"])
        self.assertNotIn(self.fake.location, str(self.fake.calls))
        self.client.delete(self.url).raise_for_status()
        access = self.allow("onenote")
        self.fake.on_read = lambda: setattr(self.fake, "revision", "newer")
        self.assertFalse(self.read(access)["success"])

    def test_window_and_resource_mismatch(self):
        self.fake.now -= timedelta(days=8)
        for provider in ("slack", "teams", "jira"):
            access = self.allow(provider)
            self.assertEqual(self.read(access)["hits"], [])
            if provider != "slack":
                setattr(self.fake, "channel" if provider == "teams" else "project", "other")
                self.assertFalse(self.read(access)["success"])
            self.client.delete(self.url).raise_for_status()

    def test_saved_run_links_and_citations(self):
        self.allow("slack")

        def model(messages, system_prompt, **kwargs):
            self.assertIn("slack_read", system_prompt)
            if len(messages) == 1:
                return json.dumps(dict(tool="slack_read", parameters={}))
            data, _ = json.JSONDecoder().raw_decode(messages[-1]["content"].split("\n", 1)[1])
            self.assertNotIn("work_sources", data)
            return "FINAL ANSWER: Release update " + data["hits"][0]["citation"]

        result = AgentRuntime().execute_agent(self.agent, custom_model_caller=model)
        self.assertTrue(result["success"], result)
        with self.sessions() as db:
            action = db.query(AgentAction).one()
            self.assertNotIn("PRIVATE", action.tool_calls)
            self.assertIn("Coverage was limited", action.final_output)
            detail = self.client.get(f"agents/{self.agent}/actions/{action.id}").json()
            source, = detail["work_sources"]
            self.assertIn(source["citation"], action.final_output)
            self.assertIn("studio.slack.com/archives/", source["url"])
            self.assertIn("Insufficient", work.cited_answer(source["citation"] + " [Sbogus]", result["tool_calls"]))


class TransportTests(unittest.TestCase):
    def test_limits_errors_and_redirects(self):
        for response in [httpx.Response(429), httpx.Response(403), httpx.Response(302), httpx.Response(401),
                         httpx.Response(200, content=b"PRIVATE" * 20), httpx.Response(200, content=b"{")]:
            with patch.object(httpx.HTTPTransport, "handle_request", return_value=response), self.assertRaises(
                    consent.Unavailable) as error:
                oauth.request("GET", oauth.GRAPH, limit=60)
            self.assertNotIn("PRIVATE", str(error.exception))
        with patch.object(httpx.HTTPTransport, "handle_request",
                          return_value=httpx.Response(302, headers={"location": DOWNLOAD})) as call:
            self.assertEqual(oauth.request("GET", oauth.GRAPH, token="fixture", kind="location"), DOWNLOAD)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(call.call_args.args[0].headers["authorization"], "Bearer fixture")

    def test_link_and_config_validation(self):
        for url in (DOWNLOAD, WEB + "?sig=x", "https://a.sharepoint.com@other.net/", "file:///tmp/doc"):
            with self.assertRaises(ValueError):
                work.checked_url(url, "onedrive")
        with patch.dict(os.environ, settings()):
            os.environ.pop("WORKBENCH_SLACK_REDIRECT_URI")
            with self.assertRaises(consent.Configuration):
                oauth.config("slack")
