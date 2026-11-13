"""
Signing in, refreshing and signing out.

Security rules (same as the Phase 1 mock, now enforced by the server):
1. One vague error for unknown email AND wrong password ("Email or password is incorrect."), and the
   same response time for both — so nobody can test which emails have accounts.
2. Lockout: after 5 failed attempts in a row for an email, that email is locked for 30 seconds
   (429 Too Many Requests + Retry-After). Counted per EMAIL, including emails with no account.
3. Refresh tokens are stored only as hashes, can be revoked, and are ROTATED: each use returns a
   new one and kills the old. If a killed token is used again, someone has a copy (stolen) —
   so every session of that user is revoked.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    hash_token,
    new_refresh_token,
    utc_now,
    verify_password,
)
from app.models import LoginAttempt, RefreshToken, User

INVALID_CREDENTIALS = AppError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
INVALID_REFRESH = AppError(401, "INVALID_REFRESH_TOKEN", "Your session has ended. Please sign in again.")


@dataclass
class ClientInfo:
    """Where a request came from — shown in Settings → "Where you're signed in"."""

    ip_address: str | None
    user_agent: str | None


@dataclass
class IssuedTokens:
    access_token: str
    expires_in: int
    refresh_token: str
    refresh_expires_at: datetime
    user: User


def _now() -> datetime:
    """Naive UTC in whole seconds — exactly what a MySQL DATETIME column stores. (MySQL ROUNDS extra
    microseconds, so returning them would make the API's expiry differ from the stored one.)"""
    return utc_now().replace(tzinfo=None, microsecond=0)


# Order matters: Edge's User-Agent also contains "Chrome/", and Chrome's also contains "Safari/".
_BROWSERS = (("Edg/", "Edge"), ("Chrome/", "Chrome"), ("Firefox/", "Firefox"), ("Safari/", "Safari"),
             ("PostmanRuntime", "Postman"), ("curl/", "curl"), ("python-httpx", "Python"))
_SYSTEMS = (("iPhone", "iPhone"), ("Android", "Android"), ("Mac OS X", "macOS"), ("Windows", "Windows"), ("Linux", "Linux"))


def device_label(user_agent: str | None) -> str:
    """'Chrome on macOS' from a User-Agent header — rough, but enough to recognise a device."""
    ua = user_agent or ""
    browser = next((name for key, name in _BROWSERS if key in ua), "Unknown browser")
    system = next((name for key, name in _SYSTEMS if key in ua), None)
    return f"{browser} on {system}" if system else browser


# ---------- lockout ----------


def seconds_until_unlocked(db: Session, email: str) -> int:
    """0 if the email may try to sign in now; otherwise how many seconds to wait."""
    settings = get_settings()
    recent = db.execute(
        select(LoginAttempt.success, LoginAttempt.attempted_at)
        .where(LoginAttempt.email == email)
        .order_by(LoginAttempt.attempted_at.desc(), LoginAttempt.id.desc())
        .limit(settings.login_lock_after_failures)
    ).all()
    if len(recent) < settings.login_lock_after_failures or any(row.success for row in recent):
        return 0  # fewer than 5 attempts, or a success among the last 5 → not locked
    unlock_at = recent[0].attempted_at + timedelta(seconds=settings.login_lock_seconds)
    remaining = (unlock_at - _now()).total_seconds()
    return max(0, int(remaining) + (1 if remaining % 1 else 0))  # round UP, so "Retry-After: 1" never comes too early


# ---------- sign in ----------


def authenticate(db: Session, email: str, password: str, client: ClientInfo) -> User:
    wait = seconds_until_unlocked(db, email)
    if wait:
        raise AppError(
            429,
            "TOO_MANY_ATTEMPTS",
            f"Too many attempts. Try again in {wait} seconds.",
            {"retry_after_seconds": wait},
            headers={"Retry-After": str(wait)},  # standard header: tells clients how long to wait
        )

    user = db.scalar(select(User).where(User.email == email))
    # Always run bcrypt — against a dummy hash if there's no such user — so both cases take the same time.
    password_ok = verify_password(password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    success = bool(user and user.is_active and password_ok)

    db.add(LoginAttempt(email=email, ip_address=client.ip_address, success=success))
    if not success:
        db.commit()  # the failed attempt must be saved, or the lockout couldn't count it
        raise INVALID_CREDENTIALS
    user.last_login_at = _now()
    return user


def issue_tokens(db: Session, user: User, client: ClientInfo, *, remember_me: bool) -> IssuedTokens:
    settings = get_settings()
    refresh_token, refresh_hash = new_refresh_token()
    lifetime = timedelta(days=settings.refresh_token_remember_days) if remember_me else timedelta(hours=settings.refresh_token_hours)
    expires_at = _now() + lifetime
    session = RefreshToken(
        user_id=user.id,
        token_hash=refresh_hash,
        device_label=device_label(client.user_agent),
        ip_address=client.ip_address,
        last_used_at=_now(),
        expires_at=expires_at,
    )
    db.add(session)
    db.flush()  # get the row id: it goes into the access token as "sid"
    access_token, expires_in = create_access_token(user.id, session_id=session.id)
    db.commit()
    db.refresh(user)
    return IssuedTokens(access_token, expires_in, refresh_token, expires_at, user)


# ---------- refresh & sign out ----------


def refresh_session(db: Session, raw_token: str, client: ClientInfo) -> IssuedTokens:
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    if stored is None:
        raise INVALID_REFRESH
    if stored.revoked_at is not None:
        # A token we already replaced or revoked is back: a copy exists somewhere. Revoke every
        # session of this user; the real user simply signs in again.
        revoke_all_sessions(db, stored.user_id)
        db.commit()
        raise INVALID_REFRESH
    user = db.get(User, stored.user_id)
    if stored.expires_at <= _now() or user is None or not user.is_active:
        raise INVALID_REFRESH

    # Rotation: the old token dies, a new one is issued with the SAME expiry
    # (refreshing keeps you signed in until the original end — it doesn't extend it forever).
    stored.revoked_at = _now()
    new_token, new_hash = new_refresh_token()
    session = RefreshToken(
        user_id=user.id,
        token_hash=new_hash,
        device_label=stored.device_label,
        ip_address=client.ip_address,
        last_used_at=_now(),
        expires_at=stored.expires_at,
    )
    db.add(session)
    db.flush()
    access_token, expires_in = create_access_token(user.id, session_id=session.id)
    db.commit()
    return IssuedTokens(access_token, expires_in, new_token, stored.expires_at, user)


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    """Sign out this device. Unknown or already-revoked tokens are fine: the result is the same."""
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    db.commit()


def revoke_all_sessions(db: Session, user_id: int) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)).values(revoked_at=_now()))
