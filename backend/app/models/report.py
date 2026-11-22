"""Saved reports and the activity feed (design §3.12)."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import CURRENT_TIMESTAMP, Base, BigId, UtcDateTime, id_column
from app.models.enums import ReportKind, db_enum


class Report(Base):
    """
    A frozen snapshot: `content` holds everything the report showed when it was generated,
    so later edits to the contract don't change an old report.
    """

    __tablename__ = "reports"
    __table_args__ = (Index(None, "user_id", "generated_at"),)

    id: Mapped[int] = id_column()
    # Owner. A portfolio report covers ALL the user's contracts, so it can't hang off one contract.
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # SET NULL: deleting the contract keeps the report (it's a snapshot); the link just goes away.
    contract_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("contracts.id", ondelete="SET NULL"), index=True)
    kind: Mapped[ReportKind] = mapped_column(db_enum(ReportKind), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(255))  # if a PDF is stored server-side later
    generated_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)

    @property
    def risk_level(self) -> str | None:
        """A contract report's risk level when it was made (for the reports list, step 7.7)."""
        contract = (self.content or {}).get("contract") or {}
        return contract.get("riskLevel")


class ActivityLog(Base):
    """Powers the Dashboard's "Recent activity" and the AI-result notifications."""

    __tablename__ = "activity_logs"
    __table_args__ = (Index(None, "user_id", "created_at"),)

    id: Mapped[int] = id_column()
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # 'uploaded' | 'analyzed' | 'risk_found' | 'reminder_created' | 'chat' | 'report_generated'.
    # A string (not ENUM) on purpose: new kinds of activity shouldn't need a schema migration.
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    # What it's about, e.g. ("contract", 101). Not a foreign key: it can point to different tables,
    # and the log entry should survive the thing being deleted.
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[int | None] = mapped_column(BigInteger)
    message: Mapped[str] = mapped_column(String(255), nullable=False)  # "Analysis complete: Office Lease"
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)
