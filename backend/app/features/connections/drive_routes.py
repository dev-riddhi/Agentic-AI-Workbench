"""Owner-only file browser and explicit snapshots of selected Drive resources."""
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.connectors import drive
from app.connectors.google_oauth import Missing
from app.features.connections.google_routes import account_router, local_mode
from app.features.connections.routes import Database, save_grant
from database.models import Agent, AgentGrant

router, Current = account_router(drive.PROVIDER)


class Grant(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    resources: list[Annotated[str, Field(max_length=361)]] = Field(min_length=1, max_length=drive.MAX_FILES)
    read: bool


@router.get("/{connection_id}/files")
def files(item: Current, db: Database, parent: Annotated[str, Query(pattern=drive.ID)] = "root",
          cursor: Annotated[str | None, Query(max_length=2048)] = None):
    with local_mode(db):
        return drive.Drive(db, item).browse(parent, cursor)


@router.get("/{connection_id}/grants/{agent_id}")
def selected(item: Current, db: Database, agent_id: UUID):
    grant = db.scalar(select(AgentGrant).join(Agent).where(
        AgentGrant.connection_id == item.id, Agent.id == agent_id, Agent.owner_id == item.owner_id
    ))
    if not grant:
        raise HTTPException(404, "Grant unavailable")
    with local_mode(db):
        reader = drive.Drive(db, item)
        entries = []
        for ref in grant.resources:
            try:
                entry = reader.check(drive.Selection.parse(ref))
                entries.append(dict(ref=ref, name=entry["name"]))
            except Missing:
                entries.append(dict(ref=ref, name=None))
        return entries


@router.put("/{connection_id}/grants/{agent_id}", status_code=204)
def grant(item: Current, db: Database, agent_id: UUID, body: Grant):
    agent = db.scalar(select(Agent).filter_by(id=agent_id, owner_id=item.owner_id))
    if not agent:
        raise HTTPException(404, "Agent not found")
    if agent.tools:
        raise HTTPException(409, "Disable other tools before granting Drive access.")
    with local_mode(db):
        files = [drive.Selection.parse(ref) for ref in body.resources]
        if len({file.file_id for file in files}) != len(files):
            raise HTTPException(422, "Select each file only once.")
        reader = drive.Drive(db, item)
        for file in files:
            reader.check(file)
        actions = ["drive_search", "drive_read"] if body.read else ["drive_search"]
        save_grant(db, item, agent_id, body.resources, actions)
