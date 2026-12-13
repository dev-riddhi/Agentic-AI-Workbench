"""Offline API and migration checks. Never start the application scheduler."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
from pathlib import Path
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.features.agent_outputs.model import create_agent_output
from app.features.notifications.manager import NotificationManager
from app.features.user.controller import hash_password
from app.runtime.agent_runtime import AgentRuntime, current_execution_context
from app.runtime.schedule_dispatch import claim, due_occurrences
from app.runtime.schedule_parser import first_run, following_run
from app.tools.file.file_security import get_outputs_dir, get_upload_dir, resolve_output_path
from database import database
from database.models import Agent, AgentAction, AgentTrigger, AIModel, RefreshToken, User
from database.models.agent import ScheduleClaim
from main import app


class TemporaryDatabase(unittest.TestCase):
    def setUp(self):
        # Windows runners can expose TEMP through a short (8.3) path. Approve the
        # canonical fixture directory, just as operators do for local notes.
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve(strict=True)
        self.engine = create_engine(f"sqlite:///{self.root / 'test.db'}")
        self.addCleanup(self.engine.dispose)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        self.enterContext(patch.object(database, "engine", self.engine))
        self.enterContext(patch.object(database, "SessionLocal", self.sessions))
        self.enterContext(patch("app.runtime.agent_runtime.SessionLocal", self.sessions))
        self.enterContext(patch("app.features.notifications.manager.SessionLocal", self.sessions))
        self.enterContext(patch.dict(os.environ, UPLOAD_DIR=str(self.root / "uploads")))
        self.enterContext(patch("app.tools.file.file_security._get_backend_dir", return_value=self.root))


class MigrationTests(TemporaryDatabase):
    def test_upgrade_preserves_rows_without_granting_access(self):
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, "workbench_v1")
            conn.exec_driver_sql(
                "INSERT INTO settings VALUES (?, 'general', ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (uuid4().hex, '{"is_testing":true,"company_name":"Test"}'),
            )
            conn.exec_driver_sql(
                "INSERT INTO users VALUES (?, 'Admin', 'admin@example.com', 'old', CURRENT_TIMESTAMP)",
                (uuid4().hex,),
            )
            conn.exec_driver_sql(
                "INSERT INTO documents VALUES (?, 'Old', 'old.txt', NULL, CURRENT_TIMESTAMP)",
                (uuid4().hex,),
            )
            conn.exec_driver_sql(
                "INSERT INTO refresh_tokens SELECT ?, 'old', id, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 0 FROM users",
                (uuid4().hex,),
            )
        database.init_db()
        database.init_db()
        with self.engine.connect() as conn:
            self.assertEqual(conn.exec_driver_sql("SELECT name, is_admin FROM users").one(), ("Admin", 0))
            self.assertEqual(conn.exec_driver_sql("SELECT name, owner_id FROM documents").one(), ("Old", None))
            self.assertEqual(conn.exec_driver_sql("SELECT revoked FROM refresh_tokens").scalar_one(), 1)
            from database.models.setting import Setting
            settings = conn.scalar(select(Setting.data))
            self.assertEqual(settings, {"is_testing": False, "company_name": "Test"})

    def test_incomplete_schema_rolls_back(self):
        with self.engine.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE users (id TEXT)")
        with self.assertRaisesRegex(RuntimeError, "Unrecognized legacy schema"):
            database.init_db()
        with self.engine.connect() as conn:
            tables = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'").scalars()
            self.assertEqual(list(tables), ["users"])


class WorkspaceFixture(TemporaryDatabase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe(24)
        cls.password_hash = hash_password(cls.password)

    def setUp(self):
        super().setUp()
        database.init_db()
        self.client = TestClient(app, base_url="http://testserver/api/v1/")
        self.addCleanup(self.client.close)
        self.manager = NotificationManager()
        self.enterContext(patch("app.features.notifications.routes.notification_manager", self.manager))
        self.owner, self.peer, self.model_id = uuid4(), uuid4(), uuid4()
        with self.sessions.begin() as db:
            for name, key in (("owner", self.owner), ("peer", self.peer)):
                db.add(User(id=key, name=name, email=f"{name}@example.com",
                            password_hash=self.password_hash, is_admin=name == "owner"))
            db.add(AIModel(id=self.model_id, name="Fixture", repo_id="local",
                           filename="fixture.gguf", file_path="models/fixture.gguf"))
        self.payload = dict(name="Assistant", instructions="Summarize", model_id=str(self.model_id))

    def health(self, version):
        grant, = self.client.get("connections").json()["grants"]
        path = f"connections/{grant['connection_id']}/grants/{grant['agent_id']}/check"
        result = self.client.post(path, json={"version": str(version)})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertIn("no-store", result.headers["cache-control"])
        self.assertEqual(set(result.json()), {"status", "checked_at", "next_run_at", "missing"})
        return result.json()

    def login(self, name):
        result = self.client.post("users/login", json={"email": f"{name}@example.com", "password": self.password})
        self.assertEqual(result.status_code, 200, result.text)
        tokens = result.json()
        self.client.headers["Authorization"] = "Bearer " + tokens["access_token"]
        return tokens["refresh_token"]


class WorkspaceTests(WorkspaceFixture):
    def test_access_and_refresh_are_revoked_together(self):
        token = self.login("peer")
        with self.sessions() as db:
            self.assertNotEqual(db.scalar(select(RefreshToken.token)), token)
        old = {"refresh_token": token}
        rotated = self.client.post("users/refresh", json=old)
        self.assertEqual(rotated.status_code, 200)
        self.assertEqual(self.client.get("users/me").status_code, 401)
        self.assertEqual(self.client.post("users/refresh", json=old).status_code, 401)
        self.client.headers["Authorization"] = "Bearer " + rotated.json()["access_token"]
        self.assertEqual(self.client.get("users/me").status_code, 200)
        new = {"refresh_token": rotated.json()["refresh_token"]}
        self.assertEqual(self.client.post("users/logout", json=new).status_code, 204)
        self.assertEqual(self.client.get("users/me").status_code, 401)
        self.assertEqual(self.client.post("users/refresh", json=new).status_code, 401)

    def test_administrator_grants(self):
        for path in ("users/", "agents", "models", "documents/", "notifications", "outputs/", "runtime/status"):
            self.assertEqual(self.client.get(path).status_code, 401, path)
        self.login("peer")
        for path in ("users/", "settings", "models/runtime/logs", "runtime/models/logs"):
            self.assertEqual(self.client.get(path).status_code, 403, path)
        for path in ("runtime/agents/scheduler/stop", "runtime/models/stop", "models/runtime/stop"):
            self.assertEqual(self.client.post(path).status_code, 403, path)
        self.assertEqual(self.client.get("models").status_code, 200)
        self.login("owner")
        self.assertTrue(self.client.get("users/me").json()["is_admin"])
        with self.sessions.begin() as db:
            db.add(User(name="Legacy", email="operator@local", password_hash=""))
        self.assertEqual(self.client.get("users/").status_code, 200)
        self.assertEqual(self.client.patch("settings/is_testing", json={"is_testing": "true"}).status_code, 422)

    def test_provider_requires_explicit_administrator_choice(self):
        from app.features.settings.model import get_is_testing

        self.login("owner")
        self.assertEqual(self.client.patch("settings", json={"is_testing": "false"}).status_code, 422)
        for enabled in (True, False):
            result = self.client.patch("settings", json={"is_testing": enabled})
            self.assertEqual(result.status_code, 200, result.text)
            with self.sessions() as db:
                self.assertIs(get_is_testing(db), enabled)
            self.assertIs(self.client.get("settings").json()["data"]["is_testing"], enabled)

    def test_local_model_selection_never_substitutes_another_model(self):
        runtime = AgentRuntime()
        with patch("app.llm.llama_cpp.get_running_models", return_value=["other.gguf"]), \
             patch.object(runtime, "_get_llama_request_model") as send:
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                runtime._call_model(messages=[], system_prompt="", model_name="Target",
                                    model_filename="target.gguf", is_testing=False)
            send.assert_not_called()

    def test_private_resources_and_bindings(self):
        self.login("owner")
        doc = self.client.post("documents/", files={"file": ("note.txt", b"notes", "text/plain")})
        self.assertEqual(doc.status_code, 201, doc.text)
        self.assertEqual(doc.json()["status"], "stored")
        self.assertEqual(doc.json()["size_bytes"], 5)
        document = doc.json()["id"]
        payload = dict(self.payload, document_ids=[document])
        response = self.client.post("agents", json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["documents"][0]["id"], document)
        agent = response.json()["id"]
        with self.sessions() as db:
            output = create_agent_output(db, title="Memo", agent_id=UUID(agent))
            output_id = str(output.id)
        self.assertEqual(self.client.get(f"outputs/{output_id}").status_code, 200)
        self.login("peer")
        for path in ("agents", "documents/", "outputs/"):
            self.assertEqual(self.client.get(path).json(), [], path)
        for path in (f"agents/{agent}", f"agents/{agent}/actions", f"agents/{agent}/documents",
                     f"documents/{document}/download", f"outputs/{output_id}/preview"):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        for path in (f"agents/{agent}/run/stream", f"runtime/agents/{agent}/stop"):
            self.assertEqual(self.client.post(path, json={}).status_code, 404, path)
        self.assertEqual(self.client.post("agents", json=payload).status_code, 404)
        self.assertEqual(self.client.delete(f"documents/{document}").status_code, 404)
        self.assertEqual(self.client.delete(f"outputs/{output_id}").status_code, 404)

    def test_account_scoped_tool_directories(self):
        token = current_execution_context.set({"owner_id": self.owner})
        try:
            self.assertEqual(get_upload_dir().name, str(self.owner))
            self.assertEqual(get_outputs_dir().name, str(self.owner))
            with self.assertRaises(PermissionError):
                resolve_output_path(self.root / "outputs" / str(self.peer) / "file.txt")
        finally:
            current_execution_context.reset(token)

    def test_notification_history_and_live_subscriptions(self):
        owner_queue = self.manager.subscribe(owner_id=self.owner)
        peer_queue = self.manager.subscribe(owner_id=self.peer)
        self.login("owner")
        item = self.client.post("notifications", json={"message": "Hello"}).json()
        self.assertEqual(owner_queue.get_nowait()["id"], item["id"])
        self.assertTrue(peer_queue.empty())
        self.login("peer")
        self.assertEqual(self.client.get("notifications").json(), [])
        self.assertFalse(self.client.patch("notifications/" + item["id"] + "/read").json()["success"])
        self.client.delete("notifications")
        self.assertFalse(self.manager.get_recent(owner_id=self.owner)[0]["read"])

    def test_schedule_validation_and_editing(self):
        self.login("peer")
        for schedule in ("Every 0 days at 10:00", "Every 1 day at 24:00", "Once on 2020-04-01 at 10:00"):
            result = self.client.post("agents", json=dict(self.payload, trigger="schedule", schedule=schedule))
            self.assertEqual(result.status_code, 422, result.text)
        result = self.client.post("agents", json=dict(self.payload, trigger="schedule", schedule="Every 2 days at 10:30"))
        agent = result.json()
        self.assertTrue(agent["next_run_at"].endswith("10:30:00Z"))
        path = "agents/" + agent["id"]
        self.assertEqual(self.client.patch(path, json={"name": "Edited"}).json()["next_run_at"], agent["next_run_at"])
        self.assertIsNone(self.client.patch(path, json={"trigger": "manual"}).json()["next_run_at"])

    def add_due(self, now, once=False):
        key = uuid4()
        with self.sessions.begin() as db:
            db.add(Agent(id=key, owner_id=self.owner, name="Due", instructions="Test", model_id=self.model_id,
                         trigger=AgentTrigger.ONETIME if once else AgentTrigger.SCHEDULE,
                         schedule="Once on 2025-01-01 at 09:00" if once else "Every 2 hours at 09:00",
                         next_run_at=now))
        return key

    def test_competing_workers_claim_once_across_sessions(self):
        due = datetime(2025, 1, 1, 9)
        now = due + timedelta(hours=7)
        key = self.add_due(due)
        with self.sessions.begin() as db:
            db.add_all([Agent(owner_id=self.owner, name="Other", instructions="Test", model_id=self.model_id)
                        for _ in range(105)])
        with self.sessions() as db:
            item, = due_occurrences(db, now)
        barrier = threading.Barrier(2)

        def attempt(_):
            with self.sessions.begin() as db:
                barrier.wait(timeout=5)
                return claim(db, item, now, uuid4())

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(attempt, range(2)), [True, False])
        with self.sessions() as db:
            self.assertEqual(db.get(Agent, key).next_run_at, due + timedelta(hours=8))
            self.assertEqual(due_occurrences(db, now), [])

    def test_one_time_dispatch_survives_runtime_restart(self):
        due = datetime(2025, 1, 1, 9)
        key = self.add_due(due, once=True)
        with self.sessions() as db:
            item, = due_occurrences(db, due)
        with patch.object(AgentRuntime, "_execute_agent", return_value={"success": True}) as execute:
            AgentRuntime().execute_agent(key, occurrence=item)
            AgentRuntime().execute_agent(key, occurrence=item)
            execute.assert_called_once()
        with self.sessions() as db:
            self.assertIsNone(db.get(Agent, key).next_run_at)
            self.assertEqual(db.get(ScheduleClaim, (key, due)).execution_id, execute.call_args.args[0])

    def test_busy_run_and_cancellation_match_execution(self):
        runtime = AgentRuntime()
        key = uuid4()

        def worker(execution_id, agent_id, *args):
            self.assertEqual(runtime.get_agent_thread_status(key)["execution_id"], str(execution_id))
            self.assertEqual(runtime.execute_agent(key)["status"], "busy")
            self.assertIsNone(runtime.stop_agent_execution(key, uuid4()))
            self.assertFalse(args[-1].is_set())
            self.assertEqual(runtime.stop_agent_execution(key, execution_id), execution_id)
            self.assertTrue(args[-1].is_set())
            return {}

        with patch.object(runtime, "_execute_agent", side_effect=worker):
            runtime.execute_agent(key)
        self.assertFalse(runtime.is_agent_executing(key))
        self.assertEqual(runtime.get_agent_thread_status(key)["status"], "idle")

    def test_stale_poll_cannot_dispatch_after_manual_override(self):
        due = datetime(2025, 1, 1, 9)
        key = self.add_due(due)
        with self.sessions.begin() as db:
            item, = due_occurrences(db, due)
            agent = db.get(Agent, key)
            agent.trigger = AgentTrigger.MANUAL
            agent.next_run_at = None
        with self.sessions.begin() as db:
            self.assertFalse(claim(db, item, due, uuid4()))
            self.assertIsNone(db.scalar(select(ScheduleClaim)))

    def test_catalog_is_independent_of_runtime_installation(self):
        self.login("peer")
        with patch("app.features.ai_model.controller.Path.is_file", return_value=False):
            response = self.client.get("models/status")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["installed"])
        self.assertEqual(response.json()["models"][0]["id"], str(self.model_id))

    def test_dashboard_and_run_links_are_owner_scoped(self):
        key = self.add_due(datetime(2030, 1, 1, 9))
        action = uuid4()
        with self.sessions.begin() as db:
            db.add(AgentAction(id=action, agent_id=key, final_output="Private text", tool_calls_count=1,
                               tool_calls='[{"name":"read_file","arguments":{"path":"private"}}]'))
            db.add(AgentAction(agent_id=key, final_output="Old", created_at=datetime(2020, 1, 1)))
            db.add(Agent(id=uuid4(), name="Other", owner_id=self.owner, model_id=self.model_id, instructions="Test"))
        with self.sessions() as db:
            create_agent_output(db, title="Result", agent_id=key, action_id=action)
        self.login("owner")
        url = f"agents/{key}/actions/{action}"
        result = self.client.get("agents/dashboard?search=due&group=scheduled")
        self.assertEqual(result.status_code, 200, result.text)
        data = result.json()
        self.assertEqual((data["total"], data["matched"], data["scheduled"]), (2, 1, 1))
        self.assertEqual(len(data["days"]), 7)
        self.assertEqual(sum(day["runs"] for day in data["days"]), 1)
        self.assertEqual(data["agents"][0]["last_run"]["id"], str(action))
        self.assertNotIn("Private text", result.text)
        self.assertEqual(self.client.get("agents/dashboard?search=%25").json()["matched"], 0)
        self.assertEqual(len(self.client.get("agents/dashboard?skip=1&limit=1").json()["agents"]), 1)
        detail = self.client.get(url).json()
        self.assertEqual(detail["tools"], ["read_file"])
        self.assertEqual(detail["outputs"][0]["title"], "Result")
        self.assertEqual(self.client.get("runtime/status").json()["provider"], "llama.cpp")
        self.login("peer")
        self.assertEqual(self.client.get(url).status_code, 404)
        other = self.client.get("agents/dashboard").json()
        self.assertEqual(other["total"], 0)
        self.assertEqual(other["recent"], [])
        self.assertEqual(sum(day["runs"] for day in other["days"]), 0)

    def test_clock_rules(self):
        now = datetime(2024, 1, 31, 9)
        self.assertEqual(first_run("schedule", "Every 2 weeks at 08:00", now), datetime(2024, 2, 1, 8))
        self.assertEqual(following_run("Every 1 month at 09:00", now, now), datetime(2024, 2, 29, 9))
        with self.assertRaises(ValueError):
            first_run("onetime", "Once on 2024-01-30 at 10:00", now)
