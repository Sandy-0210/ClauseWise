"""
Documents: upload, list, status, file download, page text, reprocess, delete.

Processing itself (text extraction, OCR, chunking, embeddings, AI analysis) is Phases 4–6. For now an
upload stores the file, creates its contract (or adds a version), and queues a processing job.
"""

import math
import re

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.analysis.store import clear_contract_analysis
from app.core import storage
from app.core.errors import AppError
from app.models import Contract, Document, DocumentChunk, DocumentPage, ProcessingJob, User
from app.models.enums import ContractStatus, ContractType, DocumentStatus, JobStage, JobStatus
from app.rag import vector_store
from app.services.activity import log_activity

NOT_FOUND = AppError(404, "DOCUMENT_NOT_FOUND", "Document not found.")
PROCESSING = [DocumentStatus.UPLOADED, DocumentStatus.EXTRACTING, DocumentStatus.CHUNKING, DocumentStatus.EMBEDDING,
              DocumentStatus.ANALYZING]

_TYPE_HINTS = [  # same guesses as the Upload page (frontend/src/hooks/useUploadQueue.ts)
    (r"lease|rent|tenan", ContractType.RENTAL),
    (r"\bnda\b|non.?disclosure|confidential", ContractType.NDA),
    (r"employ|offer|appointment", ContractType.EMPLOYMENT),
    (r"freelanc|consult", ContractType.FREELANCE),
    (r"loan|credit|emi", ContractType.LOAN),
    (r"partner", ContractType.PARTNERSHIP),
    (r"service|msa|sow|vendor|licen[cs]e|saas", ContractType.SERVICE),
]


def title_from_filename(name: str) -> str:
    base = re.sub(r"\s+", " ", re.sub(r"[_\-.]+", " ", re.sub(r"\.pdf$", "", name, flags=re.I))).strip()
    return (base[0].upper() + base[1:])[:255] if base else "Untitled contract"


def guess_type(name: str) -> ContractType:
    lower = name.lower()
    return next((t for pattern, t in _TYPE_HINTS if re.search(pattern, lower)), ContractType.OTHER)


def display_filename(name: str | None) -> str:
    """The user's file name, kept as TEXT only: path parts and control characters removed."""
    base = re.split(r"[\\/]", name or "")[-1]
    base = "".join(ch for ch in base if ch.isprintable()).strip()
    return base[:255] or "document.pdf"


# ---------- upload ----------


def upload(db: Session, user: User, file, filename: str | None, *, contract_id: int | None, title: str | None,
           contract_type: ContractType | None, counterparty: str | None) -> dict:
    original = display_filename(filename)
    contract = None
    if contract_id is not None:  # a new version of an existing contract
        contract = db.scalar(select(Contract).where(Contract.id == contract_id, Contract.user_id == user.id))
        if contract is None or contract.status == ContractStatus.ARCHIVED:
            raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found (or archived).")

    stored = storage.save_pdf(file)  # 400 / 413 if it isn't an acceptable PDF
    try:
        duplicate = db.execute(
            select(Document.id, Contract.id, Contract.title).join(Contract)
            .where(Contract.user_id == user.id, Document.sha256_hash == stored.sha256)
        ).first()
        if duplicate:
            raise AppError(409, "DUPLICATE_FILE", f"You already uploaded this exact file (in “{duplicate[2]}”).",
                           {"document_id": duplicate[0], "contract_id": duplicate[1], "contract_title": duplicate[2]})

        new_contract = contract is None
        if new_contract:
            contract = Contract(
                user_id=user.id,
                title=(title or "").strip() or title_from_filename(original),
                contract_type=contract_type or guess_type(original),
                counterparty=(counterparty or "").strip() or None,
                status=ContractStatus.PROCESSING,
            )
            db.add(contract)
            db.flush()

        document = Document(
            contract_id=contract.id,
            original_filename=original,
            stored_filename=stored.stored_filename,
            file_size_bytes=stored.size_bytes,
            sha256_hash=stored.sha256,
            page_count=stored.page_count,
            status=DocumentStatus.UPLOADED,
        )
        db.add(document)
        db.flush()
        job = ProcessingJob(document_id=document.id, stage=JobStage.EXTRACTING, status=JobStatus.QUEUED, progress=0)
        db.add(job)
        log_activity(db, user.id, "uploaded", f"Uploaded {contract.title}" if new_contract else f"New version of {contract.title}",
                     contract_id=contract.id)
        db.commit()
    except BaseException:
        db.rollback()
        storage.delete_files([stored.stored_filename])  # don't keep a file the database doesn't know about
        raise
    return {"document_id": document.id, "contract_id": contract.id, "job_id": job.id, "status": document.status,
            "new_contract": new_contract}


# ---------- read ----------


def get_owned(db: Session, user: User, document_id: int) -> Document:
    document = db.scalar(select(Document).join(Contract).where(Document.id == document_id, Contract.user_id == user.id))
    if document is None:
        raise NOT_FOUND
    return document


