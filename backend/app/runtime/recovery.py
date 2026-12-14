"""Reconcile durable execution markers before dispatch on a single workstation."""
from contextlib import closing, contextmanager
import logging
from pathlib import Path
import sqlite3
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.orm import Session

from database import database
from database.models import Agent, AgentAction, Runtime
from database.models.agent import ScheduleClaim

logger = logging.getLogger(__name__)
PENDING = (AgentAction.status == "interrupted", AgentAction.reviewed_at.is_(None))


@contextmanager
def runtime_owner():
    """Hold an OS-backed SQLite lock on a separate file while this API owns dispatch."""
    path = Path(database.engine.url.database).resolve()
    with closing(sqlite3.connect(str(path) + ".runtime.lock", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise RuntimeError("Cannot acquire the Workbench runtime lock. Use one API process per database.") from exc
        yield


def held(agent_id):
    return select(AgentAction.id).where(AgentAction.agent_id == agent_id, *PENDING).exists()


def _snapshot(configuration: str | None) -> dict | None:
    from app.runtime.run_history import RunContext

    if not configuration:
        return None
    try:
        context = RunContext.model_validate_json(configuration)
    except ValidationError:
        return None
    context.execution_status = "interrupted"
    return context.model_dump(mode="json")


def reconcile(db: Session, execution_id: UUID | None = None) -> int:
    """Run globally only under the startup lock, or for one worker after it has stopped."""
    # SQLAlchemy stores UUIDs as hex in SQLite. Older actions use dashed strings.
    recorded = select(AgentAction.agent_id, func.lower(func.replace(AgentAction.execution_id, "-", ""))).where(
        AgentAction.agent_id.is_not(None), AgentAction.execution_id.is_not(None)
    )
    claims = select(ScheduleClaim, Agent.name).join(Agent, Agent.id == ScheduleClaim.agent_id).where(
        tuple_(ScheduleClaim.agent_id, ScheduleClaim.execution_id).not_in(recorded)
    )
    markers = select(Runtime, Agent.name).join(Agent, Agent.id == Runtime.agent_id)
    cleanup = delete(Runtime)
    if execution_id is not None:
        claims = claims.where(ScheduleClaim.execution_id == execution_id)
        markers = markers.where(Runtime.id == execution_id)
        cleanup = cleanup.where(Runtime.id == execution_id)

    missing = {item.execution_id: (item, name) for item, name in db.execute(claims)}
    claimed_agents = {item.agent_id for item, _ in missing.values()}
    count = 0
    for marker, name in db.execute(markers):
        if marker.status != "running":
            continue
        snapshot = _snapshot(marker.configuration)
        # Before recovery support, runtime IDs were unrelated to execution IDs.
        # Never invent an execution ID or double-count an unmatched legacy claim.
        if snapshot is None and marker.agent_id in claimed_agents:
            continue
        if snapshot is not None:
            missing.pop(marker.id, None)
            if db.scalar(select(AgentAction.id).where(
                AgentAction.agent_id == marker.agent_id,
                AgentAction.execution_id == str(marker.id),
            )):
                continue
        db.add(AgentAction(
            agent_id=marker.agent_id, agent_name=name, status="interrupted",
            execution_id=str(marker.id) if snapshot else None,
            run_context=snapshot, created_at=marker.started_at,
            final_output="Execution stopped without a confirmed result. Some actions may already have taken effect.",
        ))
        count += 1

    for item, name in missing.values():
        db.add(AgentAction(
            agent_id=item.agent_id, agent_name=name, status="interrupted",
            execution_id=str(item.execution_id), created_at=item.scheduled_for,
            final_output="A scheduled occurrence was claimed without a saved result. Work may have started.",
        ))
        count += 1
    db.execute(cleanup)
    db.flush()
    return count


def recover_on_startup():
    from sqlalchemy import update
    from database.models import AIModel, ActionRequest

    with database.SessionLocal.begin() as db:
        db.execute(update(AIModel).where(AIModel.status == "downloading").values(
            status="failed", error_message="Download interrupted. Retry the import.",
        ))
        # A remote write may have succeeded before the process stopped. Never replay it.
        db.execute(update(ActionRequest).where(ActionRequest.status == "sending").values(status="uncertain"))
        count = reconcile(db)
    if count:
        logger.warning("Recovered %d interrupted executions for owner review", count)
