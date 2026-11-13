"""
All database models. Importing this package registers every table on Base.metadata,
which is what Alembic reads to generate migrations.
"""

from app.models.analysis import Clause, ExtractedEntity, PaymentObligation, RiskAssessment
from app.models.base import Base
from app.models.chat import ChatMessage, ChatMessageSource, ChatSession, chat_session_contracts
from app.models.contract import Contract
from app.models.document import Document, DocumentChunk, DocumentPage, ProcessingJob
from app.models.reminder import Reminder
from app.models.report import ActivityLog, Report
from app.models.user import LoginAttempt, NotificationRead, PasswordResetToken, RefreshToken, User, UserSettings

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
