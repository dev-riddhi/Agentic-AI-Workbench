"""Recovery uses disposable SQLite databases, simulated providers and one short-lived worker."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys
from threading import Event
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import event, select

from app.runtime.agent_runtime import AgentRuntime
from app.runtime.recovery import reconcile, recover_on_startup, runtime_owner
from app.runtime.run_history import RunContext, save_run
from app.runtime.schedule_dispatch import claim, due_occurrences
from database import database
from database.models import Agent, AgentAction, AgentTrigger, Runtime
from database.models.agent import ScheduleClaim
from test.test_access_and_schedule import TemporaryDatabase, WorkspaceFixture


class RecoveryMigration(TemporaryDatabase):
    def test_downgrade_protects_unreviewed_runs(self):
        database.init_db()
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with self.sessions.begin() as db:
            db.add(AgentAction(status="interrupted", final_output="Check effects"))
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            with self.assertRaisesRegex(RuntimeError, "outstanding"):
                command.downgrade(config, "run_history")
            conn.exec_driver_sql("UPDATE agent_actions SET reviewed_at = CURRENT_TIMESTAMP")
            command.downgrade(config, "run_history")
        database.init_db()
        with self.sessions() as db:
            self.assertEqual(db.query(AgentAction).one().final_output, "Check effects")


class Recovery(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.key = UUID(self.client.post("agents", json=self.payload).json()["id"])
        self.path = f"agents/{self.key}"
        self.runtime = AgentRuntime()
        self.due = datetime(2025, 1, 1, 9)
        self.model = Mock(return_value="FINAL ANSWER: OK")

    def schedule(self, key):
        with self.sessions.begin() as db:
            agent = db.get(Agent, key)
            agent.trigger = AgentTrigger.SCHEDULE
            agent.schedule = "Every 1 day at 09:00"
            agent.next_run_at = self.due
            db.flush()
            return next(item for item in due_occurrences(db, self.due) if item.agent_id == key)

    def dashboard(self):
        response = self.client.get("agents/dashboard")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_process_exit_leaves_one_review_and_releases_runtime_lock(self):
        self.schedule(self.key)
        # Exit during the first model call, bypassing all Python cleanup in the child.
        script = """
import os, sys
sys.path.insert(0, sys.argv[1])
from datetime import datetime
from database import database
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
database.engine = create_engine('sqlite:///test.db')
database.SessionLocal = sessionmaker(database.engine, autoflush=False)
from app.runtime.agent_runtime import AgentRuntime
from app.runtime.schedule_dispatch import due_occurrences
from app.runtime.recovery import runtime_owner
with runtime_owner():
    with database.SessionLocal() as db:
        occurrence, = due_occurrences(db, datetime(2025, 1, 1, 9))
    AgentRuntime().execute_agent(occurrence.agent_id, occurrence=occurrence,
        print_to_terminal=False, custom_model_caller=lambda **kwargs: os._exit(17))
