"""Owner-only approval inbox. A model or scheduler can never claim a remote action."""
from datetime import timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, select, update
from sqlalchemy.exc import IntegrityError

from app.connectors import google_oauth as google
from app.connectors.accounts import Account
from app.features.automation import calendar, drafts
from app.features.connections.account_routes import account_router, local_mode
from app.features.connections.routes import Actor, Database, prevent_caching
from database.models import Agent, AgentAction, Workflow, ActionRequest as Request

router = APIRouter(prefix="/automation", dependencies=[Depends(prevent_caching)])
# Keep write credentials out of the hosted agent connector registry.
editor_router, Current = account_router(calendar.PROVIDER, account_config=Account("Calendar edits", google),
                                        return_page="automation")


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(ge=0)
    template: drafts.Template


class ChooseRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=1)
    run: UUID


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    decision: Literal["approve", "reject"]


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value else None


def view(row):
    status = "expired" if row.status == "pending" and row.expires_at <= drafts.now() else row.status
    return dict(id=row.id, kind=row.kind, status=status, agent_id=row.agent_id,
                payload=row.payload, digest=row.digest, created_at=utc(row.created_at),
                expires_at=utc(row.expires_at), decided_at=utc(row.decided_at), receipt=row.receipt)


def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This version was already used. Refresh the review queue.") from None


def owned(db, owner, agent):
    if not db.scalar(select(Agent.id).filter_by(id=agent, owner_id=owner)):
        raise HTTPException(404, "Agent unavailable.")


def review(db, owner, key):
    row = db.scalar(select(Request).filter_by(id=key, owner_id=owner).execution_options(populate_existing=True))
    if not row:
        raise HTTPException(404, "Request unavailable.")
    if row.digest != drafts.fingerprint(row):
        raise HTTPException(409, "Payload changed. Prepare a new request.")
    return row


def pending(row, body):
    if row.status != "pending" or row.digest != body.digest or row.expires_at <= drafts.now():
        raise HTTPException(409, "Review expired, changed or already decided.")


@router.get("")
def queue(db: Database, user: Actor, history: bool = False, skip: int = Query(default=0, ge=0)):
    active = and_(Request.status == "pending", Request.expires_at > drafts.now())
    rows = db.scalars(select(Request).where(Request.owner_id == user.id, ~active if history else active)
                      .order_by(Request.created_at.desc(), Request.id.desc()).offset(skip).limit(11)).all()
    return dict(items=[view(row) for row in rows[:10]], more=len(rows) > 10)


@router.get("/agents/{agent}")
def workflow(db: Database, user: Actor, agent: UUID):
    owned(db, user.id, agent)
    versions = db.scalars(select(Workflow).filter_by(owner_id=user.id, agent_id=agent)
                          .order_by(Workflow.version.desc()).limit(10))
    runs = db.execute(
        select(AgentAction.id, AgentAction.created_at, func.substr(AgentAction.final_output, 1, 100).label("preview"))
        .filter_by(agent_id=agent, status="completed")
        .order_by(AgentAction.created_at.desc(), AgentAction.id.desc()).limit(10)
    )
    return dict(versions=[dict(version=v.version, template=v.template, created_at=utc(v.created_at))
                          for v in versions],
                runs=[dict(id=r.id, at=utc(r.created_at), preview=r.preview) for r in runs])


@router.put("/agents/{agent}")
def revise(db: Database, user: Actor, agent: UUID, body: Revision):
    # Acquire SQLite's writer lock before checking the version, including a first save.
    db.execute(update(Request).where(Request.owner_id == user.id, Request.agent_id == agent,
                                     Request.status == "pending").values(status="superseded"))
    owned(db, user.id, agent)
    previous = drafts.latest(db, user.id, agent)
    if (previous.version if previous else 0) != body.version:
        raise HTTPException(409, "Workflow changed. Reload the latest version.")
    version = body.version + 1
    db.add(Workflow(owner_id=user.id, agent_id=agent, version=version, template=body.template.model_dump(),
                    created_at=drafts.now()))
    commit(db)
    return {"version": version}


