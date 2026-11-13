"""
Reminders — /api/v1/reminders

    GET    /reminders                list (dismissed hidden unless asked for)   → 200
    GET    /reminders/badge          number for the sidebar badge               → 200
    POST   /reminders                create (date today or later)               → 201
    PATCH  /reminders/{id}           edit                                       → 200
    POST   /reminders/{id}/complete  mark done                                  → 200
    POST   /reminders/{id}/reopen    mark not done                              → 200
    POST   /reminders/{id}/snooze    {days}                                     → 200
    DELETE /reminders/{id}           soft delete (hidden)                       → 204
    POST   /reminders/{id}/restore   undo a delete                              → 200

Why separate /complete, /reopen, /snooze instead of PATCH {status}? Each is an ACTION with its own
rule (completed_at, "snooze from today if overdue"). Naming the action keeps those rules on the server.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.models.enums import ReminderStatus, ReminderType
from app.schemas.reminder import BadgeCount, ReminderCreate, ReminderRow, ReminderUpdate, SnoozeRequest
from app.services import reminders as service

router = APIRouter(prefix="/reminders", tags=["Reminders"])
ReminderId = Annotated[int, Path(gt=0)]


@router.get("", response_model=list[ReminderRow], summary="My reminders, by due date")
def list_reminders(
    user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[ReminderStatus | None, Query(alias="status")] = None,
    contract_id: Annotated[int | None, Query(gt=0)] = None,
    reminder_type: Annotated[ReminderType | None, Query(alias="type")] = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[dict]:
    """Not paginated: a person's reminders fit in one response (capped at 1,000). The calendar
    view asks for one month with from_date / to_date."""
    return service.list_reminders(db, user, status=status_filter, contract_id=contract_id, reminder_type=reminder_type,
                                  from_date=from_date, to_date=to_date)


@router.get("/badge", response_model=BadgeCount, summary="Count for the sidebar badge")
def badge(user: CurrentUser, db: DbSession) -> BadgeCount:
    return BadgeCount(count=service.badge_count(db, user))


@router.post("", response_model=ReminderRow, status_code=status.HTTP_201_CREATED, summary="Create a reminder")
def create(body: ReminderCreate, user: CurrentUser, db: DbSession) -> dict:
    return service.as_row(db, user, service.create_reminder(db, user, body))


@router.patch("/{reminder_id}", response_model=ReminderRow, summary="Edit a reminder")
def update(reminder_id: ReminderId, body: ReminderUpdate, user: CurrentUser, db: DbSession) -> dict:
    return service.as_row(db, user, service.update_reminder(db, user, reminder_id, body))


@router.post("/{reminder_id}/complete", response_model=ReminderRow, summary="Mark done")
def complete(reminder_id: ReminderId, user: CurrentUser, db: DbSession) -> dict:
    return service.as_row(db, user, service.set_done(db, user, reminder_id, True))


@router.post("/{reminder_id}/reopen", response_model=ReminderRow, summary="Mark not done")
def reopen(reminder_id: ReminderId, user: CurrentUser, db: DbSession) -> dict:
    return service.as_row(db, user, service.set_done(db, user, reminder_id, False))


@router.post("/{reminder_id}/snooze", response_model=ReminderRow, summary="Move the due date forward")
def snooze(reminder_id: ReminderId, body: SnoozeRequest, user: CurrentUser, db: DbSession) -> dict:
    return service.as_row(db, user, service.snooze(db, user, reminder_id, body.days))


@router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a reminder")
def delete(reminder_id: ReminderId, user: CurrentUser, db: DbSession) -> Response:
    """Soft delete: hidden from lists and the badge; POST /restore undoes it."""
    service.delete_reminder(db, user, reminder_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{reminder_id}/restore", response_model=ReminderRow, summary="Undo a delete")
def restore(reminder_id: ReminderId, user: CurrentUser, db: DbSession) -> dict:
    return service.as_row(db, user, service.restore_reminder(db, user, reminder_id))
