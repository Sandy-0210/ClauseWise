"""Uploaded files and what the processing pipeline extracts from them (design §3.3–3.5)."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Float, ForeignKey, Index, Integer, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import CURRENT_TIMESTAMP, Base, BigId, LongText, UtcDateTime, id_column
from app.models.enums import DocumentStatus, JobStage, JobStatus, db_enum


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index(None, "contract_id", "uploaded_at"),
        CheckConstraint("file_size_bytes > 0", name="file_size_positive"),
        CheckConstraint("page_count >= 0", name="page_count_non_negative"),
    )

    id: Mapped[int] = id_column()
    contract_id: Mapped[int] = mapped_column(BigId, ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)  # display only — never used as a path
    # UUID-based name on disk. Unique, and contains no user input, so "../../etc/passwd" tricks are impossible.
    stored_filename: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False, server_default="application/pdf")
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # duplicate detection
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    is_scanned: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")  # OCR used on any page
    status: Mapped[DocumentStatus] = mapped_column(
        db_enum(DocumentStatus), nullable=False, server_default=DocumentStatus.UPLOADED.value
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    contract: Mapped["Contract"] = relationship(back_populates="documents")  # noqa: F821
    pages: Mapped[list["DocumentPage"]] = relationship(back_populates="document", passive_deletes=True, order_by="DocumentPage.page_number")
    chunks: Mapped[list["DocumentChunk"]] = relationship(back_populates="document", passive_deletes=True)
    jobs: Mapped[list["ProcessingJob"]] = relationship(back_populates="document", passive_deletes=True)


class DocumentPage(Base):
    """Extracted text of one page — what the "p. 4" preview shows."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number"),  # a page can't be stored twice
        CheckConstraint("page_number >= 1", name="page_number_positive"),
    )

    id: Mapped[int] = id_column()
    document_id: Mapped[int] = mapped_column(BigId, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(LongText, nullable=False)
    ocr_used: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    # Tesseract's average word confidence (0–100) for OCR'd pages. Low = hard to read: the app can
    # warn "check this page against the original" (step 4.7: bad scans scored ~64, good ones ~95).
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    document: Mapped[Document] = relationship(back_populates="pages")


class DocumentChunk(Base):
    """
    A piece of text (a few hundred words) that RAG searches. The same chunk lives in ChromaDB
    as a vector under `vector_id` — that id links the two stores (Phase 5).
    """

    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index"),
        CheckConstraint("page_end >= page_start", name="page_range_valid"),
    )

    id: Mapped[int] = id_column()
    document_id: Mapped[int] = mapped_column(BigId, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_start: Mapped[int] = mapped_column(Integer, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    vector_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)

    document: Mapped[Document] = relationship(back_populates="chunks")


class ProcessingJob(Base):
    """One run of the pipeline for a document; drives the Upload page progress bar and "Try again"."""

    __tablename__ = "processing_jobs"
    __table_args__ = (
        Index(None, "document_id", "started_at"),
        Index(None, "status"),  # the worker asks "which jobs are queued?"
        CheckConstraint("progress BETWEEN 0 AND 100", name="progress_range"),
    )

    id: Mapped[int] = id_column()
    document_id: Mapped[int] = mapped_column(BigId, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    stage: Mapped[JobStage] = mapped_column(db_enum(JobStage), nullable=False, server_default=JobStage.EXTRACTING.value)
    status: Mapped[JobStatus] = mapped_column(db_enum(JobStatus), nullable=False, server_default=JobStatus.QUEUED.value)
    progress: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)
    # Created (queued) at first; set again when a worker picks the job up.
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=CURRENT_TIMESTAMP, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # ---- worker bookkeeping (step 4.5) ----
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")  # tries so far, incl. the current one
    worker_id: Mapped[str | None] = mapped_column(String(64))  # "hostname:pid" of the worker running it
    # The worker updates this every few seconds while it works. A running job whose heartbeat is
    # old belongs to a worker that crashed or hung: it is retried (or failed after the last attempt).
    heartbeat_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    run_after: Mapped[datetime | None] = mapped_column(UtcDateTime)  # a retry waits until then (back-off)

    document: Mapped[Document] = relationship(back_populates="jobs")
