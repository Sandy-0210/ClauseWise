"""
Contract schemas.

Four directions of data, four kinds of schema:
- ContractOut       one row in the list (what the All Contracts table shows)
- ContractDetails   everything the Contract Details page shows, in one response
- ContractCreate    body of POST  — a NEW contract: required fields must be present
- ContractUpdate    body of PATCH — a CHANGE: every field optional; only the fields you SEND change

PATCH vs PUT: PUT means "replace the whole thing" (send every field, missing = cleared).
PATCH means "change just these fields". Editing one date shouldn't require resending the title,
so ClauseWise uses PATCH.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator

from app.models.enums import (
    ClauseType,
    ContractStatus,
    ContractType,
    DocumentStatus,
    EntityType,
    Importance,
    PaymentFrequency,
    Priority,
    ReminderSource,
    ReminderStatus,
    ReminderType,
    RiskCategory,
    RiskLevel,
    RiskReviewStatus,
)
from app.schemas.common import UtcDateTime

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=255)]
Counterparty = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
# Pydantic checks the pattern BEFORE to_upper, so the pattern accepts either case; the result is uppercase.
Currency = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$")]
Money = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)]
NoticeDays = Annotated[int, Field(ge=0, le=3650)]

StatusTab = Literal["all", "active", "expiring_soon", "expired", "archived"]
SortField = Literal["created_at", "title", "expiry_date", "risk_score", "contract_value"]


class _Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- output ----------


class ContractOut(_Orm):
    id: int
    title: str
    contract_type: ContractType
    status: ContractStatus
    counterparty: str | None
    effective_date: date | None
    expiry_date: date | None
    auto_renewal: bool | None
    notice_period_days: int | None
    contract_value: Decimal | None
    currency: str
    risk_score: int | None
    risk_level: RiskLevel | None
    open_risks: int = Field(description="Risks still marked 'open' (counted from risk_assessments)")
    is_favorite: bool
    created_at: UtcDateTime
    updated_at: UtcDateTime


class StatusCounts(BaseModel):
    all: int
    active: int
    expiring_soon: int
    expired: int
    archived: int


class ContractPage(BaseModel):
    """A page of results. `total` counts ALL matches, so the UI can show "11–15 of 15"."""

    items: list[ContractOut]
    total: int
    page: int
    page_size: int
    total_pages: int
    status_counts: StatusCounts = Field(description="How many contracts each status tab would show, with the other filters applied")


class EntityOut(_Orm):
    id: int
    entity_type: EntityType
    label: str
    raw_value: str
    normalized_value: str | None
    page_number: int
    confidence: Decimal | None
    user_verified: bool


class ClauseOut(_Orm):
    id: int
    clause_type: ClauseType
    title: str
    original_text: str
    plain_english: str | None
    plain_english_source: str | None = Field(default=None, description="ai = written by the AI (check it against the text); user = edited")
    page_number: int
    importance: Importance
    confidence: Decimal | None


class RiskOut(_Orm):
    id: int
    clause_id: int | None
    title: str
    category: RiskCategory
    severity: RiskLevel
    explanation: str
    recommendation: str | None
    page_number: int
    review_status: RiskReviewStatus


class PaymentOut(_Orm):
    id: int
    description: str
    amount: Decimal
    currency: str
    frequency: PaymentFrequency
    next_due_date: date | None
    due_rule: str | None
    page_number: int


class DocumentSummary(_Orm):
    """Document facts only. Page text comes from GET /documents/{id}/pages/{n} (step 3.6)."""

    id: int
    original_filename: str
    file_size_bytes: int
    page_count: int
    is_scanned: bool
    status: DocumentStatus
    uploaded_at: UtcDateTime


class ReminderOut(_Orm):
    id: int
    contract_id: int | None
    title: str
    reminder_type: ReminderType
    due_date: date
    priority: Priority
    status: ReminderStatus
    source: ReminderSource


class ContractDetails(BaseModel):
    contract: ContractOut
    executive_summary: str | None
    detailed_summary: list[str]
    governing_law: str | None
    entities: list[EntityOut]
    clauses: list[ClauseOut]
    risks: list[RiskOut]
    payments: list[PaymentOut]
    documents: list[DocumentSummary]
    reminders: list[ReminderOut]


class FavoriteOut(BaseModel):
    id: int
    is_favorite: bool


# ---------- input ----------


class _DatesCheck(BaseModel):
    @field_validator("expiry_date", check_fields=False)
    @classmethod
    def expiry_not_before_effective(cls, expiry: date | None, info: ValidationInfo) -> date | None:
        # A rule about two fields, attached to expiry_date so the 422 names the field the user should fix.
        # info.data holds the fields validated before this one (effective_date is declared first).
        # This only sees the REQUEST; a PATCH sending just expiry_date is checked against the stored
        # effective_date in the service (app/services/contracts.py).
        effective = info.data.get("effective_date")
        if effective and expiry and expiry < effective:
            raise ValueError("The expiry date can't be before the effective date.")
        return expiry


class ContractCreate(_DatesCheck):
    """Create a contract by hand (uploading a PDF creates one too — step 3.6)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"title": "Website Maintenance — Pixel Works", "contract_type": "service", "counterparty": "Pixel Works LLP",
                          "effective_date": "2026-11-01", "expiry_date": "2027-10-31", "contract_value": "240000.00"}]
        },
    )

    title: Title
    contract_type: ContractType
    counterparty: Counterparty | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    auto_renewal: bool | None = None
    notice_period_days: NoticeDays | None = None
    contract_value: Money | None = None
    currency: Currency = "INR"


class ContractUpdate(_DatesCheck):
    """PATCH body. Send only what changes. Sending `null` clears a field that may be empty
    (e.g. "expiry_date": null = no end date); leaving a field out keeps it unchanged."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"expiry_date": "2027-03-31", "notice_period_days": 60}]})

    title: Title | None = None
    contract_type: ContractType | None = None
    counterparty: Counterparty | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    auto_renewal: bool | None = None
    notice_period_days: NoticeDays | None = None
    contract_value: Money | None = None

    @field_validator("title", "contract_type")
    @classmethod
    def required_fields_cant_be_cleared(cls, value: object) -> object:
        # Runs only for fields the client SENT. Leaving title out is fine; sending "title": null is not.
        if value is None:
            raise ValueError("This field can't be empty.")
        return value


class BulkAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[Annotated[int, Field(gt=0)]] = Field(min_length=1, max_length=100)
    action: Literal["archive", "restore", "delete"]


class BulkResult(BaseModel):
    action: str
    affected: int
