"""Step 3.3: login, JWT access tokens, /me, refresh rotation, logout and the lockout."""

import base64
import json
import time
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import security
from app.core.security import create_access_token, hash_token
from app.models import LoginAttempt, RefreshToken, User

AUTH = "/api/v1/auth"
EMAIL, PASSWORD = "lena.test@example.com", "Contract2026"




@pytest.fixture
def user_id(client: TestClient) -> int:
    response = client.post(f"{AUTH}/register", json={"full_name": "Lena Test", "email": EMAIL, "password": PASSWORD})
    assert response.status_code == 201
    return response.json()["id"]


def login(client: TestClient, email: str = EMAIL, password: str = PASSWORD, headers: dict | None = None, **extra):
    """`extra` goes into the JSON body (e.g. remember_me=True); `headers` are HTTP headers."""
    return client.post(f"{AUTH}/login", json={"email": email, "password": password, **extra}, headers=headers)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- login ----------


def test_login_returns_tokens_and_user(client: TestClient, db: Session, user_id: int):
    response = login(client, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) Chrome/131.0"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in", "refresh_token", "refresh_expires_at", "user"}
    assert body["token_type"] == "bearer" and body["expires_in"] == 900
    assert body["user"]["id"] == user_id

    stored = db.scalar(select(RefreshToken).where(RefreshToken.user_id == user_id))
    assert stored.token_hash == hash_token(body["refresh_token"])  # only the hash is stored…
    assert body["refresh_token"] not in stored.token_hash  # …never the token itself
    assert stored.device_label == "Chrome on macOS"
    assert db.get(User, user_id).last_login_at is not None


def test_access_token_contents(client: TestClient, user_id: int):
    token = login(client).json()["access_token"]
    header, payload, _signature = token.split(".")
    decode = lambda part: json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))  # noqa: E731
    assert decode(header) == {"alg": "HS256", "typ": "JWT"}
    claims = decode(payload)
    assert claims["sub"] == str(user_id) and claims["type"] == "access"
    assert isinstance(claims["sid"], int)  # which sign-in (refresh_tokens row) this token belongs to
    assert claims["exp"] - claims["iat"] == 900
    assert EMAIL not in token and PASSWORD not in token  # nothing personal or secret inside


@pytest.mark.parametrize(("remember", "lifetime"), [(False, timedelta(hours=8)), (True, timedelta(days=30))])
def test_refresh_lifetime_depends_on_remember_me(client: TestClient, user_id: int, remember: bool, lifetime: timedelta):
    expires = datetime.fromisoformat(login(client, remember_me=remember).json()["refresh_expires_at"]).replace(tzinfo=None)
    assert abs(expires - (now_utc() + lifetime)) < timedelta(minutes=1)


def test_email_case_doesnt_matter(client: TestClient, user_id: int):
    assert login(client, email="LENA.Test@Example.com").status_code == 200


def test_wrong_password_unknown_email_and_disabled_user_look_identical(client: TestClient, db: Session, user_id: int):
    wrong = login(client, password="WrongPass1")
    unknown = login(client, email="nobody@example.com")
    db.execute(update(User).where(User.id == user_id).values(is_active=False))
    disabled = login(client)
    for response in (wrong, unknown, disabled):
        assert response.status_code == 401
        assert response.json() == wrong.json() == {
            "error": {"code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect.", "details": None}
        }


@pytest.mark.parametrize("body", [{"email": EMAIL}, {"email": EMAIL, "password": ""}, {"email": EMAIL, "password": "x", "admin": True}])
def test_login_validation(client: TestClient, body: dict):
    assert client.post(f"{AUTH}/login", json=body).status_code == 422


# ---------- lockout ----------


def test_five_failures_lock_the_email_even_for_the_right_password(client: TestClient, user_id: int):
    for _ in range(5):
        assert login(client, password="WrongPass1").status_code == 401
    locked = login(client)  # correct password, but locked
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"
    assert 1 <= int(locked.headers["retry-after"]) <= 30
    assert login(client, email="someone.else@example.com").status_code == 401  # other emails unaffected


def test_unknown_emails_are_locked_too(client: TestClient):
    """Otherwise "locked vs. not locked" would reveal which emails have accounts."""
    for _ in range(5):
        login(client, email="ghost@example.com")
    assert login(client, email="ghost@example.com").status_code == 429


def test_lock_ends_after_30_seconds(client: TestClient, db: Session, user_id: int):
    for _ in range(5):
        login(client, password="WrongPass1")
    assert login(client).status_code == 429
    # Pretend the failures happened 31 seconds ago (instead of really waiting).
    db.execute(update(LoginAttempt).where(LoginAttempt.email == EMAIL).values(attempted_at=now_utc() - timedelta(seconds=31)))
    assert login(client).status_code == 200


