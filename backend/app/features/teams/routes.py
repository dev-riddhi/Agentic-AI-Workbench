from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import EmailStr
from sqlalchemy import delete, func, select

from app.features.teams.policy import (
    Actor, Database, MANAGERS, audit, audit_invitation, clear_access, confirm, membership, now, transaction,
)
from app.features.user.model import get_user_by_email
from app.features.user.schemas import Confirmation, Input, Name
from database.models import User
from database.models.team import Membership, Permission, SharedAgent, Team, TeamEvent

router = APIRouter(prefix="/teams", dependencies=[Depends(transaction)])


class Create(Input):
    name: Name


class Invite(Confirmation):
    email: EmailStr


class ChangeRole(Confirmation):
    action: Literal["admin", "member", "transfer", "remove"]


class Reply(Input):
    accept: bool


def active():
    return (Membership.role != "pending") | (Membership.expires_at > now())


@router.get("")
def teams(db: Database, actor: Actor):
    rows = db.execute(select(Team, Membership, User.email).join(Membership, Team.id == Membership.team_id)
                      .outerjoin(User, User.id == Membership.invited_by)
                      .where(Membership.user_id == actor.id, active()).order_by(Team.name, Team.id))
    return [dict(id=team.id, name=team.name, role=m.role, membership=m.id, expires_at=m.expires_at,
                 invited_by=email if m.role == "pending" else None)
            for team, m, email in rows]


@router.post("", status_code=201)
def create(data: Create, db: Database, actor: Actor):
    if db.scalar(select(func.count()).select_from(Membership).filter_by(user_id=actor.id, role="owner")) >= 25:
        raise HTTPException(409, "You already own 25 teams.")
    team = Team(id=uuid4(), name=data.name)
    db.add(team)
    db.flush()
    db.add(Membership(team_id=team.id, user_id=actor.id, role="owner"))
    audit(db, team.id, actor, "Created team", team)
    db.commit()
    return {"id": team.id}


@router.get("/{team_id}")
def detail(team_id: UUID, db: Database, actor: Actor):
    seat = membership(db, team_id, actor.id)
    manager = seat.role in MANAGERS
    people = select(Membership, User).join(User).where(Membership.team_id == team_id, active())
    if not manager:
        people = people.where(Membership.role != "pending")
    members = [dict(id=m.id, user_id=user.id if manager and m.role != "pending" else None,
                    name="Invited account" if m.role == "pending" else user.name,
                    email=user.email if manager else None, role=m.role,
                    mine=m.user_id == actor.id, expires_at=m.expires_at)
               for m, user in db.execute(people.order_by(User.name, Membership.id))]
    query = select(Permission).join(SharedAgent).where(SharedAgent.team_id == team_id)
    if not manager:
        query = query.where(Permission.membership_id == seat.id)
    grants = {}
    for grant in db.scalars(query):
        grants.setdefault(grant.agent_id, {})[str(grant.membership_id)] = grant.access
    agents = []
    rows = select(SharedAgent).where(SharedAgent.team_id == team_id)
    if not manager:
        rows = rows.where(SharedAgent.id.in_(grants.keys()))
    for agent in db.scalars(rows.order_by(SharedAgent.name, SharedAgent.id)):
        permissions = grants.get(agent.id, {})
        agents.append(dict(id=agent.id, name=agent.name, instructions=agent.instructions,
                           revision=agent.revision, grants=permissions if manager else {},
                           access="manage" if manager else permissions[str(seat.id)]))
    return dict(id=team_id, name=db.get(Team, team_id).name, role=seat.role, members=members, agents=agents)


@router.get("/{team_id}/activity")
def activity(team_id: UUID, db: Database, actor: Actor, before: int | None = Query(None, ge=1, le=2**63 - 1)):
    membership(db, team_id, actor.id, manage=True)
    events = select(TeamEvent).filter_by(team_id=team_id)
    if before:
        events = events.where(TeamEvent.id < before)
    rows = db.scalars(events.order_by(TeamEvent.id.desc()).limit(31)).all()
    return dict(items=rows[:30], next=rows[29].id if len(rows) > 30 else None)


