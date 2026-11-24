"""Step 8.6 — rate limits per IP address (app/core/rate_limit.py)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import rate_limit, storage
from app.core.config import get_settings
from app.core.rate_limit import LIMITS, Limit, RateLimiter, limiter
from app.models import User
from tests.factories import auth, make_user

API = "/api/v1"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    """Time that moves only when the test says so (no real waiting)."""
    fake = FakeClock()
    monkeypatch.setattr(limiter, "_clock", fake)
    return fake


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(storage, "upload_root", lambda: tmp_path)
    return tmp_path


@pytest.fixture
def other_address(client: TestClient) -> Iterator[TestClient]:
    """The same app, called from another IP address."""
    with TestClient(client.app, client=("203.0.113.7", 50000)) as other:
        yield other


def assert_limited(response, what: str) -> int:
    assert response.status_code == 429, response.text[:200]
    error = response.json()["error"]
    assert error["code"] == "RATE_LIMITED" and what in error["message"] and "Please wait" in error["message"]
    wait = int(response.headers["retry-after"])
    assert wait == error["details"]["retry_after_seconds"] >= 1
    return wait


# ---------- each limited endpoint ----------


def test_sign_in_10_tries_a_minute_per_address_whatever_the_email(client: TestClient, other_address: TestClient, clock: FakeClock):
    """The per-email lockout (5 failures) can't stop one machine trying many emails; this does."""
    for n in range(10):
        response = client.post(f"{API}/auth/login", json={"email": f"guess{n}@example.com", "password": "Wrong-pass-1"})
        assert response.status_code == 401, n
    wait = assert_limited(client.post(f"{API}/auth/login", json={"email": "guess99@example.com", "password": "x"}), "sign-in attempts")
    assert wait == 60
    assert other_address.post(f"{API}/auth/login", json={"email": "guess0@example.com", "password": "x"}).status_code == 401  # not blocked
    clock.now += 60  # the oldest attempt leaves the window
    assert client.post(f"{API}/auth/login", json={"email": "guess0@example.com", "password": "x"}).status_code == 401


def test_sign_up_5_accounts_an_hour_per_address(client: TestClient, db: Session, clock: FakeClock):
    for n in range(5):
        body = {"full_name": "Rate Test", "email": f"rate{n}@example.com", "password": "Fake-pass-123"}
        assert client.post(f"{API}/auth/register", json=body).status_code == 201
    sixth = client.post(f"{API}/auth/register", json={"full_name": "Rate Test", "email": "rate5@example.com", "password": "Fake-pass-123"})
    wait = assert_limited(sixth, "new accounts")
    assert wait == 3600 and "60 minutes" in sixth.json()["error"]["message"]
    assert db.scalar(select(func.count()).select_from(User).where(User.email == "rate5@example.com")) == 0  # nothing created


def test_session_renewal_30_a_minute(client: TestClient, clock: FakeClock):
    for _ in range(30):
        assert client.post(f"{API}/auth/refresh", json={"refresh_token": "x" * 43}).status_code == 401
    assert_limited(client.post(f"{API}/auth/refresh", json={"refresh_token": "x" * 43}), "session renewals")


def test_uploads_30_an_hour(client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch, clock: FakeClock):
    monkeypatch.setitem(LIMITS, "upload", Limit(3, 3600, "uploads"))  # 3 instead of 30 keeps the test fast
    owner = make_user(db)

    def upload(pages: int):
        files = {"file": (f"{pages}.pdf", storage.pdf_bytes_for_tests(pages), "application/pdf")}
        return client.post(f"{API}/documents/upload", files=files, headers=auth(owner))

    assert [upload(n).status_code for n in (1, 2, 3)] == [202, 202, 202]
    assert_limited(upload(4), "uploads")
    assert LIMITS["upload"] == Limit(3, 3600, "uploads")


