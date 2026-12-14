"""Shared agents run one manual local inference, without credentials, tools or personal history."""
from threading import BoundedSemaphore
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from httpx import Client, HTTPError, TimeoutException
from pydantic import Field, StringConstraints
from sqlalchemy import delete, func, select

from app.features.teams.policy import (
    Actor, Database, agent_for, audit, begin, confirm, membership, transaction,
)
from app.features.user.schemas import Confirmation, Input, Name
from app.runtime.bounded import read_until
from app.runtime.model_runtime import model_runtime
from database.models.team import Membership, Permission, SharedAgent, Team

router = APIRouter(prefix="/teams/{team_id}/agents", dependencies=[Depends(transaction)])
_slots = BoundedSemaphore(2)
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class Definition(Input):
    name: Name
    instructions: Text


class Edit(Definition):
    revision: int = Field(ge=1)


class Grant(Confirmation):
    access: Literal["none", "view", "run", "edit"]


class Run(Input):
    prompt: Text
    revision: int = Field(ge=1)


def current(agent, revision):
    if agent.revision != revision:
        raise HTTPException(409, "This agent changed. Refresh and review its instructions.")


@router.post("", status_code=201)
def create(team_id: UUID, data: Definition, db: Database, actor: Actor):
    membership(db, team_id, actor.id, manage=True)
    if db.scalar(select(func.count()).select_from(SharedAgent).filter_by(team_id=team_id)) >= 100:
        raise HTTPException(409, "This team already has 100 shared agents.")
    agent = SharedAgent(id=uuid4(), team_id=team_id, name=data.name, instructions=data.instructions, revision=1)
    db.add(agent)
    audit(db, team_id, actor, "Created agent", agent)
    db.commit()
    return {"id": agent.id}


@router.put("/{agent_id}", status_code=204)
def edit(team_id: UUID, agent_id: UUID, data: Edit, db: Database, actor: Actor):
    agent = agent_for(db, membership(db, team_id, actor.id), agent_id, edit=True)
    current(agent, data.revision)
    agent.name, agent.instructions = data.name, data.instructions
    agent.revision += 1
    audit(db, team_id, actor, "Edited agent", agent)
    db.commit()


@router.delete("/{agent_id}", status_code=204)
def remove(team_id: UUID, agent_id: UUID, data: Confirmation, request: Request, db: Database, actor: Actor):
    agent = agent_for(db, membership(db, team_id, actor.id, manage=True), agent_id)
    confirm(request, db, actor, data.current_password)
    db.execute(delete(Permission).filter_by(agent_id=agent_id))
    audit(db, team_id, actor, "Deleted agent", agent)
    db.delete(agent)
    db.commit()


@router.put("/{agent_id}/access/{key}", status_code=204)
def grant(team_id: UUID, agent_id: UUID, key: UUID, data: Grant, request: Request, db: Database, actor: Actor):
    agent = agent_for(db, membership(db, team_id, actor.id, manage=True), agent_id)
    seat = db.get(Membership, key)
    if not seat or seat.team_id != team_id or seat.role != "member":
        raise HTTPException(404, "Active member not found.")
    confirm(request, db, actor, data.current_password)
    old = db.get(Permission, (agent_id, key))
    if data.access == "none":
        if old:
            db.delete(old)
    elif old:
        old.access = data.access
    else:
        db.add(Permission(agent_id=agent_id, membership_id=key, access=data.access))
    seat.stamp = uuid4()
    audit(db, team_id, actor, "Set access to " + data.access, agent, member_id=seat.user_id)
    db.commit()


def infer(instructions: str, prompt: str) -> str:
    process = model_runtime.process
    if not process or not model_runtime.is_running():
        raise HTTPException(409, "Ask an installation administrator to start a local model.")
    url = f"http://127.0.0.1:{model_runtime.port}/v1/chat/completions"
    messages = [dict(role="system", content=instructions), dict(role="user", content=prompt)]
    with Client(trust_env=False, follow_redirects=False, timeout=20) as client:
        response = client.post(url, json=dict(messages=messages, max_tokens=1024, stream=False))
        response.raise_for_status()
        choice = response.json()["choices"][0]
        answer = choice["message"]["content"]
        if choice.get("finish_reason") == "length" or not isinstance(answer, str) or not answer.strip() or len(answer) > 32000:
            raise ValueError("Incomplete reply")
    if process is not model_runtime.process or not model_runtime.is_running():
        raise HTTPException(409, "The local model changed during the run.")
    return answer


def generate(instructions, prompt):
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, "Team runs are busy. Try again shortly.")
    try:
        try:
            return read_until(lambda: infer(instructions, prompt), monotonic() + 22, None)
        except (TimeoutError, TimeoutException):
            raise HTTPException(504, "Local inference timed out.") from None
        except (HTTPError, KeyError, IndexError, TypeError, ValueError, RuntimeError):
            raise HTTPException(503, "No usable response. Check the local runtime.") from None
    finally:
        _slots.release()


def record_interruption(db, team_id, actor, agent, label):
    # A server-side outcome may outlive the session or agent that initiated it.
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    if db.get(Team, team_id):
        audit(db, team_id, actor, label, agent)
    db.commit()


@router.post("/{agent_id}/run")
def run(team_id: UUID, agent_id: UUID, data: Run, db: Database, actor: Actor):
    seat = membership(db, team_id, actor.id)
    agent = agent_for(db, seat, agent_id)
    current(agent, data.revision)
    stamp, instructions = seat.stamp, agent.instructions
    db.expunge(agent)  # Keep an immutable audit target for failures during edits or deletion.
    audit(db, team_id, actor, "Started run", agent)
    db.commit()  # No database connection or writer lock during inference.
    try:
        answer = generate(instructions, data.prompt)
    except HTTPException:
        record_interruption(db, team_id, actor, agent, "Run failed")
        raise
    original = agent
    # Re-read after commit. Suppress late results after revocation, removal or edits.
    try:
        begin(db, actor)
        seat = membership(db, team_id, actor.id)
        agent = agent_for(db, seat, agent_id)
        current(agent, data.revision)
        if seat.stamp != stamp:
            raise HTTPException(409)
    except HTTPException:
        db.rollback()
        record_interruption(db, team_id, actor, original, "Discarded result")
        raise HTTPException(409, "Access or instructions changed. The response was discarded.") from None
    audit(db, team_id, actor, "Completed run", agent)
    db.commit()
    return {"answer": answer}
