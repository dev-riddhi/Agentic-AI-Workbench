"""Owner-only calendar inventory and rolling agenda permissions."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.connectors import calendar
from app.features.connections.account_routes import account_router, local_mode
from app.features.connections.routes import Database, save_grant
from database.models import Agent

router, Current = account_router(calendar.PROVIDER)


class Grant(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    calendars: list[Annotated[str, Field(pattern=calendar.KEY)]] = Field(min_length=1, max_length=calendar.MAX_CALENDARS)
    companion_version: str | None = Field(default=None, min_length=36, max_length=36)
    version: str | None = Field(default=None, min_length=36, max_length=36)
    days: Literal[1, 3, 7]
    titles: bool


@router.get("/{connection_id}/calendars")
def calendars(item: Current, db: Database):
    with local_mode(db):
        found, limited = calendar.Schedule(db, item).calendars()
        return dict(entries=[dict(key=key, name=entry.name, zone=entry.zone.key)
                             for key, entry in found.items()], limited=limited)


@router.put("/{connection_id}/grants/{agent_id}", status_code=204)
def grant(item: Current, db: Database, agent_id: UUID, body: Grant):
    agent = db.scalar(select(Agent).filter_by(id=agent_id, owner_id=item.owner_id))
    if not agent:
        raise HTTPException(404, "Agent not found")
    if agent.tools:
        raise HTTPException(409, "Disable ordinary tools before granting access.")
    if len(set(body.calendars)) != len(body.calendars):
        raise HTTPException(422, "Select each calendar only once.")
    with local_mode(db):
        selection = calendar.Selection(tuple(body.calendars), body.days, body.titles)
        calendar.Schedule(db, item).resolve(selection.keys)
        save_grant(db, item, agent_id, selection.refs(), ["calendar_agenda"],
                   companion_version=body.companion_version, version=body.version)
