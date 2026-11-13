"""Accounts and everything about signing in (design §3.1, §3.12–3.16)."""

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CURRENT_TIMESTAMP, Base, BigId, CreatedAtMixin, TimestampMixin, UtcDateTime, id_column
from app.models.enums import AnswerLength, DefaultScope, ExplanationStyle, ThemePreference, db_enum


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = id_column()
    # Stored lowercase by the API, so "Priya@x.com" and "priya@x.com" can't both register.
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    # bcrypt hash (60 chars) — NEVER the password itself. 255 leaves room for stronger algorithms later.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(160))
    theme_preference: Mapped[ThemePreference] = mapped_column(
        db_enum(ThemePreference), nullable=False, server_default=ThemePreference.SYSTEM.value
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    last_login_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    # passive_deletes=True: let MySQL's ON DELETE CASCADE remove child rows (one fast statement)
    # instead of SQLAlchemy loading and deleting every child one by one.
    settings: Mapped["UserSettings"] = relationship(back_populates="user", uselist=False, passive_deletes=True)
    contracts: Mapped[list["Contract"]] = relationship(back_populates="user", passive_deletes=True)  # noqa: F821


class UserSettings(Base):
    """One row per user (1:1). Separate from `users` so login data stays small and settings can grow."""

    __tablename__ = "user_settings"
    __table_args__ = (CheckConstraint("remind_days_before IN (1, 3, 7, 14)", name="remind_days_before_allowed"),)

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    email_reminders: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    remind_days_before: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="7")
    weekly_digest: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    in_app_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    explanation_style: Mapped[ExplanationStyle] = mapped_column(
        db_enum(ExplanationStyle), nullable=False, server_default=ExplanationStyle.SIMPLE.value
    )
    answer_length: Mapped[AnswerLength] = mapped_column(
        db_enum(AnswerLength), nullable=False, server_default=AnswerLength.CONCISE.value
    )
    default_scope: Mapped[DefaultScope] = mapped_column(
        db_enum(DefaultScope), nullable=False, server_default=DefaultScope.ALL.value
    )
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
        server_onupdate=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="settings")


class RefreshToken(CreatedAtMixin, Base):
    """A signed-in device. Also powers Settings → "Where you're signed in"."""

    __tablename__ = "refresh_tokens"
    __table_args__ = (Index(None, "user_id", "revoked_at"),)

    id: Mapped[int] = id_column()
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # SHA-256 (64 hex chars) of the token. A stolen database can't be used to sign in.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    device_label: Mapped[str | None] = mapped_column(String(120))  # e.g. "Chrome on macOS"
    ip_address: Mapped[str | None] = mapped_column(String(45))  # 45 fits the longest IPv6 text form
    last_used_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class LoginAttempt(Base):
    """
    Every sign-in attempt, used for the "5 failures → locked" rule.
    `email` is deliberately NOT a foreign key: attempts on emails with no account must be counted
    too, otherwise an attacker could tell which emails are registered.
    """

    __tablename__ = "login_attempts"
    __table_args__ = (Index(None, "email", "attempted_at"),)

    id: Mapped[int] = id_column()
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)


class PasswordResetToken(CreatedAtMixin, Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = id_column()
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)  # the real token is only in the email
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UtcDateTime)  # set on use → a link works only once


class NotificationRead(Base):
    """Which notifications a user has read. Notifications themselves are derived, not stored."""

    __tablename__ = "notification_reads"

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    # e.g. "rem-12-2026-11-20" — includes the due date, so a snoozed reminder notifies again.
    notification_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)
