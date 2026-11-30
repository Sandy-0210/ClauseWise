"""Step 3.5: my account — profile, password, preferences, devices, export, deletion."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Contract, RefreshToken, User, UserSettings

AUTH, ME = "/api/v1/auth", "/api/v1/users/me"
EMAIL, PASSWORD = "dev.test@example.com", "Contract2026"


@pytest.fixture
def user_id(client: TestClient) -> int:
    return client.post(f"{AUTH}/register", json={"full_name": "Dev Test", "email": EMAIL, "password": PASSWORD}).json()["id"]


def sign_in(client: TestClient, user_agent: str = "Mozilla/5.0 (Macintosh; Mac OS X 14_5) Chrome/131", password: str = PASSWORD):
    response = client.post(f"{AUTH}/login", json={"email": EMAIL, "password": password}, headers={"User-Agent": user_agent})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


# ---------- profile ----------


def test_update_profile(client: TestClient, user_id: int):
    h = sign_in(client)
    body = client.patch(ME, json={"full_name": "Dev T. Rao", "organization": "Rao & Co", "theme_preference": "dark"}, headers=h).json()
    assert (body["full_name"], body["organization"], body["theme_preference"]) == ("Dev T. Rao", "Rao & Co", "dark")
    assert client.patch(ME, json={"organization": ""}, headers=h).json()["organization"] is None  # "" clears it
    assert client.get(f"{AUTH}/me", headers=h).json()["full_name"] == "Dev T. Rao"


def test_profile_email_rules(client: TestClient, user_id: int):
    h = sign_in(client)
    assert client.patch(ME, json={"email": "PRIYA.SHARMA@example.com"}, headers=h).status_code == 409  # the seeded demo user's
    assert client.patch(ME, json={"email": "not-an-email"}, headers=h).status_code == 422
    assert client.patch(ME, json={"full_name": None}, headers=h).status_code == 422
    assert client.patch(ME, json={"email": "New.Address@Example.com"}, headers=h).json()["email"] == "new.address@example.com"


# ---------- password ----------


def test_change_password_signs_out_other_devices_only(client: TestClient, db: Session, user_id: int):
    sign_in(client, "Mozilla/5.0 (iPhone) Safari/604.1")
    h = sign_in(client)
    wrong = client.post(f"{ME}/change-password", json={"current_password": "Wrong12345", "new_password": "Better2027"}, headers=h)
    assert wrong.status_code == 400 and wrong.json()["error"]["details"][0]["field"] == "current_password"
    same = client.post(f"{ME}/change-password", json={"current_password": PASSWORD, "new_password": PASSWORD}, headers=h)
    assert same.status_code == 422
    weak = client.post(f"{ME}/change-password", json={"current_password": PASSWORD, "new_password": "weak"}, headers=h)
    assert weak.status_code == 422

    ok = client.post(f"{ME}/change-password", json={"current_password": PASSWORD, "new_password": "Better2027"}, headers=h)
    assert ok.json() == {"revoked": 1}
    assert [s["device"] for s in client.get(f"{ME}/sessions", headers=h).json()] == ["Chrome on macOS"]
    assert client.post(f"{AUTH}/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 401
    assert client.post(f"{AUTH}/login", json={"email": EMAIL, "password": "Better2027"}).status_code == 200


# ---------- preferences ----------


def test_settings_defaults_and_partial_update(client: TestClient, user_id: int):
    h = sign_in(client)
    assert client.get(f"{ME}/settings", headers=h).json() == {
        "notifications": {"email_reminders": True, "remind_days_before": 7, "weekly_digest": True, "in_app_alerts": True},
        "ai": {"explanation_style": "simple", "answer_length": "concise", "default_scope": "all"},
    }
    patch = {"notifications": {"in_app_alerts": False}, "ai": {"answer_length": "detailed"}}
    body = client.patch(f"{ME}/settings", json=patch, headers=h).json()
    assert body["notifications"]["in_app_alerts"] is False and body["notifications"]["email_reminders"] is True  # others untouched
    assert body["ai"]["answer_length"] == "detailed"


@pytest.mark.parametrize("patch", [{"notifications": {"remind_days_before": 5}}, {"ai": {"explanation_style": "pirate"}},
                                   {"notifications": {"unknown": True}}, {"theme": "dark"}])
def test_settings_validation(client: TestClient, user_id: int, patch: dict):
    assert client.patch(f"{ME}/settings", json=patch, headers=sign_in(client)).status_code == 422


def test_settings_row_is_created_if_missing(client: TestClient, db: Session, user_id: int):
    db.delete(db.get(UserSettings, user_id))
    db.flush()
    assert client.get(f"{ME}/settings", headers=sign_in(client)).status_code == 200


# ---------- devices ----------


def test_sessions_mark_this_device_and_sign_out_others(client: TestClient, user_id: int):
    sign_in(client, "Mozilla/5.0 (iPhone) Safari/604.1")
    sign_in(client, "Mozilla/5.0 (Windows NT 10.0) Chrome/131 Edg/131")
    h = sign_in(client)
    sessions = client.get(f"{ME}/sessions", headers=h).json()
    assert len(sessions) == 3 and [s["device"] for s in sessions if s["current"]] == ["Chrome on macOS"]

    edge = next(s for s in sessions if s["device"] == "Edge on Windows")
    assert client.delete(f"{ME}/sessions/{edge['id']}", headers=h).status_code == 204
    assert client.delete(f"{ME}/sessions/{edge['id']}", headers=h).status_code == 404  # already ended
    assert client.post(f"{ME}/sessions/revoke-others", headers=h).json() == {"revoked": 1}
    assert len(client.get(f"{ME}/sessions", headers=h).json()) == 1


def test_cant_end_someone_elses_session(client: TestClient, db: Session, user_id: int):
    client.post(f"{AUTH}/register", json={"full_name": "Other Person", "email": "other.person@example.com", "password": PASSWORD})
    client.post(f"{AUTH}/login", json={"email": "other.person@example.com", "password": PASSWORD})
    other = db.scalar(select(RefreshToken).join(User).where(User.email == "other.person@example.com"))
    assert client.delete(f"{ME}/sessions/{other.id}", headers=sign_in(client)).status_code == 404
    db.refresh(other)
    assert other.revoked_at is None  # still signed in


# ---------- export & delete ----------


def test_export_is_a_download_without_secrets(client: TestClient, user_id: int):
    response = client.get(f"{ME}/export", headers=sign_in(client))
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="clausewise-export.json"'
    data = json.loads(response.text)
    assert data["user"]["email"] == EMAIL
    assert "password_hash" not in response.text and "token_hash" not in response.text


def test_delete_account_needs_email_and_password(client: TestClient, db: Session, user_id: int):
    h = sign_in(client)
    client.post("/api/v1/contracts", json={"title": "Mine", "contract_type": "nda"}, headers=h)
    assert client.request("DELETE", ME, json={"confirm_email": "other@example.com", "password": PASSWORD}, headers=h).status_code == 422
    assert client.request("DELETE", ME, json={"confirm_email": EMAIL, "password": "Wrong12345"}, headers=h).status_code == 400
    assert client.request("DELETE", ME, json={"confirm_email": EMAIL, "password": PASSWORD}, headers=h).status_code == 204
    assert db.get(User, user_id, populate_existing=True) is None
    assert db.scalar(select(func.count()).select_from(Contract).where(Contract.user_id == user_id)) == 0
    assert client.get(f"{AUTH}/me", headers=h).status_code == 401  # the token stops working at once


# ---------- step 8.2: a race ----------


def test_two_people_taking_the_same_new_email_at_once_get_409_not_500(db: Session, monkeypatch: pytest.MonkeyPatch):
    """Both requests pass the "already used?" check; the UNIQUE index stops the second one, which gets the friendly 409."""
    from app.core.errors import AppError
    from app.schemas.account import ProfileUpdate
    from app.services.account import update_profile
    from tests.factories import make_user

    first, second = make_user(db), make_user(db)
    db.commit()  # both accounts exist before the two requests
    taken, second_id, second_email = first.email, second.id, second.email
    with monkeypatch.context() as m, pytest.raises(AppError) as err:
        m.setattr(db, "scalar", lambda *_args, **_kwargs: None)  # the early check sees nothing
        update_profile(db, second, ProfileUpdate(email=taken))
    assert err.value.status_code == 409 and err.value.code == "EMAIL_TAKEN"
    assert db.scalar(select(User.email).where(User.id == second_id)) == second_email  # nothing half-saved
