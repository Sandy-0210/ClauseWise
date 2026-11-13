"""
User business logic. Endpoints stay thin (HTTP in, HTTP out); the rules live here, where
tests, scripts and other endpoints can reuse them.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_password
from app.models import User, UserSettings
from app.schemas.user import RegisterRequest

EMAIL_TAKEN = AppError(409, "EMAIL_TAKEN", "An account with this email already exists. Sign in instead.")


def register_user(db: Session, data: RegisterRequest) -> User:
    # Friendly early check. The database's UNIQUE rule is the real guarantee (see below).
    if db.scalar(select(User.id).where(User.email == data.email)):
        raise EMAIL_TAKEN

    user = User(
        email=data.email,  # already lowercased by the schema
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        organization=data.organization or None,
    )
    db.add(user)
    try:
        db.flush()  # INSERT now, so user.id exists for the settings row
        db.add(UserSettings(user_id=user.id))  # every account starts with the default preferences
        db.commit()
    except IntegrityError:
        # Two sign-ups with the same email at the same moment can both pass the check above;
        # the UNIQUE index lets only one win. The loser gets the same friendly 409, not a 500.
        db.rollback()
        raise EMAIL_TAKEN from None
    db.refresh(user)  # read back server-set values such as created_at
    return user
