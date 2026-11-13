"""
Pydantic schemas for users — the SHAPE of data going in and out of the API.

Why separate schemas from the database models (app/models)?
- A model says how data is STORED (it has password_hash).
- A schema says what the API ACCEPTS or RETURNS. UserOut simply has no password_hash field,
  so it is impossible to send the hash to a client by accident.
- Input schemas list exactly the fields a client may set. RegisterRequest has no `is_active`
  or `id`, and `extra="forbid"` rejects unknown fields — so nobody can sneak in
  `"is_active": false` or `"id": 1` ("mass assignment" attack).

Pydantic checks types and rules BEFORE our code runs. If anything is wrong, FastAPI answers
422 with a list of problems per field, and the endpoint function is never called.
"""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.core.security import password_problems
from app.models.enums import ThemePreference
from app.schemas.common import UtcDateTime


def _strong_password(value: str) -> str:
    problems = password_problems(value)
    if problems:
        raise ValueError("Password needs " + ", ".join(problems) + ".")
    return value


def _lowercase(value: str) -> str:
    return value.lower()


# Reusable field types: rules written once, used by every schema that needs them.
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Organization = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
# EmailStr checks the format; lowercasing makes "Priya@X.com" and "priya@x.com" the same account.
Email = Annotated[EmailStr, AfterValidator(_lowercase)]
# Passwords are NOT stripped: spaces are allowed and count.
Password = Annotated[str, Field(min_length=1), AfterValidator(_strong_password)]


class RegisterRequest(BaseModel):
    """Body of POST /api/v1/auth/register."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"full_name": "Asha Verma", "email": "asha@example.com", "password": "Contract2026", "organization": "Verma Legal"}
            ]
        },
    )

    full_name: FullName
    email: Email
    password: Password
    organization: Organization | None = None


class UserOut(BaseModel):
    """A user as the API returns it. No password hash — the field doesn't exist here."""

    # from_attributes: build this schema directly from a SQLAlchemy User object (user.email, …).
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    organization: str | None
    theme_preference: ThemePreference
    created_at: UtcDateTime