def test_a_success_resets_the_count(client: TestClient, user_id: int):
    for _ in range(4):
        login(client, password="WrongPass1")
    assert login(client).status_code == 200
    for _ in range(4):
        login(client, password="WrongPass1")
    assert login(client).status_code == 200  # 4 + success + 4 never makes 5 in a row


# ---------- /me and the Bearer token ----------


def test_me_with_a_valid_token(client: TestClient, user_id: int):
    token = login(client).json()["access_token"]
    response = client.get(f"{AUTH}/me", headers=bearer(token))
    assert response.status_code == 200 and response.json()["email"] == EMAIL


def test_me_without_a_token_is_401_with_www_authenticate(client: TestClient):
    response = client.get(f"{AUTH}/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def _forged(secret: str, **claims) -> str:
    base = {"sub": "1", "type": "access", "iat": int(time.time()), "exp": int(time.time()) + 900}
    return jwt.encode({**base, **claims}, secret, algorithm="HS256")


def _alg_none_token() -> str:
    part = lambda obj: base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{part({'alg': 'none', 'typ': 'JWT'})}.{part({'sub': '1', 'type': 'access', 'iat': 0, 'exp': 9999999999})}."


@pytest.mark.parametrize(
    ("label", "make_header"),
    [
        ("wrong scheme", lambda t: {"Authorization": f"Basic {t}"}),
        ("garbage", lambda t: bearer("not-a-jwt")),
        ("one character changed", lambda t: bearer(t[:-2] + ("A" if t[-2] != "A" else "B") + t[-1])),
        ("signed with another secret", lambda t: bearer(_forged("some-other-secret-that-is-long-enough"))),
        ("alg none", lambda t: bearer(_alg_none_token())),
        ("wrong token type", lambda t: bearer(_forged(security.get_settings().jwt_secret_key.get_secret_value(), type="refresh"))),
    ],
)
def test_bad_tokens_are_rejected(client: TestClient, user_id: int, label: str, make_header):
    token = login(client).json()["access_token"]
    response = client.get(f"{AUTH}/me", headers=make_header(token))
    assert response.status_code == 401, label


def test_expired_token_says_so(client: TestClient, user_id: int):
    token, _ = create_access_token(user_id, now=datetime.now(timezone.utc) - timedelta(minutes=20))
    response = client.get(f"{AUTH}/me", headers=bearer(token))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"  # the frontend refreshes on this code


def test_refresh_token_cannot_be_used_as_access_token(client: TestClient, user_id: int):
    refresh_token = login(client).json()["refresh_token"]
    assert client.get(f"{AUTH}/me", headers=bearer(refresh_token)).status_code == 401


def test_token_of_a_deleted_or_disabled_user_stops_working(client: TestClient, db: Session, user_id: int):
    token = login(client).json()["access_token"]
    db.execute(update(User).where(User.id == user_id).values(is_active=False))
    assert client.get(f"{AUTH}/me", headers=bearer(token)).status_code == 401


# ---------- refresh & logout ----------


def test_refresh_rotates_the_token_and_keeps_the_expiry(client: TestClient, user_id: int):
    first = login(client).json()
    second = client.post(f"{AUTH}/refresh", json={"refresh_token": first["refresh_token"]})
    assert second.status_code == 200
    body = second.json()
    assert body["refresh_token"] != first["refresh_token"]
    assert body["refresh_expires_at"] == first["refresh_expires_at"]  # refreshing doesn't extend the session
    assert client.get(f"{AUTH}/me", headers=bearer(body["access_token"])).status_code == 200


def test_reusing_an_old_refresh_token_revokes_every_session(client: TestClient, db: Session, user_id: int):
    old = login(client).json()["refresh_token"]
    other_device = login(client).json()["refresh_token"]
    new = client.post(f"{AUTH}/refresh", json={"refresh_token": old}).json()["refresh_token"]

    assert client.post(f"{AUTH}/refresh", json={"refresh_token": old}).status_code == 401  # replayed: theft signal
    for token in (new, other_device):
        assert client.post(f"{AUTH}/refresh", json={"refresh_token": token}).status_code == 401
    assert db.scalar(select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))) is None


def test_expired_and_unknown_refresh_tokens(client: TestClient, db: Session, user_id: int):
    token = login(client).json()["refresh_token"]
    db.execute(update(RefreshToken).where(RefreshToken.token_hash == hash_token(token)).values(expires_at=now_utc() - timedelta(seconds=1)))
    assert client.post(f"{AUTH}/refresh", json={"refresh_token": token}).status_code == 401
    assert client.post(f"{AUTH}/refresh", json={"refresh_token": "x" * 64}).status_code == 401
    assert client.post(f"{AUTH}/refresh", json={"refresh_token": "short"}).status_code == 422


def test_logout(client: TestClient, user_id: int):
    token = login(client).json()["refresh_token"]
    response = client.post(f"{AUTH}/logout", json={"refresh_token": token})
    assert response.status_code == 204 and response.content == b""
    assert client.post(f"{AUTH}/refresh", json={"refresh_token": token}).status_code == 401
    assert client.post(f"{AUTH}/logout", json={"refresh_token": token}).status_code == 204  # repeatable


