"""
Step 4.5 — job queue + worker (app/workers/processor.py, app/workers/isolated.py).

Most tests run the pipeline in-process (fast) through the test transaction, which is rolled back.
The SKIP LOCKED test needs two real connections, so it commits its own rows and deletes them again.
"""

import shutil
import threading
import time
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import Connection, Engine, delete, func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core import storage
from app.core.config import Settings, get_settings
from app.core.storage import pdf_bytes_for_tests
from app.models import Clause, Contract, Document, DocumentChunk, DocumentPage, ProcessingJob, User
from app.models.enums import ContractStatus, DocumentStatus, JobStage, JobStatus
from app.processing.extract import ExtractionError, extract_pdf
from app.rag.llm import LLMError
from app.services import documents as document_service
from app.workers import isolated, processor
from app.workers.isolated import ExtractorCrashed, JobCancelled, extract_isolated
from app.workers.processor import claim_next_job, process_job, recover_stale_jobs, run_worker, utc_now
from tests.factories import make_contract, make_user
from tests.worker_helpers import crashing_child, sleepy_child

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
WORKER = "test-host:1"
needs_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")


def settings(**changes) -> Settings:
    return get_settings().model_copy(update={"job_retry_backoff_seconds": 30, **changes})


def in_process(path, s, *, on_wait, wait_seconds):
    """The real extraction, without a child process; calls the heartbeat once like the real one would."""
    assert on_wait()
    return extract_pdf(path, s)


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(storage, "upload_root", lambda: folder)
    return folder


@pytest.fixture
def owner(db: Session) -> User:
    return make_user(db)


def queue_document(db: Session, user: User, pdf: bytes | Path | None, *, contract_status=ContractStatus.PROCESSING,
                   upload_dir: Path | None = None) -> ProcessingJob:
    """A contract + document + queued job, like POST /documents/upload makes. pdf=None: no file on disk."""
    contract = make_contract(db, user, status=contract_status, expiry_date=None)
    name = f"{uuid.uuid4().hex}.pdf"
    if pdf is not None:
        data = pdf.read_bytes() if isinstance(pdf, Path) else pdf
        (storage.upload_root() / name).write_bytes(data)
    document = Document(contract_id=contract.id, original_filename="contract.pdf", stored_filename=name, file_size_bytes=1000,
                        sha256_hash=uuid.uuid4().hex * 2, page_count=1, status=DocumentStatus.UPLOADED)
    db.add(document)
    db.flush()
    job = ProcessingJob(document_id=document.id, stage=JobStage.EXTRACTING, status=JobStatus.QUEUED, progress=0)
    db.add(job)
    db.commit()
    return job


def run_one(db: Session, s: Settings | None = None, extractor=in_process) -> ProcessingJob | None:
    job_id = claim_next_job(db, WORKER)
    if job_id is None:
        return None
    process_job(db, job_id, WORKER, s or settings(), extractor)
    db.expire_all()
    return db.get(ProcessingJob, job_id)


# ---------- claiming ----------


def test_claim_takes_the_oldest_queued_job(db: Session, owner: User):
    first, second = queue_document(db, owner, None), queue_document(db, owner, None)
    assert claim_next_job(db, WORKER) == first.id
    db.refresh(first)
    assert (first.status, first.attempts, first.worker_id, first.progress) == (JobStatus.RUNNING, 1, WORKER, 5)
    assert first.heartbeat_at is not None and first.document.status == DocumentStatus.EXTRACTING
    assert claim_next_job(db, WORKER) == second.id
    assert claim_next_job(db, WORKER) is None


def test_claim_waits_for_run_after(db: Session, owner: User):
    job = queue_document(db, owner, None)
    job.run_after = utc_now() + timedelta(minutes=5)
    db.commit()
    assert claim_next_job(db, WORKER) is None
    job.run_after = utc_now() - timedelta(seconds=1)
    db.commit()
    assert claim_next_job(db, WORKER) == job.id


