"""What the AI finds in a contract: clauses, key terms, risks, payments (design §3.6–3.9).

Every row stores `page_number` — the "p. 4" chip that lets the user check the AI against the PDF.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CURRENT_TIMESTAMP, Base, BigId, Money, Score, UtcDateTime, id_column
from app.models.enums import (
    ClauseType,
    EntityType,
    Importance,
    PaymentFrequency,
    RiskCategory,
    RiskLevel,
    RiskReviewStatus,
    db_enum,
)


def _page_check() -> CheckConstraint:
    return CheckConstraint("page_number >= 1", name="page_number_positive")


def _confidence_check() -> CheckConstraint:
    return CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range")


class Clause(Base):
    __tablename__ = "clauses"
    __table_args__ = (Index(None, "contract_id", "clause_type"), _page_check(), _confidence_check())

    id: Mapped[int] = id_column()
    contract_id: Mapped[int] = mapped_column(BigId, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False)
    # Deleting a document removes the clauses found in it.
    document_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    clause_type: Mapped[ClauseType] = mapped_column(db_enum(ClauseType), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)  # exact wording from the PDF
    plain_english: Mapped[str | None] = mapped_column(Text)  # AI explanation
    # Who wrote plain_english: "ai" (the analysis, or "explain again") or "user" (edited). Step 6.6: the meaning of an AI
    # explanation can't be checked automatically, so the app labels it.
    plain_english_source: Mapped[str | None] = mapped_column(String(10))
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Score)
    importance: Mapped[Importance] = mapped_column(db_enum(Importance), nullable=False, server_default=Importance.MEDIUM.value)

    contract: Mapped["Contract"] = relationship(back_populates="clauses")  # noqa: F821


class ExtractedEntity(Base):
    """A key term: party, date, notice period, amount…"""

    __tablename__ = "extracted_entities"
    __table_args__ = (Index(None, "contract_id", "entity_type"), _page_check(), _confidence_check())

    id: Mapped[int] = id_column()
    contract_id: Mapped[int] = mapped_column(BigId, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    entity_type: Mapped[EntityType] = mapped_column(db_enum(EntityType), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    raw_value: Mapped[str] = mapped_column(Text, nullable=False)  # as written: "two (2) months"
    normalized_value: Mapped[str | None] = mapped_column(String(255))  # machine-friendly: "60" or "2027-03-31"
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Score)
    user_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")  # "Mark as correct"

    contract: Mapped["Contract"] = relationship(back_populates="entities")  # noqa: F821


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (
        Index(None, "contract_id", "severity"),
        Index(None, "contract_id", "review_status"),  # "open risks" counts on every screen
        _page_check(),
    )

    id: Mapped[int] = id_column()
    contract_id: Mapped[int] = mapped_column(BigId, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False)
    # SET NULL: if a clause is removed, the risk (and the user's review of it) is kept.
    clause_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("clauses.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[RiskCategory] = mapped_column(db_enum(RiskCategory), nullable=False)
    severity: Mapped[RiskLevel] = mapped_column(db_enum(RiskLevel), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str | None] = mapped_column(Text)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    review_status: Mapped[RiskReviewStatus] = mapped_column(
        db_enum(RiskReviewStatus), nullable=False, server_default=RiskReviewStatus.OPEN.value
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)

    contract: Mapped["Contract"] = relationship(back_populates="risks")  # noqa: F821


class PaymentObligation(Base):
    __tablename__ = "payment_obligations"
    __table_args__ = (
        Index(None, "contract_id", "next_due_date"),
        CheckConstraint("amount >= 0", name="amount_non_negative"),
        _page_check(),
    )

    id: Mapped[int] = id_column()
    contract_id: Mapped[int] = mapped_column(BigId, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    frequency: Mapped[PaymentFrequency] = mapped_column(db_enum(PaymentFrequency), nullable=False)
    next_due_date: Mapped[date | None] = mapped_column(Date)
    due_rule: Mapped[str | None] = mapped_column(String(255))  # "5th of every month"
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)

    contract: Mapped["Contract"] = relationship(back_populates="payments")  # noqa: F821