def _siblings_count():
    other = select(func.count(Document.id)).where(Document.contract_id == Contract.id).correlate(Contract).scalar_subquery()
    return other


def list_documents(db: Session, user: User, *, tab: str, contract_id: int | None, search: str | None,
                   sort_by: str, order: str, page: int, page_size: int) -> dict:
    conditions = [Contract.user_id == user.id]
    if contract_id:
        conditions.append(Document.contract_id == contract_id)
    if search and search.strip():
        pattern = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        conditions.append((Document.original_filename.like(pattern, escape="\\")) | (Contract.title.like(pattern, escape="\\")))

    tab_of = case((Document.status == DocumentStatus.COMPLETED, "completed"), (Document.status == DocumentStatus.FAILED, "failed"),
                  else_="processing")
    counts = dict(db.execute(select(tab_of, func.count()).select_from(Document).join(Contract).where(*conditions).group_by(tab_of)).all())
    status_counts = {"all": sum(counts.values()), **{t: counts.get(t, 0) for t in ("completed", "processing", "failed")}}
    if tab != "all":
        conditions.append(tab_of == tab)

    total = status_counts[tab]
    total_pages = max(1, math.ceil(total / page_size))
    page = min(page, total_pages)
    column = {"uploaded_at": Document.uploaded_at, "name": Document.original_filename, "size": Document.file_size_bytes,
              "pages": Document.page_count}[sort_by]
    rows = db.execute(
        select(Document, Contract.title, _siblings_count().label("siblings")).join(Contract).where(*conditions)
        .order_by(column.asc() if order == "asc" else column.desc(), Document.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {"items": [row_out(d, title, siblings) for d, title, siblings in rows], "total": total, "page": page,
            "page_size": page_size, "total_pages": total_pages, "status_counts": status_counts}


def row_out(d: Document, contract_title: str, siblings: int) -> dict:
    return {"id": d.id, "contract_id": d.contract_id, "contract_title": contract_title, "original_filename": d.original_filename,
            "file_size_bytes": d.file_size_bytes, "page_count": d.page_count, "is_scanned": d.is_scanned, "status": d.status,
            "error_message": d.error_message, "uploaded_at": d.uploaded_at, "processed_at": d.processed_at,
            "is_only_document": siblings <= 1}


def document_row(db: Session, user: User, document_id: int) -> dict:
    d = get_owned(db, user, document_id)
    siblings = db.scalar(select(func.count()).select_from(Document).where(Document.contract_id == d.contract_id))
    return row_out(d, d.contract.title, siblings)


# The progress the worker reports when it enters each stage (app/workers/processor.py).
STAGE_PROGRESS = {DocumentStatus.EXTRACTING: 5, DocumentStatus.CHUNKING: 70, DocumentStatus.EMBEDDING: 85, DocumentStatus.ANALYZING: 92}


def processing_status(db: Session, user: User, document_id: int) -> dict:
    d = get_owned(db, user, document_id)
    job = db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == d.id).order_by(ProcessingJob.id.desc()).limit(1))
    done = d.status == DocumentStatus.COMPLETED
    chunk_count = db.scalar(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == d.id))
    # No job: a demo document (the seed gives unfinished ones none) — its own status says the stage.
    stage = job.stage if job else (JobStage(d.status) if d.status in STAGE_PROGRESS else None)
    progress = 100 if done else (job.progress if job else STAGE_PROGRESS.get(d.status, 0))
    return {"document_id": d.id, "contract_id": d.contract_id, "status": d.status, "job_status": job.status if job else None,
            "stage": stage, "progress": progress,
            "error_message": d.error_message or (job.error_message if job else None), "page_count": d.page_count,
            "chunk_count": chunk_count}


