"""Owner-selected repositories and rolling digest permissions."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.connectors import github
from app.features.connections.account_routes import account_router, local_mode
from app.features.connections.routes import Database, save_grant
from database.models import Agent

router, Current = account_router(github.PROVIDER)


class Grant(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    repositories: list[Annotated[str, Field(pattern=github.KEY)]] = Field(min_length=1, max_length=github.MAX_REPOS)
    companion_version: str | None = Field(default=None, min_length=36, max_length=36)
    version: str | None = Field(default=None, min_length=36, max_length=36)
    days: Literal[1, 7, 30]
    descriptions: bool


@router.get("/{connection_id}/repositories")
def repositories(item: Current, db: Database):
    with local_mode(db):
        found, limited = github.Projects(db, item).repositories()
        return dict(entries=[dict(key=key, name=repo.name, private=repo.private) for key, repo in found.items()],
                    limited=limited)


@router.put("/{connection_id}/grants/{agent_id}", status_code=204)
def grant(item: Current, db: Database, agent_id: UUID, body: Grant):
    agent = db.scalar(select(Agent).filter_by(id=agent_id, owner_id=item.owner_id))
    if not agent:
        raise HTTPException(404, "Agent not found")
    if agent.tools:
        raise HTTPException(409, "Disable ordinary tools before granting access.")
    if len(set(body.repositories)) != len(body.repositories):
        raise HTTPException(422, "Select each repository only once.")
    with local_mode(db):
        selection = github.Selection(tuple(body.repositories), body.days)
        github.Projects(db, item).resolve(selection.keys)
        actions = ["github_digest", "github_read"] if body.descriptions else ["github_digest"]
        save_grant(db, item, agent_id, selection.refs(), actions,
                   companion_version=body.companion_version, version=body.version)
