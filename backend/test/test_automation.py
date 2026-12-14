"""Synthetic accounts only. No calendar, mailbox or workstation data is used."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.parser import BytesParser
from email.policy import default
import os
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from sqlalchemy import inspect

from app.connectors import consent, google_oauth as google
from app.features.automation import calendar, drafts
from app.runtime.recovery import recover_on_startup
from app.runtime.run_history import save_run
from database.models import ActionRequest, AgentAction, Workflow
from test.test_access_and_schedule import TemporaryDatabase, WorkspaceFixture

BASE = "connections/calendar_edit"
TEMPLATE = dict(recipient="test@example.org", subject="Release update", body="Hello\n{{result}}", scheduled=True)


def settings():
    return dict(CALENDAR_EDIT_CLIENT_ID="fixture-editor", CALENDAR_EDIT_CLIENT_SECRET="fixture",
                CALENDAR_EDIT_TOKEN_KEY=Fernet.generate_key().decode())


class FakeEditor:
    def __init__(self):
        self.writes = []
        self.failure = None
        self.scope = google.SCOPES["calendar_edit"]
        self.email = "editor@example.org"
        start = datetime.now(timezone.utc) + timedelta(days=2)
        self.row = dict(id="1234abc", etag='"v1"', summary="Release check", eventType="default",
                        organizer={"self": True, "email": self.email}, status="confirmed",
                        start={"dateTime": start.isoformat()}, end={"dateTime": (start + timedelta(hours=1)).isoformat()})

    def __call__(self, method, url, **kwargs):
        if url == google.GOOGLE + "/token":
            return dict(access_token="editor-token", refresh_token="editor-refresh", scope=self.scope)
        if url == google.GOOGLE + "/revoke":
            return {}
        if url == google.CALENDAR_API + "/users/me/calendarList/primary":
            return dict(id=self.email, primary=True)
        assert kwargs["headers"]["Authorization"] == "Bearer editor-token"
        if method == "GET" and url == calendar.EVENTS:
            return dict(items=[self.row, dict(self.row, attendees=[{"email": "guest@example.org"}]),
                               dict(self.row, recurringEventId="series"), dict(self.row, attendeesOmitted=True),
                               dict(self.row, organizer={"self": False}), dict(self.row, locked=True)])
        assert url == calendar.EVENTS + "/" + self.row["id"]
        if method == "GET":
            return self.row.copy()
        assert method == "PATCH"
        self.writes.append(kwargs)
        if self.failure == "stale":
            raise google.PreconditionFailed("Changed")
        self.row.update(summary=kwargs["json"]["summary"], etag='"v2"')
        if self.failure == "lost":
            raise consent.Unavailable("Lost response")
        return self.row.copy()


class AutomationMigration(TemporaryDatabase):
    def test_upgrade_rollback(self):
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            for fn, rev in [(command.upgrade, "head"), (command.downgrade, "workspace_pages"), (command.upgrade, "head")]:
                fn(config, rev)
                for table in ("workflow_versions", "action_requests"):
                    self.assertEqual(inspect(conn).has_table(table), rev == "head")


class Automation(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, settings()))
        self.fake = FakeEditor()
        self.enterContext(patch.object(google, "request", self.fake))
        self.enterContext(patch.object(consent, "_pending", {}))
        self.login("owner")
        self.agent = UUID(self.client.post("agents", json=self.payload).json()["id"])
        self.flow = f"automation/agents/{self.agent}"
        self.run = uuid4()
        with self.sessions.begin() as db:
            db.add(AgentAction(id=self.run, agent_id=self.agent, agent_name="Release", status="completed",
                               final_output="Ready ✓\nBcc: ignored@example.org"))

    def save(self, version=0, **fields):
        return self.client.put(self.flow, json=dict(version=version, template={**TEMPLATE, **fields}))

    def draft(self, version=1):
        return self.client.post(self.flow + "/drafts", json=dict(version=version, run=str(self.run)))

    def decision(self, row, decision="approve", **extra):
        return self.client.post(f"automation/{row['id']}/decision",
                                json={"decision": decision, "digest": row["digest"], **extra})

    def connect(self):
        launch = self.client.post(BASE + "/start").json()["url"]
        params = parse_qs(urlsplit(launch).query)
        self.assertIn("calendar.events.owned", params["scope"][0])
        self.assertNotIn("calendar.events.owned", google.SCOPES["calendar"])
        result = self.client.get(BASE + "/callback", params=dict(code="test", state=params["state"][0]),
                                 follow_redirects=False)
        ticket = result.headers["location"].split("/automation#calendar_edit=")[1]
        return self.client.post(BASE + "/finish", json=dict(ticket=ticket))

    def proposal(self):
        account = self.connect().json()["id"]
        self.url = BASE + "/" + account
        event, = self.client.get(self.url + "/events").json()["events"]
        self.change = dict(event=event["event"], etag=event["etag"], title="Launch readiness")
        result = self.client.post(self.url + "/reviews", json=self.change)
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(self.fake.writes, [])
        return result.json()

    def test_exact_draft_and_owner(self):
        for changes in [dict(recipient="a@b.net, c@d.net"), dict(subject="Hello\nBcc: b@c.net"), dict(body="None")]:
            self.assertEqual(self.save(**changes).status_code, 422)
        self.assertEqual(self.save().json()["version"], 1)
        row = self.draft().json()
        self.assertEqual(self.draft().status_code, 409)
        path = f"automation/{row['id']}/draft"
        self.assertEqual(self.client.get(path).status_code, 409)
        self.assertEqual(self.decision(row, digest="0"*64).status_code, 409)
        self.assertEqual(self.decision(row, recipient="hidden@example.org").status_code, 422)
        self.login("peer")
        self.assertEqual(self.client.get("automation").json()["items"], [])
        self.assertEqual(self.client.get(self.flow).status_code, 404)
        self.assertEqual(self.decision(row).status_code, 404)
        self.login("owner")
        self.assertEqual(self.decision(row).json()["status"], "approved")
        msg = BytesParser(policy=default).parsebytes(self.client.get(path).content)
        self.assertEqual(msg.get_content().replace("\r\n", "\n").removesuffix("\n"), row["payload"]["body"])
        self.assertEqual(msg["To"], TEMPLATE["recipient"])
        self.assertIsNone(msg["Bcc"])
        self.assertEqual(msg["X-Unsent"], "1")
        self.assertEqual(self.decision(row).status_code, 409)
        self.assertEqual(self.fake.writes, [])

    def test_revisions_rejection_expiry_and_deletion(self):
        self.save().raise_for_status()
        row = self.draft().json()
        self.assertEqual(self.save().status_code, 409)
        self.assertEqual(self.save(1, subject="New title").json()["version"], 2)
        self.assertEqual(self.decision(row).status_code, 409)
        self.assertEqual(self.draft().status_code, 409)
        row = self.draft(2).json()
        self.assertEqual(self.decision(row, "reject").json()["status"], "rejected")
        self.assertEqual(self.decision(row).status_code, 409)
        self.save(2).raise_for_status()
        row = self.draft(3).json()
        with patch.object(drafts, "now", return_value=drafts.now() + timedelta(days=2)):
            self.assertEqual(self.decision(row).status_code, 409)
            self.assertEqual(self.client.get("automation").json()["items"], [])
        self.client.delete("agents/" + str(self.agent)).raise_for_status()
        with self.sessions() as db:
            self.assertEqual(db.query(Workflow).count(), 0)
            self.assertEqual(db.query(ActionRequest).count(), 0)

    def test_scheduler_queues_only_completed_results(self):
        self.save().raise_for_status()
        for trigger, status in [("schedule", "completed"), ("manual", "completed"), ("onetime", "cancelled")]:
            action = AgentAction(id=uuid4(), agent_id=self.agent, agent_name="Release", execution_id=str(uuid4()),
                                 final_output="Weekly note", status=status, run_context={"trigger": trigger})
            with self.sessions() as db, patch("app.runtime.run_history.prepare_outputs", return_value=([], False)):
                save_run(db, action, {}, False, "md")
        row, = self.client.get("automation").json()["items"]
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["payload"]["body"], "Hello\nWeekly note")
        self.assertEqual(self.fake.writes, [])

    def test_concurrent_claim_and_conditional_patch(self):
        row = self.proposal()
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(self.decision, [row, row]))
        self.assertEqual(sorted(r.status_code for r in results), [200, 409])
        write, = self.fake.writes
        self.assertEqual(write["headers"]["If-Match"], '"v1"')
        self.assertEqual(write["json"], {"summary": "Launch readiness"})
        self.assertEqual(write["params"]["sendUpdates"], "none")
        result, = self.client.get("automation?history=true").json()["items"]
        self.assertEqual((result["status"], result["receipt"]), ("applied", '"v2"'))

    def test_offline_scope_owner_and_disconnect(self):
        self.fake.scope = google.SCOPES["calendar"]
        self.assertEqual(self.connect().status_code, 409)
        self.fake.scope = google.SCOPES["calendar_edit"]
        row = self.proposal()
        with patch.dict(os.environ, WORKBENCH_NETWORK_MODE="local-only"):
            self.assertEqual(self.decision(row).status_code, 403)
        self.login("peer")
        self.assertEqual(self.decision(row).status_code, 404)
        self.assertEqual(self.client.get(self.url + "/events").status_code, 404)
        self.login("owner")
        self.client.delete(self.url).raise_for_status()
        self.assertEqual(self.decision(row).status_code, 404)
        self.assertEqual(self.fake.writes, [])

    def test_calendar_change_and_expiry(self):
        row = self.proposal()
        with patch.object(drafts, "now", return_value=drafts.now() + timedelta(minutes=16)):
            self.assertEqual(self.decision(row).status_code, 409)
        self.fake.row["attendees"] = [dict(email="guest@example.org")]
        self.assertEqual(self.decision(row).status_code, 409)
        del self.fake.row["attendees"]
        self.fake.row["etag"] = '"changed"'
        self.assertEqual(self.decision(row).status_code, 409)
        self.assertEqual(self.fake.writes, [])

    def test_disconnect_while_rechecking_event(self):
        row = self.proposal()
        current = calendar.Editor.current

        def disconnect(instance, event):
            result = current(instance, event)
            self.client.delete(self.url).raise_for_status()
            return result

        with patch.object(calendar.Editor, "current", disconnect):
            self.assertEqual(self.decision(row).status_code, 404)
        self.assertEqual(self.fake.writes, [])

    def test_pending_copies_cannot_repeat_an_uncertain_attempt(self):
        first = self.proposal()
        second = self.client.post(self.url + "/reviews", json=self.change).json()
        prior = self.fake.row.copy()
        self.fake.failure = "lost"
        self.assertEqual(self.decision(first).json()["status"], "uncertain")
        self.fake.row = prior  # A stale read can still return the original revision.
        self.assertEqual(self.decision(second).status_code, 409)
        self.assertEqual(len(self.fake.writes), 1)

    def test_provider_conflict_never_retries(self):
        row = self.proposal()
        self.fake.failure = "stale"
        self.assertEqual(self.decision(row).json()["status"], "stale")
        self.assertEqual(self.decision(row).status_code, 409)
        self.assertEqual(len(self.fake.writes), 1)

    def test_lost_response_reconciles_by_read_only(self):
        row = self.proposal()
        self.fake.failure = "lost"
        self.assertEqual(self.decision(row).json()["status"], "uncertain")
        self.assertEqual(self.decision(row).status_code, 409)
        checked = self.client.post(f"automation/{row['id']}/check").json()
        self.assertEqual(checked["status"], "observed")
        self.assertEqual(len(self.fake.writes), 1)

    def test_crash_recovery_and_changed_payload(self):
        row = self.proposal()
        with self.sessions.begin() as db:
            request = db.get(ActionRequest, UUID(row["id"]))
            request.status = "sending"
            request.claim = calendar.key(request.payload)
        recover_on_startup()
        self.assertEqual(self.decision(row).status_code, 409)
        self.assertEqual(self.client.post(self.url + "/reviews", json=self.change).status_code, 409)
        self.assertEqual(self.client.get("automation?history=true").json()["items"][0]["status"], "uncertain")
        self.save().raise_for_status()
        draft = self.draft().json()
        with self.sessions.begin() as db:
            request = db.get(ActionRequest, UUID(draft["id"]))
            request.payload = {**request.payload, "body": "Changed"}
        self.assertEqual(self.decision(draft).status_code, 409)
        self.assertEqual(self.fake.writes, [])