PUBLIC_ENDPOINTS = {
    ("get", "/api/v1/health"),
    ("post", "/api/v1/auth/register"),
    ("post", "/api/v1/auth/login"),
    ("post", "/api/v1/auth/refresh"),  # proves identity with the refresh token instead
    ("post", "/api/v1/auth/logout"),  # same
}


def test_every_endpoint_requires_sign_in_except_the_public_list(client: TestClient):
    """A safety net: a new endpoint that forgets `user: CurrentUser` fails this test."""
    spec = client.get("/api/v1/openapi.json").json()
    operations = {(method, path): op for path, ops in spec["paths"].items() for method, op in ops.items()}
    unprotected = {key for key, op in operations.items() if not op.get("security")}
    assert unprotected == PUBLIC_ENDPOINTS
    assert len(operations) > len(PUBLIC_ENDPOINTS)


# ---------- step 7.1: the refresh token in an httpOnly cookie (decision D10) ----------


def refresh_cookie_header(response) -> str:
    return next(v for k, v in response.headers.multi_items() if k == "set-cookie" and v.startswith("cw_refresh="))


@pytest.mark.parametrize("remember, persistent", [(False, False), (True, True)])
def test_cookie_login_hides_the_refresh_token_from_scripts(client: TestClient, user_id: int, remember: bool, persistent: bool):
    response = login(client, refresh_in_cookie=True, remember_me=remember)
    assert response.status_code == 200 and response.json()["refresh_token"] is None  # not in the JSON a script can read
    cookie = refresh_cookie_header(response).lower()
    assert all(part in cookie for part in ("httponly", "samesite=strict", "path=/api/v1/auth"))
    assert "secure" not in cookie  # development and tests run on http://
    assert ("max-age=" in cookie) is persistent  # a normal sign-in ends when the browser closes


def test_cookie_refresh_rotates_the_cookie(client: TestClient, db: Session, user_id: int):
    login(client, refresh_in_cookie=True)
    first = client.cookies.get("cw_refresh")
    response = client.post(f"{AUTH}/refresh")  # no body: the browser sends the cookie by itself
    assert response.status_code == 200 and response.json()["refresh_token"] is None
    assert client.get(f"{AUTH}/me", headers=bearer(response.json()["access_token"])).status_code == 200
    second = client.cookies.get("cw_refresh")
    assert second and second != first
    assert db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(first))).revoked_at is not None


def test_a_dead_cookie_is_removed(client: TestClient, user_id: int):
    client.cookies.set("cw_refresh", "x" * 43, domain="testserver.local", path="/api/v1/auth")
    response = client.post(f"{AUTH}/refresh")
    assert "cw_refresh=" in response.request.headers.get("cookie", "")  # the dead cookie was really sent
    assert response.status_code == 401 and response.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"
    assert "max-age=0" in refresh_cookie_header(response).lower()  # the browser deletes it
    assert response.headers.get("x-request-id")
    nothing = client.post(f"{AUTH}/refresh")
    assert nothing.status_code == 401


def test_cookie_logout_revokes_and_clears(client: TestClient, user_id: int):
    login(client, refresh_in_cookie=True)
    token = client.cookies.get("cw_refresh")
    response = client.post(f"{AUTH}/logout")
    assert response.status_code == 204 and "max-age=0" in refresh_cookie_header(response).lower()
    client.cookies.clear()
    client.cookies.set("cw_refresh", token, domain="testserver.local", path="/api/v1/auth")
    again = client.post(f"{AUTH}/refresh")
    assert again.request.headers.get("cookie") == f"cw_refresh={token}"
    assert again.status_code == 401  # signed out for real, not just a forgotten cookie


def test_body_tokens_still_work_and_win_over_the_cookie(client: TestClient, user_id: int):
    """Postman and other API clients keep the Phase 3 behaviour."""
    plain = login(client).json()
    assert plain["refresh_token"] and "cw_refresh" not in client.cookies
    login(client, refresh_in_cookie=True)
    rotated = client.post(f"{AUTH}/refresh", json={"refresh_token": plain["refresh_token"]})
    assert rotated.status_code == 200 and rotated.json()["refresh_token"]  # body in → body out
    assert client.post(f"{AUTH}/logout", json={"refresh_token": rotated.json()["refresh_token"]}).status_code == 204


def test_the_cookie_is_https_only_in_production(client: TestClient, user_id: int, monkeypatch: pytest.MonkeyPatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert "; secure" in refresh_cookie_header(login(client, refresh_in_cookie=True)).lower()


# ---------- step 8.2: a damaged password hash ----------


@pytest.mark.parametrize("stored", ["", "not-a-bcrypt-hash", "$2b$12$short"])
def test_a_damaged_password_hash_is_a_wrong_password_not_a_crash(stored: str):
    assert security.verify_password("Contract2026", stored) is False
