"""Verify browser credentials and offline operation without external services."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from threading import Event
from time import monotonic
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import HTTPException

from app import network
from app.connectors import consent, github_oauth, google_oauth, notion_oauth
from app.features.ai_model import controller as models
from app.features.user import session
from app.llm import gemini, llama_cpp
from app.runtime.agent_runtime import AgentRuntime, build_accessible_tools
from app.runtime.bounded import read_until
from app.runtime.model_runtime import ModelRuntime
from app.tools import run_tool
from database.models import RefreshToken
from test.test_access_and_schedule import WorkspaceFixture


class Sessions(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(session, "attempts", session.Attempts()))
        self.login_data = dict(email="owner@example.com", password=self.password)

    def test_browser_origin_cookie_rotation_and_revocation(self):
        url = "users/session/"
        headers = {"Origin": "http://localhost:3000", "X-Workbench": "console"}
        self.assertEqual(self.client.post(url + "login", json=self.login_data).status_code, 403)
        denied = dict(headers, Origin="http://localhost:8085")
        bad = self.client.post(url + "login", headers=denied, json=self.login_data)
        self.assertEqual(bad.status_code, 403)
        self.assertNotIn("access-control-allow-origin", bad.headers)
        result = self.client.post(url + "login", headers=headers, json=self.login_data)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.headers["cache-control"], "no-store")
        for flag in ("HttpOnly", "SameSite=strict", "Path=" + session.PATH):
            self.assertIn(flag, result.headers["set-cookie"])
        self.assertNotIn("refresh_token", result.json())
        raw = self.client.cookies[session.COOKIE]
        self.assertNotIn(raw, result.text)
        self.assertEqual(self.client.post(url + "refresh", headers=headers).status_code, 401)
        headers["X-Workbench-Session"] = result.json()["session_marker"]
        rotated = self.client.post(url + "refresh", headers=headers)
        self.assertEqual(rotated.status_code, 200, rotated.text)
        self.assertNotEqual(self.client.cookies[session.COOKIE], raw)
        self.assertEqual(self.client.post(url + "refresh", headers=headers).status_code, 401)
        self.assertEqual(self.client.post("users/refresh", json={"refresh_token": raw}).status_code, 401)
        with self.sessions() as db:
            self.assertEqual(len({row.expires_at for row in db.query(RefreshToken)}), 1)
        headers["X-Workbench-Session"] = rotated.json()["session_marker"]
        self.assertEqual(self.client.post(url + "logout", headers=headers).status_code, 204)
        self.assertNotIn(session.COOKIE, self.client.cookies)
        bearer = {"Authorization": "Bearer " + rotated.json()["access_token"]}
        self.assertEqual(self.client.get("users/me", headers=bearer).status_code, 401)

    def test_login_throttle_shared_across_clients_and_recovers(self):
        wrong = dict(self.login_data, password="wrong")
        with patch.object(session, "monotonic", return_value=10) as clock:
            with patch("app.features.user.controller.verify_password", return_value=False):
                for _ in range(6):
                    self.assertEqual(self.client.post("users/login", json=wrong).status_code, 401)
            headers = {"Origin": "http://127.0.0.1:3000", "X-Workbench": "console"}
            result = self.client.post("users/session/login", headers=headers, json=self.login_data)
            self.assertEqual(result.status_code, 429)
            self.assertEqual(result.headers["retry-after"], "60")
            clock.return_value = 71
            self.login("owner")


class LocalOnly(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.assertEqual(self.client.put("settings/is_testing", json={"is_testing": True}).status_code, 200)
        self.enterContext(patch.dict("os.environ", WORKBENCH_NETWORK_MODE="local-only"))

    def test_effective_mode_and_provider_override(self):
        result = self.client.get("runtime/status").json()
        self.assertEqual((result["network_mode"], result["provider"]), ("local-only", "llama.cpp"))
        self.assertFalse(self.client.get("settings").json()["data"]["is_testing"])
        for path in ("settings", "settings/is_testing"):
            self.assertEqual(self.client.put(path, json={"is_testing": True}).status_code, 403)
        with patch.dict("os.environ", WORKBENCH_NETWORK_MODE="connected"):
            self.assertTrue(self.client.get("settings").json()["data"]["is_testing"])
        with patch.dict("os.environ", WORKBENCH_NETWORK_MODE="typo"), self.assertRaises(RuntimeError):
            network.mode()

    def test_outbound_paths_stop_before_transport(self):
        with patch("httpx.stream") as http, patch.object(models, "hf_hub_download") as download, \
             patch.object(models, "resolve_repo_gguf_file") as lookup, patch("httpx.Client") as client:
            self.assertEqual(self.client.post("models/download", json={"repo_id": "org/model"}).status_code, 403)
            with self.assertRaises(HTTPException):
                gemini.request_model(model="fixture", messages="hello", client=Mock())
            self.assertEqual(build_accessible_tools(list(network.WEB_TOOLS)), [])
            self.assertTrue(build_accessible_tools(["read_file"]))
            for name in network.WEB_TOOLS:
                self.assertFalse(run_tool(name)["success"])
            for provider in (google_oauth, notion_oauth, github_oauth):
                with self.assertRaises(consent.Unavailable):
                    provider.start(uuid4(), uuid4(), "sample")
                with self.assertRaises(consent.Unavailable):
                    provider.request("GET", "/")
            with self.assertRaises(ValueError):
                llama_cpp.get_client(base_url="https://inference.example/v1")
            with self.assertRaises(ValueError):
                ModelRuntime().start("sample", host="0.0.0.0")
            for transport in (http, client, download, lookup):
                transport.assert_not_called()
        options = network.inference_options("http://127.0.0.1:8080/v1", 2)
        with options["http_client"] as client:
            self.assertFalse(client.follow_redirects)
            self.assertFalse(client.trust_env)


class BoundedCalls(TestCase):
    def test_stop_during_local_inference_does_not_wait_for_provider(self):
        entered, release, cancel = Event(), Event(), Event()

        def slow(**kwargs):
            entered.set()
            release.wait(8)
            return "Late"

        runtime = AgentRuntime()
        with patch.object(llama_cpp, "get_running_models", return_value=["fixture"]), \
             patch.object(runtime, "_get_llama_request_model", return_value=slow), \
             ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(runtime._call_model, [], "", "fixture", False,
                                 deadline=monotonic() + 20, cancel_event=cancel)
            try:
                self.assertTrue(entered.wait(4))
                cancel.set()
                with self.assertRaisesRegex(TimeoutError, "stopped"):
                    future.result(timeout=2)
            finally:
                release.set()

    def test_deadline_and_worker_capacity_with_context(self):
        from threading import BoundedSemaphore

        context = ContextVar("fixture")
        context.set("present")
        self.assertEqual(read_until(context.get, monotonic() + 2, None), "present")
        done, release = Event(), Event()

        def slow():
            release.wait(6)
            done.set()

        slots = BoundedSemaphore(1)
        with patch("app.runtime.bounded.SLOTS", slots):
            try:
                with self.assertRaises(TimeoutError):
                    read_until(slow, monotonic() + 0.3, None)
                with self.assertRaisesRegex(RuntimeError, "busy"):
                    read_until(lambda: None, monotonic() + 1, None)
            finally:
                release.set()
                self.assertTrue(done.wait(2))
                self.assertTrue(slots.acquire(timeout=2))
                slots.release()
