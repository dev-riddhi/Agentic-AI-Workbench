"""Claim a UTC occurrence before starting any agent work."""
from datetime import datetime
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.runtime.recovery import held
from app.runtime.schedule_parser import following_run
from database.models import Agent, AgentTrigger, User
from database.models.agent import ScheduleClaim


class Occurrence(NamedTuple):
    agent_id: UUID
    schedule: str
    due: datetime
    trigger: AgentTrigger


def due_occurrences(db: Session, now: datetime, limit: int = 32) -> list[Occurrence]:
    statement = (
        select(Agent.id, Agent.schedule, Agent.next_run_at, Agent.trigger)
        .join(User, User.id == Agent.owner_id)
        .where(
            Agent.trigger.in_([AgentTrigger.ONETIME, AgentTrigger.SCHEDULE]),
            Agent.next_run_at <= now,
            ~held(Agent.id),
        )
        .order_by(Agent.next_run_at, Agent.id)
        .limit(limit)
    )
    return [Occurrence(*row) for row in db.execute(statement)]


def claim(db: Session, item: Occurrence, now: datetime, execution_id: UUID) -> bool:
    """Caller commits both writes together, before invoking a model or tool."""
    if item.due > now:
        return False
    result = db.execute(
        update(Agent)
        .where(
            Agent.id == item.agent_id,
            Agent.next_run_at == item.due,
            Agent.schedule == item.schedule,
            Agent.trigger == item.trigger,
            Agent.trigger != AgentTrigger.MANUAL,
            ~held(Agent.id),
        )
        .values(next_run_at=following_run(item.schedule, item.due, now))
    )
    if not result.rowcount:
        return False
    inserted = db.execute(
        insert(ScheduleClaim)
        .values(agent_id=item.agent_id, scheduled_for=item.due, execution_id=execution_id)
        .on_conflict_do_nothing(index_elements=["agent_id", "scheduled_for"])
    )
    return inserted.rowcount == 1
