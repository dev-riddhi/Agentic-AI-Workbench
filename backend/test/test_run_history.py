"""Exercise real migrations, provider routing, terminal events and output transactions offline."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import event, inspect

from app.llm import gemini, llama_cpp
from app.runtime.agent_runtime import AgentRuntime, current_execution_context
from app.runtime.schedule_dispatch import due_occurrences
from database import database
from database.models import Agent, AgentAction, AgentOutput, AgentTrigger, AIModel
from test.test_access_and_schedule import TemporaryDatabase, WorkspaceFixture


class HistoryMigration(TemporaryDatabase):
    def test_old_answer_survives_upgrade_downgrade_and_reopen(self):
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, "combined_briefing")
            conn.exec_driver_sql(
                "INSERT INTO agent_actions (id, final_output, status, tool_calls_count, created_at) "
                "VALUES (?, 'Previous answer', 'completed', 0, CURRENT_TIMESTAMP)", (uuid4().hex,),
            )
        database.init_db()
        with self.engine.begin() as conn:
            self.assertIsNone(conn.exec_driver_sql("SELECT run_context FROM agent_actions").scalar_one())
            config.attributes["connection"] = conn
            command.downgrade(config, "combined_briefing")
            self.assertNotIn("run_context", {col["name"] for col in inspect(conn).get_columns("agent_actions")})
        database.init_db()
        with self.sessions() as db:
            action = db.query(AgentAction).one()
            self.assertEqual(action.final_output, "Previous answer")
            self.assertIsNone(action.run_context)


class RunHistory(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.agent = UUID(self.client.post("agents", json=self.payload).json()["id"])
        self.path = f"agents/{self.agent}"
        self.runtime = AgentRuntime()
        self.events = []
        self.enterContext(patch.object(llama_cpp, "get_running_models", return_value=["fixture.gguf"]))
        self.local = Mock(return_value=SimpleNamespace(text="FINAL ANSWER: Keep this answer", model="served-model"))
        self.enterContext(patch.object(AgentRuntime, "_get_llama_request_model", return_value=self.local))

    def execute(self, **kwargs):
        return self.runtime.execute_agent(self.agent, print_to_terminal=False,
                                          event_callback=self.events.append, **kwargs)

    def detail(self):
        action, = self.client.get(self.path + "/actions").json()
        return self.client.get(self.path + "/actions/" + action["id"]).json()

    def test_manual_execution_of_scheduled_agent_keeps_original_context(self):
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).trigger = AgentTrigger.SCHEDULE
        result = self.client.post(self.path + "/run", json={"prompt": "Test"}).json()
        ctx = result["run_context"]
        self.assertEqual(self.local.call_args.kwargs["model"], "fixture.gguf")
        self.assertEqual(ctx, dict(provider="llama.cpp", requested_model="Fixture", models=["served-model"],
                                   trigger="manual", scheduled_for=None, execution_status="completed",
                                   instruction_revision=sha256(b"Summarize").hexdigest()))
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).instructions = "Replace"
            db.get(AIModel, self.model_id).name = "Other"
        with patch("app.features.settings.model.get_is_testing", return_value=True):
            detail = self.detail()
            self.assertEqual(detail["run_context"], ctx)
            for path in [self.path + "/actions", "agents/actions/latest"]:
                self.assertEqual(self.client.get(path).json()[0]["run_context"], ctx)
        self.login("peer")
        self.assertEqual(self.client.get(self.path + "/actions/" + detail["id"]).status_code, 404)
        self.assertEqual(self.client.get("agents/actions/latest").json(), [])

    def test_actual_gemini_fallback_and_model_change_between_turns(self):
        client = Mock()
        client.models.generate_content.side_effect = [
            gemini.errors.APIError(429, {"message": "RESOURCE_EXHAUSTED"}),
            SimpleNamespace(text='{"tool":"unknown","arguments":{}}'),
            SimpleNamespace(text="FINAL ANSWER: OK", model_version="preferred-v2"),
        ]
        with patch("app.features.settings.model.get_is_testing", return_value=True), \
             patch.object(gemini, "HARDCODED_MODEL", "preferred"), \
             patch.object(gemini, "FREE_TIER_FALLBACKS", ["alternate"]), \
             patch.object(gemini, "get_client", return_value=client):
            result = self.execute()
        self.assertTrue(result["success"], result)
        self.assertEqual(self.detail()["run_context"], result["run_context"])
        self.assertEqual(result["run_context"]["models"], ["alternate", "preferred-v2"])
        self.assertEqual(result["run_context"]["provider"], "gemini")
        self.local.assert_not_called()

    def test_trigger_and_due_instant_come_from_claim(self):
        for day, trigger, schedule in [(1, AgentTrigger.ONETIME, "Once on 2025-01-01 at 09:00"),
                                       (2, AgentTrigger.SCHEDULE, "Every 1 day at 09:00")]:
            due = datetime(2025, 1, day, 9)
            with self.sessions.begin() as db:
                agent = db.get(Agent, self.agent)
                agent.trigger, agent.schedule, agent.next_run_at = trigger, schedule, due
                db.flush()
                occurrence, = due_occurrences(db, due)
            self.local.return_value = "OK"
            result = self.execute(occurrence=occurrence)
            ctx = result["run_context"]
            self.assertEqual(ctx["trigger"], trigger.value)
            self.assertEqual(ctx["scheduled_for"], due.isoformat() + "Z")
            self.assertEqual(ctx["models"], ["fixture.gguf"])
            with self.sessions() as db:
                action = db.query(AgentAction).filter_by(execution_id=result["execution_id"]).one()
                self.assertEqual(action.run_context, ctx)

    def test_runtime_start_exposes_save_warning_and_answer(self):
        with patch("app.tools.file.create_file.create_file", side_effect=OSError("private path")):
            response = self.client.post("runtime/" + self.path + "/start")
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertFalse(result["success"])
        self.assertEqual(result["message"], result["error"])
        self.assertEqual(result["status"], "output_failed")
        self.assertEqual(result["response"], "Keep this answer")
        self.assertNotIn("private", response.text)

    def test_failed_file_tool_cannot_report_a_successful_run(self):
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = ["create_file"]
        self.local.side_effect = [
            '{"tool":"create_file","arguments":{"file_path":"report.md","content":"hello"}}',
            "FINAL ANSWER: Done",
        ]
        with patch("app.runtime.agent_runtime.run_tool", return_value={"success": False}):
            result = self.execute()
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "output_failed")
        detail = self.detail()
        self.assertEqual(detail["run_context"]["execution_status"], "completed")
        self.assertEqual(detail["steps"][0]["status"], "failed")
        self.assertGreaterEqual(detail["steps"][0]["duration_ms"], 0)

    def test_cancelled_and_failed_runs_do_not_claim_a_model_response(self):
        stop = Event()
        stop.set()
        result = self.execute(cancel_event=stop)
        self.assertEqual(result["run_context"]["models"], [])
        self.assertEqual(result["run_context"]["execution_status"], "cancelled")
        self.local.assert_not_called()
        self.local.side_effect = RuntimeError("Unavailable")
        failed = self.execute()
        self.assertEqual(failed["run_context"]["models"], [])
        self.assertEqual(failed["run_context"]["execution_status"], "failed")
        self.assertEqual(self.events[-1]["run_context"], failed["run_context"])

    def test_file_writer_error_keeps_answer_and_reports_failure_in_stream(self):
        with patch("app.tools.file.create_file.create_file", return_value={"success": False, "error": "private"}):
            response = self.client.post(self.path + "/run/stream", json={})
        events = [json.loads(line[6:]) for line in response.text.splitlines()
                  if line.startswith("data: {")]
        last, = [ev for ev in events if ev["type"] in ("completed", "error")]
        self.assertEqual((last["type"], last["status"]), ("error", "output_failed"))
        self.assertEqual(last["response"], "Keep this answer")
        self.assertNotIn("private", last["error"])
        detail = self.detail()
        self.assertEqual(detail["status"], "output_failed")
        self.assertEqual(detail["run_context"]["execution_status"], "completed")
        self.assertEqual(detail["outputs"], [])

    def test_output_insert_error_keeps_history_without_phantom_links(self):
        def fail(*args):
            raise RuntimeError("private database details")

        event.listen(AgentOutput, "before_insert", fail)
        self.addCleanup(event.remove, AgentOutput, "before_insert", fail)
        result = self.client.post(self.path + "/run", json={}).json()
        self.assertEqual(result["status"], "output_failed")
        self.assertNotIn("private", result["error"])
        self.assertEqual(self.detail()["outputs"], [])

    def test_commit_failure_rolls_back_output_rows_and_preserves_live_answer(self):
        def fail(session):
            if session.info.get("saving_history") and not session.in_nested_transaction():
                raise RuntimeError("private database details")

        def mark(session, context, instances):
            if any(isinstance(item, AgentAction) for item in session.new):
                session.info["saving_history"] = True

        for name, callback in [("before_flush", mark), ("before_commit", fail)]:
            event.listen(self.sessions, name, callback)
            self.addCleanup(event.remove, self.sessions, name, callback)
        result = self.execute()
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "history_failed")
        self.assertEqual(result["response"], "Keep this answer")
        self.assertEqual(self.events[-1]["outputs"], [])
        self.assertEqual(self.events[-1]["type"], "error")
        self.assertNotIn("private", result["error"])
        self.assertIsNone(current_execution_context.get())
        with self.sessions() as db:
            self.assertEqual(db.query(AgentOutput).count(), 0)
            self.assertEqual(db.query(AgentAction).count(), 0)
