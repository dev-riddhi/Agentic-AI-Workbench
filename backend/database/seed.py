"""Local-only administrator bootstrap and password reset."""

import getpass
import os

from sqlalchemy import select, update

from app.features.user.controller import hash_password
from app.features.user.codes import invalidate
from app.features.user.schemas import password_policy
from database import database
from database.models import User


ADMIN_EMAIL = "admin@example.com"


def seed_admin() -> None:
    password = os.getenv("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    password_policy(password)

    database.init_db()
    with database.SessionLocal.begin() as db:
        # Serialize with first-run enrollment. Never add a fallback administrator
        # to a workstation whose owner chose a different login.
        db.execute(update(User).where(User.email == ADMIN_EMAIL).values(name=User.name))
        if db.scalar(select(User.id).where(User.is_admin.is_(True), User.email != ADMIN_EMAIL)):
            raise RuntimeError("Administrator already configured. Use python -m database.accounts reset.")
        admin = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
        if admin is None:
            admin = User(email=ADMIN_EMAIL)
            db.add(admin)
        else:
            invalidate(db, admin.id)
        admin.name = "Administrator"
        admin.password_hash = hash_password(password)
        admin.is_admin = True
    print(f"Configured administrator {ADMIN_EMAIL}")


if __name__ == "__main__":
    seed_admin()
