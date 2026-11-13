"""The activity log behind the Dashboard's "Recent activity" feed."""

from sqlalchemy.orm import Session

from app.models import ActivityLog


def log_activity(db: Session, user_id: int, action: str, message: str, *, contract_id: int | None = None) -> None:
    """Adds a row to the current transaction; it is saved together with the change it describes."""
    db.add(ActivityLog(
        user_id=user_id,
        action=action,
        message=message[:255],
        entity_type="contract" if contract_id else None,
        entity_id=contract_id,
    ))
