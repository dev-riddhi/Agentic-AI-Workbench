from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints


def password_policy(value: str):
    if len(value.strip()) < 15 or len(value) > 1024:
        raise ValueError("Use 15 to 1024 characters.")
    normalized = value.strip().casefold()
    common = {"password123456789", "123456789012345", "1234567890123456", "qwertyuiopasdfgh",
              "agentic ai workbench", "agentic-ai-workbench", "correct horse battery staple",
              "letmeinletmeinletmein", "passwordpassword", "workbench123456", "administrator123"}
    if normalized in common or any(normalized == normalized[:n] * (len(normalized) // n) for n in range(1, 9)):
        raise ValueError("Choose a less predictable passphrase.")
    return value


Password = Annotated[str, Field(min_length=15, max_length=1024), AfterValidator(password_policy)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100,
                                         pattern=r"^[^\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]+$")]
Code = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{43}$", repr=False)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class AccountDetails(Input):
    name: Name
    email: EmailStr
    password: Password = Field(repr=False)


class Confirmation(Input):
    current_password: str = Field(max_length=1024, repr=False)


class UserCreate(AccountDetails, Confirmation):
    pass


class Enrollment(AccountDetails):
    code: Code


class Recovery(Input):
    email: EmailStr
    password: Password = Field(repr=False)
    code: Code


class Invitation(Confirmation):
    email: EmailStr


class PasswordChange(Confirmation):
    password: Password = Field(repr=False)


class Profile(Input):
    name: Name


class UserUpdate(Input):
    current_password: str | None = Field(default=None, max_length=1024, repr=False)
    name: Name | None = None
    email: EmailStr | None = None
    password: Password | None = Field(default=None, repr=False)


class UserResponse(BaseModel):
    # Old standalone installs could create this non-login placeholder.
    name: str
    email: EmailStr | Literal["operator@local"]
    is_admin: bool
    id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LoginRequest(Input):
    verification_code: str | None = Field(default=None, max_length=40, repr=False)
    email: EmailStr
    password: str = Field(max_length=1024, repr=False)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(Input):
    refresh_token: str = Field(max_length=512, repr=False)
