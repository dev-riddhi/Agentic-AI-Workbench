"""Offline migration, permission and combined morning briefing regressions."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet

from app.connectors import github_oauth, google_oauth
from app.features.connections import policy
from app.runtime.agent_runtime import AgentRuntime
from app.runtime.schedule_dispatch import due_occurrences
from database import database
from database.models import Agent, AgentAction, AgentGrant, AgentTrigger, Connection, Setting
from test.test_access_and_schedule import TemporaryDatabase, WorkspaceFixture
from test.test_calendar import FakeCalendar, event
from test.test_github import FakeGitHub, timestamp


class GrantMigration(TemporaryDatabase):
    def test_upgrade_preserves_single_grant_and_downgrade_protects_pairs(self):
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        row = (uuid4().hex, uuid4().hex, uuid4().hex, '["notes_search"]', '["selected"]')
        insert = "INSERT INTO agent_grants VALUES (?, ?, ?, ?, ?)"
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, "gmail")
            conn.exec_driver_sql(insert, row)
        database.init_db()
        database.init_db()
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            self.assertEqual(conn.exec_driver_sql("SELECT * FROM agent_grants").one(), row)
            conn.exec_driver_sql(insert, (row[0], uuid4().hex, *row[2:]))
            with self.assertRaisesRegex(RuntimeError, "second grant"):
                command.downgrade(config, "gmail")
            self.assertEqual(conn.exec_driver_sql("SELECT COUNT(*) FROM agent_grants").scalar(), 2)


class BriefingTests(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.agent = UUID(self.client.post("agents", json=self.payload).json()["id"])
        self.google, self.git = FakeCalendar(), FakeGitHub()
        self.google.rows[0]["timeZone"] = "UTC"
        self.enterContext(patch.object(google_oauth, "request", self.google))
        self.enterContext(patch.object(github_oauth, "request", self.git))
        self.urls = {}
        self.bodies = {}
        for provider, prefix, resource, options in (
            ("calendar", "CALENDAR", "calendars", dict(titles=True)),
            ("github", "WORKBENCH_GITHUB", "repositories", dict(descriptions=False)),
        ):
            self.enterContext(patch.dict(os.environ, {
                prefix + "_CLIENT_ID": provider, prefix + "_CLIENT_SECRET": "fixture",
                prefix + "_TOKEN_KEY": Fernet.generate_key().decode(),
            }))
            item = Connection(id=uuid4(), owner_id=self.owner, provider=provider,
                              alias=provider.title(), binding="oauth")
            base = f"connections/{provider}/{item.id}"
            if provider == "calendar":
                item.encrypted_credentials = google_oauth.seal(item, "team@example.com", "calendar-refresh")
            else:
                github_oauth._exchange(item, code="fixture")
            with self.sessions.begin() as db:
                db.add(item)
            self.urls[provider] = f"{base}/grants/{self.agent}"
            keys = self.client.get(f"{base}/{resource}").json()["entries"]
            self.bodies[provider] = {resource: [keys[0]["key"]], "days": 1, **options}

    def versions(self):
        return {g["provider"]: g["version"] for g in self.client.get("connections").json()["grants"]}

    def save(self, provider, expected=204, **values):
        response = self.client.put(self.urls[provider], json={**self.bodies[provider], **values})
        self.assertEqual(response.status_code, expected, response.text)

    def snapshots(self):
        with self.sessions() as db:
            return {a.provider: a for a in policy.snapshot_all(db, self.owner, self.agent, uuid4())}

    def pair(self, first="calendar", second="github"):
        self.save(first)
        self.save(second, companion_version=self.versions()[first])
        return self.snapshots()

    def call(self, access, name):
        with self.sessions() as db:
            return policy.dispatch(db, access, name, {})

    def test_concurrent_first_grants_need_explicit_pairing(self):
        def grant(provider):
            return self.client.put(self.urls[provider], json=self.bodies[provider]).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(grant, self.urls), [204, 409])
        self.assertEqual(len(self.versions()), 1)

    def test_confirm_current_sources_and_narrow_independently(self):
        self.save("github")
        first = self.versions()["github"]
        self.save("calendar", 409)
        self.save("github", descriptions=True)
        self.save("calendar", 409, companion_version=first)
        github = self.versions()["github"]
        self.save("calendar", companion_version=github)
        sources = self.snapshots()
        calendar = self.versions()["calendar"]
        self.assertEqual(sources["calendar"].started_at, sources["github"].started_at)
        self.assertFalse(self.call(sources["calendar"], "github_digest")["success"])
        self.save("github", 409, companion_version=calendar)
        self.save("github", companion_version=calendar, version=github)
        self.assertFalse(self.call(sources["github"], "github_digest")["success"])
        self.assertTrue(self.call(sources["calendar"], "calendar_agenda")["success"])
        self.assertEqual(self.snapshots()["github"].actions, ("github_digest",))
        self.assertEqual(self.versions()["calendar"], calendar)
        self.client.delete(self.urls["calendar"]).raise_for_status()
        self.save("github", 409, companion_version=calendar, version=self.versions()["github"])

    def test_an_unrelated_grant_cannot_be_paired_even_with_its_version(self):
        with self.sessions.begin() as db:
            other = Connection(id=uuid4(), owner_id=self.owner, provider="gmail", alias="mail", binding="oauth")
            db.add(other)
            db.add(AgentGrant(agent_id=self.agent, connection_id=other.id, actions=["gmail_search"], resources=["INBOX"]))
        self.save("github", 409, companion_version=self.versions()["gmail"])
        self.assertEqual(set(self.versions()), {"gmail"})

    def test_adding_a_grant_during_a_run_does_not_expand_its_tools(self):
        self.save("calendar")
        events = []

        def model(messages, **kwargs):
            if len(messages) == 1:
                self.save("github", companion_version=self.versions()["calendar"])
                return json.dumps(dict(tool="github_digest", parameters={}))
            return "FINAL ANSWER: Done"

        result = AgentRuntime().execute_agent(self.agent, custom_model_caller=model, event_callback=events.append)
        self.assertTrue(result["success"], result)
        self.assertEqual(events[0]["tools"], ["calendar_agenda"])
        self.assertEqual(events[-1]["tool_calls"][0]["status"], "failed")
        self.assertFalse(any(path == "/graphql" for _, path, _ in self.git.calls))

    def test_other_providers_and_other_users_cannot_join(self):
        self.pair()
        with self.sessions.begin() as db:
            other = Connection(id=uuid4(), owner_id=self.owner, provider="gmail", alias="mail", binding="oauth")
            db.add(other)
            db.add(AgentGrant(agent_id=self.agent, connection_id=other.id, actions=["gmail_search"], resources=["INBOX"]))
        self.assertFalse(self.snapshots())
        self.save("calendar", 409, companion_version=self.versions()["github"], version=self.versions()["calendar"])
        self.login("peer")
        self.assertFalse(self.versions())
        self.save("github", 404)
        self.assertEqual(self.client.delete(self.urls["calendar"]).status_code, 404)

    def test_inflight_revocation_and_disconnect_leave_other_grant(self):
        sources = self.pair("github", "calendar")
        self.git.on_query = lambda: self.client.delete(self.urls["github"]).raise_for_status()
        result = self.call(sources["github"], "github_digest")
        self.assertFalse(result["success"])
        self.assertNotIn("Untrusted title", str(result))
        self.assertTrue(self.call(sources["calendar"], "calendar_agenda")["success"])
        self.save("github", companion_version=self.versions()["calendar"])
        self.assertFalse(self.call(sources["github"], "github_digest")["success"])
        self.client.delete(self.urls["calendar"].split("/grants/")[0]).raise_for_status()
        self.assertEqual(set(self.versions()), {"github"})

    def test_tools_and_remote_mode_pause_both(self):
        sources = self.pair()
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = ["web_search"]
        self.assertFalse(self.snapshots())
        self.assertFalse(self.call(sources["github"], "github_digest")["success"])
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = []
            db.add(Setting(key="general", data={"is_testing": True}))
        self.assertFalse(self.call(sources["calendar"], "calendar_agenda")["success"])
        self.assertFalse(self.call(sources["github"], "github_digest")["success"])

    def execute(self, *tools, occurrence=None):
        events = []
        calls = iter(tools)

        def model(system_prompt, **kwargs):
            self.assertIn("Prepare one briefing", system_prompt)
            tool = next(calls, None)
            if tool:
                return json.dumps(dict(tool=tool, parameters={}))
            return "FINAL ANSWER: Morning report"

        result = AgentRuntime().execute_agent(self.agent, occurrence=occurrence,
                                              custom_model_caller=model, event_callback=events.append)
        self.assertTrue(result["success"], result)
        for name in ("Milestones", "Untrusted title"):
            self.assertNotIn(name, str(events))
        return events[-1]["response"]

    def test_scheduled_report_saves_both_citations_and_redacts_history(self):
        sources = self.pair()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        self.google.events = [event(start={"date": now.date().isoformat()},
                                    end={"date": (now.date() + timedelta(days=1)).isoformat()})]
        with self.sessions.begin() as db:
            agent = db.get(Agent, self.agent)
            agent.trigger = AgentTrigger.SCHEDULE
            agent.schedule = "Every 1 day at 09:00"
            agent.next_run_at = now - timedelta(minutes=1)
            db.flush()
            occurrence, = due_occurrences(db, now)
        answer = self.execute("calendar_agenda", "github_digest", occurrence=occurrence)
        self.assertIn("events found", answer)
        self.assertIn("updates found", answer)
        with self.sessions() as db:
            self.assertGreater(db.get(Agent, self.agent).next_run_at, now)
            action = db.query(AgentAction).one()
            detail = self.client.get(f"agents/{self.agent}/actions/{action.id}").json()
            self.assertEqual(detail["final_output"], answer)
            self.assertEqual(detail["calendar_sources"][0]["eid"], "TOKEN")
            self.assertEqual([s["number"] for s in detail["github_sources"]], [7, 8])
            for call, provider in zip(json.loads(action.tool_calls), ("calendar", "github"), strict=True):
                self.assertEqual(call["result"]["connection_id"], str(sources[provider].connection))
                self.assertEqual(call["arguments"], {})

    def test_unchecked_repository_cannot_be_reported_as_empty(self):
        base = self.urls["github"].split("/grants/")[0]
        repos = self.client.get(base + "/repositories").json()["entries"]
        self.bodies["github"]["repositories"].append(repos[1]["key"])
        self.pair()
        answer = self.execute("github_digest")
        self.assertIn("repo 1 updates found, repo 2 not checked", answer)
        self.assertIn("Calendar today — not checked", answer)

    def test_empty_partial_and_unchecked_are_distinct(self):
        self.pair()
        self.google.events = []
        self.git.issue["updatedAt"] = self.git.pull["updatedAt"] = timestamp(3)
        answer = self.execute("github_digest", "calendar_agenda")
        self.assertIn("no events", answer)
        self.assertIn("no updates", answer)
        self.google.more = True
        answer = self.execute("calendar_agenda")
        self.assertIn("partial", answer)
        self.assertIn("not checked", answer)

    def test_unavailable_source_does_not_hide_other_results(self):
        self.pair()
        with patch.dict(os.environ, CALENDAR_TOKEN_KEY=""):
            answer = self.execute("github_digest")
            self.assertIn("Calendar today — unavailable", answer)
            self.assertIn("updates found", answer)
        self.git.repos.clear()
        self.google.events = []
        answer = self.execute("github_digest", "calendar_agenda")
        self.assertIn("repo 1 unavailable", answer)
        self.assertIn("no events", answer)
