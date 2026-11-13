"""Portfolio risk and key-term schemas."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import ContractType, RiskCategory, RiskLevel, RiskReviewStatus
from app.schemas.contract import RiskOut


class PortfolioRisk(RiskOut):
    """A risk plus where it lives — the Risk Analysis page shows these across all contracts."""

    contract_id: int
    contract_title: str
    contract_type: ContractType
    document_id: int | None
    clause_title: str | None


class RiskPage(BaseModel):
    items: list[PortfolioRisk]
    total: int
    page: int
    page_size: int
    total_pages: int


class RiskyContract(BaseModel):
    id: int
    title: str
    contract_type: ContractType
    risk_score: int
    risk_level: RiskLevel
    open_risks: int


class RiskSummary(BaseModel):
    """Numbers for the charts and tiles (dismissed risks are not counted as open)."""

    open_by_severity: dict[RiskLevel, int]
    open_by_category: dict[RiskCategory, int]
    by_review_status: dict[RiskReviewStatus, int]
    riskiest_contracts: list[RiskyContract]


class RiskStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"review_status": "reviewed"}]})
    review_status: RiskReviewStatus


class RiskStatusResult(BaseModel):
    risk: PortfolioRisk
    contract_open_risks: int = Field(description="The contract's new open-risk count (badges and tiles update without another request)")


Value = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class EntityCorrection(BaseModel):
    """Correct an AI-extracted key term. Saving a correction also marks it verified."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"raw_value": "sixty (60) days", "normalized_value": "60"}]})
    raw_value: Value | None = None
    normalized_value: Value | None = None

