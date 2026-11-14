"""
Reusable dependencies for endpoints.

`Annotated[Session, Depends(get_db)]` packs "this is a Session, and FastAPI should get it by calling
get_db()" into one name. Endpoints then just write `db: DbSession`.

`CurrentUser` protects an endpoint: add `user: CurrentUser` to its parameters and it can only be
called with a valid `Authorization: Bearer <access token>` header — otherwise 401, and the endpoint
never runs. One line per endpoint, so protection can't be forgotten in the middle of a function.
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import TokenError, decode_access_token
from app.db.session import get_db, get_session_factory
from app.models import User
from app.services.auth import ClientInfo

DbSession = Annotated[Session, Depends(get_db)]
SessionFactory = Annotated[object, Depends(get_session_factory)]  # a callable that opens a new Session

# HTTPBearer reads the Authorization header. auto_error=False: we raise our own error (our format).
# It also puts the padlock / "Authorize" button into Swagger UI.
bearer_scheme = HTTPBearer(auto_error=False, description="Paste the access_token from /auth/login")

# 401 responses must say how to authenticate (HTTP standard): "WWW-Authenticate: Bearer".
_BEARER = {"WWW-Authenticate": "Bearer"}


def get_current_user(
    request: Request,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    if credentials is None:
        raise AppError(401, "NOT_AUTHENTICATED", "Please sign in to continue.", headers=_BEARER)
    try:
        claims = decode_access_token(credentials.credentials)
    except TokenError as err:
        raise AppError(401, err.code, err.message, headers=_BEARER) from None
    request.state.session_id = claims.session_id  # read by CurrentSessionId ("this device")
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active:  # deleted or disabled since the token was issued
        raise AppError(401, "INVALID_TOKEN", "Invalid access token.", headers=_BEARER)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_session_id(request: Request, _user: CurrentUser) -> int | None:
    return getattr(request.state, "session_id", None)


CurrentSessionId = Annotated[int | None, Depends(get_current_session_id)]


def get_client_info(request: Request) -> ClientInfo:
    return ClientInfo(
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


Client = Annotated[ClientInfo, Depends(get_client_info)]
