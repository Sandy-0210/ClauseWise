"""
Reminder rules (same as the Phase 1 Reminders page):
- New reminders can't be in the past. Editing an overdue reminder may keep its old date.
- Snooze: overdue reminders move forward from TODAY, others from their own due date.
- The sidebar badge counts pending reminders that are overdue or due within 7 days.
- A linked contract must be yours (otherwise 422 on that field — no hint whether it exists).
- Delete is a SOFT delete: the reminder is marked "dismissed" and hidden everywhere, so "Undo" can
  bring it back exactly as it was (re-creating it would fail for an overdue one — no past dates).
"""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dates import today
from app.core.errors import AppError
from app.models import Contract, Reminder, User
from app.models.enums import ContractStatus, ReminderSource, ReminderStatus
from app.schemas.reminder import ReminderCreate, ReminderUpdate
from app.services.activity import log_activity

NOT_FOUND = AppError(404, "REMINDER_NOT_FOUND", "Reminder not found.")
BADGE_WITHIN_DAYS = 7


def _field_error(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", "Some fields are invalid.", [{"field": field, "location": "body", "message": message}])


def _check_contract(db: Session, user: User, contract_id: int | None) -> None:
    if contract_id is None:
        return
    ok = db.scalar(select(Contract.id).where(Contract.id == contract_id, Contract.user_id == user.id,
                                             Contract.status != ContractStatus.ARCHIVED))
    if ok is None:
        raise _field_error("contract_id", "Choose one of your (non-archived) contracts.")


def _rows_query(user: User):
    return (
        select(Reminder, Contract.title.label("contract_title"))
        .outerjoin(Contract, Contract.id == Reminder.contract_id)
        .where(Reminder.user_id == user.id)
    )


def reminder_row(reminder: Reminder, contract_title: str | None) -> dict:
    return {**{c: getattr(reminder, c) for c in (
        "id", "contract_id", "title", "description", "reminder_type", "due_date", "priority", "status", "source",
        "completed_at", "created_at")}, "contract_title": contract_title}


def get_owned(db: Session, user: User, reminder_id: int) -> Reminder:
    reminder = db.scalar(select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user.id))
    if reminder is None:
        raise NOT_FOUND
    return reminder


def as_row(db: Session, user: User, reminder: Reminder) -> dict:
    title = db.scalar(select(Contract.title).where(Contract.id == reminder.contract_id)) if reminder.contract_id else None
    return reminder_row(reminder, title)


def list_reminders(
    db: Session, user: User, *, status: ReminderStatus | None, contract_id: int | None, reminder_type: str | None,
    from_date: date | None, to_date: date | None,
) -> list[dict]:
    query = _rows_query(user)
    query = query.where(Reminder.status == status) if status else query.where(Reminder.status != ReminderStatus.DISMISSED)
    if contract_id:
        query = query.where(Reminder.contract_id == contract_id)
    if reminder_type:
        query = query.where(Reminder.reminder_type == reminder_type)
    if from_date:
        query = query.where(Reminder.due_date >= from_date)
    if to_date:
        query = query.where(Reminder.due_date <= to_date)
    rows = db.execute(query.order_by(Reminder.due_date, Reminder.id).limit(1000)).all()
    return [reminder_row(r.Reminder, r.contract_title) for r in rows]


def badge_count(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count()).select_from(Reminder).where(
            Reminder.user_id == user.id,
            Reminder.status == ReminderStatus.PENDING,
            Reminder.due_date <= today() + timedelta(days=BADGE_WITHIN_DAYS),
        )
    ) or 0


def create_reminder(db: Session, user: User, data: ReminderCreate) -> Reminder:
    if data.due_date < today():
        raise _field_error("due_date", "Pick today or a future date.")
    _check_contract(db, user, data.contract_id)
    reminder = Reminder(user_id=user.id, **data.model_dump(), status=ReminderStatus.PENDING, source=ReminderSource.MANUAL)
    db.add(reminder)
    log_activity(db, user.id, "reminder_created", f"Reminder created: {data.title}", contract_id=data.contract_id)
    db.commit()
    db.refresh(reminder)
    return reminder


def update_reminder(db: Session, user: User, reminder_id: int, data: ReminderUpdate) -> Reminder:
    reminder = get_owned(db, user, reminder_id)
    changes = data.model_dump(exclude_unset=True)
    if "due_date" in changes and changes["due_date"] != reminder.due_date and changes["due_date"] < today():
        raise _field_error("due_date", "Pick today or a future date.")  # keeping an overdue date is fine; moving INTO the past isn't
    if "contract_id" in changes:
        _check_contract(db, user, changes["contract_id"])
    for field, value in changes.items():
        setattr(reminder, field, value)
    db.commit()
    db.refresh(reminder)
    return reminder


def set_done(db: Session, user: User, reminder_id: int, done: bool) -> Reminder:
    reminder = get_owned(db, user, reminder_id)
    reminder.status = ReminderStatus.COMPLETED if done else ReminderStatus.PENDING
    reminder.completed_at = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0) if done else None
    db.commit()
    db.refresh(reminder)
    return reminder


def snooze(db: Session, user: User, reminder_id: int, days: int) -> Reminder:
    reminder = get_owned(db, user, reminder_id)
    start = max(reminder.due_date, today())  # overdue → from today
    reminder.due_date = start + timedelta(days=days)
    reminder.status = ReminderStatus.PENDING
    reminder.completed_at = None
    db.commit()
    db.refresh(reminder)
    return reminder


def delete_reminder(db: Session, user: User, reminder_id: int) -> None:
    reminder = get_owned(db, user, reminder_id)
    if reminder.status == ReminderStatus.DISMISSED:
        raise NOT_FOUND  # already deleted: behaves like it's gone
    reminder.status = ReminderStatus.DISMISSED
    db.commit()


def restore_reminder(db: Session, user: User, reminder_id: int) -> Reminder:
    """Undo a delete: back to "completed" if it had been done (completed_at is kept), else "pending"."""
    reminder = get_owned(db, user, reminder_id)
    if reminder.status == ReminderStatus.DISMISSED:
        reminder.status = ReminderStatus.COMPLETED if reminder.completed_at else ReminderStatus.PENDING
        db.commit()
        db.refresh(reminder)
    return reminder
