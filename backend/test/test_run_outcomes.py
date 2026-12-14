"""Exercise the real agent loop with an isolated store and no external services."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from app.features.agents import controller
from app.features.agents.schemas import AgentRunRequest
from app.runtime.agent_runtime import AgentRuntime
from database.models import Agent, AgentAction, AgentOutput, Runtime
from database.models.base import Base


class RunOutcomes(unittest.TestCase):
    def setUp(self):
        engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(bind=engine, autoflush=False)
        self.agent_id = uuid4()
        self.owner = uuid4()
        with self.sessions.begin() as db:
            db.add(Agent(
                id=self.agent_id, owner_id=self.owner, model_id=uuid4(),
                name="Test", instructions="Summarize", max_tool_calls=1,
            ))

        self.runtime = AgentRuntime()
        self.events = []
        self.enterContext(patch("app.runtime.agent_runtime.SessionLocal", self.sessions))
        self.enterContext(patch.object(controller, "agent_runtime", self.runtime))
        self.enterContext(patch("app.features.settings.model.get_is_testing", return_value=True))
        self.enterContext(patch("database.database.SessionLocal", self.sessions))
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.outputs = root / "outputs"
        self.uploads = root / "uploads" / str(self.owner)
        self.outputs.mkdir()
        self.uploads.mkdir(parents=True)
        self.enterContext(patch("app.tools.file.file_security._get_backend_dir", return_value=root))
        self.enterContext(patch.dict("os.environ", UPLOAD_DIR=str(root / "uploads")))

    def execute(self, caller, **kwargs):
        return self.runtime.execute_agent(
            self.agent_id, custom_model_caller=caller, print_to_terminal=False,
            event_callback=self.events.append, **kwargs,
        )

    def assert_outcome(self, status, execution_id):
        with self.sessions() as db:
            action = db.scalars(select(AgentAction)).one()
            self.assertEqual((action.status, action.execution_id), (status, execution_id))
            self.assertIsNone(db.scalar(select(Runtime)))
        terminal = [e for e in self.events if e["type"] in ("error", "completed")]
        self.assertEqual(len(terminal), 1)
        self.assertEqual(terminal[0]["type"], "completed" if status == "completed" else "error")
        self.assertEqual(terminal[0]["status"], status)
        self.assertEqual(terminal[0]["execution_id"], execution_id)
        self.assertEqual(self.events[0]["execution_id"], execution_id)
        if status != "completed":
            self.assertFalse(any(p.is_file() for p in self.outputs.rglob("*")))

    def test_empty_owner_list_remains_empty(self):
        with self.sessions() as db:
            self.assertEqual(controller.get_agents_controller(db, owner_id=uuid4()), [])

    def test_reading_an_agent_preserves_activity_from_other_workers(self):
        with self.sessions.begin() as db:
            db.add(Runtime(agent_id=self.agent_id, status="running"))
        with self.sessions() as db:
            controller.get_agent_controller(db, self.agent_id)
            self.assertIsNotNone(db.scalar(select(Runtime)))

    def test_manual_run_with_scheduler_paused(self):
        result = self.execute(Mock(return_value="FINAL ANSWER: OK"))
        self.assertTrue(result["success"])
        self.assertEqual(result["response"], "OK")
        self.assert_outcome("completed", result["execution_id"])

    def test_real_tool_output_is_registered_once(self):
        with self.sessions.begin() as db:
            agent = db.get(Agent, self.agent_id)
            agent.tools = ["create_file"]
            agent.max_tool_calls = 2
        result = self.execute(Mock(side_effect=[
            '{"tool":"create_file","arguments":{"file_path":"memo.md","content":"hello"}}',
            "Done",
        ]))
        self.assert_outcome("completed", result["execution_id"])
        with self.sessions() as db:
            output = db.scalars(select(AgentOutput)).one()
            self.assertEqual(output.execution_id, result["execution_id"])
            self.assertEqual(Path(output.file_path).read_text(), "hello")
            self.assertEqual(str(output.id), result["outputs"][0]["id"])

    def test_document_writers_preserve_output_subfolders(self):
        from app.tools.file.create_file import create_file

        for suffix in ("csv", "xlsx", "docx", "pptx", "pdf", "md"):
            with self.subTest(suffix=suffix):
                filename = f"reports/memo.{suffix}"
                result = create_file(filename, content="Summary")
                self.assertTrue(result["success"], result)
                self.assertEqual(Path(result["file_path"]), self.outputs / filename)
                self.assertFalse(create_file(filename, content="Other", overwrite=False)["success"])

    def test_uploads_stay_separate_from_deliverables(self):
        from app.tools.file.file_security import resolve_output_path
        from app.tools.file.read_file import read_file

        source = self.uploads / "note.md"
        source.write_text("source")
        self.assertTrue(read_file(str(source))["success"])
        with self.assertRaises(PermissionError):
            resolve_output_path(source)
        with self.sessions.begin() as db:
            agent = db.get(Agent, self.agent_id)
            agent.tools = ["read_file"]
            agent.max_tool_calls = 2
        result = self.execute(Mock(side_effect=[
            '{"tool":"read_file","arguments":{"file_path":"note.md"}}',
            "Summary",
        ]))
        self.assertTrue(result["tool_calls"][0]["result"]["success"])
        with self.sessions() as db:
            output = db.scalars(select(AgentOutput)).one()
            self.assertEqual(Path(output.file_path).parent, self.outputs / str(self.owner) / "runs" / result["execution_id"])
            self.assertEqual(read_file(output.file_path)["content"].strip(), "Summary")

    def test_files_outside_workspace_are_unavailable(self):
        from app.tools.file.file_security import resolve_output_path
        from app.tools.file.read_file import read_file

        other = self.outputs.parent / "other.md"
        other.write_text("other")
        self.assertFalse(read_file(str(other))["success"])
        with self.assertRaises(PermissionError):
            resolve_output_path(other)

    def test_model_failure_has_one_terminal_event_and_no_deliverable(self):
        with self.assertLogs("app.runtime.agent_runtime", level="ERROR"):
            result = self.execute(Mock(side_effect=RuntimeError("provider unavailable")))
        self.assertFalse(result["success"])
        self.assert_outcome("failed", result["execution_id"])

    def test_empty_model_response_is_failure(self):
        result = self.execute(Mock(return_value="  "))
        self.assert_outcome("failed", result["execution_id"])

    def test_cancel_during_inference_prevents_tool_dispatch(self):
        cancelled = threading.Event()

        def cancel(**kwargs):
            cancelled.set()
            return '{"tool":"read_file"}'

        result = self.execute(cancel, cancel_event=cancelled)
        self.assertEqual(result["tool_call_count"], 0)
        self.assert_outcome("cancelled", result["execution_id"])

    def test_deadline_during_inference(self):
        with patch("app.runtime.agent_runtime.time") as clock:
            clock.time.return_value = 0
            clock.monotonic.side_effect = [0, 1, 601, 602]
            result = self.execute(Mock(return_value="Late answer"))
        self.assert_outcome("timed_out", result["execution_id"])

    def test_tool_budget_is_not_success(self):
        result = self.execute(Mock(return_value='{"tool":"unknown","arguments":{}}'))
        self.assertEqual(result["tool_call_count"], 1)
        self.assert_outcome("tool_limit", result["execution_id"])

    def test_sync_controller_uses_recorded_id_and_status(self):
        with self.sessions() as db, patch.object(self.runtime, "_call_model", return_value=""):
            response = controller.run_agent_controller(db, self.agent_id, AgentRunRequest())
            action = db.scalars(select(AgentAction)).one()
            self.assertEqual(str(response.execution_id), action.execution_id)
            self.assertEqual(response.status, "failed")

    def test_stream_failure_finishes_once(self):
        with self.sessions() as db, patch.object(self.runtime, "_call_model", return_value=""):
            frames = list(controller.run_agent_stream_controller(db, self.agent_id, AgentRunRequest()))
        self.assertEqual(frames[-1], "data: [DONE]\n\n")
        self.events = [json.loads(f[6:]) for f in frames[:-1] if f.startswith("data:")]
        self.assert_outcome("failed", self.events[0]["execution_id"])

    def test_agent_provider_selection_survives_settings_change(self):
        with patch("app.features.settings.model.get_is_testing", side_effect=[True, False]) as setting, \
             patch("app.llm.gemini.request_model", return_value="OK") as gemini, \
             patch("app.llm.llama_cpp.get_running_models") as local:
            result = self.execute(None)
        self.assertTrue(result["success"])
        setting.assert_called_once()
        gemini.assert_called_once()
        local.assert_not_called()


class SchedulerLifecycle(unittest.IsolatedAsyncioTestCase):
    async def test_start_after_init_and_stop_on_shutdown(self):
        self.assertFalse(main.agent_runtime.is_alive())
        runtime = AgentRuntime()
        initialized = threading.Event()
        tick = threading.Event()
        with patch.object(main, "agent_runtime", runtime), \
             patch.object(main, "runtime_owner"), \
             patch.object(main, "recover_on_startup"), patch.object(main, "recover_chat_turns"), \
             patch.object(main, "init_db", side_effect=initialized.set), \
             patch.object(runtime, "check_triggers", side_effect=tick.set):
            self.assertFalse(main.agent_runtime.is_alive())
            async with main.lifespan(main.app):
                self.assertTrue(initialized.is_set())
                self.assertTrue(tick.wait(timeout=2))
                worker = runtime.runtime_thread
                runtime.start()
                self.assertIs(worker, runtime.runtime_thread)
            self.assertFalse(worker.is_alive())