def test_ai_questions_20_a_minute_shared_by_chat_stream_and_explain(client: TestClient, db: Session, clock: FakeClock):
    """Counted before anything else, so even refused requests (here: a missing chat) use up the allowance."""
    headers = auth(make_user(db))
    for _ in range(20):
        assert client.post(f"{API}/chat/sessions/999999/messages", json={"content": "Rent?"}, headers=headers).status_code == 404
    assert_limited(client.post(f"{API}/chat/sessions/999999/messages", json={"content": "Rent?"}, headers=headers), "questions to the AI")
    assert_limited(client.post(f"{API}/chat/sessions/999999/messages/stream", json={"content": "Rent?"}, headers=headers), "questions")
    assert_limited(client.post(f"{API}/clauses/999999/explain", headers=headers), "questions to the AI")
    # Everything else still works: the limit is only on what is expensive or guessable.
    assert client.get(f"{API}/chat/sessions", headers=headers).status_code == 200


# ---------- the rules around it ----------


def test_x_forwarded_for_does_not_give_a_fresh_allowance(client: TestClient, clock: FakeClock):
    """Anyone can type this header; the app only uses the real connection's address."""
    for n in range(10):
        client.post(f"{API}/auth/login", json={"email": f"g{n}@example.com", "password": "x"}, headers={"X-Forwarded-For": f"10.0.0.{n}"})
    response = client.post(f"{API}/auth/login", json={"email": "g@example.com", "password": "x"}, headers={"X-Forwarded-For": "10.9.9.9"})
    assert response.status_code == 429


def test_the_wait_counts_down_as_the_window_moves(client: TestClient, clock: FakeClock):
    for _ in range(10):
        client.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "x"})
        clock.now += 3  # 10 attempts over 30 seconds
    response = client.post(f"{API}/auth/login", json={"email": "a@example.com", "password": "x"})
    assert int(response.headers["retry-after"]) == 30  # the first attempt (30 s ago) leaves the 60 s window in 30 s
    clock.now += 30
    assert client.post(f"{API}/auth/login", json={"email": "b@example.com", "password": "x"}).status_code == 401


def test_limits_can_be_turned_off_for_measuring(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings(), "rate_limits_enabled", False)
    for n in range(15):
        assert client.post(f"{API}/auth/login", json={"email": f"off{n}@example.com", "password": "x"}).status_code == 401


def test_limited_answers_carry_the_security_headers(client: TestClient, clock: FakeClock):
    for n in range(10):
        client.post(f"{API}/auth/login", json={"email": f"h{n}@example.com", "password": "x"})
    response = client.post(f"{API}/auth/login", json={"email": "h@example.com", "password": "x"})
    assert response.status_code == 429 and response.headers["x-content-type-options"] == "nosniff"


def test_an_unknown_rule_fails_at_start_up():
    with pytest.raises(KeyError):
        rate_limit.rate_limit("logn")


# ---------- the limiter on its own ----------


def test_limiter_counts_per_rule_and_per_address():
    clock = FakeClock()
    counts = RateLimiter(clock)
    limit = Limit(2, 10, "tries")
    assert [counts.hit("a", "1.1.1.1", limit) for _ in range(3)] == [0, 0, 10]
    assert counts.hit("a", "2.2.2.2", limit) == 0  # another address
    assert counts.hit("b", "1.1.1.1", limit) == 0  # another rule
    clock.now += 9.5
    assert counts.hit("a", "1.1.1.1", limit) == 1  # rounded up, never 0 while refused
    clock.now += 0.5
    assert counts.hit("a", "1.1.1.1", limit) == 0


def test_limiter_forgets_idle_addresses():
    clock = FakeClock()
    counts = RateLimiter(clock)
    limit = Limit(5, 60, "tries")
    for n in range(999):
        counts.hit("login", f"10.0.{n // 250}.{n % 250}", limit)
    assert len(counts._hits) == 999
    clock.now += 3601  # longer than the longest window (1 hour)
    counts.hit("login", "10.9.9.9", limit)  # the 1000th call tidies up
    assert list(counts._hits) == [("login", "10.9.9.9")]
