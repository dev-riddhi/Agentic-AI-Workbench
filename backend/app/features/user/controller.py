from datetime import datetime, timedelta, timezone
import hashlib
import os
import secrets
from uuid import UUID, uuid4

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.features.user import codes, model
from app.features.user.schemas import (
    LoginRequest,
    TokenResponse,
    UserCreate,
    UserUpdate,
)
from database import database
from database.models import RefreshToken, User

JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY") or secrets.token_urlsafe(48)
if len(JWT_SECRET_KEY.encode()) < 32:
    raise RuntimeError("JWT_SECRET_KEY must contain at least 32 bytes")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7

http_bearer = HTTPBearer(auto_error=True)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        600_000,
    )
    return f"pbkdf2_sha256$600000${salt.hex()}${password_hash.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        _, iterations, salt_hex, hash_hex = hashed_password.split("$")
        salt = bytes.fromhex(salt_hex)
        expected_hash = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt,
            int(iterations),
        )
        return secrets.compare_digest(expected_hash.hex(), hash_hex)
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> tuple[str, int]:
    to_encode = data.copy()
    expire_delta = expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    expire = datetime.now(timezone.utc) + expire_delta
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded_jwt, int(expire_delta.total_seconds())


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _issue_session(db: Session, user_id: UUID, expires_at: datetime | None = None,
                   *, family_id=None, client=None) -> TokenResponse:
    raw = secrets.token_urlsafe(64)
    session = RefreshToken(
        user_id=user_id, token=_digest(raw), family_id=family_id or uuid4(), client=client,
        expires_at=expires_at or datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session)
    db.flush()
    access, lifetime = create_access_token({"sub": str(user_id), "sid": str(session.id)})
    db.commit()
    return TokenResponse(access_token=access, refresh_token=raw, expires_in=lifetime)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401, detail="Invalid or expired session", headers={"WWW-Authenticate": "Bearer"}
    )


def login_controller(db: Session, login_data: LoginRequest, client: str) -> TokenResponse:
    from app.features.user import security
    user = model.get_user_by_email(db, login_data.email)
    # Run the same password derivation when there is no matching account.
    encoded = user.password_hash if user else "pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32
    if not verify_password(login_data.password, encoded) or not user:
        if user:
            security.event(db, user.id, "Password failed", client)
            db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")
    # A password change racing the derivation must win or revoke the new session.
    if not db.scalar(update(User).where(User.id == user.id, User.password_hash == encoded, User.email == user.email)
                     .values(password_hash=encoded).returning(User.id)):
        raise _unauthorized()
    security.verify_login(db, user.id, login_data.verification_code, client)
    return _issue_session(db, user.id, client=client)


def resume_browser(db: Session, raw: str) -> TokenResponse:
    # Preserve the session ID across navigation and provider consent redirects.
    # Reloading cannot extend the original access-token window.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    row = db.scalar(select(RefreshToken).where(
        RefreshToken.token == _digest(raw), RefreshToken.revoked.is_(False), RefreshToken.expires_at > now,
    ))
    if not row or not db.get(User, row.user_id):
        raise _unauthorized()
    end = min(row.created_at + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES), row.expires_at)
    if end <= now + timedelta(seconds=15):
        return refresh_token_controller(db, raw)
    token, lifetime = create_access_token({"sub": str(row.user_id), "sid": str(row.id)}, end - now)
    return TokenResponse(access_token=token, refresh_token=raw, expires_in=lifetime)


def reauthenticate(db: Session, actor: User, password: str):
    if not verify_password(password, actor.password_hash):
        raise HTTPException(403, "Current password is incorrect.")
    valid = select(RefreshToken.id).where(
        RefreshToken.user_id == actor.id, RefreshToken.id == actor._session_id,
        RefreshToken.revoked.is_(False), RefreshToken.expires_at > datetime.now(timezone.utc),
    ).exists()
    if not db.scalar(update(User).where(
        User.id == actor.id, User.password_hash == actor.password_hash, User.is_admin == actor.is_admin, valid
    ).values(password_hash=actor.password_hash).returning(User.id)):
        raise _unauthorized()


