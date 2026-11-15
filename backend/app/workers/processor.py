"""
The document processor: a separate worker process (decision D4).

Run it next to the API:     python -m app.workers.processor          (Ctrl+C stops it)
Process the queue and exit: python -m app.workers.processor --once

What it does, in a loop:
1. Recover stale jobs. A "running" job whose heartbeat is older than JOB_STALE_SECONDS belongs to
   a worker that crashed, hung or was killed. It is queued again, or failed after JOB_MAX_ATTEMPTS.
2. Claim the oldest queued job with SELECT … FOR UPDATE SKIP LOCKED. The row lock means two
   workers can never take the same job, and SKIP LOCKED means the second worker simply takes
   the next job instead of waiting. The claim is committed at once, so the lock is short.
3. Process it: extract (in a child process, see isolated.py) → clean → chunk → embed the chunks
   into ChromaDB (step 5.2) → save the pages and chunks, all in one transaction. The document's
   status and the job's stage/progress are updated on the way: the Upload page's progress bar.
4. On failure:
   - a problem with the file itself (damaged, password, no text, OCR missing…) fails at once with a
     message the user can act on;
   - anything else (database hiccup, crashed child) is retried after a back-off, up to
     JOB_MAX_ATTEMPTS; then it fails with a general message. Details go to the log only.

Stages: extracting → chunking → embedding → analyzing (Phase 6: clauses, facts, risks, summary, reminders) → completed.
If the analysis fails, the document still completes (its text is searchable) and the job says why.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.analysis.pipeline import analyze
from app.analysis.store import save_analysis
from app.core import storage
from app.core.config import Settings, get_settings
from app.models import DocumentChunk, DocumentPage, ProcessingJob
from app.models.enums import ContractStatus, DocumentStatus, JobStage, JobStatus
from app.processing.chunk import Chunk, chunk_document
from app.processing.clean import clean_pages
from app.processing.extract import ExtractionError
from app.rag.embeddings import get_embedder
from app.rag.llm import LLMError, get_llm
from app.rag.vector_store import ChunkVector, get_store
from app.services.contracts import status_from_dates
from app.workers.isolated import JobCancelled, extract_isolated

logger = logging.getLogger("clausewise.worker")

Extractor = Callable[..., object]  # extract_isolated, or a stand-in in tests


def utc_now() -> datetime:
    """Naive UTC, whole seconds — how DATETIME columns store it."""
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def make_worker_id() -> str:
    return f"{socket.gethostname()[:40]}:{os.getpid()}"


# ---------- 1. stale jobs ----------


def recover_stale_jobs(db: Session, settings: Settings) -> int:
    cutoff = utc_now() - timedelta(seconds=settings.job_stale_seconds)
    jobs = db.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.status == JobStatus.RUNNING, func.coalesce(ProcessingJob.heartbeat_at, ProcessingJob.started_at) < cutoff)
        .with_for_update(skip_locked=True)
    ).all()
    for job in jobs:
        logger.warning("Job %d (document %d) stopped responding (worker %s, attempt %d)", job.id, job.document_id, job.worker_id,
                       job.attempts)
        if job.attempts >= settings.job_max_attempts:
            _mark_failed(db, job, "Processing stopped unexpectedly several times. Try again, or upload the file again.")
        else:
            _requeue(db, job, settings, "The previous attempt stopped responding; trying again.")
    db.commit()
    return len(jobs)


# ---------- 2. claim ----------


def claim_next_job(db: Session, worker_id: str) -> int | None:
    now = utc_now()
    job = db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.status == JobStatus.QUEUED, or_(ProcessingJob.run_after.is_(None), ProcessingJob.run_after <= now))
        .order_by(ProcessingJob.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        db.rollback()  # ends the transaction (and its locks)
        return None
    job.status, job.stage, job.progress = JobStatus.RUNNING, JobStage.EXTRACTING, 5
    job.attempts += 1
    job.worker_id, job.started_at, job.heartbeat_at, job.finished_at, job.run_after = worker_id, now, now, None, None
    job.document.status = DocumentStatus.EXTRACTING
    db.commit()
    logger.info("Claimed job %d (document %d, attempt %d)", job.id, job.document_id, job.attempts)
    return job.id


# ---------- 3. process ----------


def _still_ours(db: Session, job_id: int, worker_id: str) -> bool:
    """Heartbeat. False if the job was deleted (document deleted) or recovered by someone else."""
    result = db.execute(
        update(ProcessingJob)
        .where(ProcessingJob.id == job_id, ProcessingJob.worker_id == worker_id, ProcessingJob.status == JobStatus.RUNNING)
        .values(heartbeat_at=utc_now())
    )
    db.commit()
    return result.rowcount == 1


def _lock_if_ours(db: Session, job_id: int, worker_id: str) -> ProcessingJob:
    job = db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id).with_for_update())
    if job is None or job.worker_id != worker_id or job.status != JobStatus.RUNNING:
        raise JobCancelled(f"Job {job_id} is no longer ours")
    return job


def process_job(db: Session, job_id: int, worker_id: str, settings: Settings, extractor: Extractor = extract_isolated) -> None:
    started = time.monotonic()
    try:
        job = _lock_if_ours(db, job_id, worker_id)
        document = job.document
        path = storage.path_for(document.stored_filename)
        db.commit()
        if not path.exists():
            raise ExtractionError("FILE_MISSING", "The original PDF is missing on the server. Delete this document and upload it again.")

        result = extractor(path, settings, on_wait=lambda: _still_ours(db, job_id, worker_id),
                           wait_seconds=settings.job_heartbeat_seconds)

        job = _lock_if_ours(db, job_id, worker_id)
        job.stage, job.progress, job.heartbeat_at = JobStage.CHUNKING, 70, utc_now()
        job.document.status = DocumentStatus.CHUNKING
        db.commit()

        pages = clean_pages([p.text for p in result.pages])
        chunks = chunk_document(job.document_id, pages, settings)
        if not chunks:
            raise ExtractionError("NO_TEXT", "No readable text was found in this PDF. If it is a photo or scan, try a clearer copy.")

        job = _lock_if_ours(db, job_id, worker_id)
        job.stage, job.progress, job.heartbeat_at = JobStage.EMBEDDING, 85, utc_now()
        job.document.status = DocumentStatus.EMBEDDING
        document_id, contract_id, user_id = job.document_id, job.document.contract_id, job.document.contract.user_id
        db.commit()
        embed_and_index(document_id, contract_id, user_id, chunks)  # before the MySQL commit, see vector_store.py

        job = _lock_if_ours(db, job_id, worker_id)  # saving: everything below is one transaction
        document = job.document
        db.execute(delete(DocumentPage).where(DocumentPage.document_id == document.id))  # a reprocess replaces old results
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        db.add_all(
            DocumentPage(document_id=document.id, page_number=clean.page_number, text=clean.text, ocr_used=raw.ocr_used,
                         ocr_confidence=raw.ocr_confidence, char_count=len(clean.text))
            for raw, clean in zip(result.pages, pages, strict=True)
        )
        db.add_all(
            DocumentChunk(document_id=document.id, chunk_index=c.chunk_index, page_start=c.page_start, page_end=c.page_end,
                          content=c.content, token_count=c.token_count, vector_id=c.vector_id)
            for c in chunks
        )
        document.page_count, document.is_scanned = result.page_count, result.is_scanned
        document.status, document.error_message = DocumentStatus.ANALYZING, None
        job.stage, job.progress, job.heartbeat_at = JobStage.ANALYZING, 92, utc_now()
        db.commit()

        note = analyze_and_save(db, job_id, worker_id, settings, pages)  # step 6.5; never fails the document

        job = _lock_if_ours(db, job_id, worker_id)
        document, now = job.document, utc_now()
        document.status, document.processed_at = DocumentStatus.COMPLETED, now
        job.status, job.progress, job.error_message, job.finished_at, job.heartbeat_at = JobStatus.COMPLETED, 100, note, now, now
        contract = document.contract
        if contract.status in (ContractStatus.PROCESSING, ContractStatus.DRAFT):
            contract.status = status_from_dates(contract.expiry_date)  # the analysis may just have filled in the dates
        db.commit()
        hard = [p.page_number for p in result.pages if p.ocr_confidence is not None and p.ocr_confidence < settings.ocr_retry_confidence]
        if hard:
            logger.warning("Document %d: page(s) %s were hard to read (low OCR confidence)", document.id, hard)
        logger.info("Job %d done: document %d, %d pages (%d OCR), %d chunks in %.1f s", job_id, document.id, result.page_count,
                    result.ocr_page_count, len(chunks), time.monotonic() - started)
    except JobCancelled as exc:
        db.rollback()
        logger.info("Job %d stopped: %s", job_id, exc)
    except ExtractionError as exc:  # a problem with the file: retrying won't help
        db.rollback()
        logger.info("Job %d failed: %s %s", job_id, exc.code, exc.message)
        _finish_with_error(db, job_id, worker_id, settings, exc.message, retry=False)
    except Exception:
        db.rollback()
        logger.exception("Job %d hit an unexpected error", job_id)
        _finish_with_error(db, job_id, worker_id, settings, None, retry=True)


def analysis_llm(settings: Settings):
    """The LLM for summaries and explanations, or None (then the analysis uses its rules and a template summary)."""
    if not settings.analysis_llm:
        return None
    try:
        return get_llm(settings)
    except LLMError as exc:
        logger.warning("Analysis without an LLM: %s", exc.message)
        return None


def analyze_and_save(db: Session, job_id: int, worker_id: str, settings: Settings, pages: list) -> str | None:
    """Step 6.5: analyse the cleaned pages and save clauses, facts, payments, risks, summary and reminders.
    → None, or a note for job.error_message if the analysis couldn't be completed (the text is still ready)."""
    try:
        job = _lock_if_ours(db, job_id, worker_id)
        document_id, kind = job.document_id, job.document.contract.contract_type
        db.commit()

        def keep_alive() -> None:
            if not _still_ours(db, job_id, worker_id):
                raise JobCancelled("The job was cancelled during the analysis.")

        started = time.monotonic()
        result = analyze(pages, kind, llm=analysis_llm(settings), plain_english=True, keep_alive=keep_alive)
        job = _lock_if_ours(db, job_id, worker_id)
        counts = save_analysis(db, job.document, result)
        db.commit()
        logger.info("Analysed document %d in %.1f s: %s", document_id, time.monotonic() - started, counts)
        return None
    except JobCancelled:
        raise
    except Exception:
        db.rollback()
        logger.exception("Analysis of job %d failed; the document's text is still saved", job_id)
        return "The text is ready, but the contract analysis could not be completed. Try processing it again."


