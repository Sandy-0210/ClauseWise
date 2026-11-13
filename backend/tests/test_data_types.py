"""Values come back exactly as they went in: money, Unicode, JSON, enums and timestamps."""

import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.models import Contract
from app.models.enums import ContractStatus
from tests.factories import make_contract, make_user


def reload(db: Session, contract: Contract) -> Contract:
    """Forget the in-memory object and read the row again from MySQL."""
    db.expire_all()
    return db.scalars(select(Contract).where(Contract.id == contract.id)).one()


def test_money_is_exact_to_the_paisa(db: Session):
    contract = make_contract(db, make_user(db), contract_value=Decimal("1080000.50"))
    assert reload(db, contract).contract_value == Decimal("1080000.50")


def test_decimal_avoids_floating_point_errors(db: Session):
    """0.1 + 0.2 is 0.30000000000000004 as a float; DECIMAL keeps it exactly 0.30."""
    user = make_user(db)
    make_contract(db, user, contract_value=Decimal("0.10"))
    make_contract(db, user, contract_value=Decimal("0.20"))
    total = db.execute(text("SELECT SUM(contract_value) FROM contracts WHERE user_id = :u"), {"u": user.id}).scalar()
    assert total == Decimal("0.30")
    assert 0.1 + 0.2 != 0.3  # the float problem we avoided


def test_unicode_round_trips(db: Session):
    title = "किराया करार — Chennai வாடகை ₹90,000 🏠"
    contract = make_contract(db, make_user(db), title=title)
    assert reload(db, contract).title == title


def test_json_summary_round_trips(db: Session):
    paragraphs = ["The lease runs for 12 months.", "Rent is ₹90,000 per month."]
    contract = make_contract(db, make_user(db), detailed_summary=paragraphs)
    assert reload(db, contract).detailed_summary == paragraphs


def test_enums_are_stored_as_the_frontend_values(db: Session):
    contract = make_contract(db, make_user(db), status=ContractStatus.EXPIRING_SOON)
    stored = db.execute(text("SELECT status FROM contracts WHERE id = :id"), {"id": contract.id}).scalar()
    assert stored == "expiring_soon"  # the value, not the Python name EXPIRING_SOON
    assert reload(db, contract).status is ContractStatus.EXPIRING_SOON


def test_timestamps_are_utc_and_updated_at_moves(db: Session):
    contract = make_contract(db, make_user(db))
    first = reload(db, contract)
    created, updated = first.created_at, first.updated_at
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    assert abs(created - now_utc) < timedelta(minutes=2)  # stored in UTC, not local time

    time.sleep(1.1)  # DATETIME has one-second precision
    db.execute(update(Contract).where(Contract.id == contract.id).values(title="Renamed"))
    again = reload(db, contract)
    assert again.updated_at > updated  # MySQL's ON UPDATE CURRENT_TIMESTAMP did this, not our code
    assert again.created_at == created
