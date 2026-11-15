"""
The result of analysing one contract (Phase 6). Plain data, no database code: the pipeline fills it,
the evaluation (scripts/analysis_eval.py) scores it, and the worker saves it into the Phase 2 tables
(clauses, extracted_entities, payment_obligations, risk_assessments, and the contract's own fields).

`method` / `source` say WHERE each result came from — "rule" (exact, repeatable) or "llm" (judgement) —
so the app can show AI-suggested items differently and the evaluation can measure each separately.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.models.enums import ClauseType, EntityType, Importance, PaymentFrequency, RiskCategory, RiskLevel


@dataclass
class ClauseResult:
    title: str  # the heading as written, without its number: "LOCK-IN PERIOD"
    clause_type: ClauseType
    text: str  # exact wording (the heading line not included)
    page_start: int
    page_end: int
    number: str | None = None  # "7", "4.2"
    plain_english: str | None = None
    importance: Importance = Importance.MEDIUM
    confidence: float = 1.0
    method: str = "rule"  # rule | llm


@dataclass
class FactResult:
    entity_type: EntityType
    label: str  # shown to the user: "Security deposit"
    raw_value: str  # as written: "Rs. 1,50,000", "two (2) months'"
    normalized_value: str | None  # machine-friendly: "150000", "60", "2027-01-31", "India"
    page: int
    confidence: float = 1.0
    method: str = "rule"


@dataclass
class PaymentResult:
    description: str
    amount: Decimal
    frequency: PaymentFrequency
    page: int
    currency: str = "INR"
    due_rule: str | None = None  # "on or before the 5th day of each month"
    next_due_date: date | None = None


@dataclass
class RiskResult:
    key: str  # the checklist rule that fired ("lock_in", "fixed_exit_charge"…) or "ai"
    title: str
    category: RiskCategory
    severity: RiskLevel
    explanation: str
    page: int
    clause_title: str | None = None  # links the risk to its clause
    recommendation: str | None = None
    source: str = "rule"  # rule | llm (shown as "AI-suggested")


@dataclass
class ContractFacts:
    """The contract's own columns (contracts table)."""

    effective_date: date | None = None
    expiry_date: date | None = None
    auto_renewal: bool | None = None  # None = the contract doesn't say
    notice_period_days: int | None = None
    contract_value: Decimal | None = None
    governing_law: str | None = None
    renewal_notice_days: int | None = None  # notice needed to stop an automatic renewal (not a contracts column: for reminders)


@dataclass
class AnalysisResult:
    clauses: list[ClauseResult] = field(default_factory=list)
    facts: list[FactResult] = field(default_factory=list)
    payments: list[PaymentResult] = field(default_factory=list)
    risks: list[RiskResult] = field(default_factory=list)
    contract: ContractFacts = field(default_factory=ContractFacts)
    executive_summary: str | None = None
    detailed_summary: list[str] = field(default_factory=list)
    risk_score: int | None = None  # 0–100
    risk_level: RiskLevel | None = None
