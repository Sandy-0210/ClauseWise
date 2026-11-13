"""
Shared building blocks for every table.

- Base: the parent class of all models. Its `metadata` is the full list of tables,
  which Alembic compares with the real database to write migrations.
- NAMING_CONVENTION: gives every index / foreign key / check a predictable name
  (e.g. fk_contracts_user_id_users). Without it MySQL invents names, and later
  migrations can't reliably find a constraint to change or drop.
- Reusable column types so the same idea is always stored the same way.
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, MetaData, Numeric, Text, text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# ---------- column types ----------

# BIGINT UNSIGNED on MySQL (ids never go negative, so the range doubles); plain BIGINT elsewhere.
# A foreign key must have EXACTLY the same type as the id it points to, so both use this.
BigId = BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")

# Money: DECIMAL(15,2) stores exact rupees and paise. FLOAT would store 0.1 + 0.2 as 0.30000000000000004.
Money = Numeric(15, 2, asdecimal=True)

# 0–1 scores (AI confidence, retrieval relevance) with 3 decimals, e.g. 0.875.
Score = Numeric(4, 3, asdecimal=True)

# LONGTEXT on MySQL (up to 4 GB): OCR text of a page or a long chat answer can exceed TEXT's 64 KB.
LongText = Text().with_variant(mysql.LONGTEXT(), "mysql")

# Times are stored in UTC (the session sets time_zone = '+00:00'); the frontend shows local time.
UtcDateTime = DateTime(timezone=False)


# Server-side default for "now"; the same form MySQL itself documents for DATETIME columns.
CURRENT_TIMESTAMP = text("CURRENT_TIMESTAMP")


def id_column() -> Mapped[int]:
    return mapped_column(BigId, primary_key=True, autoincrement=True)


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)


class TimestampMixin:
    """created_at + updated_at (declared here together so created_at comes first in the table)."""

    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)
    # ON UPDATE CURRENT_TIMESTAMP: MySQL refreshes it on every UPDATE, even ones not made by our code.
    # The ON UPDATE rule must be part of the DEFAULT clause for MySQL to create it.
    # (server_onupdate alone only tells SQLAlchemy "the database changes this"; it emits no DDL.)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
        server_onupdate=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )


__all__ = [
    "Base", "BigId", "Money", "Score", "LongText", "UtcDateTime",
    "CURRENT_TIMESTAMP", "id_column", "CreatedAtMixin", "TimestampMixin",
]
