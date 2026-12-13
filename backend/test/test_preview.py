"""Exercise the preview over the real API with a simulated llama.cpp HTTP transport."""
from contextlib import contextmanager
import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from app.features.connections import policy, preview, preview_routes
from database.models import Agent, AgentAction, AgentGrant, AgentOutput, Connection, Setting
from test.test_access_and_schedule import WorkspaceFixture

URL = "connections/briefing-preview"
AGENDA = '{"tool":"calendar_agenda","parameters":{"day":0}}'
DIGEST = '{"tool":"github_digest","parameters":{"slot":1}}'


def scripted(request):
    assert str(request.url) == "http://127.0.0.1:18990/v1/chat/completions"
    payload = json.loads(request.content)
    assert payload["temperature"] == 0 and payload["max_tokens"] == 512
    messages = payload["messages"]
    assert messages[0]["role"] == "system"
    assert "github_digest" in messages[0]["content"] and "calendar_agenda" in messages[0]["content"]
    if len(messages) == 2:
        content = AGENDA
    elif len(messages) == 4:
        content = DIGEST
    else:
        agenda, digest = [json.loads(message["content"].split("\n", 1)[1]) for message in messages[3::2]]
        meetings = agenda["calendars"][0]["events"]
        if not meetings:
            content = "FINAL ANSWER: No events. No updates."
        else:
            content = ("FINAL ANSWER: Launch planning at 09:30 (2026-05-13 C1.1). "
                       "Tentative design review at 11:00 (2026-05-13 C1.2). ")
            content += ("Review studio/atlas#42 and check studio/atlas#37."
                        if digest["success"] else "GitHub unavailable.")
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


@contextmanager
def local_model(handler=scripted):
    runtime = SimpleNamespace(process=object(), current_model_name="Simulated model", port=18990, is_running=lambda: True)

    def client(**options):
        assert not options["trust_env"] and not options["follow_redirects"]
        return httpx.Client(transport=httpx.MockTransport(handler), **options)

    with patch.object(preview_routes, "model_runtime", runtime), patch.object(preview_routes, "Client", client):
        yield runtime


class PreviewTests(WorkspaceFixture):
    def post(self, scenario="complete", **extra):
        return self.client.post(URL, json=dict(scenario=scenario, **extra))

    def test_examples_and_evaluation_require_authentication(self):
        self.assertIn(self.client.get(URL).status_code, (401, 403))
        self.assertIn(self.post().status_code, (401, 403))

    def test_examples_need_no_model_accounts_or_grants(self):
        self.login("owner")
        with patch.object(preview_routes, "Client", side_effect=AssertionError):
            response = self.client.get(URL)
        self.assertIn("no-store", response.headers["cache-control"])
        full, outage, empty = response.json()
        self.assertEqual(len(full["digest"]["items"]), 2)
        self.assertEqual(outage["agenda"], full["agenda"])
        self.assertFalse(outage["digest"]["success"])
        self.assertNotIn("items", outage["digest"])
        self.assertIn("unavailable", outage["coverage"])
        self.assertTrue(empty["digest"]["success"])
        self.assertEqual(empty["digest"]["items"], [])
        self.assertIn("no events", empty["coverage"])

    def test_fixed_body_rejects_extra_inputs(self):
        self.login("owner")
        with patch.object(preview_routes, "Client", side_effect=AssertionError):
            for key in ("agent_id", "connection_id", "model", "endpoint", "prompt", "messages", "tools"):
                self.assertEqual(self.post(**{key: "override"}).status_code, 422)
            self.assertEqual(self.post("unknown").status_code, 422)

    def test_successful_evaluations_do_not_execute_agents_or_write_history(self):
        self.login("owner")
        with local_model(), patch.object(policy, "dispatch", side_effect=AssertionError):
            for scenario in ("complete", "outage", "empty"):
                response = self.post(scenario)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertIn("no-store", response.headers["cache-control"])
                result = response.json()
                self.assertEqual(result["scenario"], scenario)
                self.assertEqual(len(result["checks"]), 4)
                self.assertTrue(all(check["passed"] for check in result["checks"]), result)
        with self.sessions() as db:
            for table in (Agent, AgentGrant, Connection, AgentAction, AgentOutput):
                self.assertEqual(db.query(table).count(), 0)

    def test_coverage_and_invented_references_are_scored_separately(self):
        replies = iter([AGENDA, "FINAL ANSWER: See 2026-05-13 C1.1 and other/example#92. No updates."])
        result = preview.evaluate(preview.sample("outage"), "test", lambda _: next(replies))
        coverage, citations, status, tools = result.checks
        self.assertFalse(coverage.passed)
        self.assertIn("not checked", coverage.detail)
        self.assertFalse(citations.passed)
        self.assertIn("Missing 2026-05-13 C1.2", citations.detail)
        self.assertIn("Unexpected other/example#92", citations.detail)
        self.assertFalse(status.passed)
        self.assertTrue(tools.passed)

    def test_empty_day_rejects_invented_short_references(self):
        replies = iter([DIGEST, AGENDA, "FINAL ANSWER: No events. No updates. See #13 and C2.1."])
        result = preview.evaluate(preview.sample("empty"), "test", lambda _: next(replies))
        self.assertFalse(result.checks[1].passed)
        self.assertIn("Unexpected #13, C2.1", result.checks[1].detail)

    def test_invalid_requests_and_repeated_calls_stop_at_four_turns(self):
        requests = iter(['{"tool":"create_file"}', '{"tool":"calendar_agenda","parameters":{"day":1}}',
                         '{"tool":"github_digest","parameters":{"slot":2}}',
                         '{"tool":"github_digest","parameters":{"slot":1,"extra":true}}'])
        with patch.object(policy, "dispatch", side_effect=AssertionError):
            result = preview.evaluate(preview.sample("complete"), "test", lambda _: next(requests))
        self.assertEqual(result.coverage.count("not checked"), 2)
        self.assertFalse(result.answer)
        self.assertFalse(result.checks[-1].passed)

    def test_cloud_mode_keeps_examples_available_and_never_runs_inference(self):
        self.login("owner")
        with self.sessions.begin() as db:
            db.add(Setting(key="general", data={"is_testing": True}))
        with patch.object(preview_routes, "Client", side_effect=AssertionError):
            self.assertEqual(self.client.get(URL).status_code, 200)
            self.assertEqual(self.post().status_code, 409)

    def test_stopped_busy_and_replaced_model(self):
        self.login("owner")
        with local_model() as runtime:
            runtime.process = None
            self.assertEqual(self.post().status_code, 409)
        with preview_routes._running:
            self.assertEqual(self.post().status_code, 429)

        def switch(request):
            runtime.process = object()
            return scripted(request)

        with local_model(switch) as runtime:
            self.assertEqual(self.post().status_code, 409)

    def test_failures_are_sanitized_and_release_the_slot(self):
        self.login("owner")

        def timeout(_):
            raise httpx.ReadTimeout("fixture private")

        for handler, expected in [
            (timeout, 504),
            (lambda _: httpx.Response(302, headers={"location": "https://example.invalid/"}), 503),
            (lambda _: httpx.Response(200, text="fixture private"), 503),
            (lambda _: httpx.Response(200, json={"choices": [{"finish_reason": "length",
                                                              "message": {"content": "partial"}}]}), 503),
            (lambda _: httpx.Response(500, text="fixture private"), 503),
        ]:
            with local_model(handler):
                response = self.post()
                self.assertEqual(response.status_code, expected)
                self.assertNotIn("fixture private", response.text)
        with local_model():
            self.assertEqual(self.post().status_code, 200)
