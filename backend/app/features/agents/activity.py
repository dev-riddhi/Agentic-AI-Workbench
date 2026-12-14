"""Account-scoped activity summaries and read-only schedule previews."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.datetime_utils import UTCDateTime
from app.features.agents.dashboard import Run
from app.runtime.recovery import PENDING
from app.runtime.schedule_parser import first_run, following_run
from database.models import Agent, AgentAction


class HistoryItem(Run):
    tool_calls_count: int


class History(BaseModel):
    total: int
    completed: int
    average_seconds: float | None
    items: list[HistoryItem]


def history(db: Session, owner: UUID, agent_id: UUID | None, outcome: str, days: int,
            search: str, skip: int, limit: int) -> History:
    filters = [Agent.owner_id == owner]
    if agent_id:
        filters.append(Agent.id == agent_id)
    if search.strip():
        filters.append(Agent.name.icontains(search.strip(), autoescape=True))
    if days:
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
        filters.append(AgentAction.created_at >= cutoff)
    if outcome == "review":
        filters.extend(PENDING)
    elif outcome == "issues":
        filters.append(AgentAction.status.not_in(("completed", "cancelled")))
    elif outcome != "all":
        filters.append(AgentAction.status == outcome)

    summary = select(
        func.count(), func.count().filter(AgentAction.status == "completed"),
        func.avg(AgentAction.execution_time_seconds),
    ).select_from(Agent).join(AgentAction).where(*filters)
    total, completed, average = db.execute(summary).one()
    page = select(
        Agent.id.label("agent_id"), Agent.name, AgentAction.id, AgentAction.status,
        AgentAction.created_at, AgentAction.execution_time_seconds, AgentAction.tool_calls_count,
    ).join(AgentAction).where(*filters).order_by(AgentAction.created_at.desc(), AgentAction.id.desc())
    return History(total=total, completed=completed, average_seconds=average,
                   items=db.execute(page.offset(skip).limit(limit)).mappings().all())


class PreviewRequest(BaseModel):
    trigger: Literal["schedule", "onetime"]
    schedule: str = Field(min_length=1, max_length=255)
    agent_id: UUID | None = None


class Preview(BaseModel):
    occurrences: list[UTCDateTime]
    overdue: bool


def preview(db: Session, owner: UUID, body: PreviewRequest, now: datetime) -> Preview:
    """Keep the saved anchor on an unchanged rule, as the update endpoint does."""
    rule = body.schedule.strip()
    anchor = None
    if body.agent_id:
        saved = db.execute(select(Agent.trigger, Agent.schedule, Agent.next_run_at).where(
            Agent.owner_id == owner, Agent.id == body.agent_id,
        )).first()
        if not saved:
            raise HTTPException(404, "Agent not found")
        if saved.trigger.value == body.trigger and saved.schedule == rule:
            anchor = saved.next_run_at
    try:
        # Validate even a stored recurring rule before advancing its clock.
        if body.trigger == "schedule" or anchor is None:
            first = first_run(body.trigger, rule, now)
            anchor = anchor or first
        dates = [anchor]
        while len(dates) < 3 and body.trigger == "schedule":
            dates.append(following_run(rule, dates[-1], max(now, dates[-1])))
        return Preview(occurrences=dates, overdue=anchor <= now)
    except (ValueError, OverflowError):
        raise HTTPException(422, "Check the UTC date, time and interval. One-time runs must be in the future.") from None
