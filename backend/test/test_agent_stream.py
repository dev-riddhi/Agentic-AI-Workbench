"""Offline stream, disconnect, cancellation and execution lookup tests."""
import asyncio
import json
from threading import Event
from time import monotonic
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from starlette.requests import ClientDisconnect

from app.features.agents import controller, stream
from app.features.agents.schemas import AgentRunRequest
from app.llm import gemini, llama_cpp
from app.runtime.agent_runtime import AgentRuntime, _tool_arguments
from database.models import Agent, AgentAction, Runtime
from test.test_access_and_schedule import WorkspaceFixture


def data(frame):
    return json.loads(frame.removeprefix("data: "))


class SlowReader(TestCase):
    def test_stalled_consumer_preserves_start_and_exactly_one_terminal(self):
        buffer = stream.StreamBuffer()
        key = str(uuid4())
        buffer.publish(dict(type="agent_started", execution_id=key, agent_id=str(uuid4()),
                            prompt="文" * stream.FRAME_LIMIT))
        buffer.publish(dict(type="model_output", content="文" * stream.FRAME_LIMIT))
        for i in range(10000):
            buffer.publish(dict(type="reasoning_step", step=i))
        self.assertEqual(buffer.frames.qsize(), stream.MAX_FRAMES)
        buffer.publish(dict(type="completed", execution_id=key, response="OK",
                            tool_calls=["x" * stream.TERMINAL_LIMIT]))
        buffer.publish(dict(type="error", error="duplicate"))
        buffer.finished.set()
        frames = list(buffer.read())
        self.assertTrue(all(len(f.encode()) <= stream.FRAME_LIMIT for f in frames[:-2]))
        self.assertEqual(data(frames[0])["execution_id"], key)
        self.assertEqual(len(frames), stream.MAX_FRAMES + 2)
        outcome = data(frames[-2])
        self.assertEqual(outcome["response"], "OK")
        self.assertTrue(outcome["details_omitted"])
        self.assertEqual(outcome["skipped_events"], 10002 - stream.MAX_FRAMES)
        self.assertEqual(frames[-1], "data: [DONE]\n\n")

    def test_tool_timeout_cannot_exceed_default_or_remaining_budget(self):
        for requested, remaining, expected in [(9999, 60, 15), (None, 3, 3), (1, 3, 1)]:
            args = {"timeout": requested}
            self.assertEqual(_tool_arguments("fetch_webpage", args, remaining)["timeout"], expected)
            self.assertEqual(args["timeout"], requested)
        self.assertEqual(_tool_arguments("read_file", {}, 2), {})

    def test_large_unsaved_answer_is_explicitly_marked_partial(self):
        buffer = stream.StreamBuffer()
        buffer.publish(dict(type="error", status="history_failed", response="文" * 300000))
        buffer.finished.set()
        frame, _ = buffer.read()
        self.assertLessEqual(len(frame.encode()), stream.TERMINAL_LIMIT)
        self.assertTrue(data(frame)["truncated"])
        self.assertEqual(data(frame)["status"], "history_failed")


class Transport(IsolatedAsyncioTestCase):
    async def test_blocked_write_signals_cancellation(self):
        cancel = Event()

        async def send(message):
            if message["type"] == "http.response.body":
                await asyncio.sleep(10)

        response = stream.AgentStreamResponse(iter(["data: {}\n\n"]), cancel)
        with patch.object(stream, "SEND_TIMEOUT", 0.05), self.assertRaises(ClientDisconnect):
            await asyncio.wait_for(response({"type": "http", "asgi": {"spec_version": "2.4"}},
                                            Mock(), send), timeout=2)
        self.assertTrue(cancel.is_set())


class StreamLifecycle(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.agent = UUID(self.client.post("agents", json=self.payload).json()["id"])
        self.path = f"agents/{self.agent}"
        self.runtime = AgentRuntime()
        self.enterContext(patch.object(controller, "agent_runtime", self.runtime))

    def test_disconnect_resolves_exact_saved_result_without_replay(self):
        entered, release = Event(), Event()

        def blocked(**kwargs):
            entered.set()
            release.wait(10)
            raise TimeoutError("late error")

        with patch.object(self.runtime, "_call_model", side_effect=blocked) as call, self.sessions() as db:
            frames = controller.run_agent_stream_controller(db, self.agent, AgentRunRequest(prompt="private"))
            opening = data(next(frames))
            url = self.path + "/executions/" + opening["execution_id"]
            try:
                self.assertTrue(entered.wait(5))
                stale = self.client.post("runtime/" + self.path + "/stop", json={"execution_id": str(uuid4())})
                self.assertEqual(stale.status_code, 409)
                current = self.client.get(url)
                self.assertEqual(current.headers["cache-control"], "no-store")
                self.assertEqual(current.json()["status"], "running")
                frames.close()
                self.assertEqual(self.client.get(url).json()["status"], "cancelling")
                self.assertEqual(self.client.post(self.path + "/run", json={}).status_code, 409)
            finally:
                release.set()
            with self.runtime._drained:
                self.assertTrue(self.runtime._drained.wait_for(lambda: not self.runtime._active_runs, timeout=5))
            saved = self.client.get(url).json()
            self.assertEqual(saved["status"], "cancelled")
            self.assertNotIn("private", str(saved))
            self.assertEqual(self.client.get(url).json(), saved)
            self.assertEqual(self.client.get(self.path + "/actions/" + saved["action_id"]).status_code, 200)
            self.assertEqual(db.query(AgentAction).count(), 1)
            self.assertEqual(db.query(Runtime).count(), 0)
            call.assert_called_once()
        other = self.client.post("agents", json=self.payload).json()["id"]
        self.assertEqual(self.client.get(url.replace(str(self.agent), other)).status_code, 404)
        self.login("peer")
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_stop_at_tool_boundary_skips_dispatch(self):
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = ["read_file"]
        cancel = Event()

        def observe(event):
            if event["type"] == "tool_call":
                cancel.set()

        with patch("app.runtime.agent_runtime.run_tool") as tool:
            result = self.runtime.execute_agent(self.agent, print_to_terminal=False, cancel_event=cancel,
                custom_model_caller=Mock(return_value='{"tool":"read_file"}'), event_callback=observe)
            self.assertEqual(result["status"], "cancelled")
            self.assertEqual(result["tool_call_count"], 0)
            tool.assert_not_called()

    def test_model_requests_observe_budget_and_cancellation_before_fallback(self):
        cancel = Event()
        client = Mock()

        def busy(**kwargs):
            options = kwargs["config"].http_options
            self.assertTrue(0 < options.timeout <= 5000)
            self.assertEqual(options.retry_options.attempts, 1)
            cancel.set()
            raise gemini.errors.APIError(429, {"message": "RESOURCE_EXHAUSTED"})

        client.models.generate_content.side_effect = busy
        with patch.object(gemini, "get_client", return_value=client), \
             patch.object(gemini, "FREE_TIER_FALLBACKS", ["alternate"]), self.assertRaises(TimeoutError):
            self.runtime._call_model([], "", "requested", True, deadline=monotonic() + 5, cancel_event=cancel)
        client.models.generate_content.assert_called_once()
        with patch.object(llama_cpp, "get_running_models") as lookup, self.assertRaises(TimeoutError):
            self.runtime._call_model([], "", "requested", False, deadline=monotonic() - 1)
        lookup.assert_not_called()
