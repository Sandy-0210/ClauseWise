"""Dashboard schema — everything the Dashboard page shows, in one response."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ContractType, RiskLevel
from app.schemas.common import UtcDateTime
from app.schemas.contract import ContractOut
from app.schemas.reminder import ReminderRow


class DashboardStats(BaseModel):
    total_contracts: int = Field(description="Not archived")
    active_contracts: int = Field(description="Active or expiring soon")
    expiring_in_30_days: int
    high_risk_contracts: int = Field(description="High or critical, among contracts still in force")
    open_risks: int
    portfolio_value: Decimal = Field(description="Sum of contract values still in force")


class LevelCount(BaseModel):
    level: RiskLevel
    count: int


class TypeCount(BaseModel):
    type: ContractType
    count: int


class ExpiryMonth(BaseModel):
    month: str = Field(description="YYYY-MM; the frontend formats it for the reader's language")
    count: int
    titles: list[str]


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    action: str
    message: str
    contract_id: int | None = Field(validation_alias="entity_id")
    created_at: UtcDateTime


class Dashboard(BaseModel):
    stats: DashboardStats
    risk_distribution: list[LevelCount]
    contracts_by_type: list[TypeCount]
    expiry_timeline: list[ExpiryMonth] = Field(description="The next 12 months, including empty ones")
    upcoming_deadlines: list[ReminderRow] = Field(description="Pending reminders overdue or due within 30 days")
    needs_attention: list[ContractOut] = Field(description="Top 5 by AI risk score")
    recent_activity: list[ActivityOut]
