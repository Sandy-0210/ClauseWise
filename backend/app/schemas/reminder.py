"""Reminder schemas."""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.models.enums import Priority, ReminderSource, ReminderStatus, ReminderType
from app.schemas.common import UtcDateTime

ReminderTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class ReminderRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contract_id: int | None
    contract_title: str | None = Field(description="So the list can show the contract without another request")
    title: str
    description: str | None
    reminder_type: ReminderType
    due_date: date
    priority: Priority
    status: ReminderStatus
    source: ReminderSource
    completed_at: UtcDateTime | None
    created_at: UtcDateTime


class ReminderCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"title": "Send renewal notice to landlord", "due_date": "2026-12-01",
                                         "reminder_type": "renewal_notice", "priority": "high", "contract_id": 101}]},
    )

    title: ReminderTitle
    due_date: date
    reminder_type: ReminderType = ReminderType.CUSTOM
    priority: Priority = Priority.MEDIUM
    contract_id: Annotated[int, Field(gt=0)] | None = None
    description: Description | None = None


class ReminderUpdate(BaseModel):
    """PATCH: send only what changes. To mark done / not done use /complete and /reopen."""

    model_config = ConfigDict(extra="forbid")

    title: ReminderTitle | None = None
    due_date: date | None = None
    reminder_type: ReminderType | None = None
    priority: Priority | None = None
    contract_id: Annotated[int, Field(gt=0)] | None = None  # null unlinks the contract
    description: Description | None = None

    @field_validator("title", "due_date", "reminder_type", "priority")
    @classmethod
    def not_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field can't be empty.")
        return value


class SnoozeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: int = Field(ge=1, le=365, description="Overdue reminders snooze from today; others from their due date")


class BadgeCount(BaseModel):
    count: int = Field(description="Pending reminders that are overdue or due within 7 days")
