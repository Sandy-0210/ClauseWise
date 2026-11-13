"""Schemas for signing in, refreshing and signing out."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UtcDateTime
from app.schemas.user import Email, UserOut


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"email": "asha@example.com", "password": "Contract2026", "remember_me": False}]},
    )

    email: Email
    # No strength rules here: we only CHECK the password. Telling a visitor "needs a number"
    # would leak the rules and is pointless — a wrong password just doesn't match.
    password: str = Field(min_length=1, max_length=200)
    remember_me: bool = False  # "Keep me signed in": 30-day refresh token instead of 8 hours


class TokenResponse(BaseModel):
    """What login and refresh return. OAuth2 naming (access_token, token_type, expires_in) on purpose:
    tools like Postman and Swagger understand it."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until the access token expires")
    refresh_token: str
    refresh_expires_at: UtcDateTime
    user: UserOut


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: str = Field(min_length=20, max_length=200)


class LogoutRequest(RefreshRequest):
    pass