def test_two_workers_never_get_the_same_job(engine: Engine):
    """Worker A holds a lock on job 1 (mid-claim). Worker B must skip it and take job 2 — without waiting."""
    with Session(engine) as setup:
        user = make_user(setup)
        jobs = [queue_document(setup, user, None) for _ in range(2)]
        job_ids, user_id = [j.id for j in jobs], user.id
    try:
        with Session(engine) as worker_a, Session(engine) as worker_b:
            locked = worker_a.scalar(select(ProcessingJob).where(ProcessingJob.id == job_ids[0]).with_for_update())
            assert locked is not None
            started = time.monotonic()
            assert claim_next_job(worker_b, "worker-b:2") == job_ids[1]
            assert time.monotonic() - started < 2  # SKIP LOCKED: no waiting for A's lock
            worker_a.rollback()
    finally:
        with Session(engine) as cleanup:
            cleanup.execute(delete(User).where(User.id == user_id))  # cascades to contracts, documents, jobs
            cleanup.commit()


# ---------- a whole job ----------


def test_typed_pdf_is_processed_and_saved(db: Session, owner: User):
    job = queue_document(db, owner, SAMPLES / "rental-agreement.pdf")
    job = run_one(db)
    document = job.document
    assert (job.status, job.stage, job.progress, job.error_message) == (JobStatus.COMPLETED, JobStage.ANALYZING, 100, None)
    assert job.finished_at is not None
    assert (document.status, document.page_count, document.is_scanned) == (DocumentStatus.COMPLETED, 2, False)
    assert document.processed_at is not None and document.contract.status == ContractStatus.ACTIVE
    pages = db.scalars(select(DocumentPage).where(DocumentPage.document_id == document.id).order_by(DocumentPage.page_number)).all()
    assert [p.page_number for p in pages] == [1, 2] and not any(p.ocr_used for p in pages)
    assert pages[0].text.startswith("RESIDENTIAL RENTAL AGREEMENT")  # cleaned: no repeated header
    assert pages[0].char_count == len(pages[0].text)
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == document.id).order_by(DocumentChunk.chunk_index)).all()
    assert len(chunks) == 5 and [(c.page_start, c.page_end) for c in chunks][2] == (1, 2)
    assert all(c.vector_id.startswith(f"doc{document.id}-") for c in chunks)


@needs_tesseract
def test_scanned_pdf_marks_ocr(db: Session, owner: User):
    queue_document(db, owner, SAMPLES / "service-agreement-mixed.pdf")
    job = run_one(db)
    assert job.status == JobStatus.COMPLETED and job.document.is_scanned
    pages = sorted(job.document.pages, key=lambda p: p.page_number)
    assert [p.ocr_used for p in pages] == [False, True]
    assert "ANNEXURE A" in pages[1].text


def test_reprocessing_replaces_pages_and_chunks(db: Session, owner: User):
    job = queue_document(db, owner, SAMPLES / "nda.pdf")
    document = run_one(db).document
    first_chunks = db.scalar(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == document.id))
    document.status = DocumentStatus.FAILED  # pretend it failed, so "Try again" is allowed
    document.contract.status = ContractStatus.DRAFT
    db.commit()
    document_service.reprocess(db, document.contract.user, document.id)
    assert document.contract.status == ContractStatus.PROCESSING  # the draft is processing again
    run_one(db)
    assert db.scalar(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == document.id)) == first_chunks
    assert db.scalar(select(func.count()).select_from(DocumentPage).where(DocumentPage.document_id == document.id)) == 2
    assert job.id != db.scalar(select(func.max(ProcessingJob.id)).where(ProcessingJob.document_id == document.id))


def test_new_version_does_not_change_an_active_contract(db: Session, owner: User):
    job = queue_document(db, owner, None, contract_status=ContractStatus.EXPIRING_SOON)
    job = run_one(db)  # fails: no file
    assert job.status == JobStatus.FAILED and job.document.contract.status == ContractStatus.EXPIRING_SOON


# ---------- problems with the file: fail at once, with a useful message ----------


def test_missing_file_fails_without_retry(db: Session, owner: User):
    queue_document(db, owner, None)
    job = run_one(db)
    assert (job.status, job.attempts) == (JobStatus.FAILED, 1)
    assert "missing" in job.error_message and job.document.error_message == job.error_message
    assert job.document.status == DocumentStatus.FAILED
    assert job.document.contract.status == ContractStatus.DRAFT  # nothing usable: draft until "Try again" or delete


