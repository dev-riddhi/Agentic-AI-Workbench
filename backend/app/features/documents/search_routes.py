"""User search, local agent access and saved-run excerpts share one revision check."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.connectors import local_notes as notes, pdf_text, pdf_worker, uploads
from app.features.connections.routes import Actor, Database, prevent_caching, remove_grant, save_grant
from database.models import Agent, Connection

router = APIRouter(prefix="/documents", dependencies=[Depends(prevent_caching)])
References = Annotated[list[Annotated[str, Field(pattern=uploads.REF)]],
                       Field(min_length=1, max_length=uploads.MAX_FILES)]


class Search(uploads.Search):
    document_ids: list[Annotated[UUID, Field(strict=False)]] = Field(min_length=1, max_length=uploads.MAX_FILES)
    resources: References | None = None


class Permission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resources: References
    version: UUID | None = None


def unavailable():
    return HTTPException(409, "A file changed or is unavailable. Use UTF-8 .md or .txt up to 128 KiB or PDFs up to 4 MiB.")


@router.post("/search")
def search(body: Search, db: Database, user: Actor):
    try:
        if body.offset and not body.resources:
            raise notes.Unavailable
        files = uploads.load(db, user.id, body.document_ids, body.resources)
        refs = [text.ref for text in files]
        result = uploads.search(files, body)
        if any(text.pdf for text in files):
            uploads.verify(db, user.id, refs)
        return dict(resources=refs, **result)
    except pdf_text.Unavailable as exc:
        raise HTTPException(409, str(exc)) from None
    except notes.Unavailable:
        raise unavailable() from None


@router.get("/{document_id}/excerpt")
def excerpt(document_id: UUID, revision: Annotated[str, Query(pattern=notes.DIGEST)],
            line: Annotated[int, Query(ge=1, le=notes.MAX_BYTES)],
            start: Annotated[int, Query(ge=0, le=notes.MAX_BYTES)], db: Database, user: Actor,
            page: Annotated[int | None, Query(ge=1, le=pdf_worker.MAX_PAGES)] = None):
    try:
        text, = uploads.selected(db, user.id, [f"{document_id}/{revision}"])
        if text.pdf:
            uploads.verify(db, user.id, [text.ref])
        return uploads.excerpt(text, line, start, page)
    except pdf_text.Unavailable as exc:
        raise HTTPException(409, str(exc)) from None
    except notes.Unavailable:
        raise unavailable() from None


def connection(db: Database, user: Actor):
    return db.scalar(select(Connection).filter_by(owner_id=user.id, provider=uploads.PROVIDER))


@router.put("/grants/{agent_id}", status_code=204)
def grant(agent_id: UUID, body: Permission, db: Database, user: Actor):
    if not db.scalar(select(Agent.id).where(Agent.id == agent_id, Agent.owner_id == user.id)):
        raise HTTPException(404, "Agent not found")
    try:
        files = uploads.selected(db, user.id, body.resources)
        if any(text.pdf for text in files):
            uploads.verify(db, user.id, body.resources)
    except pdf_text.Unavailable as exc:
        raise HTTPException(409, str(exc)) from None
    except notes.Unavailable:
        raise unavailable() from None
    item = connection(db, user)
    if not item:
        item = Connection(owner_id=user.id, provider=uploads.PROVIDER, alias="Documents", binding="workspace")
        db.add(item)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Access changed. Refresh Documents and try again.") from None
    save_grant(db, item, agent_id, body.resources, ["documents_search"],
               version=str(body.version) if body.version else None)


@router.delete("/grants/{agent_id}", status_code=204)
def revoke(agent_id: UUID, db: Database, user: Actor):
    item = connection(db, user)
    if not item:
        raise HTTPException(404, "Grant not found")
    remove_grant(db, item, agent_id)
