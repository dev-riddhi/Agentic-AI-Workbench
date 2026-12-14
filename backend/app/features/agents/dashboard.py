"""Bounded workspace queries. Keep prompts and tool results out of the list view."""
from datetime import date, datetime, timedelta, timezone
import json
import re
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.connectors import calendar, drive, github, gmail, notion, uploads
from app.connectors import work_sources as work
from app.connectors.local_notes import Source
from app.datetime_utils import UTCDateTime
from app.runtime.run_history import RunContext
from app.runtime.recovery import PENDING
from database.models import Agent, AgentAction, AgentOutput, AgentTrigger, Runtime


class Day(BaseModel):
    day: date
    runs: int = 0
    completed: int = 0


class Run(BaseModel):
    id: UUID
    agent_id: UUID
    name: str
    status: str
    created_at: UTCDateTime
    execution_time_seconds: float | None


class AgentRow(BaseModel):
    id: UUID
    name: str
    model: str | None
    trigger: AgentTrigger
    next_run_at: UTCDateTime | None
    running: bool
    last_run: Run | None


class Dashboard(BaseModel):
    total: int
    running: int
    scheduled: int
    matched: int
    days: list[Day]
    agents: list[AgentRow]
    recent: list[Run]
    review_count: int
    review: list[Run]


class Artifact(BaseModel):
    id: UUID
    title: str
    output_type: str


class Step(BaseModel):
    name: str
    status: str
    duration_ms: int | None


def _step(call: dict) -> Step:
    status = call.get("status")
    result = call.get("result")
    if status not in ("success", "failed"):
        status = "unknown"
        if isinstance(result, dict) and isinstance(result.get("success"), bool):
            status = "success" if result["success"] else "failed"
    ms = call.get("duration_ms")
    return Step(name=str(call.get("name") or call.get("tool") or "Tool"), status=status,
                duration_ms=ms if type(ms) is int and ms >= 0 else None)


class RunDetail(Run):
    reviewed_at: UTCDateTime | None
    next_run_at: UTCDateTime | None
    run_context: RunContext | None
    execution_id: str | None
    prompt: str | None
    final_output: str
    tool_calls_count: int
    tools: list[str]
    steps: list[Step]
    sources: list[Source]
    gmail_threads: list[str]
    drive_sources: list[drive.Source]
    notion_sources: list[notion.Source]
    calendar_sources: list[calendar.Source]
    github_sources: list[github.Source]
    work_sources: list[work.Source]
    document_sources: list[uploads.Source]
    outputs: list[Artifact]


def dashboard(db: Session, owner: UUID, search: str, group: str, skip: int, limit: int) -> Dashboard:
    mine = Agent.owner_id == owner
    active = Agent.runtime_instances.any(Runtime.status == "running")
    scheduled = Agent.next_run_at.is_not(None)
    total, running, pending = db.execute(
        select(func.count(Agent.id), func.count().filter(active), func.count().filter(scheduled)).where(mine)
    ).one()

    first = datetime.now(timezone.utc).date() - timedelta(days=6)
    days = {str(first + timedelta(days=i)): Day(day=first + timedelta(days=i)) for i in range(7)}
    day = func.date(AgentAction.created_at)
    stats = (
        select(day, func.count(), func.count().filter(AgentAction.status == "completed"))
        .select_from(AgentAction).join(Agent)
        .where(mine, AgentAction.created_at >= first)
        .group_by(day)
    )
    for key, runs, completed in db.execute(stats):
        if key in days:
            days[key].runs = runs
            days[key].completed = completed

    filters = [mine]
    if search.strip():
        term = search.strip()
        filters.append(or_(Agent.name.icontains(term, autoescape=True), Agent.model.icontains(term, autoescape=True)))
    if group == "running":
        filters.append(active)
    elif group == "scheduled":
        filters.append(scheduled)
    elif group == "manual":
        filters.append(Agent.trigger == AgentTrigger.MANUAL)
    matched = total if len(filters) == 1 else db.scalar(select(func.count(Agent.id)).where(*filters))
    order = (AgentAction.created_at.desc(), AgentAction.id.desc())
    latest = (
        select(AgentAction.id).where(AgentAction.agent_id == Agent.id)
        .order_by(*order).limit(1).correlate(Agent).scalar_subquery()
    )
    columns = (AgentAction.id, AgentAction.status, AgentAction.created_at, AgentAction.execution_time_seconds)
    rows = (
        select(Agent.id, Agent.name, Agent.model, Agent.trigger, Agent.next_run_at, active, *columns)
        .outerjoin(AgentAction, AgentAction.id == latest)
        .where(*filters).order_by(Agent.created_at.desc(), Agent.id).offset(skip).limit(limit)
    )
    agents = []
    for key, name, model, trigger, due, live, action, status, created, seconds in db.execute(rows):
        last = Run(id=action, agent_id=key, name=name, status=status, created_at=created,
                   execution_time_seconds=seconds) if action else None
        agents.append(AgentRow(id=key, name=name, model=model, trigger=trigger,
                               next_run_at=due, running=live, last_run=last))

    recent = (
        select(Agent.id.label("agent_id"), Agent.name, *columns).join(AgentAction)
        .where(mine).order_by(*order).limit(5)
    )
    review = (
        select(Agent.id.label("agent_id"), Agent.name, *columns, func.count().over().label("pending_count"))
        .join(AgentAction).where(mine, *PENDING).order_by(AgentAction.created_at, AgentAction.id).limit(5)
    )
    reviews = db.execute(review).mappings().all()
    review_count = reviews[0]["pending_count"] if reviews else 0
    return Dashboard(total=total, running=running, scheduled=pending, matched=matched,
                     review_count=review_count, review=reviews,
                     days=list(days.values()), agents=agents, recent=db.execute(recent).mappings().all())


