"""
All database models. Importing this package registers every table on Base.metadata,
which is what Alembic reads to generate migrations.
"""

# Computed, not stored: how many of a contract's risks are still "open". Loaded with every contract
# as a small subquery, so it can never go out of sync the way a stored counter could.
# (Defined here because it needs both Contract and RiskAssessment.)
from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import column_property  # noqa: E402

from app.models.analysis import Clause, ExtractedEntity, PaymentObligation, RiskAssessment
from app.models.base import Base
from app.models.chat import ChatMessage, ChatMessageSource, ChatSession, chat_session_contracts
from app.models.contract import Contract
from app.models.document import Document, DocumentChunk, DocumentPage, ProcessingJob
from app.models.reminder import Reminder
from app.models.report import ActivityLog, Report
from app.models.user import LoginAttempt, NotificationRead, PasswordResetToken, RefreshToken, User, UserSettings

Contract.open_risks = column_property(
    select(func.count(RiskAssessment.id))
    .where(RiskAssessment.contract_id == Contract.id, RiskAssessment.review_status == "open")
    .correlate_except(RiskAssessment)
    .scalar_subquery()
)

__all__ = [
    "Base",
    "User", "UserSettings", "RefreshToken", "LoginAttempt", "PasswordResetToken", "NotificationRead",
    "Contract",
    "Document", "DocumentPage", "DocumentChunk", "ProcessingJob",
    "Clause", "ExtractedEntity", "RiskAssessment", "PaymentObligation",
    "Reminder",
    "ChatSession", "chat_session_contracts", "ChatMessage", "ChatMessageSource",
    "Report", "ActivityLog",
]