def embed_and_index(document_id: int, contract_id: int, user_id: int, chunks: list[Chunk]) -> None:
    """Step 5.2: chunk texts → vectors (Sentence Transformers) → ChromaDB, replacing the document's old vectors."""
    vectors = get_embedder().embed_documents([c.content for c in chunks])
    get_store().replace_document(document_id, [
        ChunkVector(vector_id=c.vector_id, embedding=v, content=c.content, user_id=user_id, contract_id=contract_id,
                    document_id=document_id, chunk_index=c.chunk_index, page_start=c.page_start, page_end=c.page_end)
        for c, v in zip(chunks, vectors, strict=True)
    ])


# ---------- 4. failures ----------


def _mark_failed(db: Session, job: ProcessingJob, message: str) -> None:
    now = utc_now()
    job.status, job.error_message, job.finished_at = JobStatus.FAILED, message, now
    document = job.document
    document.status, document.error_message = DocumentStatus.FAILED, message
    if document.contract.status == ContractStatus.PROCESSING:
        document.contract.status = ContractStatus.DRAFT  # nothing usable yet; "Try again" or delete
        # (a new version of an existing contract leaves the contract as it was)


def _requeue(db: Session, job: ProcessingJob, settings: Settings, message: str) -> None:
    job.status, job.worker_id, job.error_message = JobStatus.QUEUED, None, message
    job.run_after = utc_now() + timedelta(seconds=settings.job_retry_backoff_seconds * job.attempts)
    job.document.status = DocumentStatus.UPLOADED


