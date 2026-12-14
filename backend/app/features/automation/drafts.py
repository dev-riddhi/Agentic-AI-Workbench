"""Render a saved result as literal text. No expression evaluation or network calls."""
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import SMTP
from hashlib import sha256
import json
import re
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from database.models import Agent, AgentAction
from database.models.automation import Request, Workflow

MAX_BODY = 32_000
HEADER = r"^[^\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]+$"


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def digest(*values):
    data = json.dumps(values, sort_keys=True, separators=(",", ":"), default=str)
    return sha256(data.encode()).hexdigest()


def fingerprint(item):
    return digest(item.id, item.owner_id, item.agent_id, item.kind, item.payload, item.expires_at)


def proposal(owner, kind, payload, minutes, *, agent=None, claim=None):
    created = now()
    row = Request(id=uuid4(), owner_id=owner, agent_id=agent, kind=kind, payload=payload, claim=claim,
                  status="pending", created_at=created, expires_at=created + timedelta(minutes=minutes))
    row.digest = fingerprint(row)
    return row


class Template(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    recipient: str = Field(max_length=254)
    subject: str = Field(min_length=1, max_length=180, pattern=HEADER)
    body: str = Field(min_length=1, max_length=4000)
    scheduled: bool = False

    @field_validator("subject")
    @classmethod
    def plain_subject(cls, value):
        if not value.strip() or value != value.strip() or "=?" in value:
            raise ValueError("Use a plain subject without encoded words or surrounding spaces")
        return value

    @field_validator("recipient")
    @classmethod
    def single_address(cls, value):
        local, _, domain = value.partition("@")
        if (not re.fullmatch(r"[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*", local) or len(local) > 64
                or "." not in domain or not all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", s)
                                               for s in domain.split("."))):
            raise ValueError("Use one plain email address")
        return value

    @field_validator("body")
    @classmethod
    def placeholder(cls, value):
        if value.count("{{result}}") != 1 or "\0" in value:
            raise ValueError("Include {{result}} once")
        return value.replace("\r\n", "\n").replace("\r", "\n")


def latest(db, owner, agent):
    return db.scalar(select(Workflow).filter_by(owner_id=owner, agent_id=agent)
                     .order_by(Workflow.version.desc()).limit(1))


def render(flow, run):
    template = Template.model_validate(flow.template)
    text = run.final_output.replace("\r\n", "\n").replace("\r", "\n")
    body = template.body.replace("{{result}}", text)
    if not text.strip() or len(body) > MAX_BODY or "\0" in body:
        raise ValueError("Result empty or too large for a draft.")
    payload = dict(recipient=template.recipient, subject=template.subject, body=body, version=flow.version,
                   agent=run.agent_name, run=str(run.id), execution=run.execution_id)
    return proposal(flow.owner_id, "draft", payload, 1440, agent=flow.agent_id,
                    claim=digest("draft", flow.id, run.id))


def scheduled_draft(db, run: AgentAction):
    if run.status != "completed" or (run.run_context or {}).get("trigger") not in ("schedule", "onetime"):
        return
    owner = db.scalar(select(Agent.owner_id).where(Agent.id == run.agent_id))
    flow = latest(db, owner, run.agent_id)
    if flow and flow.template.get("scheduled") is True:
        db.add(render(flow, run))


def export(payload):
    mail = EmailMessage(policy=SMTP)
    mail["X-Unsent"] = "1"
    mail["To"] = payload["recipient"]
    mail["Subject"] = payload["subject"]
    mail.set_content(payload["body"], charset="utf-8", cte="base64")
    return mail.as_bytes()
