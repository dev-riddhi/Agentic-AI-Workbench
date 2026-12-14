"""Authorization and audit operations for the single-process SQLite installation."""
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.features.user import controller, session
from database.database import get_db
from database.models import RefreshToken, User
from database.models.team import Membership, Permission, SharedAgent, TeamEvent

Actor = Annotated[User, Depends(controller.get_current_user)]
Database = Annotated[Session, Depends(get_db)]
MANAGERS = ("owner", "admin")


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def begin(db: Session, actor: User, *, write=True):
    # Keep permission checks and mutations in one serialized SQLite transaction.
    db.connection().exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
    if not db.scalar(select(RefreshToken.id).where(
        RefreshToken.id == actor._session_id, RefreshToken.user_id == actor.id,
        RefreshToken.revoked.is_(False), RefreshToken.expires_at > now(),
    )):
        raise HTTPException(401, "Session expired.")


def transaction(request: Request, response: Response, db: Database, actor: Actor):
    response.headers["Cache-Control"] = "private, no-store"
    begin(db, actor, write=request.method != "GET")


def confirm(request, db, user, password):
    with session.attempts.check(request, user.email):
        controller.reauthenticate(db, user, password)


def membership(db: Session, team_id: UUID, user_id: UUID, *, manage=False) -> Membership:
    seat = db.scalar(select(Membership).where(
        Membership.team_id == team_id, Membership.user_id == user_id, Membership.role != "pending"))
    if not seat:
        raise HTTPException(404, "Team not found.")
    if manage and seat.role not in MANAGERS:
        raise HTTPException(403, "Team manager access required.")
    return seat


def agent_for(db: Session, seat: Membership, agent_id: UUID, *, edit=False):
    agent = db.get(SharedAgent, agent_id)
    if not agent or agent.team_id != seat.team_id:
        raise HTTPException(404, "Shared agent not found.")
    if seat.role not in MANAGERS:
        grant = db.get(Permission, (agent.id, seat.id))
        if not grant:
            raise HTTPException(404, "Shared agent not found.")
        if grant.access == "view" or (edit and grant.access != "edit"):
            raise HTTPException(403, "This agent needs a higher permission.")
    return agent


def audit_invitation(db, seat, actor, action):
    # Do not reveal an invitee’s profile or account ID before they join.
    declining = actor.id == seat.user_id
    db.add(TeamEvent(team_id=seat.team_id, created_at=now(),
                     actor_id=seat.id if declining else actor.id, actor="Invitee" if declining else actor.name,
                     action=action, target_id=seat.id, target="Invitation"))


def audit(db, team_id, user, action, target, *, member_id=None):
    db.add(TeamEvent(team_id=team_id, created_at=now(), actor_id=user.id, actor=user.name,
                     action=action, target_id=target.id, target=target.name,
                     member_id=member_id, revision=getattr(target, "revision", None)))


def clear_access(db, seat):
    db.execute(delete(Permission).filter_by(membership_id=seat.id))
    db.execute(delete(Membership).filter_by(team_id=seat.team_id, role="pending", invited_by=seat.user_id))
    seat.stamp = uuid4()


def directory_change(db, actor, user, *, removing=False):
    """Called under the directory's password confirmation lock."""
    for seat in db.scalars(select(Membership).filter_by(user_id=user.id)).all():
        if seat.role == "owner":
            raise HTTPException(409, "Transfer team ownership or close the team first.")
        if seat.role != "pending" and not removing:
            raise HTTPException(409, "Team members must use personal password recovery or leave their teams first.")
        if seat.role == "pending":
            audit_invitation(db, seat, actor, "Cancelled invitation")
        else:
            audit(db, seat.team_id, actor, "Removed account", user)
        clear_access(db, seat)
        db.delete(seat)
