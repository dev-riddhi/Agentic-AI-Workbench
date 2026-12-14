from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.connectors import local_notes as notes, uploads, work_sources
from app.features.connections import health, policy
from app.features.settings.model import get_is_testing
from app.features.user.controller import get_current_user
from database.database import get_db
from database.models import Agent, AgentGrant, Connection, User

def prevent_caching(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/connections", dependencies=[Depends(prevent_caching)])
Database = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(get_current_user)]


class Connect(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["local_notes"]
    alias: str = Field(max_length=64)


class Permission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    resources: list[Annotated[str, Field(pattern=notes.DIGEST)]] = Field(min_length=1, max_length=notes.MAX_GRANT)
    read: bool


def owned(connection_id: UUID, db: Database, user: Actor) -> Connection:
    item = db.scalar(select(Connection).filter_by(id=connection_id, owner_id=user.id, provider=notes.PROVIDER))
    if not item:
        raise HTTPException(404, "Connection not found")
    return item


Current = Annotated[Connection, Depends(owned)]


def unavailable():
    return HTTPException(409, "Folder or note unavailable. Check host approval and refresh the list.")


def inventory(item: Connection):
    try:
        root, _ = notes.resolve(item.owner_id, item.alias, item.binding)
        return notes.scan(root, item.id)
    except notes.Unavailable:
        raise unavailable() from None


@router.get("")
def catalog(db: Database, user: Actor):
    agents = db.execute(
        select(Agent.id, Agent.name, Agent.next_run_at, Agent.agent_tools.any().label("has_tools"))
        .where(Agent.owner_id == user.id).order_by(Agent.name)
    ).mappings().all()
    connections = []
    for item in db.scalars(select(Connection).filter_by(owner_id=user.id, provider=notes.PROVIDER)
                           .order_by(Connection.alias)):
        try:
            notes.resolve(user.id, item.alias, item.binding)
            available = True
        except notes.Unavailable:
            available = False
        connections.append(dict(id=item.id, alias=item.alias, provider=item.provider, available=available))
    grants = db.execute(
        select(AgentGrant.agent_id, AgentGrant.connection_id, AgentGrant.version,
               AgentGrant.resources, AgentGrant.actions, Connection.provider)
        .join(Agent).join(Connection, Connection.id == AgentGrant.connection_id)
        .where(Agent.owner_id == user.id, Connection.owner_id == user.id)
    ).mappings().all()
    return dict(owner=user.id, testing=get_is_testing(db), agents=agents, grants=grants,
                providers=[dict(id=notes.PROVIDER, aliases=sorted(notes.approved(user.id)),
                                max_grant=notes.MAX_GRANT)], connections=connections)


@router.post("/{connection_id}/grants/{agent_id}/check")
def check_access(connection_id: UUID, agent_id: UUID, body: health.Check, db: Database, user: Actor) -> health.Result:
    return health.check(db, user.id, connection_id, agent_id, body.version)


@router.post("", status_code=201)
def connect(body: Connect, db: Database, user: Actor):
    try:
        _, binding = notes.resolve(user.id, body.alias)
    except notes.Unavailable:
        raise unavailable() from None
    item = Connection(owner_id=user.id, provider=body.provider, alias=body.alias, binding=binding)
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Already connected") from None
    return {"id": item.id}


@router.delete("/{connection_id}", status_code=204)
def disconnect(item: Current, db: Database):
    db.delete(item)
    db.commit()


@router.get("/{connection_id}/notes")
def list_notes(item: Current):
    files, limited = inventory(item)
    return dict(notes=[dict(id=f.id, title=f.title) for f in files.values()], limited=limited)


@router.get("/{connection_id}/notes/{note_id}")
def preview(item: Current, note_id: str, revision: Annotated[str, Query(pattern=notes.DIGEST)],
            line: Annotated[int, Query(ge=1, le=notes.MAX_BYTES + 1)] = 1):
    files, _ = inventory(item)
    if note_id not in files:
        raise unavailable()
    try:
        return notes.read(item.id, files, notes.Read(note_id=note_id, revision=revision, line=line))
    except notes.Unavailable:
        raise unavailable() from None


@router.put("/{connection_id}/grants/{agent_id}", status_code=204)
def grant(item: Current, agent_id: UUID, body: Permission, db: Database):
    agent = db.scalar(select(Agent).filter_by(id=agent_id, owner_id=item.owner_id))
    if not agent:
        raise HTTPException(404, "Agent not found")
    if agent.tools or get_is_testing(db):
        raise HTTPException(409, "Use local mode and an agent with no other tools.")
    files, _ = inventory(item)
    resources = sorted(set(body.resources))
    try:
        for key in resources:
            files[key].content()
    except (KeyError, notes.Unavailable):
        raise unavailable() from None
    actions = ["notes_search", "notes_read"] if body.read else ["notes_search"]
    save_grant(db, item, agent_id, resources, actions)


def save_grant(db: Session, item: Connection, agent_id: UUID, resources: list[str], actions: list[str],
               *, companion_version: str | None = None, version: str | None = None):
    # Take SQLite's writer lock after provider I/O, even when the agent has no grants.
    # Two simultaneous first saves must never create an unconfirmed pair.
    db.execute(update(AgentGrant).where(AgentGrant.agent_id == agent_id).values(version=AgentGrant.version))
    if not db.scalar(select(Connection.id).filter_by(id=item.id, owner_id=item.owner_id)):
        raise HTTPException(409, "Connection changed. Refresh and try again.")
    if not db.scalar(select(Agent.id).where(
        Agent.id == agent_id, Agent.owner_id == item.owner_id, ~Agent.agent_tools.any()
    )) or get_is_testing(db):
        raise HTTPException(409, "Agent or inference mode changed. Refresh and try again.")
    permission = db.get(AgentGrant, (agent_id, item.id))
    others = db.execute(
        select(AgentGrant.version, Connection.provider, Connection.owner_id).join(Connection)
        .where(AgentGrant.agent_id == agent_id, AgentGrant.connection_id != item.id)
    ).all()
    if (item.provider == uploads.PROVIDER or item.provider in work_sources.ACTION) and permission and not version:
        raise HTTPException(409, "Review the saved selection before replacing it.")
    if others:
        if (len(others) != 1 or others[0].owner_id != item.owner_id
                or {item.provider, others[0].provider} != policy.BRIEFING):
            raise HTTPException(409, "Revoke the previous connection first.")
        if companion_version != str(others[0].version) or version != (str(permission.version) if permission else None):
            raise HTTPException(409, "Refresh Connections and confirm both sources before saving.")
    elif companion_version or (version and (not permission or version != str(permission.version))):
        raise HTTPException(409, "Access changed. Refresh Connections and try again.")
    if not permission:
        permission = AgentGrant(agent_id=agent_id, connection_id=item.id)
        db.add(permission)
    permission.actions = actions
    permission.resources = resources
    permission.version = uuid4()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Access changed. Refresh and try again.") from None


@router.delete("/{connection_id}/grants/{agent_id}", status_code=204)
def revoke(item: Current, agent_id: UUID, db: Database):
    remove_grant(db, item, agent_id)


def remove_grant(db: Session, item: Connection, agent_id: UUID):
    permission = db.get(AgentGrant, (agent_id, item.id))
    if not permission:
        raise HTTPException(404, "Grant not found")
    db.delete(permission)
    db.commit()
