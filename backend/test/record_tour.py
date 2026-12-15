"""Build product media with only the disposable browser fixture and simulated providers."""
from pathlib import Path
import json
import socket
import subprocess
import sys
from threading import Thread
import time

from unittest.mock import patch

import uvicorn
from sqlalchemy import delete, update
from app.features.user.session import ORIGINS
from database.models import Agent, AgentAction, AIModel, User
from database.models.agent import ScheduleClaim
from app.runtime.agent_runtime import agent_runtime
from main import app
from test.browser_connections import BrowserConnections


def capture(case, video):
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    assert (frontend / ".next/BUILD_ID").is_file(), "Build the production console first"
    # Only the status response is simulated. No actual scheduler or model is started.
    status = dict(agent_runtime.get_status(), running=True, scheduler_alive=True)
    case.enterContext(patch.object(agent_runtime, "get_status", return_value=status))
    with case.sessions.begin() as db:
        db.execute(delete(ScheduleClaim))
        db.execute(delete(AgentAction).where(AgentAction.status != "completed"))
        db.execute(update(Agent).values(name="Release summary", model="Local 8B", instructions="Review this week's changes."))
        db.execute(update(User).where(User.id == case.owner).values(name="Mira Patel"))
        db.execute(update(AIModel).values(name="Local 8B", filename="local-8b.gguf"))
        db.execute(update(AgentAction).values(agent_name="Release summary"))
        for name in ["Research assistant", "Inbox digest", "Project notes"]:
            db.add(Agent(owner_id=case.owner, model_id=case.model_id, name=name, model="Local 8B",
                         instructions="Prepare a short update and include references."))
    api = case.enterContext(socket.socket())
    api.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="warning"))
    worker = Thread(target=server.run, kwargs={"sockets": [api]}, daemon=True)
    worker.start()
    case.addCleanup(worker.join, 10)
    case.addCleanup(setattr, server, "should_exit", True)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    ORIGINS.append(origin)
    case.addCleanup(ORIGINS.remove, origin)
    web = subprocess.Popen(["node", "node_modules/next/dist/bin/next", "start",
                            "-H", "127.0.0.1", "-p", str(port)], cwd=frontend)
    case.addCleanup(web.wait, 10)
    case.addCleanup(web.terminate)
    for _ in range(150):
        with socket.socket() as probe:
            if server.started and probe.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(.1)
    else:
        raise RuntimeError("Disposable servers failed to start")
    data = dict(origin=origin, api=api.getsockname()[1], password=case.password,
                root=str(case.root), video=video)
    subprocess.run(["node", "../backend/test/capture-tour.cjs"], cwd=frontend, check=True,
                   input=json.dumps(data), text=True, timeout=180)


if __name__ == "__main__":
    BrowserConnections.setUpClass()
    case = BrowserConnections("test_permissions")
    try:
        case.setUp()
        capture(case, "--video" in sys.argv)
    finally:
        case.doCleanups()
        BrowserConnections.tearDownClass()
