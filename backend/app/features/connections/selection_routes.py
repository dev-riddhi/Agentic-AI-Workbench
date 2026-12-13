"""Shared explicit resource grants for document providers."""
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.connectors.consent import Missing
from app.features.connections.account_routes import account_router, local_mode
from app.features.connections.routes import Database, save_grant
from database.models import Agent, AgentGrant


def selection_router(provider, reader_type, selection_type, resource_id, limit):
    router, Current = account_router(provider)

    class Grant(BaseModel):
        model_config = ConfigDict(strict=True, extra="forbid")
        resources: list[Annotated[str, Field(max_length=361)]] = Field(min_length=1, max_length=limit)
        read: bool

    @router.get("/{connection_id}/grants/{agent_id}")
    def selected(item: Current, db: Database, agent_id: UUID):
        grant = db.scalar(select(AgentGrant).join(Agent).where(
            AgentGrant.connection_id == item.id, Agent.id == agent_id, Agent.owner_id == item.owner_id
        ))
        if not grant:
            raise HTTPException(404, "Grant unavailable")
        with local_mode(db):
            reader = reader_type(db, item)
            entries = []
            for ref in grant.resources:
                try:
                    entry = reader.check(selection_type.parse(ref))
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
            raise HTTPException(409, "Disable other tools before granting access.")
        with local_mode(db):
            resources = [selection_type.parse(ref) for ref in body.resources]
            if len({resource_id(resource) for resource in resources}) != len(resources):
                raise HTTPException(422, "Select each item only once.")
            reader = reader_type(db, item)
            for resource in resources:
                reader.check(resource)
            actions = [provider + "_search"]
            if body.read:
                actions.append(provider + "_read")
            save_grant(db, item, agent_id, body.resources, actions)

    return router, Current
