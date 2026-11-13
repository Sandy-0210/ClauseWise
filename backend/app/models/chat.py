"""AI Assistant conversations and their citations (design §3.11)."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Column, ForeignKey, Index, Integer, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CURRENT_TIMESTAMP, Base, BigId, LongText, Score, TimestampMixin, UtcDateTime, id_column
from app.models.enums import ChatRole, ChatScope, Feedback, db_enum

# Junction table for a many-to-many link: a chat can search several contracts, and a contract
# can be in several chats. Only used when scope = 'selected'. It has no model class of its own
# because it holds nothing but the two ids.
chat_session_contracts = Table(
    "chat_session_contracts",
    Base.metadata,
    Column("session_id", BigId, ForeignKey("chat_sessions.id", ondelete="CASCADE"), primary_key=True),
    Column("contract_id", BigId, ForeignKey("contracts.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class ChatSession(TimestampMixin, Base):
    __tablename__ = "chat_sessions"
    __table_args__ = (Index(None, "user_id", "updated_at"),)  # history list: newest first

    id: Mapped[int] = id_column()
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    scope: Mapped[ChatScope] = mapped_column(db_enum(ChatScope), nullable=False, server_default=ChatScope.ALL.value)

    contracts: Mapped[list["Contract"]] = relationship(secondary=chat_session_contracts, passive_deletes=True)  # noqa: F821
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session", passive_deletes=True, order_by="ChatMessage.created_at"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index(None, "session_id", "created_at"),
        CheckConstraint("latency_ms >= 0", name="latency_non_negative"),
    )

    id: Mapped[int] = id_column()
    session_id: Mapped[int] = mapped_column(BigId, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[ChatRole] = mapped_column(db_enum(ChatRole), nullable=False)
    content: Mapped[str] = mapped_column(LongText, nullable=False)
    # FALSE = the assistant found no supporting evidence and said so (no made-up answers).
    grounded: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    stopped: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")  # user pressed Stop
    feedback: Mapped[Feedback | None] = mapped_column(db_enum(Feedback))  # 👍 / 👎
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)

    session: Mapped[ChatSession] = relationship(back_populates="messages")
    sources: Mapped[list["ChatMessageSource"]] = relationship(
        back_populates="message", passive_deletes=True, order_by="ChatMessageSource.citation_index"
    )


class ChatMessageSource(Base):
    """
    One citation ([1], [2]…) behind an answer.

    The links to chunk / document / contract are SET NULL on delete, and the text the user sees
    (contract title, file name, page, snippet) is copied here. So an old answer still shows its
    citations after the document is deleted — the chat history stays honest about what it used.
    """

    __tablename__ = "chat_message_sources"
    __table_args__ = (
        CheckConstraint("citation_index >= 1", name="citation_index_positive"),
        CheckConstraint("page_number >= 1", name="page_number_positive"),
        CheckConstraint("relevance_score BETWEEN 0 AND 1", name="relevance_range"),
    )

    id: Mapped[int] = id_column()
    message_id: Mapped[int] = mapped_column(BigId, ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("document_chunks.id", ondelete="SET NULL"), index=True)
    document_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("documents.id", ondelete="SET NULL"), index=True)
    contract_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("contracts.id", ondelete="SET NULL"), index=True)
    citation_index: Mapped[int] = mapped_column(Integer, nullable=False)
    contract_title: Mapped[str] = mapped_column(String(255), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    snippet: Mapped[str] = mapped_column(Text, nullable=False)
    relevance_score: Mapped[Decimal | None] = mapped_column(Score)

    message: Mapped[ChatMessage] = relationship(back_populates="sources")
