"""Teams have their own agents. No link delegates the personal owner's capabilities."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100))


class Membership(Base):
    __tablename__ = "team_members"
    __table_args__ = (
        UniqueConstraint("team_id", "user_id"),
        CheckConstraint("role IN ('pending','member','admin','owner')"),
        Index("ix_team_owner", "team_id", unique=True, sqlite_where=text("role = 'owner'")),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(12))
    invited_by: Mapped[UUID | None]
    expires_at: Mapped[datetime | None]
    stamp: Mapped[UUID] = mapped_column(default=uuid4)


class SharedAgent(Base):
    __tablename__ = "shared_agents"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    instructions: Mapped[str]
    revision: Mapped[int] = mapped_column(default=1)


class Permission(Base):
    __tablename__ = "shared_permissions"
    __table_args__ = (CheckConstraint("access IN ('view','run','edit')"),)
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("shared_agents.id"), primary_key=True)
    membership_id: Mapped[UUID] = mapped_column(ForeignKey("team_members.id"), primary_key=True, index=True)
    access: Mapped[str] = mapped_column(String(8))


class TeamEvent(Base):
    __tablename__ = "team_events"
    __table_args__ = (Index("ix_team_activity", "team_id", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id"))
    created_at: Mapped[datetime]
    actor_id: Mapped[UUID]
    actor: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[UUID]
    target: Mapped[str] = mapped_column(String(100))
    member_id: Mapped[UUID | None]
    revision: Mapped[int | None]