def test_password_protected_file_fails(db: Session, owner: User):
    queue_document(db, owner, pdf_bytes_for_tests(password="secret"))
    job = run_one(db)
    assert job.status == JobStatus.FAILED and "password" in job.error_message


@needs_tesseract
def test_pdf_without_any_text_fails_with_no_text(db: Session, owner: User):
    queue_document(db, owner, pdf_bytes_for_tests(pages=2))  # two blank pages
    job = run_one(db)
    assert job.status == JobStatus.FAILED and "No readable text" in job.error_message
    assert db.scalar(select(func.count()).select_from(DocumentPage).where(DocumentPage.document_id == job.document_id)) == 0


# ---------- other errors: retry with back-off, then fail ----------


def test_unexpected_error_is_retried_then_fails(db: Session, owner: User):
    def database_hiccup(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("Lost connection to MySQL server"))

    job = queue_document(db, owner, SAMPLES / "nda.pdf")
    s = settings(job_max_attempts=3)
    for attempt in (1, 2):
        job = run_one(db, s, database_hiccup)
        assert (job.status, job.attempts, job.worker_id) == (JobStatus.QUEUED, attempt, None)
        assert job.run_after >= utc_now() + timedelta(seconds=30 * attempt - 2)  # back-off grows
        assert job.document.status == DocumentStatus.UPLOADED and "retrying" in job.error_message
        assert "MySQL" not in job.error_message  # internal details stay in the log
        job.run_after = None  # skip the wait
        db.commit()
    job = run_one(db, s, database_hiccup)
    assert (job.status, job.attempts) == (JobStatus.FAILED, 3)
    assert job.error_message == "Something went wrong while processing this document. Try again later."


def test_a_crashed_extractor_counts_as_temporary(db: Session, owner: User):
    def crashed(*args, **kwargs):
        raise ExtractorCrashed("The extraction process stopped unexpectedly (exit code -9).")

    queue_document(db, owner, SAMPLES / "nda.pdf")
    assert run_one(db, settings(), crashed).status == JobStatus.QUEUED


# ---------- cancelled or taken over while working ----------


def test_document_deleted_while_processing(db: Session, owner: User):
    def delete_then_heartbeat(path, s, *, on_wait, wait_seconds):
        db.execute(delete(Document).where(Document.id == document_id))  # the user deletes it meanwhile
        db.commit()
        if not on_wait():
            raise JobCancelled("gone")
        raise AssertionError("the heartbeat should have noticed")

    job = queue_document(db, owner, SAMPLES / "nda.pdf")
    document_id, job_id = job.document_id, job.id
    assert run_one(db, settings(), delete_then_heartbeat) is None  # nothing left, and no crash
    assert db.get(ProcessingJob, job_id) is None


def test_job_taken_over_is_not_saved_twice(db: Session, owner: User):
    def recovered_meanwhile(path, s, *, on_wait, wait_seconds):
        db.execute(update(ProcessingJob).where(ProcessingJob.id == job_id).values(worker_id="other-worker:9"))
        db.commit()
        return extract_pdf(path, s)

    job = queue_document(db, owner, SAMPLES / "nda.pdf")
    job_id = job.id
    job = run_one(db, settings(), recovered_meanwhile)
    assert job.status == JobStatus.RUNNING and job.worker_id == "other-worker:9"  # left to the other worker
    assert db.scalar(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == job.document_id)) == 0


# ---------- step 8.2: the remaining error paths ----------


def test_job_taken_over_while_failing_is_left_alone(db: Session, owner: User):
    """An unexpected error after another worker recovered the job: neither retried nor failed by us."""
    def taken_then_broken(path, s, *, on_wait, wait_seconds):
        db.execute(update(ProcessingJob).where(ProcessingJob.id == job_id).values(worker_id="other-worker:9"))
        db.commit()
        raise RuntimeError("bug")

    job = queue_document(db, owner, SAMPLES / "nda.pdf")
    job_id = job.id
    job = run_one(db, settings(), taken_then_broken)
    assert (job.status, job.worker_id, job.attempts, job.error_message) == (JobStatus.RUNNING, "other-worker:9", 1, None)


