"""Deadlines, renewal notices and payments (design §3.10)."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, BigId, TimestampMixin, UtcDateTime, id_column
from app.models.enums import Priority, ReminderSource, ReminderStatus, ReminderType, db_enum


class Reminder(TimestampMixin, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        # The Reminders page and the sidebar badge both ask: "this user's pending reminders, by due date".
        Index(None, "user_id", "status", "due_date"),
        CheckConstraint("remind_days_before >= 0", name="remind_days_before_non_negative"),
    )

    id: Mapped[int] = id_column()
    # user_id is stored directly (not only via the contract) because custom reminders have no contract.
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    contract_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("contracts.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)  # same 200-character limit as the form
    description: Mapped[str | None] = mapped_column(Text)
    reminder_type: Mapped[ReminderType] = mapped_column(db_enum(ReminderType), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    remind_days_before: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="7")
    priority: Mapped[Priority] = mapped_column(db_enum(Priority), nullable=False, server_default=Priority.MEDIUM.value)
    status: Mapped[ReminderStatus] = mapped_column(
        db_enum(ReminderStatus), nullable=False, server_default=ReminderStatus.PENDING.value
    )
    source: Mapped[ReminderSource] = mapped_column(
        db_enum(ReminderSource), nullable=False, server_default=ReminderSource.MANUAL.value
    )
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    contract: Mapped["Contract | None"] = relationship(back_populates="reminders")  # noqa: F821
