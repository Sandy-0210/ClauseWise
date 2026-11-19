"""Schemas for the analysis APIs (step 6.6): clauses, comparison, semantic search, reports."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import ClauseType, ReportKind
from app.schemas.common import UtcDateTime

PlainText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ClauseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"clause_type": "maintenance"}]})

    clause_type: ClauseType | None = None
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None = None
    plain_english: PlainText | None = Field(default=None, description="Your own explanation (marked as source = user)")


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"contract_a_id": 101, "contract_b_id": 102}]})

    contract_a_id: Annotated[int, Field(gt=0)]
    contract_b_id: Annotated[int, Field(gt=0)]


class CompareRow(BaseModel):
    aspect: str
    a: str
    b: str
    same: bool


class CompareSide(BaseModel):
    id: int
    title: str


class CompareResult(BaseModel):
    contract_a: CompareSide
    contract_b: CompareSide
    rows: list[CompareRow]
    differences: list[str] = Field(description="The aspects that differ, in table order")


class SearchHit(BaseModel):
    contract_id: int
    contract_title: str
    contract_type: str
    document_id: int
    page_number: int
    snippet: str
    score: float = Field(description="Similarity 0–1 of the best matching passage")
    matches: int = Field(description="How many passages of this contract matched")


class SearchResult(BaseModel):
    query: str
    results: list[SearchHit]


ReportSection = Literal["summary", "key_terms", "risks", "clauses", "payments_dates"]


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"kind": "contract", "contract_id": 101}]})

    kind: ReportKind
    contract_id: Annotated[int, Field(gt=0)] | None = Field(default=None, description="Required for a contract report; empty for portfolio")
    sections: list[ReportSection] | None = Field(default=None, min_length=1, max_length=5,
                                                 description="Contract report: the sections to include (default: all)")


class ReportRow(BaseModel):
    id: int
    kind: ReportKind
    title: str
    contract_id: int | None
    generated_at: UtcDateTime
    risk_level: str | None = Field(default=None, description="A contract report's risk level when it was made")


class ReportOut(ReportRow):
    content: dict[str, Any] = Field(description="A snapshot taken when the report was made (the frontend's report layout)")

