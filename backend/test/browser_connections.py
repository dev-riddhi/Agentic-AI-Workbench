"""Opt-in browser regression. Build frontend first, then run python -m unittest test.browser_connections."""
from datetime import datetime, timedelta, timezone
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
import uvicorn

from app.connectors import consent, google_oauth, notion_oauth
from database.models import Agent, AgentGrant, AgentTrigger, Connection
from main import app
from test.test_access_and_schedule import WorkspaceFixture
from test.test_drive import FakeDrive
from test.test_gmail import FakeGoogle
from test.test_notion import FakeNotion, PAGE


class BrowserConnections(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        self.login("owner")
        folder = self.root / "project"
        folder.mkdir()
        (folder / "Launch.md").write_text("Synthetic text")
        config = self.root / "folders.json"
        config.write_text(json.dumps({str(self.owner): {"Project": str(folder)}}))
        self.enterContext(patch.dict(os.environ, WORKBENCH_NOTES_CONFIG=str(config)))
        self.client.post("connections", json=dict(provider="local_notes", alias="Project")).raise_for_status()
        self.notion = FakeNotion()
        mail, drive = FakeGoogle(), FakeDrive()

        def google(method, url, **kwargs):
            refresh = kwargs.get("data", {}).get("refresh_token")
            adapter = drive if refresh == "private-refresh" or url.startswith(google_oauth.DRIVE_API) else mail
            return adapter(method, url, **kwargs)

        self.enterContext(patch.object(google_oauth, "request", google))
        self.enterContext(patch.object(notion_oauth, "request", self.notion))
        with self.sessions.begin() as db:
            db.add(Agent(owner_id=self.owner, model_id=self.model_id, name="Release notes",
                         trigger=AgentTrigger.SCHEDULE, schedule="Every 1 day at 11:15",
                         next_run_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1),
                         instructions="Summarize"))
            for provider in ("notion", "drive", "gmail"):
                prefix = provider.upper()
                self.enterContext(patch.dict(os.environ, {
                    prefix + "_CLIENT_ID": provider, prefix + "_CLIENT_SECRET": "fixture",
                    prefix + "_TOKEN_KEY": Fernet.generate_key().decode(),
                }))
                item = Connection(id=uuid4(), owner_id=self.owner, provider=provider,
                                  alias=provider.title(), binding="oauth")
                if provider == "notion":
                    notion_oauth._store(item, self.notion("POST", "/oauth/token", json={"grant_type": "fixture"}))
                else:
                    token = "private-refresh" if provider == "drive" else "fake-refresh"
                    item.encrypted_credentials = google_oauth.seal(item, "team@example.com", token)
                db.add(item)

    def test_permissions(self):
        frontend = Path(__file__).resolve().parents[2] / "frontend"
        self.assertTrue((frontend / ".next/BUILD_ID").exists(), "Build the frontend first")
        cli = shutil.which("playwright-cli")
        self.assertIsNotNone(cli, "Install @playwright/cli and expose playwright-cli on PATH")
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
        run("open", "about:blank")
        self.addCleanup(run, "close")
        for phase in ("permissions", "retry", "reauthorize", "unshared"):
            code = script.replace("__PORT__", str(port)).replace("__PHASE__", phase)
            code = code.replace("__API__", str(api.getsockname()[1])).replace("__PASSWORD__", self.password)
            (self.root / "check.js").write_text(code, encoding="utf-8")
            if phase == "unshared":
                del self.notion.pages[PAGE]
            errors = {"retry": consent.Unavailable, "reauthorize": consent.Reauthorize}
            if phase in errors:
                with patch.object(notion_oauth, "request", side_effect=errors[phase]("Fixture error")):
                    output = run("run-code", "--filename=check.js")
            else:
                output = run("run-code", "--filename=check.js")
            self.assertIn("passed " + phase, output)
        with self.sessions() as db:
            self.assertEqual(db.query(AgentGrant).count(), 0)
