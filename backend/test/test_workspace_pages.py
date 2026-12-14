"""Long workspace lists, owner boundaries and scheduler previews."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from database.models import Agent, AgentAction, AgentOutput, AgentTrigger
from test.test_access_and_schedule import TemporaryDatabase
from test.test_document_search import DocumentFixture


class PageMigration(TemporaryDatabase):
    def test_indexes_round_trip(self):
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            for operation, revision in [(command.upgrade, "head"), (command.downgrade, "chat_turns"),
                                        (command.upgrade, "head")]:
                operation(config, revision)
                for table, index in [("agent_actions", "ix_action_history"), ("documents", "ix_document_page"),
                                     ("agent_documents", "ix_agent_document_lookup"), ("agent_outputs", "ix_output_page")]:
                    names = {item["name"] for item in inspect(conn).get_indexes(table)}
                    self.assertEqual(index in names, revision == "head")


class WorkspacePages(DocumentFixture):
    def test_history_projection_filters_and_timeline(self):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        calls = json.dumps([dict(name="read", result={"success": False, "secret": 12}),
                            dict(tool="old"), dict(name="write", status="success", duration_ms=5)])
        with self.sessions.begin() as db:
            for i, status in enumerate(["completed", "cancelled", "interrupted", "failed"], 1):
                db.add(AgentAction(id=UUID(int=i), agent_id=self.agent, final_output="private", status=status,
                                   execution_time_seconds=i, tool_calls=calls, tool_calls_count=3,
                                   created_at=now if i > 1 else now - timedelta(days=10)))
        path = "agents/history"
        page = self.client.get(path, params={"limit": 2, "search": "ASSIST"}).json()
        self.assertEqual((page["total"], page["completed"], page["average_seconds"]), (4, 1, 2.5))
        self.assertNotIn("private", str(page))
        self.assertNotIn("secret", str(page))
        more = self.client.get(path + "?skip=2").json()
        self.assertEqual([UUID(item["id"]).int for item in page["items"] + more["items"]], [4, 3, 2, 1])
        for query, total in [("days=2", 3), ("outcome=issues", 2), ("outcome=review", 1), ("search=_", 0)]:
            self.assertEqual(self.client.get(path + "?" + query).json()["total"], total)
        detail = self.client.get(f"agents/{self.agent}/actions/{UUID(int=4)}").json()
        self.assertNotIn("secret", str(detail))
        self.assertEqual([step["status"] for step in detail["steps"]], ["failed", "unknown", "success"])
        self.assertEqual(detail["steps"][-1]["duration_ms"], 5)
        trace = f"agents/{self.agent}/actions?action_id={UUID(int=2)}"
        self.assertEqual([UUID(row["id"]).int for row in self.client.get(trace).json()], [2])
        self.login("peer")
        self.assertEqual(self.client.get(trace).status_code, 404)
        self.assertEqual(self.client.get(path, params={"agent_id": self.agent}).json()["total"], 0)

    def test_output_counts_and_page_limits(self):
        with self.sessions.begin() as db:
            for i, ext in enumerate(["CSV", "xls", "md", "pdf", "xml", "zip"], 1):
                db.add(AgentOutput(id=UUID(int=i), title=f"report_{i}", output_type=ext,
                                   agent_id=self.agent, file_size=i, created_at=datetime(2025, 1, 1)))
        page = self.client.get("outputs/page?category=data&limit=1&skip=1").json()
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["items"][0]["title"], "report_1")
        self.assertEqual(page["total_bytes"], 21)
        self.assertEqual(page["counts"], dict(all=6, pdf=1, data=2, json=1, markdown=1, other=1))
        self.assertEqual(self.client.get("outputs/page?search=report%25").json()["total"], 0)
        for path in ["agents/history", "outputs/page", "documents/page"]:
            for query in ["limit=51", "skip=-1"]:
                self.assertEqual(self.client.get(path + "?" + query).status_code, 422)
        self.login("peer")
        page = self.client.get("outputs/page").json()
        self.assertEqual((page["total"], page["agents"]), (0, []))

    def test_document_links_distinguish_grants(self):
        self.grant()
        attached = self.client.post("agents", json=dict(self.payload, name="Other", document_ids=[self.id])).json()
        self.upload("another.md", b"hello")
        page = self.client.get("documents/page?search=guide").json()
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["items"][0]["attached"][0]["id"], attached["id"])
        self.assertEqual(page["items"][0]["grants"][0]["id"], str(self.agent))
        self.assertEqual(self.client.get("documents/page?skip=2").json()["items"], [])
        self.login("peer")
        self.assertEqual(self.client.get("documents/page").json()["total"], 0)

    def test_preview_preserves_anchor_without_writes(self):
        rule = "Every 2 days at 09:00"
        due = datetime(2024, 1, 1, 9)
        with self.sessions.begin() as db:
            agent = db.get(Agent, self.agent)
            agent.trigger, agent.schedule, agent.next_run_at = AgentTrigger.SCHEDULE, rule, due
        body = dict(agent_id=str(self.agent), trigger="schedule", schedule=rule)
        path = "agents/schedule-preview"
        result = self.client.post(path, json=body).json()
        self.assertTrue(result["overdue"])
        first, second, third = result["occurrences"]
        self.assertEqual(first, "2024-01-01T09:00:00Z")
        self.assertEqual(datetime.fromisoformat(third) - datetime.fromisoformat(second), timedelta(days=2))
        self.assertEqual(self.client.post(path, json=dict(body, schedule="bad")).status_code, 422)
        once = dict(trigger="onetime", schedule="Once on 2099-01-01 at 10:00")
        self.assertEqual(self.client.post(path, json=once).json()["occurrences"], ["2099-01-01T10:00:00Z"])
        with self.sessions() as db:
            self.assertEqual(db.get(Agent, self.agent).next_run_at, due)
        self.login("peer")
        self.assertEqual(self.client.post(path, json=body).status_code, 404)
