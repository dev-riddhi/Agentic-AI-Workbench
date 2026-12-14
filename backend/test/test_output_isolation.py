"""Offline runs and authenticated output access in disposable storage."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from app.runtime.agent_runtime import AgentRuntime, current_execution_context
from app.tools.file.create_file import create_file
from app.tools.file.delete_rename_file import delete_rename_file
from app.tools.file.file_security import get_outputs_dir, get_upload_dir, resolve_output_path
from app.tools.file.read_file import read_file
from app.tools.file.read_write_csv_excel_json_xml import read_write_csv_excel_json_xml
from database.models import Agent, AgentOutput
from test.test_access_and_schedule import WorkspaceFixture


def call(tool, **arguments):
    return json.dumps(dict(tool=tool, arguments=arguments))


class OutputIsolation(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.agent = self.add_agent("First")
        self.outputs = self.root / "outputs"
        self.home = self.outputs / str(self.owner)
        self.home.mkdir(parents=True)
        self.runtime = AgentRuntime()

    def add_agent(self, name):
        response = self.client.post("agents", json=dict(self.payload, name=name))
        self.assertEqual(response.status_code, 201, response.text)
        key = UUID(response.json()["id"])
        with self.sessions.begin() as db:
            agent = db.get(Agent, key)
            agent.tools = ["create_file", "delete_rename_file"]
            agent.max_tool_calls = 8
        return key

    def execute(self, agent, model):
        result = self.runtime.execute_agent(agent, custom_model_caller=model, print_to_terminal=False)
        self.assertEqual(result["status"], "completed", result)
        return result

    def record(self, path, **fields):
        with self.sessions.begin() as db:
            row = AgentOutput(id=uuid4(), title="Memo", agent_id=fields.pop("agent_id", self.agent),
                              file_path=str(path), content_preview="excerpt", **fields)
            db.add(row)
            return f"outputs/{row.id}"

    def unavailable(self, link):
        for suffix in ("/preview", "/download"):
            self.assertEqual(self.client.get(link + suffix).status_code, 404)
        self.assertEqual(self.client.delete(link).status_code, 404)

    def test_two_live_agents_can_publish_the_same_name(self):
        second = self.add_agent("Second")
        written = Barrier(2, timeout=15)

        def publish(agent, content):
            def replies():
                yield call("create_file", file_path="reports/memo.md", content=content)
                written.wait()
                yield "Done"

            return self.execute(agent, Mock(side_effect=replies()))

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(publish, key, body) for key, body in [(self.agent, "one"), (second, "two")]]
            results = [future.result() for future in futures]
        links = []
        for run, body in zip(results, ("one", "two")):
            output, = run["outputs"]
            link = "outputs/" + output["id"]
            links.append(link)
            self.assertEqual(Path(output["file_path"]), self.home / "runs" / run["execution_id"] / "reports/memo.md")
            self.assertEqual(self.client.get(link + "/download").text, body)
            self.assertEqual(self.client.get(link + "/preview").json()["content"], body)
        self.login("peer")
        self.unavailable(links[0])
        self.login("owner")
        self.assertEqual(self.client.delete(links[0]).status_code, 204)
        self.assertFalse(Path(results[0]["outputs"][0]["file_path"]).exists())
        self.assertEqual(self.client.get(links[1] + "/download").text, "two")

    def test_directory_move_delete_and_reuse_register_only_final_files(self):
        result = self.execute(self.agent, Mock(side_effect=[
            call("create_file", file_path="draft/memo.md", content="one"),
            call("create_file", file_path="draft/drop.md", content="remove"),
            call("delete_rename_file", action="rename", source_path="draft", target_path="final"),
            call("delete_rename_file", action="delete", source_path="final/drop.md"),
            call("create_file", file_path="draft/memo.md", content="two"),
            "Done",
        ]))
        self.assertEqual(len(result["outputs"]), 2)
        files = [Path(item["file_path"]) for item in result["outputs"]]
        self.assertEqual({p.parent.name: p.read_text() for p in files}, {"final": "one", "draft": "two"})

    def test_automatic_deliverable_uses_the_same_scope(self):
        result = self.execute(self.agent, Mock(return_value="Done"))
        output, = result["outputs"]
        self.assertEqual(Path(output["file_path"]).parent, self.home / "runs" / result["execution_id"])
        self.assertEqual(self.client.get("outputs/" + output["id"] + "/download").text.strip(), "Done")

    def test_tools_read_current_run_and_explicit_uploads_only(self):
        token = current_execution_context.set(dict(owner_id=self.owner, execution_id=str(uuid4()), pending_outputs={}))
        self.addCleanup(current_execution_context.reset, token)
        other = self.home / "runs" / str(uuid4()) / "memo.md"
        other.parent.mkdir(parents=True)
        other.write_text("other")
        uploaded = get_upload_dir() / "memo.md"
        uploaded.write_text("input")
        self.assertTrue(create_file("memo.md", content="new")["success"])
        self.assertEqual(read_file("memo.md")["content"], "new")
        self.assertEqual(read_file("uploads/memo.md")["content"], "input")
        self.assertFalse(read_file(str(other))["success"])
        self.assertFalse(delete_rename_file("delete", str(other))["success"])
        self.assertFalse(delete_rename_file("rename", "memo.md", str(other))["success"])
        self.assertFalse(create_file("../other.md", content="bad")["success"])
        self.assertFalse(read_write_csv_excel_json_xml("write", "uploads/n.json", data=[1])["success"])
        self.assertTrue(read_write_csv_excel_json_xml("write", "n.json", data=[1])["success"])
        self.assertTrue((get_outputs_dir() / "n.json").exists())
        alias = get_outputs_dir() / "linked.md"
        alias.hardlink_to(other)
        with self.assertRaises(PermissionError):
            resolve_output_path(alias)
        self.assertEqual(other.read_text(), "other")

    def test_mismatched_storage_and_run_links_are_denied(self):
        execution = str(uuid4())
        for path in [self.outputs / str(self.peer) / "memo.md",
                     self.home / "runs" / str(uuid4()) / "memo.md",
                     self.root / "uploads" / "memo.md"]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("private")
            self.unavailable(self.record(path, execution_id=execution))
            self.assertEqual(path.read_text(), "private")
        result = self.execute(self.agent, Mock(return_value="Done"))
        saved, = self.client.get(f"agents/{self.agent}/actions").json()
        path = result["outputs"][0]["file_path"]
        other_agent = self.add_agent("Other")
        self.unavailable(self.record(path, agent_id=other_agent, action_id=UUID(saved["id"]),
                                     execution_id=result["execution_id"]))

    def test_legacy_paths_and_duplicate_references(self):
        for directory in [self.home, self.outputs / "archive"]:
            directory.mkdir(exist_ok=True)
            file = directory / "café.md"
            file.write_text("previous")
            first = self.record(file, execution_id=str(uuid4()))
            last = self.record(file.relative_to(self.root))
            self.assertEqual(self.client.get(first + "/preview").json()["content"], "previous")
            self.assertEqual(self.client.delete(first).status_code, 204)
            response = self.client.get(last + "/download")
            self.assertEqual(response.text, "previous")
            self.assertIn("caf%C3%A9.md", response.headers["content-disposition"])
            self.assertEqual(self.client.delete(last).status_code, 204)
            self.assertFalse(file.exists())

    def test_ambiguous_legacy_file_is_preserved(self):
        file = self.outputs / "legacy.md"
        file.write_text("previous")
        link = self.record(file)
        self.login("peer")
        peer_link = self.record("outputs/legacy.md", agent_id=self.add_agent("Peer"))
        self.unavailable(peer_link)
        self.login("owner")
        self.unavailable(link)
        self.assertTrue(file.exists())

    def test_failed_unlink_keeps_link_and_missing_file_never_downloads_excerpt(self):
        file = self.home / "memo.md"
        file.write_text("complete")
        link = self.record(file)
        with patch.object(Path, "unlink", side_effect=PermissionError):
            self.assertEqual(self.client.delete(link).status_code, 409)
        self.assertEqual(self.client.get(link + "/download").text, "complete")
        file.unlink()
        self.assertEqual(self.client.get(link + "/download").status_code, 404)
        self.assertEqual(self.client.get(link + "/preview").json()["content"], "excerpt")
        self.assertEqual(self.client.delete(link).status_code, 204)
