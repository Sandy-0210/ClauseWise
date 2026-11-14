"""Document schemas."""

from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import DocumentStatus, JobStage, JobStatus
from app.schemas.common import UtcDateTime

DocumentTab = Literal["all", "completed", "processing", "failed"]


class UploadAccepted(BaseModel):
    """202 Accepted: the file is stored; reading and analysing it happens in the background (Phases 4–6)."""

    document_id: int
    contract_id: int
    job_id: int
    status: DocumentStatus
    new_contract: bool = Field(description="True if this upload created a contract; False if it's a new version of one")


class DocumentRow(BaseModel):
    id: int
    contract_id: int
    contract_title: str
    original_filename: str
    file_size_bytes: int
    page_count: int
    is_scanned: bool
    status: DocumentStatus
    error_message: str | None
    uploaded_at: UtcDateTime
    processed_at: UtcDateTime | None
    is_only_document: bool = Field(description="Deleting it isn't allowed (delete the contract instead)")


class DocumentPage(BaseModel):
    items: list[DocumentRow]
    total: int
    page: int
    page_size: int
    total_pages: int
    status_counts: dict[DocumentTab, int]


class ProcessingStatus(BaseModel):
    """What the Upload page polls while a document is being processed."""

    document_id: int
    contract_id: int
    status: DocumentStatus
    job_status: JobStatus | None
    stage: JobStage | None
    progress: int = Field(ge=0, le=100)
    error_message: str | None
    page_count: int
    chunk_count: int = Field(description="Searchable text passages saved so far (0 until processing finishes)")


class PageText(BaseModel):
    document_id: int
    page_number: int
    page_count: int
    text: str
    ocr_used: bool
    ocr_confidence: float | None = Field(
        description="OCR'd pages only: Tesseract's average word confidence, 0–100. Below ~85 the scan was hard to read: "
                    "check figures against the original PDF")


class ChunkOut(BaseModel):
    """One passage of the document as RAG will search it (step 4.4)."""

    chunk_index: int
    page_start: int
    page_end: int = Field(description="Equals page_start unless the passage crosses a page break")
    content: str
    char_count: int
    token_count: int = Field(description="Estimate: words + punctuation marks")


class ChunkPage(BaseModel):
    document_id: int
    items: list[ChunkOut]
    total: int
    page: int
    page_size: int
    total_pages: int
