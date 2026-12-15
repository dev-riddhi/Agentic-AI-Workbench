from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Index, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Authenticator(Base):
    __tablename__ = "authenticators"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    secret: Mapped[bytes]
    pending_family: Mapped[UUID | None]
    expires_at: Mapped[datetime | None]
    last_step: Mapped[int] = mapped_column(BigInteger, default=-1)
    recovery: Mapped[list[str]] = mapped_column(JSON, default=list)


class SecurityEvent(Base):
    __tablename__ = "security_events"
    __table_args__ = (Index("ix_security_events", "user_id", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(60))
    client: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime]
