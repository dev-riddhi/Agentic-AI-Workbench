"""On-demand checks scoped to one saved grant. Uploaded documents require a local revision check."""
from datetime import datetime, timezone
import re
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import network
from app.connectors import work_sources as work
from app.connectors.accounts import ACCOUNTS
from app.connectors import calendar, consent, drive, github, gmail, local_notes as notes, notion, pdf_text, uploads
from app.features.settings.model import get_is_testing
from database.models import Agent, AgentGrant, Connection


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: UUID


Status = Literal["ok", "missing", "limited", "folder", "setup", "reauthorize",
                 "retry", "testing", "tools", "denied", "offline"]


class Result(BaseModel):
    status: Status
    missing: int = 0
    checked_at: datetime
    next_run_at: datetime | None


def _verify(db: Session, item: Connection, refs: list[str]) -> tuple[Status, int]:
    if item.provider == uploads.PROVIDER:
        deadline = monotonic() + pdf_text.BATCH_SECONDS
        missing = 0
        for ref in refs:
            try:
                if "/ocr/" in ref:
                    uploads.selected(db, item.owner_id, [ref], deadline=deadline)
                uploads.verify(db, item.owner_id, [ref])
            except pdf_text.Unavailable:
                return "retry", 0
            except notes.Unavailable:
                missing += 1
    elif item.provider == notes.PROVIDER:
        root, _ = notes.resolve(item.owner_id, item.alias, item.binding)
        files, limited = notes.scan(root, item.id)
        missing = sum(key not in files for key in refs)
        if missing and limited:
            return "limited", 0
    elif item.provider in work.ACTION:
        with work.valid_response():
            work.Reader(db, item).resolve(work.selection(item.provider, refs))
        return "ok", 0
    elif item.provider == github.PROVIDER:
        selection = github.Selection.parse(refs)
        found, limited = github.Projects(db, item).repositories()
        missing = sum(key not in found for key in selection.keys)
        if missing and limited:
            return "retry", 0
    elif item.provider == calendar.PROVIDER:
        selection = calendar.Selection.parse(refs)
        found, limited = calendar.Schedule(db, item).calendars()
        missing = sum(key not in found for key in selection.keys)
        if missing and limited:
            return "retry", 0
    elif item.provider == gmail.PROVIDER:
        if len(refs) not in (1, 2) or not re.fullmatch(gmail.LABEL, refs[0]):
            return "missing", len(refs)
        mailbox = gmail.Mailbox(db, item)
        if refs[0] not in {label["id"] for label in mailbox.labels()}:
            return "missing", len(refs)
        if len(refs) == 2:
            mailbox.thread(*refs, verify_only=True)
        return "ok", 0
    else:
        if item.provider == drive.PROVIDER and len(refs) <= drive.MAX_FILES:
            reader, parse = drive.Drive(db, item), drive.Selection.parse
        elif item.provider == notion.PROVIDER and len(refs) <= notion.MAX_PAGES:
            reader, parse = notion.Workspace(db, item), notion.Selection.parse
        else:
            return "setup", 0
        missing = 0
        for ref in refs:
            try:
                reader.check(parse(ref))
            except consent.Missing:
                missing += 1
    return ("missing", missing) if missing else ("ok", 0)


def _probe(db: Session, item: Connection, refs: list[str]) -> tuple[Status, int]:
    if not 1 <= len(refs) <= notes.MAX_GRANT:
        return "setup", 0
    try:
        return _verify(db, item, refs)
    except notes.Unavailable:
        return "folder", 0
    except consent.Configuration:
        return "setup", 0
    except consent.Reauthorize:
        return "reauthorize", 0
    except consent.Denied:
        return "denied", 0
    except consent.Missing:
        return "missing", 1
    except consent.Unavailable:
        return "retry", 0


def check(db: Session, owner: UUID, connection: UUID, agent: UUID, version: UUID) -> Result:
    query = (
        select(Connection, AgentGrant.version, AgentGrant.resources, Agent.next_run_at,
               Agent.agent_tools.any().label("has_tools"))
        .select_from(Connection).join(AgentGrant).join(Agent)
        .where(Connection.owner_id == owner, Connection.id == connection,
               Agent.owner_id == owner, Agent.id == agent)
    )

    def current():
        row = db.execute(query).first()
        if not row:
            raise HTTPException(404, "Grant unavailable")
        if row.version != version:
            raise HTTPException(409, "Grant changed. Refresh Connections.")
        paused = "testing" if get_is_testing(db) else "tools" if row.has_tools else None
        if row.Connection.provider in ACCOUNTS and network.local_only():
            paused = "offline"
        return row, paused

    row, status = current()
    missing = 0
    if not status:
        status, missing = _probe(db, row.Connection, row.resources)
        # A slow request can race edits, disconnects or a switch to remote inference.
        db.expire_all()
        row, paused = current()
        if paused:
            status, missing = paused, 0
    return Result(status=status, missing=missing, checked_at=datetime.now(timezone.utc),
                  next_run_at=row.next_run_at)
