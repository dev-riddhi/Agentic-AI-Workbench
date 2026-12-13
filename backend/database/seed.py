"""Local-only administrator bootstrap and password reset."""

import getpass
import os

from sqlalchemy import select, update

from app.features.user.controller import hash_password
from database.database import SessionLocal, init_db
from database.models import RefreshToken, User


ADMIN_EMAIL = "admin@example.com"


def seed_admin() -> None:
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    if len(password.strip()) < 12:
        raise RuntimeError("Use an administrator password of at least 12 characters")

    init_db()
    with SessionLocal.begin() as db:
        admin = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
        if admin is None:
            admin = User(email=ADMIN_EMAIL)
            db.add(admin)
        else:
            db.execute(update(RefreshToken).where(RefreshToken.user_id == admin.id).values(revoked=True))
        admin.name = "Administrator"
        admin.password_hash = hash_password(password)
        admin.is_admin = True
    print(f"Configured administrator {ADMIN_EMAIL}")


if __name__ == "__main__":
    seed_admin()
