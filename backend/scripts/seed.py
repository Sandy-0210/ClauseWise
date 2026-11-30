"""
Fills the database with the demo workspace — the same data the Phase 1 frontend shows.

Run from the backend folder:
    .venv/bin/python -m scripts.seed            # seed (refuses if the demo user already exists)
    .venv/bin/python -m scripts.seed --reset    # delete the demo user's data and seed again
    .venv/bin/python -m scripts.seed --test     # same, but in clausewise_test

Data comes from seed/sample_data.json (first exported from the Phase 1 frontend mocks; since step 7.8 the mocks are
gone and this file is the one source of the demo data — edit it directly). Every date is shifted by (today − export day),
so "expires in 12 days" is still true whenever you run it.

Safety:
- The demo password is read from SEED_DEMO_PASSWORD in backend/.env. If it isn't set, a random
  one is generated and appended to .env. It is never printed and never committed.
- Only a bcrypt HASH of the password is stored in the database.
- Everything is inserted in ONE transaction: if anything fails, nothing is saved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import ENV_FILE, get_settings
from app.core.dates import today
from app.core.security import hash_password
from app.models import (
    ActivityLog,
    ChatMessage,
    ChatMessageSource,
    ChatSession,
    Clause,
    Contract,
    Document,
    DocumentPage,
    ExtractedEntity,
    LoginAttempt,
    PaymentObligation,
    ProcessingJob,
    Reminder,
    Report,
    RiskAssessment,
    User,
    UserSettings,
)
from app.models.enums import DocumentStatus, JobStage, JobStatus

DATA_FILE = Path(__file__).resolve().parents[1] / "seed" / "sample_data.json"


# ---------- dates ----------

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T")


class DateShifter:
    """Moves exported dates forward by the days passed since the export."""

    def __init__(self, exported_on: str):
        self.delta = today() - date.fromisoformat(exported_on)

    def day(self, value: str | None) -> date | None:
        return None if value is None else date.fromisoformat(value) + self.delta

    def moment(self, value: str | None) -> datetime | None:
        """ISO text → naive UTC datetime (the database stores UTC). A plain date becomes 09:00 UTC."""
        if value is None:
            return None
        if DATE_RE.match(value):
            return datetime.combine(self.day(value), datetime.min.time()) + timedelta(hours=9)
        moment = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
        return (moment + self.delta).replace(tzinfo=None)

    def deep(self, obj: Any) -> Any:
        """Shift every date found inside a JSON snapshot (used for report content)."""
        if isinstance(obj, dict):
            return {k: self.deep(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.deep(v) for v in obj]
        if isinstance(obj, str) and DATE_RE.match(obj):
            return self.day(obj).isoformat()
        if isinstance(obj, str) and DATETIME_RE.match(obj):
            return self.moment(obj).isoformat() + "Z"
        return obj


# ---------- password ----------


def demo_password() -> str:
    configured = get_settings().seed_demo_password
    if configured and configured.get_secret_value():
        return configured.get_secret_value()
    generated = secrets.token_urlsafe(12)  # 16 random characters
    with ENV_FILE.open("a", encoding="utf-8") as env:
        env.write(f"\n# Added by scripts/seed.py — password of the demo account\nSEED_DEMO_PASSWORD={generated}\n")
    print(f"  A demo password was generated and saved as SEED_DEMO_PASSWORD in {ENV_FILE} (not printed).")
    return generated


# ---------- seeding ----------


def money(value: float | int | None) -> Decimal | None:
    return None if value is None else Decimal(str(value)).quantize(Decimal("0.01"))


def score(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(min(max(value, 0), 1))).quantize(Decimal("0.001"))


def seed(db: Session, data: dict[str, Any], password: str) -> dict[str, int]:
    shift = DateShifter(data["exportedOn"])
    u = data["user"]

    user = User(email=u["email"].lower(), password_hash=hash_password(password), full_name=u["fullName"], organization=u["organization"])
    db.add(user)
    db.flush()  # sends the INSERT now, so user.id is known

    s = data["settings"]
    db.add(UserSettings(
        user_id=user.id,
        email_reminders=s["notifications"]["emailReminders"],
        remind_days_before=s["notifications"]["remindDaysBefore"],
        weekly_digest=s["notifications"]["weeklyDigest"],
        in_app_alerts=s["notifications"]["inAppAlerts"],
        explanation_style=s["ai"]["explanationStyle"],
        answer_length=s["ai"]["answerLength"],
        default_scope=s["ai"]["defaultScope"],
    ))

    # Old (frontend) id → new database id, for rows that other rows point to.
    document_ids: dict[int, int] = {}
    for c in data["contracts"]:
        a = c["analysis"]
        contract = Contract(
            id=c["id"],  # keep 101, 102… so links like /contracts/101 mean the same contract as in Phase 1
            user_id=user.id,
            title=c["title"],
            contract_type=c["contractType"],
            status=c["status"],
            counterparty=c["counterparty"],
            effective_date=shift.day(c["effectiveDate"]),
            expiry_date=shift.day(c["expiryDate"]),
            auto_renewal=c["autoRenewal"],
            notice_period_days=c["noticePeriodDays"],
            contract_value=money(c["contractValue"]),
            currency=c["currency"],
            governing_law=a["governingLaw"],
            executive_summary=a["executiveSummary"],
            detailed_summary=a["detailedSummary"],
            risk_score=c["riskScore"],
            risk_level=c["riskLevel"],
            is_favorite=c["isFavorite"],
            created_at=shift.moment(c["createdAt"]),
        )
        db.add(contract)
        db.flush()

        first_doc_id: int | None = None
        for d in a["documents"]:
            full_text = "\n".join(p["text"] for p in d["pages"])
            done = d["status"] == DocumentStatus.COMPLETED
            uploaded = shift.moment(d["uploadedAt"])
            doc = Document(
                contract_id=contract.id,
                original_filename=d["originalFilename"],
                stored_filename=f"{uuid.uuid4().hex}.pdf",  # random name on disk; never the user's file name
                file_size_bytes=d["fileSizeBytes"],
                # Real uploads hash the PDF bytes; seed documents have no PDF, so hash their text.
                sha256_hash=hashlib.sha256(full_text.encode()).hexdigest(),
                page_count=d["pageCount"],
                is_scanned=d["isScanned"],
                status=d["status"],
                uploaded_at=uploaded,
                processed_at=uploaded + timedelta(minutes=2) if done else None,
            )
            db.add(doc)
            db.flush()
            document_ids[d["id"]] = doc.id
            first_doc_id = first_doc_id or doc.id
            db.add_all(
                DocumentPage(
                    document_id=doc.id,
                    page_number=p["pageNumber"],
                    text=p["text"],
                    ocr_used=d["isScanned"],
                    char_count=len(p["text"]),
                )
                for p in d["pages"]
            )
            # Only a FINISHED demo document gets a (completed) job. Found in 6.7: an unfinished one used to get a "running" job
            # with no heartbeat; the real worker's stale-job recovery took it as abandoned, re-ran it, found no PDF (seed
            # documents have none) and marked the demo document failed. Its stage now comes from the document itself.
            if done:
                db.add(ProcessingJob(
                    document_id=doc.id,
                    stage=JobStage.ANALYZING,
                    status=JobStatus.COMPLETED,
                    progress=100,
                    started_at=uploaded,
                    finished_at=uploaded + timedelta(minutes=2),
                ))

        db.add_all(
            ExtractedEntity(
                contract_id=contract.id,
                document_id=first_doc_id,
                entity_type=e["entityType"],
                label=e["label"],
                raw_value=e["rawValue"],
                normalized_value=shift.day(e["normalizedValue"]).isoformat()
                if e["normalizedValue"] and DATE_RE.match(e["normalizedValue"])
                else e["normalizedValue"],
                page_number=e["pageNumber"],
                confidence=score(e["confidence"]),
                user_verified=e["userVerified"],
            )
            for e in a["entities"]
        )

        clause_ids: dict[int, int] = {}
        for cl in a["clauses"]:
            clause = Clause(
                contract_id=contract.id,
                document_id=first_doc_id,
                clause_type=cl["clauseType"],
                title=cl["title"],
                original_text=cl["originalText"],
                plain_english=cl["plainEnglish"],
                # Step 8.3: the demo explanations stand for the AI analysis, so they carry its label (they had none).
                plain_english_source="ai" if cl["plainEnglish"] else None,
                page_number=cl["pageNumber"],
                confidence=score(cl["confidence"]),
                importance=cl["importance"],
            )
            db.add(clause)
            db.flush()
            clause_ids[cl["id"]] = clause.id

        db.add_all(
            RiskAssessment(
                contract_id=contract.id,
                clause_id=clause_ids.get(r["clauseId"]),
                title=r["title"],
                category=r["category"],
                severity=r["severity"],
                explanation=r["explanation"],
                recommendation=r["recommendation"],
                page_number=r["pageNumber"],
                review_status=r["reviewStatus"],
            )
            for r in a["risks"]
        )
        db.add_all(
            PaymentObligation(
                contract_id=contract.id,
                description=p["description"],
                amount=money(p["amount"]),
                currency=p["currency"],
                frequency=p["frequency"],
                next_due_date=shift.day(p["nextDueDate"]),
                due_rule=p["dueRule"],
                page_number=p["pageNumber"],
            )
            for p in a["payments"]
        )

    for r in data["reminders"]:
        due = shift.day(r["dueDate"])
        db.add(Reminder(
            user_id=user.id,
            contract_id=r["contractId"],
            title=r["title"],
            reminder_type=r["reminderType"],
            due_date=due,
            remind_days_before=s["notifications"]["remindDaysBefore"],
            priority=r["priority"],
            status=r["status"],
            source=r["source"],
            completed_at=datetime.combine(due, datetime.min.time()) + timedelta(hours=9) if r["status"] == "completed" else None,
        ))

    db.add_all(
        ActivityLog(
            user_id=user.id,
            action=act["action"],
            entity_type="contract" if act["contractId"] else None,
            entity_id=act["contractId"],
            message=act["message"],
            created_at=shift.moment(act["createdAt"]),
        )
        for act in data["activity"]
    )

    for ch in data["chatSessions"]:
        session = ChatSession(
            user_id=user.id,
            title=ch["title"],
            scope=ch["scope"],
            created_at=shift.moment(ch["createdAt"]),
            updated_at=shift.moment(ch["updatedAt"]),
        )
        if ch["scope"] == "selected":
            session.contracts = list(db.scalars(select(Contract).where(Contract.id.in_(ch["contractIds"]))))
        db.add(session)
        db.flush()
        for m in ch["messages"]:
            message = ChatMessage(
                session_id=session.id,
                role=m["role"],
                content=m["content"],
                grounded=m["grounded"],
                stopped=bool(m.get("stopped")),
                feedback=m.get("feedback"),
                created_at=shift.moment(m["createdAt"]),
            )
            db.add(message)
            db.flush()
            db.add_all(
                ChatMessageSource(
                    message_id=message.id,
                    document_id=document_ids.get(src["documentId"]),
                    contract_id=src["contractId"],
                    citation_index=src["index"],
                    contract_title=src["contractTitle"],
                    file_name=src["fileName"],
                    page_number=src["pageNumber"],
                    snippet=src["snippet"],
                    relevance_score=score(src["score"]),
                )
                for src in m["sources"]
            )

    db.add_all(
        Report(
            user_id=user.id,
            contract_id=rep["contractId"],
            kind=rep["kind"],
            title=rep["title"],
            content=shift.deep(rep["content"]),
            generated_at=shift.moment(rep["generatedAt"]),
        )
        for rep in data["reports"]
    )

    db.flush()
    return {
        model.__tablename__: db.scalar(select(func.count()).select_from(model)) or 0
        for model in (Contract, Document, DocumentPage, ExtractedEntity, Clause, RiskAssessment, PaymentObligation,
                      Reminder, ActivityLog, ChatSession, ChatMessage, ChatMessageSource, Report)
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the ClauseWise demo workspace.")
    parser.add_argument("--reset", action="store_true", help="delete the demo user's data first")
    parser.add_argument("--test", action="store_true", help="use clausewise_test instead of clausewise")
    parser.add_argument("--no-index", action="store_true", help="skip building chunks and vectors (scripts.reindex) afterwards")
    args = parser.parse_args()

    from app.db.session import make_engine  # imported here so --help works without a database

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    email = data["user"]["email"].lower()
    engine = make_engine(test=args.test)
    target = engine.url.database

    with Session(engine) as db, db.begin():  # one transaction: all or nothing
        existing = db.scalar(select(User).where(User.email == email))
        if existing and not args.reset:
            print(f"✗ {target} already has the demo user ({email}). Run with --reset to start over.")
            return 1
        if existing:
            # ON DELETE CASCADE removes the contracts, documents, reminders, chats… in one statement.
            db.execute(delete(User).where(User.id == existing.id))
            db.execute(delete(LoginAttempt).where(LoginAttempt.email == email))
            print(f"  Removed the existing demo user and all their data from {target}.")

        taken = db.scalars(select(Contract.id).where(Contract.id.in_([c["id"] for c in data["contracts"]]))).all()
        if taken:
            print(f"✗ Contract ids {sorted(taken)} already belong to another user in {target}; not seeding.")
            return 1

        counts = seed(db, data, demo_password())

    shift = DateShifter(data["exportedOn"]).delta.days
    print(f"✓ Seeded {target} with the demo workspace for {email} (dates shifted by {shift} days)")
    for table, n in counts.items():
        print(f"  {table:<22} {n}")

    if not args.no_index:  # the demo documents have page text; give them chunks and vectors for the assistant
        from scripts.reindex import describe, reindex

        with Session(engine) as db:
            print("  " + describe(reindex(db), check=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