@router.post("/{team_id}/invite", status_code=204)
def invite(team_id: UUID, data: Invite, request: Request, actor: Actor, db: Database):
    membership(db, team_id, actor.id, manage=True)
    confirm(request, db, actor, data.current_password)
    target = get_user_by_email(db, data.email)
    db.execute(delete(Membership).where(Membership.team_id == team_id, Membership.role == "pending",
                                         Membership.expires_at <= now()))
    if not target or db.scalar(select(Membership.id).filter_by(team_id=team_id, user_id=target.id)):
        raise HTTPException(409, "Check the account email, team members and pending invitations.")
    if db.scalar(select(func.count()).select_from(Membership).filter_by(team_id=team_id)) >= 100:
        raise HTTPException(409, "This team has reached 100 members and pending invitations.")
    pending = Membership(id=uuid4(), team_id=team_id, user_id=target.id, invited_by=actor.id,
                         role="pending", expires_at=now() + timedelta(days=1))
    db.add(pending)
    audit_invitation(db, pending, actor, "Invited member")
    db.commit()


@router.post("/{team_id}/invitations/{key}", status_code=204)
def reply(team_id: UUID, key: UUID, data: Reply, actor: Actor, db: Database):
    seat = db.get(Membership, key)
    if not seat or seat.team_id != team_id or seat.user_id != actor.id or seat.role != "pending" or seat.expires_at <= now():
        raise HTTPException(404, "Invitation unavailable.")
    membership(db, team_id, seat.invited_by, manage=True)
    if data.accept:
        seat.role, seat.invited_by, seat.expires_at = "member", None, None
        audit(db, team_id, actor, "Joined team", actor)
    else:
        db.delete(seat)
        audit_invitation(db, seat, actor, "Declined invitation")
    db.commit()


@router.post("/{team_id}/members/{key}", status_code=204)
def change_member(team_id: UUID, key: UUID, data: ChangeRole, request: Request, db: Database, actor: Actor):
    seat = membership(db, team_id, actor.id)
    other = db.get(Membership, key)
    if not other or other.team_id != team_id:
        raise HTTPException(404, "Member not found.")
    action = data.action
    if other.role == "owner":
        raise HTTPException(409, "Transfer ownership before leaving.")
    if action == "remove":
        allowed = seat == other or seat.role == "owner" or (seat.role == "admin" and other.role != "admin")
    else:
        allowed = seat.role == "owner" and other.role != "pending" and other.role != action
    if not allowed:
        raise HTTPException(403, "This role change is unavailable.")
    confirm(request, db, actor, data.current_password)
    target = db.get(User, other.user_id)
    clear_access(db, other)
    if action == "remove":
        label = "Left team" if seat == other else "Cancelled invitation" if other.role == "pending" else "Removed member"
        db.delete(other)
    elif action == "transfer":
        seat.role, seat.stamp = "admin", uuid4()
        db.flush()  # Release the unique owner slot inside the same transaction.
        other.role = "owner"
        label = "Transferred ownership"
    else:
        other.role = action
        label = "Promoted to admin" if action == "admin" else "Changed to member"
    if other.role == "pending":
        audit_invitation(db, other, actor, label)
    else:
        audit(db, team_id, actor, label, target)
    db.commit()


@router.delete("/{team_id}", status_code=204)
def close(team_id: UUID, data: Confirmation, request: Request, actor: Actor, db: Database):
    seat = membership(db, team_id, actor.id)
    if seat.role != "owner":
        raise HTTPException(403, "Only the owner can close the team.")
    if db.scalar(select(Membership.id).where(Membership.team_id == team_id, Membership.role.in_(("admin", "member")))):
        raise HTTPException(409, "Remove remaining members before closing this team.")
    confirm(request, db, actor, data.current_password)
    db.execute(delete(Permission).where(Permission.agent_id.in_(select(SharedAgent.id).filter_by(team_id=team_id))))
    for table in (TeamEvent, SharedAgent, Membership):
        db.execute(delete(table).filter_by(team_id=team_id))
    db.execute(delete(Team).filter_by(id=team_id))
    db.commit()