def _finish_with_error(db: Session, job_id: int, worker_id: str, settings: Settings, message: str | None, *, retry: bool) -> None:
    try:
        job = _lock_if_ours(db, job_id, worker_id)
    except JobCancelled:
        db.rollback()
        return
    if retry and job.attempts < settings.job_max_attempts:
        _requeue(db, job, settings, f"A temporary problem stopped processing; retrying (attempt {job.attempts + 1} of "
                                    f"{settings.job_max_attempts}).")
    else:
        _mark_failed(db, job, message or "Something went wrong while processing this document. Try again later.")
    db.commit()


# ---------- the loop ----------


def run_worker(
    *,
    once: bool = False,
    session_factory: Callable[[], Session] | None = None,
    settings: Settings | None = None,
    extractor: Extractor = extract_isolated,
    stop: threading.Event | None = None,
) -> int:
    """Returns how many jobs it processed (useful for --once and tests)."""
    from app.db.session import SessionLocal  # imported here so tests can run without the real database

    s = settings or get_settings()
    factory = session_factory or SessionLocal
    stop = stop or threading.Event()
    worker_id = make_worker_id()
    processed, last_recovery = 0, float("-inf")
    logger.info("Worker %s started (polling every %s s)", worker_id, s.worker_poll_seconds)
    while not stop.is_set():
        try:
            db = factory()
            try:
                if time.monotonic() - last_recovery >= s.job_stale_seconds / 2:
                    if recovered := recover_stale_jobs(db, s):
                        logger.info("Recovered %d stale job(s)", recovered)
                    last_recovery = time.monotonic()
                job_id = claim_next_job(db, worker_id)
                if job_id is not None:
                    process_job(db, job_id, worker_id, s, extractor)
                    processed += 1
                    continue  # look for the next job straight away
            finally:
                db.close()
        except OperationalError:
            logger.exception("Database unavailable; retrying in %s s", s.worker_poll_seconds * 5)
            stop.wait(s.worker_poll_seconds * 5)
            continue
        if once:
            break
        stop.wait(s.worker_poll_seconds)
    logger.info("Worker %s stopped after %d job(s)", worker_id, processed)
    return processed


def main() -> None:
    parser = argparse.ArgumentParser(description="ClauseWise document processor")
    parser.add_argument("--once", action="store_true", help="process the queued jobs, then exit")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    stop = threading.Event()

    def ask_to_stop(signum, _frame):  # Ctrl+C / `kill`: finish the current job, then exit
        logger.info("Got %s: stopping after the current job", signal.Signals(signum).name)
        stop.set()

    signal.signal(signal.SIGINT, ask_to_stop)
    signal.signal(signal.SIGTERM, ask_to_stop)
    started = time.monotonic()
    embedder = get_embedder()  # load the embedding model now, so the first upload doesn't wait for it
    logger.info("Embedding model %s ready in %.1f s", embedder.model_name, time.monotonic() - started)
    run_worker(once=args.once, stop=stop)


if __name__ == "__main__":
    main()
