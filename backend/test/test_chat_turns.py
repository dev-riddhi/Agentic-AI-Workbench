"""Chat requests use a disposable database and simulated providers."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from threading import Barrier, Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import select
from starlette.requests import ClientDisconnect

from app.features.chat import controller, turns
from app.features.chat.routes import ChatStreamResponse
from app.features.chat.schemas import SendMessageRequest
from database import database
from database.models import Conversation
from test.test_access_and_schedule import TemporaryDatabase, WorkspaceFixture


class ChatMigration(TemporaryDatabase):
    def test_preserve_legacy_messages_and_require_idle_downgrade(self):
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        messages = [{"role": "user", "content": "Existing text"}]
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, "run_recovery")
            conn.exec_driver_sql(
                "INSERT INTO conversations (id,user_id,messages,created_at,updated_at) "
                "VALUES (?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)", (uuid4().hex, uuid4().hex, json.dumps(messages)))
        database.init_db()
        with self.sessions.begin() as db:
            row = db.scalars(select(Conversation)).one()
            self.assertEqual((row.revision, row.messages), (0, messages))
            row.active_turn_id = uuid4()
        with self.engine.begin() as conn:
            config.attributes["connection"] = conn
            with self.assertRaisesRegex(RuntimeError, "active chat"):
                command.downgrade(config, "run_recovery")
            conn.exec_driver_sql("UPDATE conversations SET active_turn_id = NULL")
            command.downgrade(config, "run_recovery")
        database.init_db()
        with self.sessions() as db:
            self.assertEqual(db.scalars(select(Conversation)).one().messages, messages)


class ChatTurns(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.new()
        self.ready = self.enterContext(patch.object(controller, "_ensure_model_running"))
        self.generate = controller.generate
        self.provider = self.enterContext(patch.object(controller, "generate", return_value=["Hello", " there"]))

    def new(self, **extra):
        response = self.client.post("chat/", json=dict(model_id=str(self.model_id), **extra))
        response.raise_for_status()
        self.key = UUID(response.json()["id"])
        self.path = f"chat/{self.key}"
        self.payload = dict(message="Question", turn_id=str(uuid4()), expected_revision=0)

    def read(self):
        return self.client.get(self.path).json()

    def submit(self, **changes):
        return self.client.post(self.path + "/messages", json={**self.payload, **changes})

    def stream(self, **changes):
        response = self.client.post(self.path + "/stream", json={**self.payload, **changes})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.text.endswith("data: [DONE]\n\n"))
        return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: {")]

    def prepare(self):
        with self.sessions() as db:
            return controller.prepare(db, self.owner, self.key, SendMessageRequest(**self.payload), True)

    def test_replay_across_endpoints_and_intentional_repeat(self):
        events = self.stream()
        self.assertTrue(all(e["turn_id"] == self.payload["turn_id"] for e in events))
        snapshot = events[-1]["conversation"]
        self.assertEqual(self.submit().json(), snapshot)
        self.assertEqual(self.stream(), [dict(turn_id=self.payload["turn_id"], done=True,
                                             replayed=True, conversation=snapshot)])
        self.assertNotIn("request_hash", str(snapshot))
        self.assertEqual(self.submit(message="changed").status_code, 409)
        self.assertEqual(self.submit(temperature=0.5).status_code, 409)
        self.provider.assert_called_once()
        self.ready.assert_called_once()
        self.assertEqual(self.submit(turn_id=str(uuid4())).status_code, 409)
        again = self.submit(turn_id=str(uuid4()), expected_revision=snapshot["revision"]).json()
        self.assertEqual([m["content"] for m in again["messages"]], ["Question", "Hello there"] * 2)
        self.assertEqual(len({m["turn_id"] for m in again["messages"]}), 2)
        self.assertEqual(self.provider.call_count, 2)

    def test_overlap_and_delete_cannot_replace_pending_turn(self):
        entered, resume = Event(), Event()

        def wait(*args, **kwargs):
            entered.set()
            resume.wait(10)
            return ["First answer"]

        self.provider.side_effect = wait
        with ThreadPoolExecutor(1) as pool:
            first = pool.submit(self.submit)
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(self.stream()[0]["conversation"]["active_turn_id"], self.payload["turn_id"])
                self.assertEqual(self.submit(turn_id=str(uuid4())).status_code, 409)
                self.assertEqual(self.client.delete(self.path).status_code, 409)
            finally:
                resume.set()
            self.assertEqual(first.result(timeout=5).status_code, 200)
        self.provider.assert_called_once()
        self.assertEqual(len(self.read()["messages"]), 2)
        self.assertEqual(self.client.delete(self.path).status_code, 200)

    def test_two_tabs_racing_from_same_revision_admit_one(self):
        barrier = Barrier(2)
        self.ready.side_effect = lambda *a, **k: barrier.wait(timeout=8)

        def send(_):
            with self.sessions() as db:
                try:
                    req = SendMessageRequest(message="Hi", turn_id=uuid4(), expected_revision=0)
                    controller.send_message_controller(db, self.owner, self.key, req)
                    return 200
                except HTTPException as exc:
                    return exc.status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(send, range(2))), [200, 409])
        self.assertEqual(len(self.read()["messages"]), 2)
        self.provider.assert_called_once()

    def test_close_records_partial_once_and_replay_never_resumes_inference(self):
        turn = self.prepare()
        frames = controller.stream_message_controller(turn, turn.req.turn_id)
        next(frames)
        next(frames)
        self.assertEqual(self.read()["messages"][-1]["content"], "Hello")
        next(frames)
        frames.close()
        controller.interrupt(turn)
        row = self.read()
        self.assertEqual(row["messages"][-1]["content"], "Hello there")
        self.assertEqual(row["messages"][-1]["status"], "interrupted")
        self.assertIsNone(row["active_turn_id"])
        self.assertEqual(self.submit().json(), row)
        self.provider.assert_called_once()

    def test_transport_disconnect_before_first_frame_releases_conversation(self):
        turn = self.prepare()
        response = ChatStreamResponse(turn, turn.req.turn_id)

        async def disconnected(message):
            raise OSError("client closed")

        with self.assertRaises(ClientDisconnect):
            asyncio.run(response({"type": "http", "asgi": {"spec_version": "2.4"}}, Mock(), disconnected))
        self.provider.assert_not_called()
        self.assertIsNone(self.read()["active_turn_id"])
        self.assertEqual(self.read()["messages"][-1]["status"], "failed")

    def test_local_context_and_hosted_input_stay_separate(self):
        self.submit()
        self.payload.update(turn_id=str(uuid4()), expected_revision=2, message="Next")
        turn = self.prepare()
        with patch.object(controller, "OpenAI") as factory:
            create = factory.return_value.__enter__.return_value.chat.completions.create
            create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="OK"))])
            self.assertEqual(list(self.generate(turn, stream=False)), ["OK"])
            messages = create.call_args.kwargs["messages"]
            self.assertEqual([m["content"] for m in messages[1:]], ["Question", "Hello there", "Next"])
            self.assertTrue(all(set(m) == {"role", "content"} for m in messages))
            create.return_value = [SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="yes"))])]
            self.assertEqual(list(self.generate(turn, stream=True)), ["yes"])
        turn.testing = True
        with patch("app.llm.gemini.stream_chat", return_value=iter(["OK"])) as hosted:
            self.assertEqual(list(self.generate(turn, stream=True)), ["OK"])
            self.assertEqual(hosted.call_args.kwargs["prompt"], "Next")
            self.assertNotIn("Question", str(hosted.call_args))
        controller.interrupt(turn)

    def test_restart_keeps_checkpoint_and_rejects_old_writer(self):
        turn = self.prepare()
        turn.append("Saved")
        turns.recover_chat_turns()
        turns.recover_chat_turns()
        with self.assertRaises(HTTPException):
            turn.save("completed")
        row = self.read()
        self.assertTrue(row["messages"][-1]["interrupted"])
        self.assertEqual(row["messages"][-1]["content"], "Saved")
        self.assertEqual(row["revision"], 2)
        self.assertEqual(controller._build_api_messages(row["messages"], "context"),
                         [dict(role="system", content="context")])
        self.assertEqual(self.submit(turn_id=str(uuid4()), expected_revision=2).status_code, 200)

    def test_provider_failure_retains_text_and_hides_exception(self):
        def broken(*args, **kwargs):
            yield "partial"
            raise ValueError("private provider message")

        self.provider.side_effect = broken
        events = self.stream()
        self.assertIn("error", events[-1])
        self.assertNotIn("private provider", str(events))
        self.assertEqual(self.read()["messages"][-1]["content"], "partial")
        self.assertTrue(self.read()["messages"][-1]["interrupted"])

    def test_empty_reply_is_failed_and_replay_is_safe(self):
        self.provider.return_value = []
        self.assertEqual(self.submit().status_code, 502)
        self.assertEqual(self.submit().json()["messages"][-1]["status"], "failed")
        self.provider.assert_called_once()

    def test_legacy_initial_message_and_generated_ids(self):
        self.new(initial_message="Question")
        self.assertEqual(self.submit(message="  ").status_code, 422)
        self.assertEqual(self.submit(turn_id="bad").status_code, 422)
        first = self.client.post(self.path + "/messages", json={"message": "Question"}).json()
        self.assertEqual(len(first["messages"]), 2)
        self.assertEqual(first["messages"][0]["turn_id"], first["messages"][1]["turn_id"])

    def test_private_chat_rejects_foreign_replay(self):
        self.submit()
        self.login("peer")
        for path in ("/messages", "/stream"):
            self.assertEqual(self.client.post(self.path + path, json=self.payload).status_code, 404)
        self.assertEqual(self.client.get(self.path).status_code, 404)
        self.provider.assert_called_once()