"""
        process = subprocess.run([sys.executable, "-c", script, str(Path(__file__).resolve().parents[1])],
                                 cwd=self.root, capture_output=True, timeout=60)
        self.assertEqual(process.returncode, 17, process.stderr[-1000:])
        with runtime_owner():
            with self.assertRaisesRegex(RuntimeError, "one API"):
                with runtime_owner():
                    self.fail("A second API acquired the same database")
            recover_on_startup()
            recover_on_startup()
        with self.sessions() as db:
            claim_row = db.scalars(select(ScheduleClaim)).one()
            action = db.scalars(select(AgentAction)).one()
            self.assertEqual(action.execution_id, str(claim_row.execution_id))
            self.assertEqual(action.run_context["trigger"], "schedule")
            self.assertEqual(action.run_context["execution_status"], "interrupted")
            self.assertEqual(action.run_context["models"], [])
            self.assertIsNone(db.scalar(select(Runtime)))
        self.assertEqual(self.dashboard()["review_count"], 1)

    def test_claim_gap_holds_all_entry_points_until_owner_review(self):
        item = self.schedule(self.key)
        with self.sessions.begin() as db:
            self.assertTrue(claim(db, item, self.due, uuid4()))
            following, = due_occurrences(db, self.due + timedelta(days=2))
        recover_on_startup()
        overview = self.dashboard()
        run, = overview["review"]
        self.assertEqual(overview["running"], 0)
        self.assertEqual(run["status"], "interrupted")
        url = self.path + "/actions/" + run["id"] + "/review"
        self.assertEqual(self.client.post(self.path + "/run", json={}).status_code, 409)
        self.assertEqual(self.client.post("runtime/" + self.path + "/start").status_code, 409)
        stream = self.client.post(self.path + "/run/stream", json={})
        self.assertIn("review_required", stream.text)
        with self.sessions.begin() as db:
            self.assertFalse(due_occurrences(db, self.due + timedelta(days=2)))
            self.assertFalse(claim(db, following, self.due + timedelta(days=2), uuid4()))
        self.login("peer")
        self.assertEqual(self.dashboard()["review"], [])
        self.assertEqual(self.client.post(url, json=dict(acknowledge=True)).status_code, 404)
        self.login("owner")
        for bad in [False, "true", 1]:
            self.assertEqual(self.client.post(url, json=dict(acknowledge=bad)).status_code, 422)
        self.assertIsNotNone(self.client.post(url, json=dict(acknowledge=True)).json()["reviewed_at"])
        self.assertEqual(self.client.post(url, json=dict(acknowledge=True)).status_code, 409)
        recover_on_startup()
        self.assertEqual(self.dashboard()["review_count"], 0)
        with self.sessions() as db:
            self.assertEqual(due_occurrences(db, self.due + timedelta(days=2)), [following])
            self.assertEqual(db.query(ScheduleClaim).count(), 1)
        result = self.runtime.execute_agent(self.key, occurrence=item, custom_model_caller=self.model)
        self.assertEqual(result["status"], "skipped")
        self.model.assert_not_called()
        result = self.runtime.execute_agent(self.key, occurrence=following, custom_model_caller=self.model)
        self.assertTrue(result["success"])
        self.model.assert_called_once()

    def test_review_is_per_execution_and_completed_claim_is_untouched(self):
        completed = uuid4()
        with self.sessions.begin() as db:
            db.add(AgentAction(agent_id=self.key, execution_id=str(completed), final_output="OK"))
            for day, execution in enumerate([completed, uuid4(), uuid4()]):
                db.add(ScheduleClaim(agent_id=self.key, scheduled_for=self.due + timedelta(days=day),
                                     execution_id=execution))
            db.add(Runtime(agent_id=self.key))  # Old builds used unrelated runtime IDs.
            db.add(ScheduleClaim(agent_id=uuid4(), scheduled_for=self.due, execution_id=uuid4()))
        recover_on_startup()
        recover_on_startup()
        first, second = self.dashboard()["review"]
        url = self.path + "/actions/" + first["id"] + "/review"
        self.client.post(url, json=dict(acknowledge=True)).raise_for_status()
        self.assertEqual(self.dashboard()["review"], [second])
        self.assertEqual(self.runtime.execute_agent(self.key)["status"], "review_required")
        with self.sessions() as db:
            self.assertEqual(db.query(AgentAction).count(), 3)

    def test_manual_marker_and_legacy_row_without_claim(self):
        other = UUID(self.client.post("agents", json=self.payload).json()["id"])
        execution = uuid4()
        context = RunContext.capture("llama.cpp", "Fixture", "Summarize", None)
        with self.sessions.begin() as db:
            db.add(Runtime(id=execution, agent_id=self.key, configuration=context.model_dump_json()))
            db.add(Runtime(agent_id=other))
        with self.sessions.begin() as db:
            self.assertEqual(reconcile(db, execution), 1)
            self.assertEqual(db.query(Runtime).one().agent_id, other)
        recover_on_startup()
        with self.sessions() as db:
            manual = db.query(AgentAction).filter_by(agent_id=self.key).one()
            self.assertEqual(manual.run_context["trigger"], "manual")
            self.assertEqual(manual.execution_id, str(execution))
            self.assertIsNone(db.query(AgentAction).filter_by(agent_id=other).one().execution_id)

    def test_shared_limit_rejects_manual_and_defers_scheduled_work(self):
        runtime = self.runtime
        runtime.capacity = 1
        other = UUID(self.client.post("agents", json=self.payload).json()["id"])
        item = self.schedule(other)
        started, release = Event(), Event()

        def block(**kwargs):
            started.set()
            release.wait(15)
            return "OK"

        with patch("app.features.agents.controller.agent_runtime", runtime), ThreadPoolExecutor(1) as pool:
            first = pool.submit(runtime.execute_agent, self.key, custom_model_caller=block)
            try:
                self.assertTrue(started.wait(10))
                self.assertEqual(runtime.execute_agent(self.key)["status"], "busy")
                self.assertEqual(runtime.execute_agent(other, occurrence=item)["status"], "capacity")
                self.assertEqual(self.client.post(f"agents/{other}/run", json={}).status_code, 429)
                with self.sessions() as db:
                    self.assertIsNone(db.scalar(select(ScheduleClaim)))
                    self.assertEqual(due_occurrences(db, self.due), [item])
            finally:
                release.set()
            self.assertTrue(first.result(timeout=10)["success"])
        self.assertTrue(runtime.execute_agent(other, occurrence=item, custom_model_caller=self.model)["success"])
        self.assertEqual(runtime.get_status()["active_agents_count"], 0)

    def test_shutdown_blocks_new_runs_until_next_lifespan(self):
        self.runtime.shutdown()
        self.assertEqual(self.runtime.execute_agent(self.key)["status"], "capacity")
        with patch.object(self.runtime, "check_triggers"):
            self.runtime.startup()
            try:
                result = self.runtime.execute_agent(self.key, print_to_terminal=False, custom_model_caller=self.model)
                self.assertTrue(result["success"])
            finally:
                self.runtime.shutdown()

    def test_registration_failure_stops_inference_and_preserves_claim(self):
        def fail(*args):
            raise RuntimeError("offline")

        event.listen(Runtime, "before_insert", fail)
        self.addCleanup(event.remove, Runtime, "before_insert", fail)
        result = self.runtime.execute_agent(self.key, occurrence=self.schedule(self.key),
                                            custom_model_caller=self.model)
        self.assertEqual(result["status"], "registration_failed")
        self.model.assert_not_called()
        self.assertEqual(self.dashboard()["review_count"], 1)

    def test_lost_commit_confirmation_preserves_saved_outcome(self):
        def lose_confirmation(*args):
            save_run(*args)
            raise RuntimeError("connection lost after commit")

        with patch("app.runtime.agent_runtime.save_run", side_effect=lose_confirmation):
            result = self.runtime.execute_agent(self.key, occurrence=self.schedule(self.key),
                                                print_to_terminal=False, custom_model_caller=self.model)
        self.assertEqual(result["status"], "history_failed")
        recover_on_startup()
        self.assertEqual(self.dashboard()["review_count"], 0)
        with self.sessions() as db:
            action = db.scalars(select(AgentAction)).one()
            self.assertEqual(action.execution_id, result["execution_id"])
            self.assertEqual(action.status, "completed")
            self.assertIsNone(db.scalar(select(Runtime)))
        self.model.assert_called_once()

    def test_failed_history_commit_creates_hold_without_replaying(self):
        with patch("app.runtime.agent_runtime.save_run", side_effect=RuntimeError("offline")):
            result = self.runtime.execute_agent(self.key, custom_model_caller=self.model)
        self.assertEqual(result["status"], "history_failed")
        self.assertEqual(self.dashboard()["review_count"], 1)
        self.assertEqual(self.runtime.execute_agent(self.key)["status"], "review_required")
        self.model.assert_called_once()
