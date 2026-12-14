"""Measure query counts, warm latency, response bytes and Python allocation peaks on disposable SQLite."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc
from uuid import UUID

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, insert
from sqlalchemy.orm import Session

from app.features.agents.controller import get_agent_actions_controller
from app.features.agents.dashboard import dashboard
from app.features.agents.activity import history
from database.models import Agent, AgentAction, AIModel, User


def seed(engine):
    owner, model = UUID(int=1), UUID(int=2)
    agent_ids = [UUID(int=i + 10) for i in range(30)]
    with Session(engine) as db:
        db.add(User(id=owner, name="Example", email="fixture@example.com", password_hash="unused"))
        db.add(AIModel(id=model, name="Fixture", repo_id="local", filename="fixture.gguf", file_path="example"))
        db.flush()
        db.add_all(Agent(id=key, name=f"Agent {i}", owner_id=owner, model_id=model, instructions="Test")
                   for i, key in enumerate(agent_ids))
        db.flush()
        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        payload = json.dumps([{"name": "read_file", "result": {"content": "x" * 1024}}])
        for start in range(0, 12000, 500):
            db.execute(insert(AgentAction), [
                dict(id=UUID(int=i + 1), agent_id=agent_ids[i % len(agent_ids)],
                     status="failed" if i % 11 == 0 else "completed", tool_calls=payload,
                     tool_calls_count=1, final_output="a" * 1024, created_at=now - timedelta(minutes=i))
                for i in range(start, start + 500)
            ])
        db.commit()
    return owner, agent_ids[0]


def measure(engine, label, query):
    count = 0

    def statement(*args):
        nonlocal count
        count += 1

    def read():
        with Session(engine) as db:
            data = query(db)
            return len(data.model_dump_json().encode() if hasattr(data, "model_dump_json")
                       else json.dumps(data, default=str, separators=(",", ":")).encode())

    event.listen(engine, "before_cursor_execute", statement)
    try:
        read()
        elapsed = []
        for _ in range(9):
            count = 0
            start = perf_counter()
            size = read()
            elapsed.append((perf_counter() - start) * 1000)
        count = 0
        tracemalloc.start()
        read()
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        print(label, "queries", count, "median ms", round(median(elapsed), 2),
              "peak KiB", round(peak / 1024), "bytes", size)
    finally:
        event.remove(engine, "before_cursor_execute", statement)


def benchmark():
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{Path(tmp) / 'workspace.db'}")
        try:
            with engine.begin() as conn:
                config.attributes["connection"] = conn
                command.upgrade(config, "chat_turns")
            owner, agent = seed(engine)
            measure(engine, "dashboard before indexes", lambda db: dashboard(db, owner, "", "all", 0, 10))
            measure(engine, "full actions", lambda db: get_agent_actions_controller(db, agent, 50))
            with engine.begin() as conn:
                config.attributes["connection"] = conn
                command.upgrade(config, "workspace_pages")
            measure(engine, "dashboard after indexes", lambda db: dashboard(db, owner, "", "all", 0, 10))
            measure(engine, "summaries", lambda db: history(db, owner, agent, "all", 0, "", 0, 50))
        finally:
            engine.dispose()


if __name__ == "__main__":
    benchmark()
