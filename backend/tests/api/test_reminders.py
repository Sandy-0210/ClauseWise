"""Step 3.5: reminders API."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import today
from app.models import ActivityLog, Reminder, User
from tests.factories import auth, make_contract, make_reminder, make_user

URL = "/api/v1/reminders"


@pytest.fixture
def owner(db: Session) -> User:
    return make_user(db)


def test_requires_sign_in(client: TestClient):
    assert client.get(URL).status_code == 401


def test_list_hides_dismissed_and_includes_contract_title(client: TestClient, db: Session, owner: User):
    contract = make_contract(db, owner, title="Office Lease")
    make_reminder(db, owner, contract, due_date=today() + timedelta(days=9))
    make_reminder(db, owner, due_date=today() + timedelta(days=2))
    make_reminder(db, owner, status="dismissed")
    make_reminder(db, make_user(db))  # someone else's
    rows = client.get(URL, headers=auth(owner)).json()
    assert [r["contract_title"] for r in rows] == [None, "Office Lease"]  # sorted by due date
    assert len(client.get(f"{URL}?status=dismissed", headers=auth(owner)).json()) == 1


def test_list_filters(client: TestClient, db: Session, owner: User):
    t = today()
    make_reminder(db, owner, due_date=t + timedelta(days=1), reminder_type="payment")
    make_reminder(db, owner, due_date=t + timedelta(days=40), reminder_type="expiry")
    assert len(client.get(f"{URL}?type=payment", headers=auth(owner)).json()) == 1
    month = client.get(f"{URL}?from_date={t}&to_date={t + timedelta(days=30)}", headers=auth(owner)).json()
    assert [r["reminder_type"] for r in month] == ["payment"]


def test_badge_counts_pending_overdue_or_due_within_7_days(client: TestClient, db: Session, owner: User):
    t = today()
    for days, status in [(-3, "pending"), (0, "pending"), (7, "pending"), (8, "pending"), (1, "completed"), (1, "dismissed")]:
        make_reminder(db, owner, due_date=t + timedelta(days=days), status=status)
    assert client.get(f"{URL}/badge", headers=auth(owner)).json() == {"count": 3}


def test_create(client: TestClient, db: Session, owner: User):
    contract = make_contract(db, owner)
    body = {"title": "  Send notice  ", "due_date": str(today()), "reminder_type": "renewal_notice", "priority": "high",
            "contract_id": contract.id}
    response = client.post(URL, json=body, headers=auth(owner))
    assert response.status_code == 201
    created = response.json()
    assert (created["title"], created["status"], created["source"]) == ("Send notice", "pending", "manual")
    assert db.scalar(select(ActivityLog).where(ActivityLog.user_id == owner.id)).action == "reminder_created"


@pytest.mark.parametrize(
    ("change", "field"),
    [({"due_date": "2000-01-01"}, "due_date"), ({"title": ""}, "title"), ({"priority": "urgent"}, "priority"),
     ({"contract_id": 999999999}, "contract_id"), ({"status": "completed"}, "status")],
)
def test_create_validation(client: TestClient, owner: User, change: dict, field: str):
    body = {"title": "Pay rent", "due_date": str(today() + timedelta(days=1)), **change}
    response = client.post(URL, json=body, headers=auth(owner))
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == field


def test_cant_link_someone_elses_or_an_archived_contract(client: TestClient, db: Session, owner: User):
    for contract in (make_contract(db, make_user(db)), make_contract(db, owner, status="archived")):
        body = {"title": "x", "due_date": str(today()), "contract_id": contract.id}
        assert client.post(URL, json=body, headers=auth(owner)).status_code == 422


def test_edit_may_keep_an_overdue_date_but_not_move_into_the_past(client: TestClient, db: Session, owner: User):
    overdue = make_reminder(db, owner, due_date=today() - timedelta(days=5))
    kept = client.patch(f"{URL}/{overdue.id}", json={"title": "Renamed", "due_date": str(overdue.due_date)}, headers=auth(owner))
    assert kept.status_code == 200 and kept.json()["title"] == "Renamed"
    moved = client.patch(f"{URL}/{overdue.id}", json={"due_date": str(today() - timedelta(days=1))}, headers=auth(owner))
    assert moved.status_code == 422


def test_complete_reopen(client: TestClient, db: Session, owner: User):
    reminder = make_reminder(db, owner)
    done = client.post(f"{URL}/{reminder.id}/complete", headers=auth(owner)).json()
    assert done["status"] == "completed" and done["completed_at"].endswith("Z")
    again = client.post(f"{URL}/{reminder.id}/reopen", headers=auth(owner)).json()
    assert again["status"] == "pending" and again["completed_at"] is None


@pytest.mark.parametrize(("offset", "expected"), [(-10, 1), (5, 6)])
def test_snooze_from_today_when_overdue_else_from_due_date(client: TestClient, db: Session, owner: User, offset: int, expected: int):
    reminder = make_reminder(db, owner, due_date=today() + timedelta(days=offset))
    body = client.post(f"{URL}/{reminder.id}/snooze", json={"days": 1}, headers=auth(owner)).json()
    assert body["due_date"] == str(today() + timedelta(days=expected))


def test_delete_is_soft_and_restore_brings_it_back_exactly(client: TestClient, db: Session, owner: User):
    overdue = make_reminder(db, owner, due_date=today() - timedelta(days=3))
    client.post(f"{URL}/{overdue.id}/complete", headers=auth(owner))
    assert client.delete(f"{URL}/{overdue.id}", headers=auth(owner)).status_code == 204
    assert overdue.id not in [r["id"] for r in client.get(URL, headers=auth(owner)).json()]
    assert client.delete(f"{URL}/{overdue.id}", headers=auth(owner)).status_code == 404  # already deleted
    restored = client.post(f"{URL}/{overdue.id}/restore", headers=auth(owner)).json()
    assert (restored["status"], restored["due_date"]) == ("completed", str(overdue.due_date))  # overdue date kept


def test_someone_elses_reminder_is_404(client: TestClient, db: Session, owner: User):
    theirs = make_reminder(db, make_user(db))
    for method, path in [("patch", ""), ("post", "/complete"), ("post", "/snooze"), ("delete", ""), ("post", "/restore")]:
        body = {"days": 1} if path == "/snooze" else ({"title": "x"} if method == "patch" else None)
        response = client.request(method.upper(), f"{URL}/{theirs.id}{path}", json=body, headers=auth(owner))
        assert response.status_code == 404, method + path
    assert db.get(Reminder, theirs.id).title == "Renewal notice"
