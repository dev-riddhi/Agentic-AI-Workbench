"""Bounded document retrieval through the owner API and local agent runtime."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from app.connectors import uploads
from app.features.connections import policy
from app.runtime.agent_runtime import AgentRuntime
from app.runtime.schedule_dispatch import due_occurrences
from database.models import Agent, AgentAction, AgentGrant, AgentTrigger, Connection, Document, Setting
from test.test_access_and_schedule import WorkspaceFixture


class DocumentFixture(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.doc = self.upload("Guide.md", "Header\r\n\r\nCafé launch is Friday.\nKeep private.".encode())
        self.path = Path(self.doc["file_path"])
        self.id = self.doc["id"]
        self.agent = UUID(self.client.post("agents", json=self.payload).json()["id"])
        self.url = f"documents/grants/{self.agent}"

    def upload(self, title, data):
        response = self.client.post("documents/", files={"file": (title, data, "text/plain")})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def search(self, query="CAFÉ", ids=None, **extra):
        return self.client.post("documents/search", json=dict(
            document_ids=[self.id] if ids is None else ids, query=query, **extra))

    def snapshot(self):
        with self.sessions() as db:
            return policy.snapshot(db, self.owner, self.agent, uuid4())

    def grant(self, ids=None, **extra):
        response = self.search(ids=ids)
        self.assertEqual(response.status_code, 200, response.text)
        result = self.client.put(self.url, json=dict(resources=response.json()["resources"], **extra))
        self.assertEqual(result.status_code, 204, result.text)
        return self.snapshot()

    def call(self, access, **extra):
        with self.sessions() as db:
            return policy.dispatch(db, access, "documents_search", dict(query="launch", **extra))

    def excerpt(self, source):
        return self.client.get(f"documents/{source['document_id']}/excerpt",
                               params={key: source[key] for key in ("line", "revision", "start")})


class DocumentSearch(DocumentFixture):
    def test_body_search_pagination_duplicate_names_and_long_lines(self):
        other = self.upload("Guide.md", b"x" * 800 + b"launch" + b"y" * 700 + b"\nlaunch" * 9)
        ids = [self.id, other["id"]]
        result = self.search("Launch", ids)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertIn("no-store", result.headers["cache-control"])
        self.assertNotIn("Keep private", result.text)
        self.assertNotIn("file_path", result.text)
        page = result.json()
        self.assertEqual(page["next_offset"], 8)
        first, second = page["hits"][:2]
        self.assertEqual(first["citation"], "[D1:L3]")
        self.assertEqual(second["citation"], "[D2:L1]")
        self.assertTrue(second["before"] and second["after"])
        self.assertIn("launch", second["text"])
        self.assertEqual(len(second["text"]), 400)
        self.assertEqual(self.excerpt(page["document_sources"][1]).json()["text"], second["text"])
        self.assertEqual(self.search("Launch", ids, offset=8).status_code, 409)
        last = self.search("Launch", ids, offset=8, resources=page["resources"]).json()
        self.assertEqual(len(last["hits"]), 3)
        self.assertIsNone(last["next_offset"])
        self.assertFalse(self.search(".*").json()["hits"])
        self.assertFalse(self.search("Guide").json()["hits"])

    def test_unsupported_binary_large_and_invalid_selections(self):
        for name, data in [("a.pdf", b"test"), ("a.txt", b"\xff"), ("a.md", b"A\x00B"),
                           ("large.txt", b"x" * (128 * 1024 + 1))]:
            doc = self.upload(name, data)
            self.assertEqual(self.search(ids=[doc["id"]]).status_code, 409)
        for ids in [[], [self.id] * 9, [self.id] * 2, [str(uuid4())]]:
            self.assertIn(self.search(ids=ids).status_code, (409, 422))
        for query in ["    ", "x" * 121]:
            self.assertEqual(self.search(query).status_code, 422)
        self.assertEqual(self.search(path="fake").status_code, 422)
        self.assertFalse(self.search(ids=[self.upload("empty.txt", b"")["id"]]).json()["hits"])

    def test_invalid_storage_path_and_link_are_unavailable(self):
        outside = self.root / self.path.name
        outside.write_text("other workspace")
        with self.sessions.begin() as db:
            db.get(Document, UUID(self.id)).file_path = str(outside)
        self.assertEqual(self.search().status_code, 409)
        with self.sessions.begin() as db:
            db.get(Document, UUID(self.id)).file_path = str(self.path)
        (self.root / "link").hardlink_to(self.path)
        self.assertEqual(self.search().status_code, 409)

    def test_other_grants_cannot_be_combined_with_uploads(self):
        with self.sessions.begin() as db:
            other = Connection(id=uuid4(), owner_id=self.owner, provider="gmail", alias="mail", binding="oauth")
            db.add(other)
            db.add(AgentGrant(agent_id=self.agent, connection_id=other.id,
                              actions=["gmail_search"], resources=["INBOX"]))
        refs = self.search().json()["resources"]
        self.assertEqual(self.client.put(self.url, json=dict(resources=refs)).status_code, 409)
        original, = self.client.get("connections").json()["grants"]
        self.assertEqual(original["provider"], "gmail")

    def test_revoking_and_regranting_never_restores_old_run_access(self):
        access = self.grant()
        self.client.delete(self.url).raise_for_status()
        current = self.grant()
        self.assertFalse(self.call(access)["success"])
        self.assertTrue(self.call(current)["success"])

    def test_access_is_owner_scoped_and_separate_from_attachments(self):
        self.assertIsNone(self.snapshot())
        access = self.grant()
        other = self.upload("Other.md", b"launch unselected")
        self.client.patch(f"agents/{self.agent}", json=dict(document_ids=[other["id"]])).raise_for_status()
        self.assertNotIn("unselected", str(self.call(access)))
        self.assertFalse(self.call(access, document_id=other["id"])["success"])
        page = self.search().json()
        self.login("peer")
        peer_agent = self.client.post("agents", json=self.payload).json()["id"]
        self.assertEqual(self.search().status_code, 409)
        self.assertEqual(self.excerpt(page["document_sources"][0]).status_code, 409)
        self.assertEqual(self.client.put(f"documents/grants/{peer_agent}",
                                         json=dict(resources=page["resources"])).status_code, 409)
        self.assertEqual(self.client.put(self.url, json=dict(resources=page["resources"])).status_code, 404)
        self.assertEqual(self.client.delete(self.url).status_code, 404)
        self.assertFalse(self.client.get("connections").json()["grants"])

    def test_replacement_and_deletion_invalidate_access_and_previews(self):
        access = self.grant()
        self.assertEqual(self.health(access.version)["status"], "ok")
        page = self.search().json()
        source = page["document_sources"][0]
        self.path.write_text("launch replacement")
        self.assertFalse(self.call(access)["success"])
        self.assertEqual(self.excerpt(source).status_code, 409)
        self.assertEqual(self.health(access.version)["missing"], 1)
        self.assertEqual(self.client.put(self.url, json=dict(resources=page["resources"],
                                                              version=str(access.version))).status_code, 409)
        new = self.grant(version=str(access.version))
        self.assertFalse(self.call(access)["success"])
        self.assertIn("replacement", str(self.call(new)))
        self.client.delete(f"documents/{self.id}").raise_for_status()
        self.upload("Guide.md", b"launch replacement")
        self.assertFalse(self.call(new)["success"])
        self.assertEqual(self.health(new.version)["missing"], 1)
        self.client.delete(self.url).raise_for_status()
        self.assertIsNone(self.snapshot())

    def test_concurrent_edit_or_revocation_discards_hits(self):
        original = uploads.search
        access = self.grant()
        for change in (lambda: self.path.write_text("launch updated"),
                       lambda: self.client.delete(self.url).raise_for_status()):
            def during(files, request):
                result = original(files, request)
                change()
                return result
            with patch.object(uploads, "search", during):
                self.assertFalse(self.call(access)["success"])
            if self.snapshot():
                access = self.grant(version=str(access.version))

    def test_stale_editor_tools_and_testing_mode(self):
        old = self.grant()
        access = self.grant(version=str(old.version))
        refs = self.search().json()["resources"]
        for body in [dict(resources=refs), dict(resources=refs, version=str(old.version))]:
            self.assertEqual(self.client.put(self.url, json=body).status_code, 409)
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = ["read_file"]
        self.assertFalse(self.call(access)["success"])
        self.assertEqual(self.health(access.version)["status"], "tools")
        with self.sessions.begin() as db:
            db.get(Agent, self.agent).tools = []
            db.add(Setting(key="general", data={"is_testing": True}))
        self.assertEqual(self.health(access.version)["status"], "testing")
        self.assertFalse(self.call(access)["success"])
        self.assertEqual(self.client.put(self.url, json=dict(resources=refs, version=str(access.version))).status_code, 409)

    def execute(self, query, answer, occurrence=None):
        events = []

        def model(messages, system_prompt, **kwargs):
            self.assertIn("documents_search", system_prompt)
            if len(messages) == 1 and query:
                return json.dumps(dict(tool="documents_search", parameters=dict(query=query)))
            if query == "launch":
                output, _ = json.JSONDecoder().raw_decode(messages[-1]["content"].split("\n", 1)[1])
                self.assertEqual(output["hits"][0]["text"], "Café launch is Friday.")
                self.assertNotIn("document_sources", output)
                self.assertNotIn("Keep private", messages[-1]["content"])
            return "FINAL ANSWER: " + answer

        result = AgentRuntime().execute_agent(self.agent, custom_model_caller=model,
                                              event_callback=events.append, occurrence=occurrence)
        self.assertTrue(result["success"], result)
        self.assertNotIn("Café launch", str(events))
        return events[-1]["response"]

    def test_insufficient_evidence_when_skipped_empty_or_wrong_citation(self):
        self.grant()
        for query, answer in [("", "A guess"), ("absent", "Friday [D1:L3]"),
                              ("launch", "Friday"), ("launch", "A guess [D1:L8]")]:
            result = self.execute(query, answer)
            self.assertIn(uploads.INSUFFICIENT, result)
            self.assertNotIn("guess", result)

    def test_scheduled_search_saves_only_source_metadata_and_can_reopen(self):
        self.grant()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with self.sessions.begin() as db:
            agent = db.get(Agent, self.agent)
            agent.trigger = AgentTrigger.SCHEDULE
            agent.schedule = "Every 1 day at 09:00"
            agent.next_run_at = now - timedelta(minutes=1)
            db.flush()
            occurrence, = due_occurrences(db, now)
        answer = "Friday [D1:L3]"
        self.assertEqual(self.execute("launch", answer, occurrence), answer)
        with self.sessions() as db:
            action = db.query(AgentAction).one()
            self.assertNotIn("launch", action.tool_calls)
            self.assertNotIn("Keep private", action.tool_calls)
            self.assertNotIn(self.path.name, action.tool_calls)
            detail = self.client.get(f"agents/{self.agent}/actions/{action.id}").json()
        source, = detail["document_sources"]
        self.assertEqual(source["line"], 3)
        self.assertEqual(self.excerpt(source).json()["text"], "Café launch is Friday.")
