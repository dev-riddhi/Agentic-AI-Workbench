"""One code per purpose and email. Raw secrets only leave the issuer once."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class AccountCode(Base):
    __tablename__ = "account_codes"
    __table_args__ = (UniqueConstraint("purpose", "email"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    purpose: Mapped[str] = mapped_column(String(16))
    email: Mapped[str] = mapped_column(String(255))
    principal: Mapped[UUID | None]
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
