"""The contract: the centre of the data model (design §3.2)."""

from datetime import date
from decimal import Decimal

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, BigId, Money, TimestampMixin, id_column
from app.models.enums import ContractStatus, ContractType, RiskLevel, db_enum


class Contract(TimestampMixin, Base):
    __tablename__ = "contracts"
    __table_args__ = (
        # Composite indexes start with user_id: every screen asks "THIS user's contracts where …".
        Index(None, "user_id", "status"),
        Index(None, "user_id", "expiry_date"),  # Dashboard: expiring in the next 30 days
        Index(None, "user_id", "contract_type"),
        Index(None, "risk_level"),
        # FULLTEXT: fast word search in titles and counterparties (top-bar search).
        Index("ft_contracts_title_counterparty", "title", "counterparty", mysql_prefix="FULLTEXT"),
        CheckConstraint("risk_score BETWEEN 0 AND 100", name="risk_score_range"),
        CheckConstraint("notice_period_days >= 0", name="notice_period_non_negative"),
        CheckConstraint("contract_value >= 0", name="contract_value_non_negative"),
        CheckConstraint("expiry_date IS NULL OR expiry_date >= effective_date", name="expiry_after_effective"),
    )

    id: Mapped[int] = id_column()
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    contract_type: Mapped[ContractType] = mapped_column(db_enum(ContractType), nullable=False)
    status: Mapped[ContractStatus] = mapped_column(
        db_enum(ContractStatus), nullable=False, server_default=ContractStatus.PROCESSING.value
    )
    counterparty: Mapped[str | None] = mapped_column(String(255))
    effective_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    auto_renewal: Mapped[bool | None] = mapped_column(Boolean)  # NULL = the contract doesn't say
    notice_period_days: Mapped[int | None] = mapped_column(Integer)
    contract_value: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")  # ISO 4217
    governing_law: Mapped[str | None] = mapped_column(String(120))
    executive_summary: Mapped[str | None] = mapped_column(Text)
    # A list of paragraphs, exactly as the Contract Details page shows them.
    detailed_summary: Mapped[list[str] | None] = mapped_column(JSON)
    risk_score: Mapped[int | None] = mapped_column(SmallInteger)
    risk_level: Mapped[RiskLevel | None] = mapped_column(db_enum(RiskLevel))
    is_favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")

    user: Mapped["User"] = relationship(back_populates="contracts")  # noqa: F821
    documents: Mapped[list["Document"]] = relationship(back_populates="contract", passive_deletes=True)  # noqa: F821
    clauses: Mapped[list["Clause"]] = relationship(back_populates="contract", passive_deletes=True)  # noqa: F821
    entities: Mapped[list["ExtractedEntity"]] = relationship(back_populates="contract", passive_deletes=True)  # noqa: F821
    risks: Mapped[list["RiskAssessment"]] = relationship(back_populates="contract", passive_deletes=True)  # noqa: F821
    payments: Mapped[list["PaymentObligation"]] = relationship(back_populates="contract", passive_deletes=True)  # noqa: F821
    reminders: Mapped[list["Reminder"]] = relationship(back_populates="contract", passive_deletes=True)  # noqa: F821

    def __repr__(self) -> str:  # helpful in tests and the Python shell
        return f"<Contract {self.id} {self.title!r} {self.status}>"

