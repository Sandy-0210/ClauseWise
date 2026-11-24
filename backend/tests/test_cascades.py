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


# ---------- step 8.3: account deletion reaches EVERY table ----------


def _owned_rows(db: Session, user_id: int) -> dict[str, set[tuple]]:
    """Primary keys of every row that hangs off this user through ON DELETE CASCADE (worked out from the models,
    so a table added later is checked too)."""
    from sqlalchemy import bindparam

    from app.models import Base

    owned: dict[str, set[tuple]] = {"users": {(user_id,)}}
    changed = True
    while changed:
        changed = False
        for table in Base.metadata.sorted_tables:
            pk = [c.name for c in table.primary_key.columns]
            for fk in table.foreign_keys:
                ref = fk.column.table.name
                if fk.ondelete != "CASCADE" or not owned.get(ref):
                    continue
                ids = [key[0] for key in owned[ref]]  # every referenced table has a single `id` key
                rows = db.execute(text(f"SELECT {', '.join(pk)} FROM {table.name} WHERE {fk.parent.name} IN :ids")
                                  .bindparams(bindparam("ids", expanding=True)), {"ids": ids}).all()
                new = {tuple(r) for r in rows} - owned.get(table.name, set())
                if new:
                    owned.setdefault(table.name, set()).update(new)
                    changed = True
    return owned


def test_deleting_an_account_removes_its_rows_in_every_table_and_nobody_elses(db: Session, tmp_path, monkeypatch):
    import json
    from datetime import datetime, timedelta

    from app.core import storage
    from app.models import Base, DocumentChunk, LoginAttempt, NotificationRead, PasswordResetToken, RefreshToken, User, UserSettings
    from app.models.chat import chat_session_contracts
    from app.schemas.account import AccountDeletion
    from app.services.account import delete_account
    from scripts.seed import DATA_FILE, seed

    monkeypatch.setattr(storage, "upload_root", lambda: tmp_path)
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    db.execute(text("DELETE FROM users WHERE email = :e"), {"e": data["user"]["email"]})
    seed(db, data, "a-test-only-password")  # the full demo workspace: contracts, documents, analysis, chats, reports…
    demo = db.query(User).filter_by(email=data["user"]["email"]).one()

    # The demo has no rows in a few tables: add one to each, for the demo AND for a second user who must keep theirs.
    other = make_user(db)
    soon = datetime.now() + timedelta(days=1)
    for i, user in enumerate((demo, other)):
        contract = make_contract(db, user)
        document = make_document(db, contract)
        session = ChatSession(user_id=user.id, title="Chat")
        db.add(session)
        db.flush()
        db.execute(chat_session_contracts.insert().values(session_id=session.id, contract_id=contract.id))
        db.add_all([
            DocumentChunk(document_id=document.id, chunk_index=0, page_start=1, page_end=1, content="Rent.", token_count=2,
                          vector_id=f"v-{i}-{user.id}"),
            RefreshToken(user_id=user.id, token_hash=f"{i}" * 64, expires_at=soon),
            PasswordResetToken(user_id=user.id, token_hash=f"{i + 2}" * 64, expires_at=soon),
            NotificationRead(user_id=user.id, notification_key="rem-1-2026-11-20"),
            LoginAttempt(email=user.email, success=False),
            ChatMessage(session_id=session.id, role="user", content="Rent?"),
        ])
        db.merge(UserSettings(user_id=user.id))
        make_reminder(db, user)
    db.flush()

    owned = _owned_rows(db, demo.id)
    cascading = {t.name for t in Base.metadata.sorted_tables
                 if any(fk.ondelete == "CASCADE" for fk in t.foreign_keys)} | {"users"}
    assert cascading - owned.keys() == set(), "the demo account must have rows in every table that cascades"
    before = {t.name: count(db, t.name) for t in Base.metadata.sorted_tables}
    others_before = _owned_rows(db, other.id)

    delete_account(db, demo, AccountDeletion(confirm_email=demo.email, password="a-test-only-password"))

    for table in Base.metadata.sorted_tables:
        expected = before[table.name] - len(owned.get(table.name, ()))
        if table.name == "login_attempts":  # no foreign key on purpose (see the model); deleted by email
            expected = before[table.name] - 1
        assert count(db, table.name) == expected, table.name
    assert _owned_rows(db, other.id) == others_before  # the other user's rows are all still there
    assert count(db, "login_attempts", "email = :e", e=other.email) == 1
