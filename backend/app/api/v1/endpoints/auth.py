"""
Authentication endpoints — /api/v1/auth/…

    POST /auth/register  create an account                  → 201 user
    POST /auth/login     email + password                   → 200 tokens + user
    GET  /auth/me        who am I? (needs an access token)  → 200 user
    POST /auth/refresh   refresh token → new token pair      → 200 tokens + user
    POST /auth/logout    revoke a refresh token              → 204 (no body)

Two ways to hold the refresh token (decision D10, step 7.1):
- API clients (Postman, scripts): it comes back in the JSON and is sent back in the JSON body.
- The web app: login with `refresh_in_cookie: true` → it is set as an httpOnly cookie instead (page scripts can't read
  it, so an injected script can't steal it), and refresh / logout read it from that cookie when the body has none.
  SameSite=Strict and a path of /api/v1/auth: the browser sends it only to these endpoints, and never from another site.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Body, Cookie, Response, status

from app.api.deps import Client, CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import AppError, error_response
from app.core.rate_limit import rate_limit
from app.schemas.auth import LoginRequest, LogoutRequest, RefreshRequest, TokenResponse
from app.schemas.user import RegisterRequest, UserOut
from app.services.auth import INVALID_REFRESH, IssuedTokens, authenticate, issue_tokens, refresh_session, revoke_refresh_token
from app.services.users import register_user

router = APIRouter(prefix="/auth", tags=["Auth"])

REFRESH_COOKIE = "cw_refresh"
COOKIE_PATH = "/api/v1/auth"
RefreshCookie = Annotated[str | None, Cookie(include_in_schema=False)]  # the parameter name below is the cookie name


def _cookie_secure() -> bool:
    settings = get_settings()
    return settings.refresh_cookie_secure if settings.refresh_cookie_secure is not None else settings.app_env == "production"


def _set_refresh_cookie(response: Response, issued: IssuedTokens) -> None:
    """A long sign-in ("Keep me signed in") gets a cookie that survives closing the browser; a normal one gets a session
    cookie, gone when the browser closes (like the Phase 1 sessionStorage). After a refresh the same rule is applied to
    the time left, so a 30-day sign-in becomes a session cookie only in its last few hours."""
    expires = issued.refresh_expires_at  # naive UTC, as stored in MySQL
    left = expires - (datetime.now(UTC) if expires.tzinfo else datetime.now(UTC).replace(tzinfo=None))
    persistent = left > timedelta(hours=get_settings().refresh_token_hours)
    response.set_cookie(REFRESH_COOKIE, issued.refresh_token, max_age=int(left.total_seconds()) if persistent else None,
                        path=COOKIE_PATH, httponly=True, secure=_cookie_secure(), samesite="strict")


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH, httponly=True, secure=_cookie_secure(), samesite="strict")


def _example(code: str, message: str) -> dict:
    return {"content": {"application/json": {"example": {"error": {"code": code, "message": message, "details": None}}}}}


def _token_response(issued: IssuedTokens, response: Response, *, in_cookie: bool) -> TokenResponse:
    if in_cookie:
        _set_refresh_cookie(response, issued)
    return TokenResponse(
        access_token=issued.access_token,
        expires_in=issued.expires_in,
        refresh_token=None if in_cookie else issued.refresh_token,
        refresh_expires_at=issued.refresh_expires_at,
        user=UserOut.model_validate(issued.user),
    )


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
    dependencies=[rate_limit("register")],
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
    dependencies=[rate_limit("login")],
    responses={
        401: {"description": "Wrong email or password", **_example("INVALID_CREDENTIALS", "Email or password is incorrect.")},
        429: {"description": "Locked after 5 failed attempts (see Retry-After)",
              **_example("TOO_MANY_ATTEMPTS", "Too many attempts. Try again in 30 seconds.")},
    },
)
def login(body: LoginRequest, db: DbSession, client: Client, response: Response) -> TokenResponse:
    """POST, not GET: the password travels in the body. A GET would put it in the URL, where it
    would end up in browser history and server logs."""
    user = authenticate(db, body.email, body.password, client)
    return _token_response(issue_tokens(db, user, client, remember_me=body.remember_me), response, in_cookie=body.refresh_in_cookie)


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
    dependencies=[rate_limit("refresh")],
    responses={401: {"description": "Unknown, expired, revoked or reused refresh token",
                     **_example("INVALID_REFRESH_TOKEN", "Your session has ended. Please sign in again.")}},
)
def refresh(db: DbSession, client: Client, response: Response, body: Annotated[RefreshRequest | None, Body()] = None,
            cw_refresh: RefreshCookie = None) -> TokenResponse | Response:
    """Called by the frontend when the 15-minute access token expires. The refresh token sent here
    stops working; keep the new one from the response. A token in the body wins; without one, the cookie is used
    (and the new token goes back into the cookie)."""
    raw = body.refresh_token if body else cw_refresh
    try:
        if not raw:
            raise INVALID_REFRESH
        issued = refresh_session(db, raw, client)
    except AppError as exc:
        if body:
            raise
        # A dead cookie would only fail again on every page load: answer the error AND remove the cookie. (A raised
        # error gets a fresh response from the error handler, which would drop the cookie header, so build it here.)
        failed = error_response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)
        _clear_refresh_cookie(failed)
        return failed
    return _token_response(issued, response, in_cookie=body is None)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out this device")
def logout(db: DbSession, body: Annotated[LogoutRequest | None, Body()] = None, cw_refresh: RefreshCookie = None) -> Response:
    """204 No Content: success, nothing to send back. Safe to repeat (idempotent): signing out twice
    — or with an unknown token — has the same result, so it never errors. The cookie, if any, is always removed."""
    raw = body.refresh_token if body else cw_refresh
    if raw:
        revoke_refresh_token(db, raw)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    return response
