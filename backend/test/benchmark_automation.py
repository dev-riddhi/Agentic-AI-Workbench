"""Read, back up and restore a synthetic queue. Never opens the workstation database."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.features.automation import drafts
from app.features.automation.routes import queue
from database.models import User


def backup(source, target):
    with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(target)) as copy:
        original.backup(copy)


def exercise(root):
    source = root / "fixture.db"
    engine = create_engine(f"sqlite:///{source}")
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    actor = SimpleNamespace(id=uuid4())
    try:
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
        with Session(engine) as db:
            db.add(User(id=actor.id, name="Owner", email="owner@example.org", password_hash="unused"))
            db.flush()
            for i in range(10_000):
                row = drafts.proposal(actor.id, "draft", {"body": "a" * 1000, "number": i}, 1440)
                if i % 10:
                    row.status = "rejected"
                db.add(row)
                if i % 500 == 499:
                    db.flush()
            db.commit()

        def read(index):
            started = perf_counter()
            with Session(engine) as db:
                result = queue(db, actor, history=bool(index % 2), skip=index % 10 * 10)
                assert len(result["items"]) == 10 and result["more"]
            return (perf_counter() - started) * 1000

        with ThreadPoolExecutor(max_workers=4) as pool:
            times = sorted(pool.map(read, range(100)))
        print(f"100 page reads across four threads, median {median(times):.2f} ms, p95 {times[94]:.2f} ms")
    finally:
        engine.dispose()
    backup(source, root / "backup.db")
    restored = root / "restored.db"
    backup(root / "backup.db", restored)
    with closing(sqlite3.connect(restored)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT count(*) FROM action_requests").fetchone() == (10_000,)
        db.execute("ATTACH DATABASE ? AS original", (str(source),))
        assert not db.execute("SELECT * FROM main.action_requests EXCEPT SELECT * FROM original.action_requests").fetchone()
    print("SQLite restore passed integrity, foreign keys and 10,000 queue row comparisons")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