def test_analysis_without_a_reachable_llm_uses_the_rules(db: Session, owner: User, monkeypatch: pytest.MonkeyPatch,
                                                          caplog: pytest.LogCaptureFixture):
    def no_llm(s):
        raise LLMError("LLM_UNAVAILABLE", "The local AI model isn't running.")

    monkeypatch.setattr(processor, "get_llm", no_llm)
    queue_document(db, owner, SAMPLES / "nda.pdf")
    job = run_one(db, settings())
    assert job.status == JobStatus.COMPLETED and job.error_message is None
    contract = job.document.contract
    assert contract.executive_summary  # the template summary
    assert db.scalars(select(Clause.plain_english).where(Clause.contract_id == contract.id)).all()  # clauses found by rules
    assert all(e is None for e in db.scalars(select(Clause.plain_english).where(Clause.contract_id == contract.id)))
    assert "Analysis without an LLM" in caplog.text


def test_job_cancelled_during_the_analysis_keeps_nothing_of_it(db: Session, owner: User, monkeypatch: pytest.MonkeyPatch):
    real_analyze = processor.analyze

    def deleted_meanwhile(pages, kind, *, keep_alive, **kwargs):
        db.execute(update(ProcessingJob).where(ProcessingJob.id == job_id).values(worker_id="other-worker:9"))
        db.commit()
        keep_alive()  # the analysis checks between clauses: this must stop it
        return real_analyze(pages, kind, keep_alive=keep_alive, **kwargs)

    monkeypatch.setattr(processor, "analyze", deleted_meanwhile)
    job = queue_document(db, owner, SAMPLES / "nda.pdf")
    job_id = job.id
    job = run_one(db, settings())
    assert job.status == JobStatus.RUNNING and job.worker_id == "other-worker:9"  # not marked done by us
    assert db.scalar(select(func.count()).select_from(Clause).where(Clause.contract_id == job.document.contract_id)) == 0


def test_hard_to_read_pages_are_logged(db: Session, owner: User, caplog: pytest.LogCaptureFixture):
    def blurry(path, s, *, on_wait, wait_seconds):
        result = extract_pdf(path, s)
        result.pages[0].ocr_used, result.pages[0].ocr_confidence = True, 60.0
        return result

    caplog.set_level("INFO", logger="app.workers.processor")
    job = queue_document(db, owner, SAMPLES / "nda.pdf")
    assert run_one(db, settings(), blurry).status == JobStatus.COMPLETED
    assert f"Document {job.document_id}: page(s) [1] were hard to read" in caplog.text


class RecordingStop(threading.Event):
    """A stop signal that records how long the loop wanted to wait, and stops it after `rounds` waits."""
    def __init__(self, rounds: int = 1):
        super().__init__()
        self.waits: list[float] = []
        self.rounds = rounds

    def wait(self, timeout=None):
        self.waits.append(timeout)
        if len(self.waits) >= self.rounds:
            self.set()
        return self.is_set()


def test_loop_waits_longer_when_the_database_is_down(caplog: pytest.LogCaptureFixture):
    def no_database() -> Session:
        raise OperationalError("SELECT 1", {}, Exception("Can't connect to MySQL server"))

    stop = RecordingStop()
    s = settings(worker_poll_seconds=2)
    assert run_worker(session_factory=no_database, settings=s, stop=stop) == 0
    assert stop.waits == [10]  # 5 × the normal pause, then it tries again (here: stopped instead)
    assert "Database unavailable" in caplog.text


def test_loop_keeps_polling_until_stopped(connection: Connection, db: Session):
    def factory() -> Session:
        return Session(bind=connection, join_transaction_mode="create_savepoint")

    stop = RecordingStop(rounds=2)
    s = settings(worker_poll_seconds=1)
    run_worker(session_factory=factory, settings=s, extractor=in_process, stop=stop)
    assert stop.waits == [1, 1]  # an empty queue: wait the normal pause, look again


# ---------- stale jobs ----------


def make_running(db: Session, job: ProcessingJob, *, heartbeat_age: int | None, attempts: int = 1, started_age: int = 0):
    job.status, job.worker_id, job.attempts = JobStatus.RUNNING, "dead-worker:7", attempts
    job.started_at = utc_now() - timedelta(seconds=started_age)
    job.heartbeat_at = None if heartbeat_age is None else utc_now() - timedelta(seconds=heartbeat_age)
    job.document.status = DocumentStatus.EXTRACTING
    db.commit()


