"""
Fixed vocabularies, stored as MySQL ENUM columns.

Each is a Python StrEnum, so code gets autocompletion (ContractStatus.ACTIVE) and typos fail early.
The VALUES are the exact strings the frontend already uses (frontend/src/types/index.ts) —
Phase 3's API can send them unchanged.

Adding a value later = a migration (ALTER TABLE … MODIFY COLUMN). That's deliberate:
an ENUM rejects unknown values, so bad data can't sneak in.
"""

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


def db_enum(enum_cls: type[StrEnum]) -> SAEnum:
    """MySQL ENUM storing the enum's VALUES ('expiring_soon'), not its Python names (EXPIRING_SOON)."""
    return SAEnum(
        enum_cls,
        values_callable=lambda cls: [member.value for member in cls],
        native_enum=True,
        validate_strings=True,
        create_constraint=False,
    )


class ThemePreference(StrEnum):
    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"


class ContractType(StrEnum):
    NDA = "nda"
    RENTAL = "rental"
    EMPLOYMENT = "employment"
    SERVICE = "service"
    FREELANCE = "freelance"
    LOAN = "loan"
    PARTNERSHIP = "partnership"
    OTHER = "other"


# Display names, same as the frontend (lib/format.ts). Used by search: "lease" finds rental contracts.
CONTRACT_TYPE_LABELS = {
    "nda": "NDA",
    "rental": "Rental / Lease",
    "employment": "Employment",
    "service": "Service / Vendor",
    "freelance": "Freelance",
    "loan": "Loan",
    "partnership": "Partnership",
    "other": "Other",
}


class ContractStatus(StrEnum):
    DRAFT = "draft"
    PROCESSING = "processing"
    ACTIVE = "active"
    EXPIRING_SOON = "expiring_soon"
    EXPIRED = "expired"
    TERMINATED = "terminated"
    ARCHIVED = "archived"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    EXTRACTING = "extracting"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    FAILED = "failed"


class JobStage(StrEnum):
    EXTRACTING = "extracting"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    ANALYZING = "analyzing"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ClauseType(StrEnum):
    TERMINATION = "termination"
    PAYMENT = "payment"
    CONFIDENTIALITY = "confidentiality"
    INDEMNITY = "indemnity"
    LIABILITY = "liability"
    NON_COMPETE = "non_compete"
    NON_SOLICITATION = "non_solicitation"
    RENEWAL = "renewal"
    GOVERNING_LAW = "governing_law"
    DISPUTE_RESOLUTION = "dispute_resolution"
    INTELLECTUAL_PROPERTY = "intellectual_property"
    FORCE_MAJEURE = "force_majeure"
    WARRANTY = "warranty"
    ASSIGNMENT = "assignment"
    SECURITY_DEPOSIT = "security_deposit"
    MAINTENANCE = "maintenance"
    OTHER = "other"


class Importance(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EntityType(StrEnum):
    PARTY = "party"
    EFFECTIVE_DATE = "effective_date"
    EXPIRY_DATE = "expiry_date"
    RENEWAL_DATE = "renewal_date"
    NOTICE_PERIOD = "notice_period"
    PAYMENT_AMOUNT = "payment_amount"
    PAYMENT_DUE = "payment_due"
    GOVERNING_LAW = "governing_law"
    JURISDICTION = "jurisdiction"
    SIGNATORY = "signatory"
    SECURITY_DEPOSIT = "security_deposit"
    OTHER = "other"


class RiskCategory(StrEnum):
    FINANCIAL = "financial"
    LEGAL = "legal"
    OPERATIONAL = "operational"
    COMPLIANCE = "compliance"
    TERMINATION = "termination"
    LIABILITY = "liability"
    PRIVACY = "privacy"
    OTHER = "other"


class RiskReviewStatus(StrEnum):
    OPEN = "open"
    REVIEWED = "reviewed"
    ACCEPTED = "accepted"
    DISMISSED = "dismissed"


class PaymentFrequency(StrEnum):
    ONE_TIME = "one_time"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    HALF_YEARLY = "half_yearly"
    YEARLY = "yearly"
    MILESTONE = "milestone"
    OTHER = "other"


class ReminderType(StrEnum):
    EXPIRY = "expiry"
    RENEWAL_NOTICE = "renewal_notice"
    PAYMENT = "payment"
    REVIEW = "review"
    CUSTOM = "custom"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ReminderStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    SNOOZED = "snoozed"
    DISMISSED = "dismissed"


class ReminderSource(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"


class ChatScope(StrEnum):
    ALL = "all"
    SELECTED = "selected"


class ChatRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class Feedback(StrEnum):
    UP = "up"
    DOWN = "down"


class ReportKind(StrEnum):
    CONTRACT = "contract"
    PORTFOLIO = "portfolio"


class ExplanationStyle(StrEnum):
    SIMPLE = "simple"
    STANDARD = "standard"
    LEGAL = "legal"


class AnswerLength(StrEnum):
    CONCISE = "concise"
    DETAILED = "detailed"


class DefaultScope(StrEnum):
    ALL = "all"
    ASK = "ask"
