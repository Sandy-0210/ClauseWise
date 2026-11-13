"""The seed loads the demo workspace correctly (run inside the test transaction, then rolled back)."""

import json
from datetime import date, timedelta

import bcrypt
import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.dates import today
from app.models import Contract, RiskAssessment, User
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
