"""Opt-in browser regression. Build frontend first, then run python -m unittest test.browser_connections."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
from threading import Thread
import time
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
import pyotp
import uvicorn
from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker

from app.connectors import consent, github_oauth, google_oauth, notion_oauth, work_oauth
from app.features.chat import controller as chat
from app.runtime.agent_runtime import agent_runtime
from app.runtime.recovery import recover_on_startup
from database import database
from database.models import RefreshToken
from database.models.agent import ScheduleClaim
from app.features.user import codes
from database.models import AIModel, Agent, AgentAction, AgentGrant, AgentOutput, AgentTrigger, Connection, Conversation
from main import app
from test.test_access_and_schedule import WorkspaceFixture
from test.test_calendar import FakeCalendar
from test.test_drive import FakeDrive
from test.test_github import FakeGitHub
from test.test_gmail import FakeGoogle
from test.test_notion import FakeNotion, PAGE
from test.test_preview import local_model
from test.test_pdf_search import sample_pdf
from test.test_retrieval import word_file
from test.test_work_sources import FakeWork, settings
from test.test_automation import FakeEditor, settings as editor_settings


class BrowserConnections(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        self.enterContext(local_model())

        def reply(turn, *, stream):
            if turn.req.message == "Partial reply":
                yield "The first draft"
                raise RuntimeError("Simulated interruption")
            yield "Answer to " + turn.req.message

        self.enterContext(patch.object(chat, "_ensure_model_running"))
        generation = self.enterContext(patch.object(chat, "generate", side_effect=reply))
        self.chat_generation = generation
        self.client.post("documents/", files={"file": ("Travel policy.docx", word_file())}).raise_for_status()
        guide = self.client.post("documents/", files={"file": ("Launch plan.md",
            b"# Project Atlas\nThe launch window opens Friday at 09:30.\nConfirm launch readiness with Design.")})
        guide.raise_for_status()
        self.client.post("documents/", files={"file": ("Team handbook.txt",
            b"Weekly routine\nPublish launch notes after the final check.")}).raise_for_status()
        self.client.post("documents/", files={"file": ("Archive.md", b"Prior milestones")}).raise_for_status()
        brief = self.client.post("documents/", files={"file": ("Atlas brief.pdf", sample_pdf())})
        brief.raise_for_status()
        self.client.post("documents/", files={"file": ("Scan.pdf", sample_pdf([None]))}).raise_for_status()
        evidence = self.client.post("documents/search", json=dict(
            document_ids=[guide.json()["id"], brief.json()["id"]], query="window"))
        evidence.raise_for_status()
        folder = self.root / "project"
        folder.mkdir()
        (folder / "Launch.md").write_text("Synthetic text")
        config = self.root / "folders.json"
        config.write_text(json.dumps({str(self.owner): {"Project": str(folder)}}))
        self.enterContext(patch.dict(os.environ, WORKBENCH_NOTES_CONFIG=str(config)))
        self.client.post("connections", json=dict(provider="local_notes", alias="Project")).raise_for_status()
        self.notion = FakeNotion()
        mail, drive, calendar = FakeGoogle(), FakeDrive(), FakeCalendar()

        self.editor = FakeEditor()
        self.enterContext(patch.dict(os.environ, editor_settings()))

        def google(method, url, **kwargs):
            refresh = kwargs.get("data", {}).get("refresh_token")
            if refresh == "editor-refresh" or kwargs.get("headers", {}).get("Authorization") == "Bearer editor-token":
                return self.editor(method, url, **kwargs)
            if refresh == "calendar-refresh" or url.startswith(google_oauth.CALENDAR_API):
                return calendar(method, url, **kwargs)
            adapter = drive if refresh == "private-refresh" or url.startswith(google_oauth.DRIVE_API) else mail
            return adapter(method, url, **kwargs)

        self.enterContext(patch.object(github_oauth, "request", FakeGitHub()))
        self.enterContext(patch.object(google_oauth, "request", google))
        self.enterContext(patch.object(notion_oauth, "request", self.notion))
        self.enterContext(patch.dict(os.environ, settings()))
        self.enterContext(patch.object(work_oauth, "request", FakeWork()))
        with self.sessions.begin() as db:
            edit = Connection(id=uuid4(), owner_id=self.owner, provider="calendar_edit",
                              alias="Calendar edits", binding="oauth")
            edit.encrypted_credentials = google_oauth.seal(edit, self.editor.email, "editor-refresh")
            db.add(edit)
            for provider, label in work_oauth.LABELS.items():
                item = Connection(id=uuid4(), owner_id=self.owner, provider=provider, alias=label, binding="oauth")
                work_oauth.exchange(item, code="fixture")
                db.add(item)
            db.get(AIModel, self.model_id).status = "ready"
            agent_id, action_id = uuid4(), uuid4()
            self.run_path = f"/agents/{agent_id}/runs/{action_id}"
            db.add(Agent(id=agent_id, owner_id=self.owner, model_id=self.model_id, name="Release notes",
                         trigger=AgentTrigger.SCHEDULE, schedule="Every 1 day at 11:15",
                         next_run_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1),
                         instructions="Summarize"))
            db.flush()
            db.add(ScheduleClaim(agent_id=agent_id, execution_id=uuid4(),
                                 scheduled_for=datetime(2026, 3, 7, 11, 15)))
            search_id = uuid4()
            self.search_path = f"/agents/{agent_id}/runs/{search_id}"
            self.search_execution = str(uuid4())
            search = dict(name="documents_search", duration_ms=42, result=dict(success=True,
                          document_sources=evidence.json()["document_sources"]))
            db.add(AgentAction(id=search_id, agent_id=agent_id, agent_name="Release notes",
                               execution_id=self.search_execution, status="completed", final_output="Friday [D1:L2]",
                               tool_calls_count=1, tool_calls=json.dumps([search])))
            db.flush()
            file = self.root / "outputs" / str(self.owner) / "runs" / self.search_execution / "summary.md"
            file.parent.mkdir(parents=True)
            file.write_text("Weekly summary", encoding="utf-8")
            db.add(AgentOutput(agent_id=agent_id, agent_name="Release notes", action_id=search_id,
                               execution_id=self.search_execution, title="Weekly summary", output_type="md",
                               file_path=str(file), file_size=file.stat().st_size))
            source = dict(citation="2026-03-08 C1.1", eid="TOKEN")
            call = dict(name="calendar_agenda", result=dict(success=True, calendar_sources=[source]))
            repo = dict(repository="studio/workbench", number=8, kind="pull", updated="2026-03-08T08:00:00Z")
            digest = dict(name="github_digest", result=dict(success=True, github_sources=[repo]))
            message = dict(provider="slack", citation="[S1234567890]",
                           url="https://studio.slack.com/archives/C01234567/p1234567890123456")
            source_call = dict(name="slack_read", result=dict(success=True, work_sources=[message]))
            db.add(AgentAction(id=action_id, agent_id=agent_id, agent_name="Release notes",
                               execution_id=str(uuid4()), status="output_failed", final_output="See 2026-03-08 C1.1",
                               run_context=dict(provider="llama.cpp", requested_model="Fixture",
                                                models=["fixture.gguf"], trigger="schedule",
                                                scheduled_for="2026-03-08T11:15:00Z", execution_status="completed",
                                                instruction_revision=sha256(b"Summarize").hexdigest()),
                               tool_calls_count=3, tool_calls=json.dumps([call, digest, source_call])))
            for days in range(2, 20):
                db.add(AgentAction(agent_id=agent_id, agent_name="Release notes", status="completed",
                                   final_output="Historic answer", execution_time_seconds=days / 10,
                                   created_at=datetime.now(timezone.utc) - timedelta(days=days)))
            for provider in ("notion", "drive", "gmail", "calendar", "github"):
                prefix = "WORKBENCH_GITHUB" if provider == "github" else provider.upper()
                self.enterContext(patch.dict(os.environ, {
                    prefix + "_CLIENT_ID": provider, prefix + "_CLIENT_SECRET": "fixture",
                    prefix + "_TOKEN_KEY": Fernet.generate_key().decode(),
                }))
                item = Connection(id=uuid4(), owner_id=self.owner, provider=provider,
                                  alias=provider.title(), binding="oauth")
                if provider == "github":
                    github_oauth._exchange(item, code="fixture")
                elif provider == "notion":
                    notion_oauth._store(item, self.notion("POST", "/oauth/token", json={"grant_type": "fixture"}))
                else:
                    token = {"drive": "private-refresh", "gmail": "fake-refresh",
                             "calendar": "calendar-refresh"}[provider]
                    item.encrypted_credentials = google_oauth.seal(item, "team@example.com", token)
                db.add(item)

        recover_on_startup()

    def test_permissions(self):
        frontend = Path(__file__).resolve().parents[2] / "frontend"
        self.assertTrue((frontend / ".next/BUILD_ID").exists(), "Build the frontend first")
        cli = shutil.which("playwright-cli", path=str(frontend / "node_modules" / ".bin"))
        self.assertIsNotNone(cli, "Run npm ci in frontend to install the pinned Playwright CLI")
        session = "-s=workbench-" + uuid4().hex[:10]

        def run(*args):
            result = subprocess.run([cli, session, *args], cwd=self.root, capture_output=True,
                                    encoding="utf-8", errors="replace", timeout=90)
            output = result.stdout + result.stderr
            if result.returncode or "### Error" in output:
                self.fail(output[:1200].replace(self.password, "[fixture]"))
            return output

        # Bind before opening a browser. Never run against an existing Workbench API.
        api = self.enterContext(socket.socket())
        api.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="warning"))
        worker = Thread(target=server.run, kwargs={"sockets": [api]}, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 10)
        self.addCleanup(setattr, server, "should_exit", True)
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        from app.features.user.session import ORIGINS
        console = f"http://127.0.0.1:{port}"
        ORIGINS.append(console)
        self.addCleanup(ORIGINS.remove, console)
        ui = subprocess.Popen(["node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1",
                               "-p", str(port)], cwd=frontend)
        self.addCleanup(ui.wait, 10)
        self.addCleanup(ui.terminate)
        for _ in range(150):
            self.assertIsNone(ui.poll(), "Next.js exited")
            with socket.socket() as probe:
                if server.started and probe.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        else:
            self.fail("Local servers failed to start")

        script = Path(__file__).with_name("connections.js").read_text(encoding="utf-8")
        run("open", "about:blank", "--browser=chrome")
        self.addCleanup(run, "close")
        capture = os.getenv("DESKLOOM_CAPTURE_GUIDE") == "1"
        for phase in ("permissions", "retry", "reauthorize", "unshared", "automation", "local", "demo", "teams", "personal", "onboarding", "reset", "security"):
            source = script
            if phase in ("demo", "teams"):
                source = Path(__file__).with_name(f"{phase}.js").read_text(encoding="utf-8")
            code = source.replace("__PORT__", str(port)).replace("__PHASE__", phase).replace("__RUN__", self.run_path)
            code = code.replace("__SEARCH_RUN__", self.search_path).replace("__EXECUTION__", self.search_execution)
            code = code.replace("__API__", str(api.getsockname()[1])).replace("__PASSWORD__", self.password)
            code = code.replace("__GUIDE__", "yes" if capture else "no")
            if phase in ("personal", "onboarding"):
                # Fresh disposable installation. Leave the seeded fixture and its assertions intact.
                fresh = create_engine(f"sqlite:///{self.root / (phase + '.db')}")
                self.addCleanup(fresh.dispose)
                self.enterContext(patch.object(database, "engine", fresh))
                self.enterContext(patch.object(database, "SessionLocal", sessionmaker(fresh, autoflush=False)))
                database.init_db()
            if phase == "security":
                secret = pyotp.random_base32()
                self.enterContext(patch.dict(os.environ, WORKBENCH_MFA_KEY=Fernet.generate_key().decode()))
                self.enterContext(patch("app.features.user.security.pyotp.random_base32", return_value=secret))
                self.enterContext(patch("app.features.user.security.time", return_value=1800000000))
                code = code.replace("__OTP__", pyotp.TOTP(secret).at(1800000000))
            if phase in ("personal", "onboarding", "reset"):
                with database.SessionLocal.begin() as db:
                    _, secret = codes.issue(db, "setup") if phase != "reset" else codes.issue(
                        db, "reset", "member@example.org")
                code = code.replace("__CODE__", secret)
            (self.root / "check.js").write_text(code, encoding="utf-8")
            if phase == "local":
                with self.sessions.begin() as db:
                    db.execute(update(RefreshToken).values(created_at=codes.now() - timedelta(minutes=31)))
                self.enterContext(patch.dict(os.environ, WORKBENCH_NETWORK_MODE="local-only"))
            if phase == "unshared":
                del self.notion.pages[PAGE]

                def waiting_model(cancel_event, **kwargs):
                    cancel_event.wait(12)
                    return "Unexpected completion"

                self.enterContext(patch.object(agent_runtime, "_call_model", side_effect=waiting_model))
            errors = {"retry": consent.Unavailable, "reauthorize": consent.Reauthorize}
            if phase == "teams":
                with patch("app.features.teams.agents.infer", return_value="The calendar now supports keyboard navigation."):
                    output = run("run-code", "--filename=check.js")
            elif phase in errors:
                with patch.object(notion_oauth, "request", side_effect=errors[phase]("Fixture error")):
                    output = run("run-code", "--filename=check.js")
            else:
                output = run("run-code", "--filename=check.js")
            self.assertIn("passed " + phase, output)
        if capture:
            destination = frontend.parent / ".documents" / "output" / "playwright"
            destination.mkdir(parents=True, exist_ok=True)
            for screenshot in self.root.glob("access-*.png"):
                shutil.copyfile(screenshot, destination / screenshot.name)
        with self.sessions() as db:
            self.assertEqual(len(self.editor.writes), 1)
            self.assertEqual(db.query(AgentGrant).count(), 0)
            self.assertEqual(db.query(AgentAction).filter_by(status="cancelled").count(), 1)
            messages = db.query(Conversation).one().messages
            self.assertEqual([m["content"] for m in messages if m["role"] == "user"],
                             ["First question", "Next question", "My draft", "Partial reply", "Recover me"])
            self.assertEqual(self.chat_generation.call_count, 5)
