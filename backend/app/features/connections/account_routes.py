"""Create separate account routes for each hosted provider."""
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.connectors import consent, google_oauth, notion_oauth
from app.features.connections.routes import Actor, Database, prevent_caching, remove_grant
from app.features.settings.model import get_is_testing
from database.models import Connection


class Ticket(BaseModel):
    ticket: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


@contextmanager
def local_mode(db):
    if get_is_testing(db):
        raise HTTPException(409, "Switch off Gemini testing before using hosted connections.")
    try:
        yield
    except consent.Unavailable as exc:
        raise HTTPException(409, str(exc)) from None


def account_router(provider: str):
    oauth = notion_oauth if provider == "notion" else google_oauth
    label = {"gmail": "Gmail", "drive": "Drive", "notion": "Notion", "calendar": "Calendar"}[provider]
    router = APIRouter(prefix=f"/connections/{provider}", dependencies=[Depends(prevent_caching)])

    def account(db: Database, user: Actor):
        return db.scalar(select(Connection).filter_by(owner_id=user.id, provider=provider))

    def owned(connection_id: UUID, db: Database, user: Actor) -> Connection:
        item = account(db, user)
        if not item or item.id != connection_id:
            raise HTTPException(404, "Account unavailable")
        return item

    Current = Annotated[Connection, Depends(owned)]

    @router.get("")
    def status(db: Database, user: Actor):
        item = account(db, user)
        name = None
        try:
            oauth.config(provider)
            if item:
                name = oauth.credentials(item)["workspace" if provider == "notion" else "email"]
            ready = True
        except consent.Unavailable:
            ready = False
        result = dict(configured=ready, id=item.id if item else None)
        result["workspace" if provider == "notion" else "email"] = name
        return result

    @router.post("/start")
    def start(db: Database, user: Actor):
        if account(db, user):
            raise HTTPException(409, "Disconnect the current account first.")
        with local_mode(db):
            return {"url": oauth.start(user.id, user._session_id, provider)}

    @router.get("/callback", include_in_schema=False)
    def callback(request: Request):
        params = request.query_params
        request.scope["query_string"] = b""  # Keep the authorization code out of the access log.
        ticket = consent.callback(params.get("state", ""), "" if "error" in params else params.get("code", ""), provider)
        return RedirectResponse(f"http://127.0.0.1:3000/connections#{provider}=" + ticket, status_code=303,
                                headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    @router.post("/finish", status_code=201)
    def finish(body: Ticket, db: Database, user: Actor):
        if account(db, user):
            raise HTTPException(409, "Account already connected.")
        item = Connection(id=uuid4(), owner_id=user.id, provider=provider,
                          alias=label, binding="oauth")
        with local_mode(db):
            oauth.finish(item, user._session_id, body.ticket)
        db.add(item)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Account already connected.") from None
        return {"id": item.id}

    @router.delete("/{connection_id}/grants/{agent_id}", status_code=204)
    def revoke(item: Current, db: Database, agent_id: UUID):
        remove_grant(db, item, agent_id)

    @router.delete("/{connection_id}")
    def disconnect(item: Current, db: Database):
        try:
            token = oauth.credentials(item)["access" if provider == "notion" else "refresh"]
        except consent.Unavailable:
            token = None
        db.delete(item)
        db.commit()
        if token:
            try:
                oauth.revoke(token)
                return {"revoked": True}
            except consent.Unavailable:
                pass
        return {"revoked": False}

    return router, Current
