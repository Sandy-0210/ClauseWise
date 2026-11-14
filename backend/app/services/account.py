"""The signed-in user's own account: profile, password, preferences, devices, export, deletion."""

from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_password, verify_password
from app.core.storage import delete_files
from app.models import (
    ActivityLog,
    ChatSession,
    Contract,
    LoginAttempt,
    RefreshToken,
    Reminder,
    Report,
    User,
    UserSettings,
)
from app.rag import vector_store
from app.schemas.account import AccountDeletion, PasswordChange, ProfileUpdate, SettingsPatch
from app.services.auth import device_label
from app.services.documents import stored_files_of
from app.services.users import EMAIL_TAKEN


def _field_error(status: int, code: str, field: str, message: str) -> AppError:
    return AppError(status, code, message, [{"field": field, "location": "body", "message": message}])


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


# ---------- profile ----------


def update_profile(db: Session, user: User, data: ProfileUpdate) -> User:
    changes = data.model_dump(exclude_unset=True)
    if "organization" in changes:
        changes["organization"] = changes["organization"] or None  # "" clears it
    if changes.get("email") and changes["email"] != user.email:
        if db.scalar(select(User.id).where(User.email == changes["email"])):
            raise EMAIL_TAKEN
    for field, value in changes.items():
        setattr(user, field, value)
    try:
        db.commit()
    except IntegrityError:  # someone took the email at the same moment
        db.rollback()
        raise EMAIL_TAKEN from None
    db.refresh(user)
    return user


def change_password(db: Session, user: User, data: PasswordChange, current_session_id: int | None) -> int:
    """Returns how many OTHER devices were signed out."""
    if not verify_password(data.current_password, user.password_hash):
        # 400, not 401: the user IS signed in; one field is wrong. (A 401 would make the app sign them out.)
        raise _field_error(400, "WRONG_PASSWORD", "current_password", "Your current password is incorrect.")
    if data.new_password == data.current_password:
        raise _field_error(422, "VALIDATION_ERROR", "new_password", "Choose a password different from your current one.")
    user.password_hash = hash_password(data.new_password)
    # A new password should lock out anyone who knew the old one: end every OTHER sign-in.
    revoked = revoke_sessions(db, user, keep=current_session_id)
    db.commit()
    return revoked


# ---------- preferences ----------


def get_settings(db: Session, user: User) -> UserSettings:
    row = db.get(UserSettings, user.id)
    if row is None:  # accounts made before step 3.2 created the row automatically
        row = UserSettings(user_id=user.id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def update_settings(db: Session, user: User, data: SettingsPatch) -> UserSettings:
    row = get_settings(db, user)
    for group in (data.notifications, data.ai):
        if group is not None:
            for field, value in group.model_dump(exclude_unset=True, exclude_none=True).items():
                setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return row


def settings_out(row: UserSettings) -> dict:
    return {"notifications": row, "ai": row}


# ---------- devices ----------


def list_sessions(db: Session, user: User, current_session_id: int | None) -> list[dict]:
    rows = db.scalars(
        select(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > _now())
        .order_by(RefreshToken.last_used_at.desc(), RefreshToken.id.desc())
    ).all()
    return [
        {"id": r.id, "device": r.device_label or device_label(None), "ip_address": r.ip_address, "signed_in_at": r.created_at,
         "last_active_at": r.last_used_at, "expires_at": r.expires_at, "current": r.id == current_session_id}
        for r in rows
    ]


def revoke_sessions(db: Session, user: User, *, keep: int | None) -> int:
    query = update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
    if keep is not None:
        query = query.where(RefreshToken.id != keep)
    return db.execute(query.values(revoked_at=_now())).rowcount


def revoke_session(db: Session, user: User, session_id: int) -> None:
    result = db.execute(
        update(RefreshToken)
        .where(RefreshToken.id == session_id, RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    if result.rowcount == 0:
        raise AppError(404, "SESSION_NOT_FOUND", "That sign-in doesn't exist or has already ended.")
    db.commit()


# ---------- data export & deletion ----------


def export_data(db: Session, user: User) -> dict:
    """Everything the user owns, as JSON (privacy requirement: your data, portable). No password hash."""
    def rows(model, *where):
        return [{c.name: getattr(r, c.name) for c in model.__table__.columns if c.name != "password_hash"}
                for r in db.scalars(select(model).where(*where))]

    return {
        "exported_at": _now().isoformat() + "Z",
        "user": rows(User, User.id == user.id)[0],
        "settings": rows(UserSettings, UserSettings.user_id == user.id),
        "contracts": rows(Contract, Contract.user_id == user.id),
        "reminders": rows(Reminder, Reminder.user_id == user.id),
        "chat_sessions": rows(ChatSession, ChatSession.user_id == user.id),
        "reports": rows(Report, Report.user_id == user.id),
        "activity": rows(ActivityLog, ActivityLog.user_id == user.id),
    }


def delete_account(db: Session, user: User, data: AccountDeletion) -> None:
    if data.confirm_email != user.email:
        raise _field_error(422, "VALIDATION_ERROR", "confirm_email", "That doesn't match your account email.")
    if not verify_password(data.password, user.password_hash):
        raise _field_error(400, "WRONG_PASSWORD", "password", "Your password is incorrect.")
    email, user_id = user.email, user.id  # read now: after the delete the object can't be refreshed
    files = stored_files_of(db, user_id=user_id)
    # ON DELETE CASCADE removes contracts, documents, reminders, chats, reports, tokens…
    db.execute(delete(User).where(User.id == user_id))
    db.execute(delete(LoginAttempt).where(LoginAttempt.email == email))
    db.commit()
    delete_files(files)  # the uploaded PDFs too, after the database change is saved
    vector_store.delete_user_quietly(user_id)  # and every vector of this user
