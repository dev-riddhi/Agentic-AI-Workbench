"""Workstation-only setup and recovery. Invitations always grant member access."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import secrets

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from database.models import Authenticator, AccountCode, RefreshToken, User
from app.features.user import model


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def empty(db):
    return db.scalar(select(User.id).limit(1)) is None


def issue(db, purpose, email="", principal=None):
    if purpose not in ("setup", "invite", "reset"):
        raise ValueError("Unknown purpose")
    # Acquire SQLite's writer lock before inspecting the account directory.
    db.execute(delete(AccountCode).where(AccountCode.expires_at <= now()))
    if purpose == "setup":
        if not empty(db):
            raise ValueError("Accounts already exist. Use reset to recover an account.")
    else:
        account = model.get_user_by_email(db, email)
        if purpose == "reset":
            if not account:
                raise ValueError("No matching local account.")
            principal, email = account.id, account.email
        elif account or not db.scalar(select(User.id).filter_by(id=principal, is_admin=True)):
            raise HTTPException(409, "Cannot invite this address. Check the member list.")
    email = model.address_key(email)
    db.execute(delete(AccountCode).filter_by(purpose=purpose, email=email))
    raw = secrets.token_urlsafe(32)
    row = AccountCode(purpose=purpose, email=email, principal=principal,
                      digest=sha256(raw.encode()).hexdigest(),
                      expires_at=now() + timedelta(minutes=1440 if purpose == "invite" else 15))
    db.add(row)
    db.flush()
    return row, raw


def invalid():
    return HTTPException(409, "Code unavailable. Check the code and email, or request a new code.")


def claim(db, purpose, data):
    result = db.execute(delete(AccountCode).where(
        AccountCode.digest == sha256(data.code.encode()).hexdigest(), AccountCode.purpose == purpose,
        AccountCode.email == ("" if purpose == "setup" else model.address_key(data.email)),
        AccountCode.expires_at > now(),
    ).returning(AccountCode.principal)).first()
    if result is None:
        raise invalid()
    return result.principal


def enroll(db, purpose, data):
    from app.features.user.controller import hash_password

    principal = claim(db, purpose, data)
    if purpose == "setup":
        if not empty(db):
            raise invalid()
    elif purpose != "invite" or not db.scalar(select(User.id).filter_by(id=principal, is_admin=True)):
        raise invalid()
    if not model.reserve_address(db, data.email):
        raise invalid()
    user = User(name=data.name, email=data.email, password_hash=hash_password(data.password),
                is_admin=purpose == "setup")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise invalid() from None
    return user


def invalidate(db, user_id):
    db.execute(delete(Authenticator).where(Authenticator.user_id == user_id, Authenticator.pending_family.is_not(None)))
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id).values(revoked=True))
    db.execute(delete(AccountCode).where(AccountCode.principal == user_id))


def reset(db, data):
    from app.features.user.controller import hash_password

    key = claim(db, "reset", data)
    user = db.get(User, key)
    if not user or model.address_key(user.email) != model.address_key(data.email):
        raise invalid()
    user.password_hash = hash_password(data.password)
    invalidate(db, key)
    db.commit()