def chunks(db: Session, user: User, document_id: int, *, page: int, page_size: int) -> dict:
    """The passages RAG searches, in reading order. Only for documents whose processing finished."""
    d = get_owned(db, user, document_id)
    if d.status == DocumentStatus.FAILED:
        raise AppError(409, "PROCESSING_FAILED", "This document's processing failed, so it has no text passages. Try again.")
    if d.status != DocumentStatus.COMPLETED:
        raise AppError(409, "TEXT_NOT_READY", "The text isn't ready yet — the document is still being processed.")
    total = db.scalar(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == d.id))
    total_pages = max(1, -(-total // page_size))
    page = min(page, total_pages)
    rows = db.scalars(
        select(DocumentChunk).where(DocumentChunk.document_id == d.id).order_by(DocumentChunk.chunk_index)
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = [{"chunk_index": c.chunk_index, "page_start": c.page_start, "page_end": c.page_end, "content": c.content,
              "char_count": len(c.content), "token_count": c.token_count} for c in rows]
    return {"document_id": d.id, "items": items, "total": total, "page": page, "page_size": page_size, "total_pages": total_pages}


def file_path(db: Session, user: User, document_id: int):
    d = get_owned(db, user, document_id)
    path = storage.path_for(d.stored_filename)
    if not path.exists():  # e.g. demo documents created by the seed have no real PDF
        raise AppError(404, "FILE_NOT_AVAILABLE", "The original PDF isn't available for this document.")
    return d, path


def page_text(db: Session, user: User, document_id: int, page_number: int) -> dict:
    d = get_owned(db, user, document_id)
    if page_number > d.page_count:
        raise AppError(404, "PAGE_NOT_FOUND", f"This document has {d.page_count} page(s).")
    page = db.scalar(select(DocumentPage).where(DocumentPage.document_id == d.id, DocumentPage.page_number == page_number))
    if page is None:
        # The page exists in the PDF, but its text hasn't been extracted yet (Phase 4 does that).
        raise AppError(409, "TEXT_NOT_READY", "This page's text isn't ready yet — the document is still being processed.")
    return {"document_id": d.id, "page_number": page_number, "page_count": d.page_count, "text": page.text, "ocr_used": page.ocr_used,
            "ocr_confidence": page.ocr_confidence}


# ---------- reprocess & delete ----------


def reprocess(db: Session, user: User, document_id: int) -> dict:
    d = get_owned(db, user, document_id)
    if d.status != DocumentStatus.FAILED:
        raise AppError(409, "NOT_FAILED", "Only documents whose processing failed can be processed again.")
    if d.contract.status == ContractStatus.DRAFT:  # a failed first upload left it as a draft
        d.contract.status = ContractStatus.PROCESSING
    job = _queue(db, d)
    db.commit()
    return {"document_id": d.id, "contract_id": d.contract_id, "job_id": job.id, "status": d.status, "new_contract": False}


def _queue(db: Session, d: Document) -> ProcessingJob:
    d.status, d.error_message = DocumentStatus.UPLOADED, None
    job = ProcessingJob(document_id=d.id, stage=JobStage.EXTRACTING, status=JobStatus.QUEUED, progress=0)
    db.add(job)
    return job


def _after_version_deleted(db: Session, contract: Contract, deleted: Document) -> None:
    """The contract's risks, payments, summary, score and automatic reminders come from its latest analysed document.
    Found live in 6.8: deleting that document left them describing a file that no longer exists. Now the newest
    remaining finished version is analysed again; if none can be, the contract-level analysis is cleared."""
    others = [x for x in contract.documents if x.id != deleted.id]
    if any(x.status in PROCESSING for x in others):
        return  # another version is on its way; it will refresh the analysis when it finishes
    # Order by when each finished, then by id: MySQL keeps whole seconds, so two versions can finish "at the same time"
    # (found in 7.7: the test for this failed about once in five runs); the later upload has the higher id.
    def finished(x: Document) -> tuple:
        return (x.processed_at, x.id)

    done = sorted((x for x in others if x.status == DocumentStatus.COMPLETED and x.processed_at), key=finished)
    if deleted.processed_at is None or (done and finished(done[-1]) > finished(deleted)):
        return  # the deleted one wasn't the source of the contract's analysis
    if done:
        _queue(db, done[-1])
    else:
        clear_contract_analysis(db, contract)


def delete_document(db: Session, user: User, document_id: int) -> None:
    """A contract's only document can't be deleted (that would leave an empty contract) — except a failed
    first upload, whose empty "draft" contract is deleted with it."""
    d = get_owned(db, user, document_id)
    contract = d.contract
    siblings = db.scalar(select(func.count()).select_from(Document).where(Document.contract_id == contract.id))
    files, document_id = [d.stored_filename], d.id
    if siblings <= 1:
        if d.status != DocumentStatus.FAILED:
            raise AppError(409, "ONLY_DOCUMENT", "This is the contract's only document. Delete the contract instead.",
                           {"contract_id": contract.id})
        db.delete(contract)  # cascades to the document, its job and pages
    else:
        _after_version_deleted(db, contract, d)
        db.delete(d)
    db.commit()
    storage.delete_files(files)  # files and vectors go only after the database change is saved
    vector_store.delete_documents_quietly([document_id])


def document_ids_of(db: Session, *, user_id: int, contract_ids: list[int]) -> list[int]:
    """Document ids of some of a user's contracts — collected before a cascade delete, for their vectors."""
    return list(db.scalars(select(Document.id).join(Contract).where(Contract.user_id == user_id, Contract.id.in_(contract_ids))))


def stored_files_of(db: Session, *, user_id: int, contract_ids: list[int] | None = None) -> list[str]:
    """Stored file names for a user's contracts (all, or some) — collected before a cascade delete."""
    query = select(Document.stored_filename).join(Contract).where(Contract.user_id == user_id)
    if contract_ids is not None:
        query = query.where(Contract.id.in_(contract_ids))
    return list(db.scalars(query))