@router.post("/agents/{agent}/drafts", status_code=201)
def prepare(db: Database, user: Actor, agent: UUID, body: ChooseRun):
    # Synchronize with revision changes before rendering the selected run.
    db.execute(update(Workflow).where(Workflow.owner_id == user.id, Workflow.agent_id == agent,
                                      Workflow.version == body.version).values(version=Workflow.version))
    owned(db, user.id, agent)
    flow = drafts.latest(db, user.id, agent)
    if not flow or flow.version != body.version:
        raise HTTPException(409, "Reload the latest workflow.")
    run = db.scalar(select(AgentAction).filter_by(id=body.run, agent_id=agent, status="completed"))
    if not run:
        raise HTTPException(404, "Completed run unavailable.")
    try:
        row = drafts.render(flow, run)
    except ValueError:
        raise HTTPException(409, "Use a non-empty result and a draft under 32,000 characters.") from None
    db.add(row)
    commit(db)
    return view(row)


@editor_router.get("/{connection_id}/events")
def upcoming(db: Database, item: Current):
    with local_mode(db):
        return calendar.Editor(db, item).upcoming()


@editor_router.post("/{connection_id}/reviews", status_code=201)
def rename(db: Database, item: Current, body: calendar.Rename):
    with local_mode(db):
        owner, connection = item.owner_id, item.id
        payload = calendar.Editor(db, item).prepare(body, connection)
        if db.scalar(select(Request.id).filter_by(owner_id=owner, claim=calendar.key(payload))):
            raise HTTPException(409, "This event revision already has an attempt. Check history.")
        row = drafts.proposal(owner, "calendar", payload, 15)
        db.add(row)
        commit(db)
        return view(row)


def editor(db, owner, payload):
    item = calendar.account(db, owner, UUID(payload["connection"]))
    instance = calendar.Editor(db, item)
    if instance.email != payload["account"]:
        raise HTTPException(409, "Account changed. Review the event again.")
    return instance


@router.post("/{key}/decision")
def decide(db: Database, user: Actor, key: UUID, body: Decision):
    owner = user.id
    row = review(db, owner, key)
    pending(row, body)
    remote = body.decision == "approve" and row.kind == "calendar"
    if remote:
        with local_mode(db):
            payload = row.payload
            client = editor(db, owner, payload)
            current = client.current(payload["event"])
            if any(payload[field] != value for field, value in current.items()):
                raise HTTPException(409, "Calendar changed. Reject this request and prepare a new one.")

    # Serialize concurrent decisions and re-read the payload and owner after provider I/O.
    db.execute(update(Request).where(Request.id == key, Request.owner_id == owner,
                                     Request.status == "pending").values(status="pending"))
    row = review(db, owner, key)
    pending(row, body)
    row.decided_at = drafts.now()
    if body.decision == "reject":
        row.status = "rejected"
    elif row.kind == "draft":
        owned(db, owner, row.agent_id)
        flow = drafts.latest(db, owner, row.agent_id)
        if not flow or flow.version != row.payload["version"]:
            raise HTTPException(409, "Workflow changed. Prepare a new draft.")
        row.status = "approved"
    elif remote:
        with local_mode(db):
            account = calendar.account(db, owner, UUID(payload["connection"]))
            if google.credentials(account)["email"] != payload["account"]:
                raise HTTPException(409, "Reconnect and review again.")
            row.claim, row.status = calendar.key(payload), "sending"
    else:
        raise HTTPException(409, "Unsupported action.")
    commit(db)
    if remote:
        # No database transaction spans this write. Recovery treats a crash here as uncertain.
        status, receipt = client.apply(payload)
        db.execute(update(Request).where(Request.id == key, Request.status == "sending")
                   .values(status=status, receipt=receipt))
        commit(db)
    return view(row)


@router.post("/{key}/check")
def check(db: Database, user: Actor, key: UUID):
    row = review(db, user.id, key)
    if row.status != "uncertain" or row.kind != "calendar":
        raise HTTPException(409, "Only an uncertain calendar change can be checked.")
    with local_mode(db):
        payload = row.payload
        current = editor(db, user.id, payload).current(payload["event"])
        if current["etag"] != payload["etag"] and current["before"] == payload["title"]:
            row.status, row.receipt = "observed", current["etag"]
            commit(db)
        return view(row)


@router.get("/{key}/draft")
def download(db: Database, user: Actor, key: UUID):
    row = review(db, user.id, key)
    if row.kind != "draft" or row.status != "approved":
        raise HTTPException(409, "Approve the draft before export.")
    return Response(drafts.export(row.payload), media_type="message/rfc822", headers={
        "Content-Disposition": f'attachment; filename="draft-{row.id}.eml"',
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
    })
