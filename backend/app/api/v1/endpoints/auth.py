"""
Authentication endpoints — /api/v1/auth/…

    POST /auth/register  create an account                  → 201 user
    POST /auth/login     email + password                   → 200 tokens + user
    GET  /auth/me        who am I? (needs an access token)  → 200 user
    POST /auth/refresh   refresh token → new token pair      → 200 tokens + user
    POST /auth/logout    revoke a refresh token              → 204 (no body)
"""

from fastapi import APIRouter, Response, status

from app.api.deps import Client, CurrentUser, DbSession
from app.schemas.auth import LoginRequest, LogoutRequest, RefreshRequest, TokenResponse
from app.schemas.user import RegisterRequest, UserOut
from app.services.auth import IssuedTokens, authenticate, issue_tokens, refresh_session, revoke_refresh_token
from app.services.users import register_user

router = APIRouter(prefix="/auth", tags=["Auth"])


def _example(code: str, message: str) -> dict:
    return {"content": {"application/json": {"example": {"error": {"code": code, "message": message, "details": None}}}}}


def _token_response(issued: IssuedTokens) -> TokenResponse:
    return TokenResponse(
        access_token=issued.access_token,
        expires_in=issued.expires_in,
        refresh_token=issued.refresh_token,
        refresh_expires_at=issued.refresh_expires_at,
        user=UserOut.model_validate(issued.user),
    )


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
    responses={
        409: {"description": "Email already registered", **_example("EMAIL_TAKEN", "An account with this email already exists.")},
        422: {"description": "Invalid fields (see error.details)"},
    },
)
def register(body: RegisterRequest, db: DbSession) -> UserOut:
    """
    `body: RegisterRequest` tells FastAPI: read the JSON body and validate it with RegisterRequest.
    If validation fails, FastAPI answers 422 and this function never runs.

    Why POST: it CREATES something and isn't safe to repeat (a second call gets 409).
    Why 201 Created (not 200): the standard way to say "a new resource now exists".
    """
    user = register_user(db, body)
    return UserOut.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Sign in and get tokens",
    responses={
        401: {"description": "Wrong email or password", **_example("INVALID_CREDENTIALS", "Email or password is incorrect.")},
        429: {"description": "Locked after 5 failed attempts (see Retry-After)",
              **_example("TOO_MANY_ATTEMPTS", "Too many attempts. Try again in 30 seconds.")},
    },
)
def login(body: LoginRequest, db: DbSession, client: Client) -> TokenResponse:
    """POST, not GET: the password travels in the body. A GET would put it in the URL, where it
    would end up in browser history and server logs."""
    user = authenticate(db, body.email, body.password, client)
    return _token_response(issue_tokens(db, user, client, remember_me=body.remember_me))


@router.get(
    "/me",
    response_model=UserOut,
    summary="The signed-in user",
    responses={
        401: {"description": "Missing, invalid or expired access token", **_example("NOT_AUTHENTICATED", "Please sign in to continue.")}
    },
)
def me(user: CurrentUser) -> UserOut:
    """`user: CurrentUser` is the whole protection: no valid Bearer token → 401 before this runs."""
    return UserOut.model_validate(user)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Swap a refresh token for a new token pair",
    responses={401: {"description": "Unknown, expired, revoked or reused refresh token",
                     **_example("INVALID_REFRESH_TOKEN", "Your session has ended. Please sign in again.")}},
)
def refresh(body: RefreshRequest, db: DbSession, client: Client) -> TokenResponse:
    """Called by the frontend when the 15-minute access token expires. The refresh token sent here
    stops working; keep the new one from the response."""
    return _token_response(refresh_session(db, body.refresh_token, client))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out this device")
def logout(body: LogoutRequest, db: DbSession) -> Response:
    """204 No Content: success, nothing to send back. Safe to repeat (idempotent): signing out twice
    — or with an unknown token — has the same result, so it never errors."""
    revoke_refresh_token(db, body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
