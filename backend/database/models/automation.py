"""Immutable draft templates and owner decisions. A calendar request never grants agent access."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Index, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Workflow(Base):
    __tablename__ = "workflow_versions"
    __table_args__ = (UniqueConstraint("agent_id", "version"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    version: Mapped[int]
    template: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime]


class Request(Base):
    __tablename__ = "action_requests"
    __table_args__ = (
        Index("ix_review_queue", "owner_id", "status", "created_at", "id"),
        Index("ix_review_history", "owner_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    payload: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    # One draft per run and version. One external attempt per event revision.
    claim: Mapped[str | None] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    decided_at: Mapped[datetime | None]
    receipt: Mapped[str | None] = mapped_column(String(256))
