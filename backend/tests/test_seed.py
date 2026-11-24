"""The seed loads the demo workspace correctly (run inside the test transaction, then rolled back)."""

import json
from datetime import date, timedelta

import bcrypt
import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.dates import today
from app.models import Clause, Contract, RiskAssessment, User
from scripts.seed import DATA_FILE, DateShifter, seed

DATA = json.loads(DATA_FILE.read_text(encoding="utf-8"))
EMAIL = DATA["user"]["email"]


@pytest.fixture
def seeded(db: Session) -> User:
    db.execute(delete(User).where(User.email == EMAIL))  # clausewise_test may already hold the demo user
    seed(db, DATA, "a-test-only-password")
    return db.scalars(select(User).where(User.email == EMAIL)).one()


def test_seed_file_has_no_secrets():
    raw = DATA_FILE.read_text(encoding="utf-8").lower()
    assert "password" not in raw and "token" not in raw


def test_counts_match_the_exported_data(db: Session, seeded: User):
    contracts = db.scalar(select(func.count()).select_from(Contract).where(Contract.user_id == seeded.id))
    risks = db.scalar(
        select(func.count()).select_from(RiskAssessment).join(Contract).where(Contract.user_id == seeded.id)
    )
    assert contracts == len(DATA["contracts"]) == 15
    assert risks == sum(len(c["analysis"]["risks"]) for c in DATA["contracts"]) == 17


def test_password_is_stored_only_as_a_bcrypt_hash(seeded: User):
    assert seeded.password_hash.startswith("$2b$12$") and len(seeded.password_hash) == 60
    assert "a-test-only-password" not in seeded.password_hash
    assert bcrypt.checkpw(b"a-test-only-password", seeded.password_hash.encode())


def test_numbers_match_the_frontend(db: Session, seeded: User):
    """Same answers the Phase 1 screens show for the demo workspace."""
    q = lambda sql: db.execute(text(sql), {"u": seeded.id}).scalar()  # noqa: E731
    assert q("SELECT COUNT(*) FROM risk_assessments r JOIN contracts c ON c.id = r.contract_id "
             "WHERE c.user_id = :u AND r.review_status = 'open'") == 17
    assert db.execute(text("SELECT COUNT(*) FROM reminders WHERE user_id = :u AND status = 'pending' AND due_date <= :d"),
                      {"u": seeded.id, "d": today() + timedelta(days=7)}).scalar() == 3  # sidebar badge
    assert (db.get(Contract, 101).expiry_date - today()).days == 12
    assert q("SELECT GROUP_CONCAT(id ORDER BY id) FROM contracts WHERE user_id = :u AND is_favorite") == "101,102,105"


def test_date_shifter_moves_dates_by_days_since_export():
    ten_days_ago = (today() - timedelta(days=10)).isoformat()
    shifter = DateShifter(ten_days_ago)
    assert shifter.day("2026-01-01") == date(2026, 1, 11)
    assert shifter.deep({"due": "2026-01-01", "n": 3, "items": ["2026-02-01"]}) == {"due": "2026-01-11", "n": 3, "items": ["2026-02-11"]}
    assert shifter.day(None) is None


def test_the_worker_leaves_demo_documents_alone(db: Session, seeded: User):
    """6.7: a seeded "still processing" document had a running job with no heartbeat; the worker recovered it, found no PDF and
    marked the demo document failed. The seed now gives unfinished documents no job at all."""
    from app.core.config import get_settings
    from app.models import Document, ProcessingJob
    from app.models.enums import DocumentStatus
    from app.services.documents import processing_status
    from app.workers.processor import claim_next_job, recover_stale_jobs

    settings = get_settings().model_copy(update={"job_stale_seconds": 0})
    assert recover_stale_jobs(db, settings) == 0 and claim_next_job(db, "test-worker") is None
    pending = db.scalar(select(Document).join(Contract).where(Contract.user_id == seeded.id, Document.status == DocumentStatus.EMBEDDING))
    assert pending is not None
    assert db.scalar(select(func.count()).select_from(ProcessingJob).where(ProcessingJob.document_id == pending.id)) == 0
    status = processing_status(db, seeded, pending.id)
    assert (status["status"], status["stage"], status["progress"], status["job_status"]) == ("embedding", "embedding", 85, None)


def test_demo_explanations_carry_the_ai_label(db: Session, seeded: User):
    """Step 8.3: the demo's 67 explanations had no source, so the app showed them with no label at all."""
    sources = db.scalars(select(Clause.plain_english_source).join(Contract).where(Contract.user_id == seeded.id,
                                                                                    Clause.plain_english.is_not(None))).all()
    assert sources and set(sources) == {"ai"}