def test_stale_jobs_are_requeued_or_failed(db: Session, owner: User):
    s = settings(job_stale_seconds=120, job_max_attempts=3)
    fresh, stale, worn_out, never_beat = (queue_document(db, owner, None) for _ in range(4))
    make_running(db, fresh, heartbeat_age=30)
    make_running(db, stale, heartbeat_age=600)
    make_running(db, worn_out, heartbeat_age=600, attempts=3)
    make_running(db, never_beat, heartbeat_age=None, started_age=3600)  # like the seed's PrintHaus job
    assert recover_stale_jobs(db, s) >= 3  # ours; the test database's demo seed has a stale "running" job too
    for job in (fresh, stale, worn_out, never_beat):
        db.refresh(job)
    assert fresh.status == JobStatus.RUNNING
    assert (stale.status, stale.worker_id, stale.document.status) == (JobStatus.QUEUED, None, DocumentStatus.UPLOADED)
    assert "stopped responding" in stale.error_message
    assert never_beat.status == JobStatus.QUEUED
    assert worn_out.status == JobStatus.FAILED and worn_out.document.status == DocumentStatus.FAILED
    assert "several times" in worn_out.error_message


# ---------- the loop ----------


def test_run_worker_once_processes_the_queue(connection: Connection, db: Session, owner: User):
    for name in ("nda", "employment-offer"):
        queue_document(db, owner, SAMPLES / f"{name}.pdf")

    def factory() -> Session:  # sessions that share the test's transaction
        return Session(bind=connection, join_transaction_mode="create_savepoint")

    # >= 2: the demo seed in the test database has a stale job, which the worker recovers and processes too
    assert run_worker(once=True, session_factory=factory, settings=settings(), extractor=in_process) >= 2
    statuses = db.scalars(select(Document.status).join(Contract).where(Contract.user_id == owner.id)).all()
    assert statuses == [DocumentStatus.COMPLETED, DocumentStatus.COMPLETED]


# ---------- the child process ----------


def test_isolated_extraction_returns_the_result():
    beats = []
    result = extract_isolated(SAMPLES / "nda.pdf", settings(), on_wait=lambda: beats.append(1) or True, wait_seconds=0.05)
    assert result.page_count == 2 and "MUTUAL NON-DISCLOSURE AGREEMENT" in result.pages[0].text


def test_isolated_extraction_passes_file_errors_through(tmp_path: Path):
    path = tmp_path / "locked.pdf"
    path.write_bytes(pdf_bytes_for_tests(password="secret"))
    with pytest.raises(ExtractionError) as err:
        extract_isolated(path, settings())
    assert err.value.code == "PDF_PASSWORD_PROTECTED"


def test_hung_child_is_killed_at_the_deadline(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(isolated, "MARGIN_SECONDS", 0)
    started = time.monotonic()
    with pytest.raises(ExtractionError) as err:
        extract_isolated(SAMPLES / "nda.pdf", settings(extract_timeout_seconds=2), wait_seconds=0.2, target=sleepy_child)
    assert err.value.code == "EXTRACT_TIMEOUT" and time.monotonic() - started < 8


def test_cancelled_job_stops_the_child():
    started = time.monotonic()
    with pytest.raises(JobCancelled):
        extract_isolated(SAMPLES / "nda.pdf", settings(), on_wait=lambda: False, wait_seconds=0.2, target=sleepy_child)
    assert time.monotonic() - started < 8


def test_crashed_child_is_reported():
    with pytest.raises(ExtractorCrashed, match="exit code 3"):
        extract_isolated(SAMPLES / "nda.pdf", settings(), wait_seconds=0.2, target=crashing_child)


def test_stale_time_must_cover_several_heartbeats():
    with pytest.raises(ValidationError, match="JOB_STALE_SECONDS"):
        Settings(job_heartbeat_seconds=60, job_stale_seconds=120)  # type: ignore[call-arg]


def test_worker_module_has_a_command_line_entry_point():
    assert callable(processor.main)
