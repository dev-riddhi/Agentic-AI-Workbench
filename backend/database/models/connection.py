from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Connection(Base):
    __tablename__ = "connections"
    __table_args__ = (UniqueConstraint("owner_id", "provider", "alias"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    provider: Mapped[str] = mapped_column(String(40))
    alias: Mapped[str] = mapped_column(String(64))
    binding: Mapped[str] = mapped_column(String(64))
    encrypted_credentials: Mapped[str | None] = mapped_column(Text, deferred=True)
    grants = relationship("AgentGrant", cascade="all, delete-orphan")


class AgentGrant(Base):
    __tablename__ = "agent_grants"

    # One connection per agent across providers.
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"), primary_key=True)
    connection_id: Mapped[UUID] = mapped_column(ForeignKey("connections.id"), index=True)
    version: Mapped[UUID] = mapped_column(default=uuid4)
    actions: Mapped[list[str]] = mapped_column(JSON)
    resources: Mapped[list[str]] = mapped_column(JSON)
