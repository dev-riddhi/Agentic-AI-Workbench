from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, Float, Index, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from .base import Base


class AgentAction(Base):
    __tablename__ = "agent_actions"
    __table_args__ = (
        Index("ix_action_review", "status", "reviewed_at", "agent_id"),
        Index("ix_action_history", "agent_id", "created_at", "id", "status", "execution_time_seconds", "tool_calls_count"),
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )

    agent_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("agents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    agent_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    execution_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )

    run_context: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    prompt: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    final_output: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="completed",
        nullable=False,
    )

    tool_calls_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    tool_calls: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    execution_time_seconds: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    agent = relationship(
        "Agent",
        back_populates="actions",
    )
