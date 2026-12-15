"""Account-bound authenticator secrets and one-use codes. All claims use the SQLite writer lock."""
from datetime import timedelta
from hashlib import sha256
import os
import secrets
from time import time
from typing import Annotated, Literal
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request
import pyotp
import segno
from pydantic import Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.features.user import codes, controller, session
from app.features.user.schemas import Confirmation
from database.database import get_db
from database.models import Authenticator, RefreshToken, SecurityEvent, User

router = APIRouter(prefix="/me/security")
Actor = Annotated[User, Depends(controller.get_current_user)]
Database = Annotated[Session, Depends(get_db)]
REQUIRED = "Second factor required."


class Verify(Confirmation):
    code: str = Field(min_length=1, max_length=40, repr=False)


def label(request):
    ua = request.headers.get("user-agent", "")[:512]
    for marker, name in (("Edg/", "Edge"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari")):
        if marker in ua:
            return name
    return "Other client"


def event(db, user_id, action, client):
    db.add(SecurityEvent(user_id=user_id, action=action, client=client, created_at=codes.now()))
    db.flush()
    keep = select(SecurityEvent.id).filter_by(user_id=user_id).order_by(SecurityEvent.id.desc()).limit(50)
    db.execute(delete(SecurityEvent).where(SecurityEvent.user_id == user_id, SecurityEvent.id.not_in(keep))
               .execution_options(synchronize_session=False))


def cipher():
    try:
        return Fernet(os.environ["WORKBENCH_MFA_KEY"].encode())
    except (KeyError, ValueError):
        raise HTTPException(503, "Authenticator key unavailable. Contact the workstation administrator.") from None


def digest(code):
    return sha256(code.encode()).hexdigest()


def proof(row: Authenticator, value: str) -> str:
    code = value.strip().replace("-", "").replace(" ", "").lower()
    if len(code) == 20:
        match = next((item for item in row.recovery if secrets.compare_digest(item, digest(code))), None)
        if match:
            row.recovery = [item for item in row.recovery if item != match]
            return "Recovery code"
    if len(code) == 6 and code.isascii() and code.isdigit():
        try:
            secret = cipher().decrypt(row.secret).decode()
        except InvalidToken:
            raise HTTPException(503, "Authenticator key unavailable. Use a recovery code or restore the key.") from None
        otp = pyotp.TOTP(secret)
        step = int(time()) // 30
        for counter in (step, step - 1, step + 1):
            if counter > row.last_step and secrets.compare_digest(otp.generate_otp(counter), code):
                row.last_step = counter
                return "Authenticator"
    raise HTTPException(403, "Invalid or already used code. Try a fresh code.")


def verify_login(db, user_id, code, client):
    row = db.get(Authenticator, user_id)
    if not row or row.pending_family is not None:
        event(db, user_id, "Signed in", client)
        return
    if not code:
        raise HTTPException(401, REQUIRED)
    try:
        method = proof(row, code)
    except HTTPException as exc:
        if exc.status_code == 403:
            event(db, user_id, "Second factor failed", client)
            db.commit()
        raise
    event(db, user_id, method + " sign-in", client)


def current(db, actor):
    row = db.scalar(select(RefreshToken).where(
        RefreshToken.user_id == actor.id, RefreshToken.id == actor._session_id,
        RefreshToken.revoked.is_(False), RefreshToken.expires_at > codes.now()))
    if not row:
        raise HTTPException(401, "Session expired.")
    return row.family_id


@router.get("")
def overview(actor: Actor, db: Database):
    active = current(db, actor)
    row = db.get(Authenticator, actor.id)
    enabled = bool(row and row.pending_family is None)
    try:
        cipher()
        configured = True
    except HTTPException:
        configured = False
    sessions = db.scalars(select(RefreshToken).where(
        RefreshToken.user_id == actor.id, RefreshToken.revoked.is_(False),
        RefreshToken.expires_at > codes.now()).order_by(RefreshToken.expires_at.desc()))
    history = db.scalars(select(SecurityEvent).filter_by(user_id=actor.id).order_by(SecurityEvent.id.desc()).limit(20))
    return dict(enabled=enabled, configured=configured, remaining=len(row.recovery) if enabled else 0,
                sessions=[dict(id=item.family_id, client=item.client or "Other client", current=item.family_id == active,
                               expires_at=item.expires_at) for item in sessions],
                history=[dict(id=item.id, action=item.action, client=item.client, created_at=item.created_at)
                         for item in history])


@router.delete("/sessions/{family}", status_code=204)
def revoke(family: UUID, request: Request, actor: Actor, db: Database):
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    if family == current(db, actor):
        raise HTTPException(409, "Use Sign out for this session.")
    result = db.execute(update(RefreshToken).where(
        RefreshToken.user_id == actor.id, RefreshToken.family_id == family,
        RefreshToken.revoked.is_(False)).values(revoked=True))
    if not result.rowcount:
        raise HTTPException(404, "Session unavailable.")
    event(db, actor.id, "Revoked session", label(request))
    db.commit()


@router.post("/setup")
def setup(data: Confirmation, request: Request, db: Database, actor: Actor):
    with session.attempts.check(request, actor.email):
        controller.reauthenticate(db, actor, data.current_password)
        row = db.get(Authenticator, actor.id)
        if row and row.pending_family is None:
            raise HTTPException(409, "Already enabled.")
        secret = pyotp.random_base32()
        if not row:
            row = Authenticator(user_id=actor.id)
            db.add(row)
        row.secret = cipher().encrypt(secret.encode())
        row.pending_family = current(db, actor)
        row.expires_at = codes.now() + timedelta(minutes=10)
        uri = pyotp.TOTP(secret).provisioning_uri(name=actor.email, issuer_name="Workbench")
        qr = segno.make_qr(uri).png_data_uri(scale=5)
        db.commit()
        return {"secret": secret, "qr": qr}


@router.post("/factor/{action}")
def change(action: Literal["enable", "replace", "disable"], data: Verify, request: Request,
           db: Database, actor: Actor):
    with session.attempts.check(request, actor.email):
        controller.reauthenticate(db, actor, data.current_password)
        family = current(db, actor)
        row = db.get(Authenticator, actor.id)
        enabling = action == "enable"
        if not row or enabling != (row.pending_family is not None):
            raise HTTPException(409, "Authenticator status changed. Refresh the page.")
        if enabling and (row.pending_family != family or row.expires_at <= codes.now()):
            raise HTTPException(409, "Setup expired or belongs to another session. Restart setup.")
        proof(row, data.code)
        recovery = []
        if action == "disable":
            db.delete(row)
        else:
            row.pending_family = row.expires_at = None
            for _ in range(8):
                raw = secrets.token_hex(10)
                recovery.append("-".join(raw[n:n+5] for n in range(0, 20, 5)))
            row.recovery = [digest(key.replace("-", "")) for key in recovery]
        db.execute(update(RefreshToken).where(RefreshToken.user_id == actor.id,
                                             RefreshToken.family_id != family).values(revoked=True))
        event(db, actor.id, {"enable": "Enabled authenticator", "replace": "Replaced recovery codes",
                            "disable": "Disabled authenticator"}[action], label(request))
        db.commit()
        return {"codes": recovery}
