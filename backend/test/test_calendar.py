"""Offline Calendar API, access, local time and agent history tests."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import os
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

from cryptography.fernet import Fernet

from app.connectors import calendar, consent, google_oauth as oauth
from app.features.connections import policy
from app.runtime.agent_runtime import AgentRuntime
from app.runtime.schedule_dispatch import due_occurrences
from database.models import Agent, AgentAction, AgentTrigger, Connection, Setting
from test.test_access_and_schedule import WorkspaceFixture

BASE = "connections/calendar"
PRIMARY = "owner@example.com"
NOW = datetime.fromisoformat("2026-03-08T15:00:00Z")


def event(title="Milestones", **changes):
    row = dict(status="confirmed", summary=title, htmlLink="https://www.google.com/calendar/event?eid=TOKEN",
               start={"dateTime": "2026-03-08T06:30:00Z"}, end={"dateTime": "2026-03-08T07:30:00Z"},
               description="PRIVATE", attendees=[{"email": "private@example.com"}])
    return dict(row, **changes)


class FakeCalendar:
    def __init__(self):
        self.rows = [
            dict(id=PRIMARY, summary="Team meetings", accessRole="owner", timeZone="America/New_York"),
            dict(id="studio@group.calendar.google.com", summary="Design studio", accessRole="reader",
                 timeZone="Asia/Kolkata"),
            dict(id="second", summary="Release dates", accessRole="writer", timeZone="Europe/Berlin"),
            dict(id="hidden", summary="Hidden", hidden=True, accessRole="owner", timeZone="UTC"),
            dict(id="busy", summary="Restricted", accessRole="freeBusyReader", timeZone="UTC"),
        ]
        self.scope = " ".join(reversed(oauth.SCOPES["calendar"].split()))
        self.events = [event()]
        self.calls = []
        self.on_events = None
        self.more = False

    def __call__(self, method, url, **kwargs):
        params = kwargs.get("params", {})
        self.calls.append((method, url, params))
        if method == "POST" and url == oauth.GOOGLE + "/token":
            return dict(access_token="fixture-access", refresh_token="calendar-refresh", scope=self.scope)
        if method == "POST" and url == oauth.GOOGLE + "/revoke":
            return {}
        if method != "GET" or not url.startswith(oauth.CALENDAR_API + "/"):
            raise AssertionError("Unexpected provider request")
        path = url[len(oauth.CALENDAR_API):]
        if path == "/users/me/calendarList/primary":
            return dict(primary=True, id=PRIMARY)
        if path == "/users/me/calendarList":
            if "pageToken" in params:
                return dict(items=self.rows[1:])
            return dict(items=self.rows[:1], nextPageToken="list-next")
        if path.startswith("/calendars/") and path.endswith("/events"):
            if self.on_events:
                self.on_events()
            return dict(items=self.events, nextPageToken="again" if self.more else None)
        raise AssertionError("Unexpected Calendar endpoint")


class CalendarTests(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, CALENDAR_CLIENT_ID="fixture-calendar",
                                     CALENDAR_CLIENT_SECRET="fixture", CALENDAR_TOKEN_KEY=Fernet.generate_key().decode()))
        self.google = FakeCalendar()
        self.enterContext(patch.object(oauth, "request", self.google))
        self.enterContext(patch.object(consent, "_pending", {}))
        self.login("owner")
        self.agent = UUID(self.client.post("agents", json=self.payload).json()["id"])

    def ticket(self):
        params = parse_qs(urlsplit(self.client.post(BASE + "/start").json()["url"]).query)
        self.assertEqual(params["scope"], [oauth.SCOPES["calendar"]])
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertEqual(params["redirect_uri"], [consent.redirect("calendar")])
        state = params["state"][0]
        result = self.client.get(BASE + "/callback", params=dict(state=state, code="temporary"),
                                 follow_redirects=False)
        return dict(ticket=result.headers["location"].split("#calendar=")[1])

    def connect(self):
        result = self.client.post(BASE + "/finish", json=self.ticket())
        self.assertEqual(result.status_code, 201, result.text)
        self.url = BASE + "/" + result.json()["id"]
        self.grants = self.url + "/grants/" + str(self.agent)
        listing = self.client.get(self.url + "/calendars")
        self.assertNotIn(PRIMARY, listing.text)
        self.keys = [entry["key"] for entry in listing.json()["entries"]]
        self.assertEqual(len(self.keys), 3)

    def grant(self, titles=True, days=1, count=1):
        response = self.client.put(self.grants, json=dict(calendars=self.keys[:count], titles=titles, days=days))
        self.assertEqual(response.status_code, 204, response.text)
        with self.sessions() as db:
            access = policy.snapshot(db, self.owner, self.agent, uuid4())
            return replace(access, started_at=NOW)

    def call(self, access, **kwargs):
        with self.sessions() as db:
            return policy.dispatch(db, access, "calendar_agenda", kwargs)

    def test_consent_scopes_binding_and_disconnect(self):
        for scope in [oauth.SCOPE, oauth.SCOPES["calendar"].split()[0], oauth.SCOPES["calendar"] + " extra"]:
            self.google.scope = scope
            ticket = self.ticket()
            self.assertEqual(self.client.post(BASE + "/finish", json=ticket).status_code, 409)
            self.assertEqual(self.client.post(BASE + "/finish", json=ticket).status_code, 409)
        self.google.scope = oauth.SCOPES["calendar"]
        self.connect()
        self.assertEqual(self.client.get(BASE).json()["email"], PRIMARY)
        with self.sessions() as db:
            self.assertNotIn("calendar-refresh", db.query(Connection).one().encrypted_credentials)
        access = self.grant()
        self.assertTrue(self.client.delete(self.url).json()["revoked"])
        self.assertFalse(self.call(access)["success"])

    def test_owner_limits_and_metadata_only_health(self):
        self.connect()
        for keys in ([], [PRIMARY], ["a" * 64], [self.keys[0]] * 2, self.keys + ["b" * 64]):
            response = self.client.put(self.grants, json=dict(calendars=keys, titles=True, days=1))
            self.assertIn(response.status_code, (409, 422))
        access = self.grant(count=2)
        self.assertEqual(self.health(access.version)["status"], "ok")
        self.google.rows[0]["timeZone"] = "UTC"
        self.assertEqual(self.health(access.version)["missing"], 1)
        self.assertFalse(self.call(access)["success"])
        self.assertFalse(any(url.endswith("/events") for _, url, _ in self.google.calls))
        self.login("peer")
        self.assertEqual(self.client.get(self.url + "/calendars").status_code, 404)
        self.assertEqual(self.client.delete(self.grants).status_code, 404)

    def test_narrowed_grant_and_refresh_scope_changes(self):
        self.connect()
        previous = self.grant(days=7, count=2)
        current = self.grant(titles=False)
        self.assertFalse(self.call(previous)["success"])
        self.google.scope += " extra"
        self.assertFalse(self.call(current)["success"])
        self.assertEqual(self.health(current.version)["status"], "reauthorize")
        self.assertFalse(any(url.endswith("/events") for _, url, _ in self.google.calls))

    def test_consent_isolated_from_other_providers(self):
        with patch.dict(os.environ, GMAIL_CLIENT_ID="fixture-calendar"):
            self.assertFalse(self.client.get(BASE).json()["configured"])
        state = parse_qs(urlsplit(self.client.post(BASE + "/start").json()["url"]).query)["state"][0]
        self.assertEqual(consent.callback(state, "temporary", "drive"), "denied")
        self.assertEqual(consent.callback(state, "temporary", "calendar"), "denied")

    def test_times_only_and_day_constraints(self):
        self.connect()
        access = self.grant(titles=False)
        for args in (dict(day=1), dict(day=-1), dict(day="0"), dict(calendar=PRIMARY), dict(titles=True)):
            self.assertFalse(self.call(access, **args)["success"])
        result = self.call(access)
        self.assertTrue(result["success"])
        self.assertNotIn("Milestones", str(result))
        self.assertFalse(result["calendar_sources"])
        params, = [p for _, url, p in self.google.calls if url.endswith("/events")]
        self.assertNotIn("summary", params["fields"])
        self.assertNotIn("htmlLink", params["fields"])
        self.assertIsNone(result["next_day"])

    def test_dst_recurrence_privacy_and_cancelled_events(self):
        self.connect()
        self.google.events = [event(recurringEventId="weekly"), event("SECRET", visibility="private"),
                              event("SECRET", visibility="confidential"), event("SECRET", status="cancelled"),
                              event("Outdated", start={"date": "2026-03-07"}, end={"date": "2026-03-08"}),
                              event("Conference", status="tentative", start={"date": "2026-03-08"},
                                    end={"date": "2026-03-09"}, htmlLink="https://example.com/calendar/event?eid=bad")]
        result = self.call(self.grant(days=3))
        events = result["calendars"][0]["events"]
        self.assertEqual(len(events), 4)
        self.assertEqual(events[0]["start"], "2026-03-08T01:30:00-05:00")
        self.assertEqual(events[0]["end"], "2026-03-08T03:30:00-04:00")
        self.assertTrue(events[3]["all_day"])
        self.assertEqual(events[3]["status"], "tentative")
        for hidden in ("PRIVATE", "SECRET", "Outdated", "example.com"):
            self.assertNotIn(hidden, str(result))
        self.assertEqual(len(result["calendar_sources"]), 1)
        self.assertEqual(result["next_day"], 1)
        params, = [p for _, url, p in self.google.calls if url.endswith("/events")]
        self.assertTrue(params["singleEvents"])
        self.assertFalse(params["showDeleted"])
        self.assertEqual(params["timeMin"], "2026-03-08T00:00:00-05:00")
        self.assertEqual(params["timeMax"], "2026-03-09T00:00:00-04:00")

    def test_multi_zone_rollover_and_overlapping_events(self):
        self.connect()
        access = replace(self.grant(days=7, count=2), started_at=datetime.fromisoformat("2026-03-08T20:00:00Z"))
        self.google.events = [event(start={"dateTime": "2026-03-07T12:00:00Z"},
                                    end={"dateTime": "2026-03-10T12:00:00Z"})]
        first, second = self.call(access)["calendars"]
        self.assertEqual((first["date"], second["date"]), ("2026-03-08", "2026-03-09"))
        self.assertTrue(first["events"][0]["clipped"])
        self.assertEqual(second["events"][0]["start"], "2026-03-09T00:00:00+05:30")
        self.assertIsNone(self.call(access, day=6)["next_day"])
        self.assertFalse(self.call(access, day=7)["success"])

    def test_paging_and_malformed_timestamps(self):
        self.connect()
        access = self.grant()
        self.google.more = True
        self.google.events = [event(start={"dateTime": "invalid"})] + [event()] * 6
        agenda, = self.call(access)["calendars"]
        self.assertEqual(len(agenda["events"]), calendar.MAX_EVENTS)
        self.assertTrue(agenda["partial"])
        self.assertEqual(sum(url.endswith("/events") for _, url, _ in self.google.calls), 2)

    def test_tool_restrictions_and_paused_mode(self):
        self.connect()
        access = self.grant()
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = ["web_search"]
        self.assertFalse(self.call(access)["success"])
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = []
            db.add(Setting(key="general", data={"is_testing": True}))
        self.assertFalse(self.call(access)["success"])
        self.assertEqual(self.client.get(self.url + "/calendars").status_code, 409)

    def test_revocation_and_provider_changes_during_request(self):
        self.connect()
        access = self.grant()
        self.google.on_events = lambda: self.google.rows[0].update(hidden=True)
        self.assertFalse(self.call(access)["success"])
        self.google.rows[0]["hidden"] = False
        self.google.on_events = lambda: self.client.delete(self.grants)
        result = self.call(access)
        self.assertFalse(result["success"])
        self.assertNotIn("Milestones", str(result))

    def test_fall_back_hour_and_clipping(self):
        self.connect()
        access = replace(self.grant(), started_at=datetime.fromisoformat("2026-11-01T06:30:00Z"))
        self.google.events = [event(start={"dateTime": "2026-11-01T05:30:00Z"},
                                    end={"dateTime": "2026-11-01T06:15:00Z"})]
        meeting, = self.call(access)["calendars"][0]["events"]
        self.assertEqual(meeting["start"], "2026-11-01T01:30:00-04:00")
        self.assertEqual(meeting["end"], "2026-11-01T01:15:00-05:00")

    def test_scheduled_briefing_citations_without_titles_in_history(self):
        self.google.rows[0]["timeZone"] = "UTC"
        self.connect()
        self.grant()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        today = now.date()
        self.google.events = [event(start={"date": today.isoformat()},
                                    end={"date": (today + timedelta(days=1)).isoformat()})]
        with self.sessions.begin() as db:
            agent = db.get(Agent, self.agent)
            agent.trigger = AgentTrigger.SCHEDULE
            agent.schedule = "Every 1 day at 09:00"
            agent.next_run_at = now - timedelta(minutes=1)
            db.flush()
            occurrence, = due_occurrences(db, now)
        events = []

        def model(messages, system_prompt, **kwargs):
            self.assertIn("calendar_agenda", system_prompt)
            if len(messages) == 1:
                return json.dumps(dict(tool="calendar_agenda", parameters={"day": 0}))
            self.assertIn("Milestones", messages[-1]["content"])
            self.assertNotIn("TOKEN", messages[-1]["content"])
            return f"FINAL ANSWER: See {today} C1.1"

        result = AgentRuntime().execute_agent(self.agent, occurrence=occurrence,
                                              custom_model_caller=model, event_callback=events.append)
        self.assertTrue(result["success"], result)
        self.assertNotIn("Milestones", str(events))
        with self.sessions() as db:
            self.assertGreater(db.get(Agent, self.agent).next_run_at, now)
            action = db.query(AgentAction).one()
            self.assertNotIn("Milestones", action.tool_calls)
            detail = self.client.get(f"agents/{self.agent}/actions/{action.id}").json()
            self.assertEqual(detail["calendar_sources"], [dict(citation=f"{today} C1.1", eid="TOKEN")])
