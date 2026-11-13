"""
What happens to related rows when something is deleted (the ON DELETE rules).

Rows are deleted with plain SQL, like the API will, and then counted with SQL — so we test
MySQL's cascade behaviour, not objects SQLAlchemy still remembers in memory.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import ChatMessage, ChatMessageSource, ChatSession, Report
from tests.factories import make_clause, make_contract, make_document, make_reminder, make_risk, make_user


def count(db: Session, table: str, where: str = "1", **params) -> int:
    return db.execute(text(f"SELECT COUNT(*) FROM {table} WHERE {where}"), params).scalar()


def test_deleting_a_contract_removes_everything_inside_it(db: Session):
    user = make_user(db)
    contract = make_contract(db, user)
    doc = make_document(db, contract, pages=3)
    clause = make_clause(db, contract, doc)
    make_risk(db, contract, clause)
    make_reminder(db, user, contract)
    cid, did = contract.id, doc.id

    db.execute(text("DELETE FROM contracts WHERE id = :id"), {"id": cid})

    assert count(db, "documents", "contract_id = :c", c=cid) == 0
    assert count(db, "document_pages", "document_id = :d", d=did) == 0  # two levels down
    assert count(db, "clauses", "contract_id = :c", c=cid) == 0
    assert count(db, "risk_assessments", "contract_id = :c", c=cid) == 0
    assert count(db, "reminders", "contract_id = :c", c=cid) == 0
    assert count(db, "users", "id = :u", u=user.id) == 1  # the owner is untouched


def test_reports_and_chat_citations_survive_a_deleted_contract(db: Session):
    """History is kept: the link becomes NULL, but the snapshot / citation text remains."""
    user = make_user(db)
    contract = make_contract(db, user, title="Office Lease")
    doc = make_document(db, contract)
    report = Report(user_id=user.id, contract_id=contract.id, kind="contract", title="Lease report", content={"risks": 3})
    session = ChatSession(user_id=user.id, title="Lease questions")
    db.add_all([report, session])
    db.flush()
    message = ChatMessage(session_id=session.id, role="assistant", content="Notice is 14 days [1].")
    db.add(message)
    db.flush()
    source = ChatMessageSource(
        message_id=message.id, contract_id=contract.id, document_id=doc.id, citation_index=1,
        contract_title="Office Lease", file_name="lease.pdf", page_number=4, snippet="fourteen (14) days",
    )
    db.add(source)
    db.flush()

    db.execute(text("DELETE FROM contracts WHERE id = :id"), {"id": contract.id})

    rep = db.execute(text("SELECT contract_id, title, content FROM reports WHERE id = :id"), {"id": report.id}).one()
    assert rep.contract_id is None and rep.title == "Lease report"
    src = db.execute(text("SELECT contract_id, document_id, contract_title, page_number, snippet "
                          "FROM chat_message_sources WHERE id = :id"), {"id": source.id}).one()
    assert (src.contract_id, src.document_id) == (None, None)
    assert (src.contract_title, src.page_number, src.snippet) == ("Office Lease", 4, "fourteen (14) days")


def test_deleting_a_clause_keeps_its_risk(db: Session):
    """The user's review of a risk shouldn't vanish if the clause is re-extracted."""
    contract = make_contract(db, make_user(db))
    clause = make_clause(db, contract)
    risk = make_risk(db, contract, clause, review_status="reviewed")

    db.execute(text("DELETE FROM clauses WHERE id = :id"), {"id": clause.id})

    row = db.execute(text("SELECT clause_id, review_status FROM risk_assessments WHERE id = :id"), {"id": risk.id}).one()
    assert row.clause_id is None and row.review_status == "reviewed"


def test_deleting_a_user_removes_all_their_data_and_nobody_elses(db: Session):
    """Account deletion (privacy requirement): everything owned goes; other users are unaffected."""
    alice, bob = make_user(db), make_user(db)
    for owner in (alice, bob):
        c = make_contract(db, owner)
        make_document(db, c)
        make_reminder(db, owner, c)
        make_reminder(db, owner)  # custom reminder without a contract
        db.add(ChatSession(user_id=owner.id, title="Chat"))
    db.flush()

    db.execute(text("DELETE FROM users WHERE id = :id"), {"id": alice.id})

    for table in ("contracts", "reminders", "chat_sessions"):
        assert count(db, table, "user_id = :u", u=alice.id) == 0, table
    assert count(db, "contracts", "user_id = :u", u=bob.id) == 1
    assert count(db, "reminders", "user_id = :u", u=bob.id) == 2
