"""Gmail label selection and optional thread access."""
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.connectors import gmail
from app.features.connections.account_routes import account_router, local_mode
from app.features.connections.routes import Database, save_grant
from database.models import Agent

router, Current = account_router(gmail.PROVIDER)


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(pattern=gmail.LABEL)
    thread_id: str | None = Field(default=None, pattern=gmail.ID)


@router.get("/{connection_id}/labels")
def labels(item: Current, db: Database):
    with local_mode(db):
        return gmail.Mailbox(db, item).labels()


@router.get("/{connection_id}/threads")
def threads(item: Current, db: Database, label: Annotated[str, Query(pattern=gmail.LABEL)],
            page: Annotated[int, Query(ge=1, le=gmail.MAX_PAGE)] = 1):
    with local_mode(db):
        return gmail.Mailbox(db, item).search(label, gmail.Search(page=page))


@router.put("/{connection_id}/grants/{agent_id}", status_code=204)
def grant(item: Current, db: Database, agent_id: UUID, body: Grant):
    agent = db.scalar(select(Agent).filter_by(id=agent_id, owner_id=item.owner_id))
    if not agent:
        raise HTTPException(404, "Agent not found")
    if agent.tools:
        raise HTTPException(409, "Disable ordinary tools before granting Gmail access.")
    with local_mode(db):
        mailbox = gmail.Mailbox(db, item)
        if body.label not in {row["id"] for row in mailbox.labels()}:
            raise HTTPException(409, "Label unavailable. Refresh Gmail.")
        resources = [body.label]
        actions = ["gmail_search"]
        if body.thread_id:
            mailbox.thread(body.label, body.thread_id, verify_only=True)
            resources.append(body.thread_id)
            actions.append("gmail_get_thread")
        save_grant(db, item, agent_id, resources, actions)