def run_detail(db: Session, agent_id: UUID, action_id: UUID) -> RunDetail:
    action = db.scalar(select(AgentAction).where(AgentAction.id == action_id, AgentAction.agent_id == agent_id))
    if not action:
        raise HTTPException(status_code=404, detail="Run not found")
    try:
        calls = json.loads(action.tool_calls or "[]")
    except ValueError:
        calls = []
    steps = [_step(c) for c in calls if isinstance(c, dict)] if isinstance(calls, list) else []
    sources = []
    drive_sources = []
    notion_sources = []
    calendar_sources = []
    github_sources = []
    work_sources = []
    document_sources = []
    batches = {"documents_search": ("document_sources", uploads.Source, document_sources),
               "calendar_agenda": ("calendar_sources", calendar.Source, calendar_sources),
               "github_digest": ("github_sources", github.Source, github_sources),
               "github_read": ("github_sources", github.Source, github_sources)}
    batches.update({action: ("work_sources", work.Source, work_sources) for action in work.ACTION.values()})
    readers = {"notes_read": (Source, sources), "drive_read": (drive.Source, drive_sources),
               "notion_read": (notion.Source, notion_sources)}
    mail = []
    for call in calls if isinstance(calls, list) else []:
        if isinstance(call, dict) and str(call.get("name")) in batches:
            key, schema, target = batches[call["name"]]
            result = call.get("result")
            if isinstance(result, dict) and result.get("success") and isinstance(result.get(key), list):
                for value in result[key]:
                    try:
                        source = schema.model_validate(value)
                    except ValidationError:
                        continue
                    if source not in target:
                        target.append(source)
        if isinstance(call, dict) and call.get("name") == "gmail_get_thread":
            result = call.get("result")
            if isinstance(result, dict) and result.get("success"):
                thread = result.get("thread_id")
                if isinstance(thread, str) and re.fullmatch(gmail.ID, thread) and thread not in mail:
                    mail.append(thread)
        if isinstance(call, dict) and str(call.get("name")) in readers:
            result = call.get("result")
            if isinstance(result, dict) and result.get("success"):
                try:
                    schema, target = readers[call["name"]]
                    source = schema.model_validate(result.get("source"))
                except ValidationError:
                    continue
                if source not in target:
                    target.append(source)
    outputs = select(AgentOutput.id, AgentOutput.title, AgentOutput.output_type).where(
        AgentOutput.agent_id == agent_id, AgentOutput.action_id == action.id
    )
    return RunDetail(
        id=action.id, agent_id=agent_id, name=action.agent_name or action.agent.name,
        reviewed_at=action.reviewed_at, next_run_at=action.agent.next_run_at,
        run_context=action.run_context, status=action.status, created_at=action.created_at, execution_id=action.execution_id,
        execution_time_seconds=action.execution_time_seconds, prompt=action.prompt,
        final_output=action.final_output, tools=[step.name for step in steps],
        steps=steps, sources=sources, tool_calls_count=action.tool_calls_count,
        document_sources=document_sources, work_sources=work_sources,
        github_sources=github_sources, calendar_sources=calendar_sources, gmail_threads=mail, drive_sources=drive_sources, notion_sources=notion_sources,
        outputs=db.execute(outputs).mappings().all(),
    )