def refresh_token_controller(db: Session, refresh_token_str: str) -> TokenResponse:
    # Claim the token and issue its replacement in one transaction.
    claimed = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token == _digest(refresh_token_str),
            RefreshToken.revoked.is_(False),
            RefreshToken.expires_at > datetime.now(timezone.utc),
        )
        .values(revoked=True)
        .returning(RefreshToken.user_id, RefreshToken.expires_at, RefreshToken.family_id, RefreshToken.client)
        .execution_options(synchronize_session=False)
    ).first()
    if not claimed or not db.get(User, claimed.user_id):
        db.rollback()
        raise _unauthorized()
    return _issue_session(db, claimed.user_id, claimed.expires_at, family_id=claimed.family_id, client=claimed.client)


def logout_controller(db: Session, refresh_token_str: str) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.token == _digest(refresh_token_str)).values(revoked=True))
    db.commit()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(http_bearer),
) -> User:
    try:
        payload = jwt.decode(
            credentials.credentials, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub", "sid"]},
        )
        user_id = UUID(str(payload["sub"]))
        session_id = UUID(str(payload["sid"]))
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized() from None

    # Return the connection before starting a long-lived stream or model call.
    with database.SessionLocal() as db:
        user = db.scalar(
            select(User).join(RefreshToken).where(
                User.id == user_id,
                RefreshToken.id == session_id,
                RefreshToken.revoked.is_(False),
                RefreshToken.expires_at > datetime.now(timezone.utc),
            )
        )
    if user is None:
        raise _unauthorized()
    user._session_id = session_id  # Transient binding for provider consent.
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user


def create_user_controller(db: Session, user_in: UserCreate) -> User:
    if not model.reserve_address(db, user_in.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    hashed_pw = hash_password(user_in.password)
    return model.create_user(
        db=db,
        name=user_in.name,
        email=user_in.email,
        password_hash=hashed_pw,
    )


def get_users_controller(db: Session, skip: int = 0, limit: int = 100) -> list[User]:
    return model.get_users(db=db, skip=skip, limit=limit)


def get_user_by_id_controller(db: Session, user_id: UUID) -> User:
    user = model.get_user_by_id(db=db, user_id=user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


def update_user_controller(db: Session, user_id: UUID, user_in: UserUpdate, actor: User) -> User:
    user = model.get_user_by_id(db=db, user_id=user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if user.is_admin:
        raise HTTPException(403, "Use your own account settings to change administrator details.")
    if user_in.email is not None and user_in.email != user.email:
        if not model.reserve_address(db, user_in.email, user_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )

    if user_in.password or (user_in.email and user_in.email != user.email):
        from app.features.teams.policy import directory_change
        directory_change(db, actor, user)
    password_hash = hash_password(user_in.password) if user_in.password else None

    return model.update_user(
        db=db,
        user=user,
        name=user_in.name,
        email=user_in.email,
        password_hash=password_hash,
    )


def delete_user_controller(db: Session, user_id: UUID, actor: User) -> None:
    user = model.get_user_by_id(db=db, user_id=user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if user.is_admin:
        raise HTTPException(status_code=409, detail="Cannot remove an administrator here")
    from app.connectors import consent, google_oauth
    from database.models import ActionRequest, Workflow, Authenticator, SecurityEvent
    from app.connectors.accounts import ACCOUNTS

    from app.features.teams.policy import directory_change
    directory_change(db, actor, user, removing=True)
    tokens = []
    for item in user.connections:
        if item.provider == "calendar_edit":
            try:
                tokens.append((google_oauth, google_oauth.credentials(item)["refresh"]))
            except consent.Unavailable:
                pass
        account = ACCOUNTS.get(item.provider)
        if account and (token := account.revocation(item)):
            tokens.append((account.oauth, token))
    codes.invalidate(db, user.id)
    for table in (Authenticator, SecurityEvent):
        db.execute(delete(table).filter_by(user_id=user.id))
    for table in (ActionRequest, Workflow):
        db.execute(delete(table).where(table.owner_id == user.id))
    model.delete_user(db=db, user=user)
    for oauth, token in tokens:
        try:
            oauth.revoke(token)
        except consent.Unavailable:
            # Local deletion must still work when a provider is unreachable.
            pass
