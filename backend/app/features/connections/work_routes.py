"""Review one resolved source, then grant its stable identity to one agent."""
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.connectors import work_sources as work
from app.features.connections.account_routes import account_router, local_mode
from app.features.connections.routes import Database, save_grant
from database.models import Agent


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    value: str = Field(min_length=1, max_length=1500)


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ref: str = Field(min_length=1, max_length=256)
    version: str | None = Field(default=None, min_length=36, max_length=36)


def work_router(provider):
    router, Current = account_router(provider)

    if provider == "onenote":
        @router.get("/{connection_id}/pages")
        def pages(item: Current, db: Database):
            with local_mode(db), work.valid_response():
                return work.Reader(db, item).pages()

    @router.post("/{connection_id}/lookup")
    def lookup(item: Current, body: Lookup, db: Database):
        with local_mode(db), work.valid_response():
            info = work.Reader(db, item).resolve(body.value, lookup=True)
            return dict(ref=info["ref"], title=info["title"])

    @router.put("/{connection_id}/grants/{agent_id}", status_code=204)
    def grant(item: Current, body: Grant, agent_id: UUID, db: Database):
        if not db.scalar(select(Agent.id).filter_by(id=agent_id, owner_id=item.owner_id)):
            raise HTTPException(404, "Agent not found")
        with local_mode(db), work.valid_response():
            work.Reader(db, item).resolve(body.ref)
            save_grant(db, item, agent_id, [body.ref], [work.ACTION[provider]], version=body.version)

    return router
