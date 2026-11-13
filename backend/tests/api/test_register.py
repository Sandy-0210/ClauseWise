"""Step 3.2: POST /api/v1/auth/register — Pydantic validation, 201, 409, 422."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.models import User, UserSettings

URL = "/api/v1/auth/register"


@pytest.fixture(autouse=True)
def fast_bcrypt():
    """Opt out of the fast-hash fixture: these tests check the real cost-12 hash."""
VALID = {"full_name": "Asha Verma", "email": "asha.test@example.com", "password": "Contract2026", "organization": "Verma Legal"}


def test_register_creates_the_user(client: TestClient, db: Session):
    response = client.post(URL, json=VALID)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "full_name", "organization", "theme_preference", "created_at"}
    assert body["email"] == "asha.test@example.com"
    assert body["theme_preference"] == "system"
    assert body["created_at"].endswith("Z")  # UTC marker, so browsers show the right local time

    user = db.get(User, body["id"])
    assert user is not None
    assert db.get(UserSettings, user.id) is not None  # default preferences row created too


def test_response_never_contains_the_password_or_its_hash(client: TestClient):
    response = client.post(URL, json=VALID)
    assert "password" not in response.text
    assert "$2b$" not in response.text


def test_password_is_stored_as_a_bcrypt_hash(client: TestClient, db: Session):
    user_id = client.post(URL, json=VALID).json()["id"]
    stored = db.get(User, user_id).password_hash
    assert stored.startswith("$2b$12$") and stored != VALID["password"]
    assert verify_password(VALID["password"], stored)
    assert not verify_password("WrongPassword1", stored)


def test_input_is_cleaned(client: TestClient):
    body = client.post(URL, json={**VALID, "full_name": "  Asha Verma  ", "email": "  Asha.Test@EXAMPLE.com "}).json()
    assert body["full_name"] == "Asha Verma"
    assert body["email"] == "asha.test@example.com"


def test_same_email_is_409_even_with_different_case(client: TestClient):
    assert client.post(URL, json=VALID).status_code == 201
    response = client.post(URL, json={**VALID, "email": "ASHA.TEST@example.com", "full_name": "Someone Else"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


def test_seeded_demo_email_is_taken(client: TestClient):
    """clausewise_test holds the seeded demo user."""
    response = client.post(URL, json={**VALID, "email": "priya.sharma@example.com"})
    assert response.status_code == 409


@pytest.mark.parametrize(
    ("change", "field", "message_part"),
    [
        ({"email": "not-an-email"}, "email", "valid email"),
        ({"password": "short1"}, "password", "at least 8 characters"),
        ({"password": "onlyletters"}, "password", "a number"),
        ({"password": "12345678"}, "password", "a letter"),
        ({"password": "a1" + "x" * 80}, "password", "72 bytes"),
        ({"full_name": "A"}, "full_name", "at least 2"),
        ({"full_name": "   "}, "full_name", "at least 2"),  # spaces are trimmed first
        ({"is_active": False}, "is_active", "Extra inputs are not permitted"),
        ({"id": 1}, "id", "Extra inputs are not permitted"),
    ],
)
def test_invalid_input_is_422_with_the_field_named(client: TestClient, change: dict, field: str, message_part: str):
    response = client.post(URL, json={**VALID, **change})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert any(d["field"] == field and message_part in d["message"] for d in error["details"]), error["details"]


def test_missing_fields_are_all_reported(client: TestClient):
    error = client.post(URL, json={"email": "x@example.com"}).json()["error"]
    assert {d["field"] for d in error["details"]} == {"full_name", "password"}


def test_body_that_is_not_json(client: TestClient):
    response = client.post(URL, content="full_name=x", headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_JSON"


def test_nothing_is_saved_when_validation_fails(client: TestClient, db: Session):
    client.post(URL, json={**VALID, "password": "weak"})
    assert db.scalar(select(User).where(User.email == VALID["email"])) is None


def test_get_is_not_allowed(client: TestClient):
    assert client.get(URL).status_code == 405


def test_simultaneous_signups_get_409_not_500(db: Session, monkeypatch: pytest.MonkeyPatch):
    """
    Two requests with the same email at the same moment can BOTH pass the "already exists?" check.
    Simulate the second one by hiding that check: the INSERT then hits the UNIQUE index, and the
    service must turn the database error into the same friendly 409.
    """
    from app.core.errors import AppError
    from app.schemas.user import RegisterRequest
    from app.services.users import register_user

    register_user(db, RegisterRequest(**VALID))
    monkeypatch.setattr(db, "scalar", lambda *_args, **_kwargs: None)  # the early check now sees nothing
    with pytest.raises(AppError) as err:
        register_user(db, RegisterRequest(**{**VALID, "full_name": "Second Request"}))
    assert err.value.status_code == 409 and err.value.code == "EMAIL_TAKEN"
