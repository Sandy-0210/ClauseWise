"""Small helpers that create valid rows, so each test only spells out what it cares about."""

import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.models import Base, Clause, Contract, Document, DocumentPage, Reminder, RiskAssessment, User


def make_user(db: Session, **overrides: Any) -> User:
    values: dict[str, Any] = dict(
        email=f"test-{uuid.uuid4().hex[:8]}@example.com",
        password_hash="not-a-real-hash",
        full_name="Test User",
    )
    values.update(overrides)  # overrides REPLACE defaults (passing both raised "multiple values for 'email'")
    user = User(**values)
    db.add(user)
    db.flush()
    return user


def make_contract(db: Session, user: User, **overrides: Any) -> Contract:
    values: dict[str, Any] = dict(
        user_id=user.id,
        title="Test Contract",
        contract_type="service",
        status="active",
        effective_date=date.today() - timedelta(days=30),
        expiry_date=date.today() + timedelta(days=300),
    )
    values.update(overrides)
    contract = Contract(**values)
    db.add(contract)
    db.flush()
    return contract


def make_document(db: Session, contract: Contract, pages: int = 2) -> Document:
    doc = Document(
        contract_id=contract.id,
        original_filename="test.pdf",
        stored_filename=f"{uuid.uuid4().hex}.pdf",
        file_size_bytes=12_345,
        sha256_hash=uuid.uuid4().hex * 2,
        page_count=pages,
        status="completed",
    )
    db.add(doc)
    db.flush()
    db.add_all(DocumentPage(document_id=doc.id, page_number=n, text=f"Page {n} text") for n in range(1, pages + 1))
    db.flush()
    return doc


def make_clause(db: Session, contract: Contract, document: Document | None = None) -> Clause:
    clause = Clause(
        contract_id=contract.id,
        document_id=document.id if document else None,
        clause_type="termination",
        title="Termination",
        original_text="Either party may terminate…",
        page_number=1,
    )
    db.add(clause)
    db.flush()
    return clause


def make_risk(db: Session, contract: Contract, clause: Clause | None = None, **overrides: Any) -> RiskAssessment:
    values: dict[str, Any] = dict(
        contract_id=contract.id,
        clause_id=clause.id if clause else None,
        title="Short notice period",
        category="termination",
        severity="high",
        explanation="Only 7 days' notice.",
        page_number=1,
    )
    values.update(overrides)
    risk = RiskAssessment(**values)
    db.add(risk)
    db.flush()
    return risk


def make_reminder(db: Session, user: User, contract: Contract | None = None, **overrides: Any) -> Reminder:
    values: dict[str, Any] = dict(
        user_id=user.id,
        contract_id=contract.id if contract else None,
        title="Renewal notice",
        reminder_type="renewal_notice",
        due_date=date.today() + timedelta(days=3),
    )
    values.update(overrides)
    reminder = Reminder(**values)
    db.add(reminder)
    db.flush()
    return reminder


def auth(user: User, session_id: int | None = None) -> dict[str, str]:
    """Headers for a signed-in request, without going through /auth/login (tested separately)."""
    from app.core.security import create_access_token

    return {"Authorization": f"Bearer {create_access_token(user.id, session_id=session_id)[0]}"}


def owned_rows(db: Session, user_id: int) -> dict[str, set[tuple]]:
    """Primary keys of every row that hangs off this user through ON DELETE CASCADE (worked out from the models,
    so a table added later is checked too)."""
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
