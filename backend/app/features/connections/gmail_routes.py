"""Consent and resource selection for one Gmail account per owner."""
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.connectors import gmail, google_oauth as oauth
from app.features.connections.routes import Actor, Database, prevent_caching, remove_grant, save_grant
from app.features.settings.model import get_is_testing
from database.models import Agent, Connection

router = APIRouter(prefix="/connections/gmail", dependencies=[Depends(prevent_caching)])


class Ticket(BaseModel):
    ticket: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(pattern=gmail.LABEL)
    thread_id: str | None = Field(default=None, pattern=gmail.ID)


def account(db: Database, user: Actor):
    return db.scalar(select(Connection).filter_by(owner_id=user.id, provider=gmail.PROVIDER))


def owned(connection_id: UUID, db: Database, user: Actor) -> Connection:
    item = account(db, user)
    if not item or item.id != connection_id:
        raise HTTPException(404, "Account unavailable")
    return item


Current = Annotated[Connection, Depends(owned)]


@contextmanager
def local_mode(db):
    if get_is_testing(db):
        raise HTTPException(409, "Switch off Gemini testing before using Gmail.")
    try:
        yield
    except oauth.Unavailable as exc:
        raise HTTPException(409, str(exc)) from None


@router.get("")
def status(db: Database, user: Actor):
    item = account(db, user)
    email = None
    try:
        oauth.config()
        if item:
            email = oauth.credentials(item)["email"]
        ready = True
    except oauth.Unavailable:
        ready = False
    return dict(configured=ready, id=item.id if item else None, email=email)


@router.post("/start")
def start(db: Database, user: Actor):
    if account(db, user):
        raise HTTPException(409, "Disconnect the current account first.")
    with local_mode(db):
        return {"url": oauth.start(user.id, user._session_id)}


@router.get("/callback", include_in_schema=False)
def callback(request: Request):
    params = request.query_params
    request.scope["query_string"] = b""  # Keep the authorization code out of the access log.
    ticket = oauth.callback(params.get("state", ""), "" if "error" in params else params.get("code", ""))
    return RedirectResponse("http://127.0.0.1:3000/connections#gmail=" + ticket, status_code=303,
                            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.post("/finish", status_code=201)
def finish(body: Ticket, db: Database, user: Actor):
    if account(db, user):
        raise HTTPException(409, "Account already connected.")
    item = Connection(id=uuid4(), owner_id=user.id, provider=gmail.PROVIDER, alias="Gmail", binding="oauth")
    with local_mode(db):
        oauth.finish(item, user._session_id, body.ticket)
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account already connected.") from None
    return {"id": item.id}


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


@router.delete("/{connection_id}/grants/{agent_id}", status_code=204)
def revoke(item: Current, db: Database, agent_id: UUID):
    remove_grant(db, item, agent_id)


@router.delete("/{connection_id}")
def disconnect(item: Current, db: Database):
    try:
        refresh = oauth.credentials(item)["refresh"]
    except oauth.Unavailable:
        refresh = None
    db.delete(item)
    db.commit()
    if refresh:
        try:
            oauth.revoke(refresh)
            return {"revoked": True}
        except oauth.Unavailable:
            pass
    return {"revoked": False}
