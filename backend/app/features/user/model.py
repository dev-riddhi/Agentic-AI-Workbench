from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from database.models import AccountCode, User


def address_key(email: str) -> str:
    # Match SQLite NOCASE without conflating distinct Unicode mailboxes.
    return email.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))


def get_user_by_id(db: Session, user_id: UUID) -> User | None:
    statement = select(User).where(User.id == user_id)
    return db.scalar(statement)


def get_user_by_email(db: Session, email: str) -> User | None:
    # Prefer exact matches on legacy installations that allowed case variants.
    exact = db.scalar(select(User).where(User.email == email))
    if exact:
        return exact
    matches = db.scalars(select(User).where(User.email.collate("NOCASE") == email).limit(2)).all()
    return matches[0] if len(matches) == 1 else None


def reserve_address(db: Session, email: str, user_id: UUID | None = None) -> bool:
    """Serialize directory changes with invite redemption and cancel old invitations."""
    db.execute(delete(AccountCode).filter_by(purpose="invite", email=address_key(email)))
    query = select(User.id).where(User.email.collate("NOCASE") == email)
    if user_id:
        query = query.where(User.id != user_id)
    return db.scalar(query.limit(1)) is None


def get_users(db: Session, skip: int = 0, limit: int = 100) -> list[User]:
    statement = select(User).offset(skip).limit(limit).order_by(User.created_at.desc())
    return list(db.scalars(statement).all())


def create_user(db: Session, name: str, email: str, password_hash: str) -> User:
    user = User(name=name, email=email, password_hash=password_hash)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_user(
    db: Session,
    user: User,
    name: str | None = None,
    email: str | None = None,
    password_hash: str | None = None,
) -> User:
    if name is not None:
        user.name = name
    if password_hash is not None or (email is not None and user.email != email):
        from app.features.user.codes import invalidate
        invalidate(db, user.id)
    if email is not None:
        user.email = email
    if password_hash is not None:
        user.password_hash = password_hash

    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user: User) -> None:
    db.delete(user)
    db.commit()


def delete_user_by_id(db: Session, user_id: UUID) -> bool:
    user = get_user_by_id(db, user_id)
    if user is None:
        return False
    delete_user(db, user)
    return True
