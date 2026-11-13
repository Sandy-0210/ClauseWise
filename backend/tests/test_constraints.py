"""
The database itself rejects bad data — even if a bug in our Python code tried to save it.

These use plain SQL on purpose: the point is to test MySQL's rules, not SQLAlchemy's checks.
Each bad insert runs inside a SAVEPOINT, so the failure doesn't spoil the rest of the test.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from tests.factories import make_contract, make_document, make_user


def rejected(db: Session, sql: str, **params) -> str:
    """Run SQL that MUST fail; return MySQL's error message."""
    with pytest.raises(DBAPIError) as err, db.begin_nested():
        db.execute(text(sql), params)
    return str(err.value.orig)


@pytest.mark.parametrize(
    ("label", "sql", "message"),
    [
        ("risk score above 100", "INSERT INTO contracts (user_id,title,contract_type,risk_score) VALUES (:uid,'X','nda',150)",
         "ck_contracts_risk_score_range"),
        ("expiry before effective date",
         "INSERT INTO contracts (user_id,title,contract_type,effective_date,expiry_date) VALUES (:uid,'X','nda','2027-01-01','2026-01-01')",
         "ck_contracts_expiry_after_effective"),
        ("negative contract value", "INSERT INTO contracts (user_id,title,contract_type,contract_value) VALUES (:uid,'X','nda',-1)",
         "ck_contracts_contract_value_non_negative"),
        ("unknown status", "INSERT INTO contracts (user_id,title,contract_type,status) VALUES (:uid,'X','nda','banana')",
         "Data truncated for column 'status'"),
        ("unknown contract type", "INSERT INTO contracts (user_id,title,contract_type) VALUES (:uid,'X','lease')",
         "Data truncated for column 'contract_type'"),
        ("missing title", "INSERT INTO contracts (user_id,contract_type) VALUES (:uid,'nda')",
         "doesn't have a default value"),
        ("contract for a user that doesn't exist", "INSERT INTO contracts (user_id,title,contract_type) VALUES (999999999,'X','nda')",
         "foreign key constraint fails"),
        ("reminder lead time not 1/3/7/14", "INSERT INTO user_settings (user_id,remind_days_before) VALUES (:uid,5)",
         "ck_user_settings_remind_days_before_allowed"),
        ("reminder for a contract that doesn't exist",
         "INSERT INTO reminders (user_id,contract_id,title,reminder_type,due_date) VALUES (:uid,999999999,'X','custom','2027-01-01')",
         "foreign key constraint fails"),
    ],
)
def test_bad_rows_are_rejected(db: Session, label: str, sql: str, message: str):
    user = make_user(db)
    assert message in rejected(db, sql, uid=user.id), label


def test_email_is_unique(db: Session):
    make_user(db, email="same@example.com")
    assert "Duplicate entry" in rejected(
        db, "INSERT INTO users (email,password_hash,full_name) VALUES ('same@example.com','x','Other')"
    )


def test_email_uniqueness_ignores_case(db: Session):
    """The collation is case-insensitive, so MAIL@… and mail@… count as the same address."""
    make_user(db, email="priya@example.com")
    assert "Duplicate entry" in rejected(
        db, "INSERT INTO users (email,password_hash,full_name) VALUES ('PRIYA@example.com','x','Other')"
    )


def test_page_numbers_start_at_one_and_are_unique_per_document(db: Session):
    doc = make_document(db, make_contract(db, make_user(db)), pages=2)
    assert "ck_document_pages_page_number_positive" in rejected(
        db, "INSERT INTO document_pages (document_id,page_number,text) VALUES (:d,0,'x')", d=doc.id
    )
    assert "Duplicate entry" in rejected(
        db, "INSERT INTO document_pages (document_id,page_number,text) VALUES (:d,1,'again')", d=doc.id
    )


def test_ai_confidence_must_be_between_0_and_1(db: Session):
    contract = make_contract(db, make_user(db))
    assert "ck_clauses_confidence_range" in rejected(
        db,
        "INSERT INTO clauses (contract_id,clause_type,title,original_text,page_number,confidence) "
        "VALUES (:c,'payment','X','Y',1,1.5)",
        c=contract.id,
    )


def test_a_valid_contract_is_accepted(db: Session):
    """Control test: the rules must not block good data."""
    user = make_user(db)
    db.execute(
        text("INSERT INTO contracts (user_id,title,contract_type,contract_value,effective_date,expiry_date,risk_score) "
             "VALUES (:uid,'Office Lease','rental',1080000.50,'2025-11-25','2026-11-25',72)"),
        {"uid": user.id},
    )
    assert db.execute(text("SELECT COUNT(*) FROM contracts WHERE user_id=:uid"), {"uid": user.id}).scalar() == 1
