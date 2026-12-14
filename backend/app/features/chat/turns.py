"""Serialize chat writes per conversation, with no open transaction during inference."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from time import monotonic
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.features.chat.schemas import ConversationResponse, SendMessageRequest
from database import database
from database.models import Conversation


def now():
    return datetime.now(timezone.utc)


def owned(db: Session, owner: UUID, key: UUID) -> Conversation:
    row = db.scalar(select(Conversation).where(Conversation.id == key, Conversation.user_id == owner)
                    .execution_options(populate_existing=True))
    if not row:
        raise HTTPException(404, "Conversation not found.")
    return row


def snapshot(row: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=row.id, user_id=row.user_id, model_id=row.model_id, agent_id=row.agent_id,
        model_name=row.model.name if row.model else None, title=row.title or "Conversation",
        revision=row.revision, active_turn_id=row.active_turn_id,
        messages=[{k: v for k, v in m.items() if k != "request_hash"} for m in row.messages],
        created_at=row.created_at, updated_at=row.updated_at,
    )


def fingerprint(req: SendMessageRequest) -> str:
    payload = req.model_dump_json(exclude={"turn_id", "expected_revision"})
    return sha256(payload.encode()).hexdigest()


def existing(row: Conversation, req: SendMessageRequest) -> ConversationResponse | None:
    for message in reversed(row.messages):
        if message.get("role") == "user" and message.get("turn_id") == str(req.turn_id):
            if message.get("request_hash") != fingerprint(req):
                raise HTTPException(409, "This turn ID belongs to a different request.")
            return snapshot(row)
    if row.active_turn_id:
        raise HTTPException(409, "A reply is already in progress. Your message was not sent.")
    if req.expected_revision is not None and req.expected_revision != row.revision:
        raise HTTPException(409, "This conversation has changed. Review the latest reply before sending.")
    return None


@dataclass
class Turn:
    owner: UUID
    key: UUID
    req: SendMessageRequest
    messages: list[dict]
    model_name: str
    testing: bool
    started: float = field(default_factory=monotonic)
    last_save: float | None = None
    finished: bool = False

    def append(self, token: str):
        self.messages[-1]["content"] += token
        if self.last_save is None or monotonic() - self.last_save >= 1:
            self.save("pending")
            self.last_save = monotonic()

    def save(self, status: str):
        if self.finished:
            return
        final = status != "pending"
        reply = {**self.messages[-1], "status": status}
        values = dict(messages=[*self.messages[:-1], reply], updated_at=now())
        if final:
            reply.update(interrupted=status != "completed", latency_ms=round((monotonic() - self.started) * 1000, 2))
            values.update(active_turn_id=None, revision=Conversation.revision + 1)
        with database.SessionLocal.begin() as db:
            changed = db.execute(update(Conversation).where(
                Conversation.id == self.key, Conversation.user_id == self.owner,
                Conversation.active_turn_id == self.req.turn_id,
            ).values(**values))
            if changed.rowcount != 1:
                raise HTTPException(409, "This turn is no longer active.")
        self.finished = final

    def result(self) -> ConversationResponse:
        with database.SessionLocal() as db:
            return snapshot(owned(db, self.owner, self.key))


def claim(db: Session, row: Conversation, req: SendMessageRequest, testing: bool) -> Turn | ConversationResponse:
    messages = list(row.messages)
    stamp = now()
    user = dict(role="user", turn_id=str(req.turn_id), content=req.message,
                timestamp=stamp.isoformat(), request_hash=fingerprint(req))
    # A pre-upgrade unanswered prompt or create-time initial_message can be adopted once.
    if (messages and messages[-1].get("role") == "user" and not messages[-1].get("turn_id")
            and messages[-1].get("content") == req.message):
        messages[-1] = {**messages[-1], **user}
    else:
        messages.append(user)
    messages.append(dict(role="assistant", turn_id=str(req.turn_id), status="pending",
                         content="", timestamp=stamp.isoformat()))
    title = row.title
    if title and (title.startswith("Chat with ") or title == "New Conversation"):
        title = req.message[:35].replace("\n", " ").strip() + ("..." if len(req.message) > 35 else "")

    turn = Turn(row.user_id, row.id, req, messages, row.model.name, testing)
    changed = db.execute(update(Conversation).where(
        Conversation.id == row.id, Conversation.user_id == row.user_id,
        Conversation.revision == row.revision, Conversation.active_turn_id.is_(None),
    ).values(messages=messages, title=title, updated_at=stamp, active_turn_id=req.turn_id,
             revision=row.revision + 1).execution_options(synchronize_session=False))
    if changed.rowcount != 1:
        db.rollback()
        replay = existing(owned(db, turn.owner, turn.key), req)
        if replay:
            return replay
        raise HTTPException(409, "Conversation changed. Refresh before sending.")
    db.commit()
    return turn


def recover_chat_turns():
    """Called only while holding API ownership, before serving requests."""
    with database.SessionLocal.begin() as db:
        for row in db.scalars(select(Conversation).where(Conversation.active_turn_id.is_not(None))):
            messages = list(row.messages)
            if (not messages or messages[-1].get("turn_id") != str(row.active_turn_id)
                    or messages[-1].get("role") != "assistant"):
                raise RuntimeError("Active chat turn does not match its saved reply.")
            messages[-1] = {**messages[-1], "status": "interrupted", "interrupted": True}
            row.messages = messages
            row.active_turn_id = None
            row.revision += 1
            row.updated_at = now()
