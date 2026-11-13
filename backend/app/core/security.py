"""
Passwords: hashing, checking, and the strength rules.

We never store a password — only a bcrypt HASH. A hash is one-way: you can check a password
against it, but you can't turn it back into the password. bcrypt is deliberately SLOW (~0.25 s)
and adds a random SALT to every hash, so:
- two users with the same password get different hashes, and
- an attacker who steals the database can only guess a few passwords per second per account.

Tokens (step 3.3):
- ACCESS token = a JWT (JSON Web Token), sent on every request as `Authorization: Bearer <token>`.
  It is three Base64 parts: header.payload.signature. Anyone can READ the payload (it's not
  encrypted — never put secrets in it), but only the server, holding JWT_SECRET_KEY, can make a
  valid signature. Change one character and verification fails. Lives 15 minutes.
- REFRESH token = a long random string, NOT a JWT. Its SHA-256 hash is stored in refresh_tokens,
  so the server can revoke it (logout, "sign out other devices") — something a JWT alone can't do.
  Used only to get a new access token. Lives 8 hours, or 30 days with "Keep me signed in".
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_settings

BCRYPT_ROUNDS = 12  # each +1 doubles the time; 12 ≈ 0.25 s on a laptop

# bcrypt only looks at the first 72 BYTES of a password, and bcrypt 5 rejects longer ones.
# We refuse them up front with a clear message instead of failing inside the hash function.
PASSWORD_MAX_BYTES = 72
PASSWORD_MIN_LENGTH = 8


def password_problems(password: str) -> list[str]:
    """Same rules as the frontend's Register page (frontend/src/services/settings.ts)."""
    problems = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"at least {PASSWORD_MIN_LENGTH} characters")
    if not any(ch.isalpha() for ch in password):
        problems.append("a letter")
    if not any(ch.isdigit() for ch in password):
        problems.append("a number")
    if len(password.encode()) > PASSWORD_MAX_BYTES:
        problems.append(f"no more than {PASSWORD_MAX_BYTES} bytes")
    return problems


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time check (bcrypt.checkpw), so response timing doesn't reveal how close a guess was."""
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:  # malformed hash or over-long password
        return False


# A real bcrypt hash of a random value: verifying against it takes as long as a real check, so an
# unknown email answers as slowly as a wrong password (timing can't reveal which emails exist).
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(16))


# ---------- access tokens (JWT) ----------


class TokenError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class AccessClaims:
    user_id: int
    session_id: int | None  # the refresh_tokens row this sign-in belongs to ("this device")


def create_access_token(
    user_id: int, *, session_id: int | None = None, now: datetime | None = None, minutes: int | None = None
) -> tuple[str, int]:
    """Returns (token, lifetime in seconds)."""
    settings = get_settings()
    issued = now or utc_now()
    lifetime = timedelta(minutes=minutes if minutes is not None else settings.access_token_minutes)
    payload = {
        "sub": str(user_id),  # "subject": who the token is about (JWT standard says it must be a string)
        "type": "access",  # so another kind of token can never be used in its place
        "iat": int(issued.timestamp()),  # issued at
        "exp": int((issued + lifetime).timestamp()),  # expires — PyJWT rejects the token after this
    }
    if session_id is not None:
        payload["sid"] = session_id  # which sign-in (device) this is — lets the API mark "this device"
    token = jwt.encode(payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm)
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> AccessClaims:
    """Returns who (and which session) the token is for, or raises TokenError.
    Never trusts the token's own claim about its algorithm."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],  # a fixed list: blocks the "alg": "none" trick
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise TokenError("TOKEN_EXPIRED", "Your session has expired. Please sign in again.") from None
    except jwt.InvalidTokenError:
        raise TokenError("INVALID_TOKEN", "Invalid access token.") from None
    sid = payload.get("sid")
    if payload.get("type") != "access" or not str(payload["sub"]).isdigit() or not (sid is None or isinstance(sid, int)):
        raise TokenError("INVALID_TOKEN", "Invalid access token.")
    return AccessClaims(user_id=int(payload["sub"]), session_id=sid)


# ---------- refresh tokens (random, stored hashed) ----------


def new_refresh_token() -> tuple[str, str]:
    """Returns (token for the client, SHA-256 hash for the database)."""
    token = secrets.token_urlsafe(48)  # 64 characters, 384 random bits — unguessable
    return token, hash_token(token)


def hash_token(token: str) -> str:
    # SHA-256 (not bcrypt) is right here: the token is already long and random, so there's nothing
    # to brute-force — we only need to avoid storing the usable value. A stolen DB can't sign anyone in.
    return hashlib.sha256(token.encode()).hexdigest()
