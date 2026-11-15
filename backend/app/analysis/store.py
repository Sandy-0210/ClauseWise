"""
Step 6.5 — save an analysis into the database, and create the automatic reminders.

What is replaced and what is kept when a document is (re)analysed:
- clauses and extracted facts of THIS document: replaced;
- the contract's payments and risks (they belong to the contract, from its latest document): replaced,
  but a risk the user already reviewed keeps its review status when the same risk comes back;
- the contract's own fields (dates, notice, value, law, auto-renewal): only FILLED IN where empty —
  what the user entered or corrected is never overwritten; summary and risk score are always refreshed;
- reminders: the contract's PENDING automatic ones are replaced; the user's own reminders and anything
  completed are left alone. No reminder is created for a date that has already passed.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.analysis.summary import rupees
from app.analysis.types import AnalysisResult, PaymentResult
from app.core.dates import today
from app.models import Clause, Contract, Document, ExtractedEntity, PaymentObligation, Reminder, RiskAssessment
from app.models.enums import PaymentFrequency, Priority, ReminderSource, ReminderStatus, ReminderType, RiskReviewStatus
from app.services.activity import log_activity

DUE_DAY = re.compile(r"(\d{1,2})(?:st|nd|rd|th)\b[^.]{0,20}?(?:day\s+)?of (?:each|every|the) (?:calendar |english )?month", re.I)


def next_due(payment: PaymentResult, start: date | None, end: date | None, on: date) -> date | None:
    """The next date a MONTHLY payment is due ("on or before the 5th day of each month"), within the contract's dates."""
    if payment.frequency != PaymentFrequency.MONTHLY or not payment.due_rule or not (m := DUE_DAY.search(payment.due_rule)):
        return None
    day_of_month = int(m.group(1))
    first = max(on, start) if start else on
    year, month = first.year, first.month
    for _ in range(2):  # this month or next
        candidate = date(year, month, min(day_of_month, calendar.monthrange(year, month)[1]))
        if candidate >= first:
            return candidate if not end or candidate <= end else None
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return None


def save_analysis(db: Session, document: Document, result: AnalysisResult) -> dict:
    """Write everything in the current transaction (the caller commits). → counts, for the log."""
    contract: Contract = document.contract
    now = today()

    db.execute(delete(Clause).where(Clause.document_id == document.id))
    db.execute(delete(ExtractedEntity).where(ExtractedEntity.document_id == document.id))
    clause_rows = {c.title: Clause(contract_id=contract.id, document_id=document.id, clause_type=c.clause_type, title=c.title.title()[:255],
                                   original_text=c.text, plain_english=c.plain_english,
                                   plain_english_source="ai" if c.plain_english else None, page_number=c.page_start,
                                   confidence=round(c.confidence, 2), importance=c.importance) for c in result.clauses}
    db.add_all(clause_rows.values())
    db.add_all(ExtractedEntity(contract_id=contract.id, document_id=document.id, entity_type=f.entity_type, label=f.label[:120],
                               raw_value=f.raw_value, normalized_value=(f.normalized_value or "")[:255] or None, page_number=f.page,
                               confidence=round(f.confidence, 2)) for f in result.facts)
    db.flush()  # clause ids, for the risks

    reviewed = {r.title: r.review_status for r in db.scalars(select(RiskAssessment).where(RiskAssessment.contract_id == contract.id))
                if r.review_status != RiskReviewStatus.OPEN}
    db.execute(delete(RiskAssessment).where(RiskAssessment.contract_id == contract.id))
    db.add_all(RiskAssessment(contract_id=contract.id, clause_id=clause_rows[r.clause_title].id if r.clause_title in clause_rows else None,
                              title=r.title[:255], category=r.category, severity=r.severity, explanation=r.explanation,
                              recommendation=r.recommendation, page_number=r.page,
                              review_status=reviewed.get(r.title[:255], RiskReviewStatus.OPEN)) for r in result.risks)

    c = result.contract
    db.execute(delete(PaymentObligation).where(PaymentObligation.contract_id == contract.id))
    payments = [PaymentObligation(contract_id=contract.id, description=p.description[:255], amount=p.amount, currency=p.currency,
                                  frequency=p.frequency, due_rule=(p.due_rule or "")[:255] or None, page_number=p.page,
                                  next_due_date=next_due(p, c.effective_date, c.expiry_date, now)) for p in result.payments]
    db.add_all(payments)

    # The contract's own fields: fill what's empty, never overwrite the user's values.
    for field in ("effective_date", "expiry_date", "auto_renewal", "notice_period_days", "contract_value", "governing_law"):
        if getattr(contract, field) is None and getattr(c, field) is not None:
            setattr(contract, field, getattr(c, field))
    if contract.expiry_date and contract.effective_date and contract.expiry_date < contract.effective_date:
        contract.expiry_date = None  # never break the "expiry after effective" rule with a misread date
    contract.executive_summary, contract.detailed_summary = result.executive_summary, result.detailed_summary or None
    contract.risk_score, contract.risk_level = result.risk_score, result.risk_level

    reminders = refresh_reminders(db, contract, result, payments, now)
    log_activity(db, contract.user_id, "analyzed",
                 f"Analysed {contract.title}: {len(result.clauses)} clauses, {len(result.risks)} risk(s)", contract_id=contract.id)
    return {"clauses": len(result.clauses), "facts": len(result.facts), "payments": len(payments), "risks": len(result.risks),
            "reminders": reminders}


def clear_contract_analysis(db: Session, contract: Contract) -> None:
    """Remove what the contract-level analysis wrote (risks, payments, summary, score, pending automatic reminders),
    for when the document it came from is deleted and no other version can replace it (found live in 6.8)."""
    db.execute(delete(RiskAssessment).where(RiskAssessment.contract_id == contract.id))
    db.execute(delete(PaymentObligation).where(PaymentObligation.contract_id == contract.id))
    db.execute(delete(Reminder).where(Reminder.contract_id == contract.id, Reminder.source == ReminderSource.AUTO,
                                      Reminder.status.in_([ReminderStatus.PENDING, ReminderStatus.SNOOZED])))
    contract.executive_summary = contract.detailed_summary = None
    contract.risk_score = contract.risk_level = None


def refresh_reminders(db: Session, contract: Contract, result: AnalysisResult, payments: list[PaymentObligation], now: date) -> int:
    db.execute(delete(Reminder).where(Reminder.contract_id == contract.id, Reminder.source == ReminderSource.AUTO,
                                      Reminder.status.in_([ReminderStatus.PENDING, ReminderStatus.SNOOZED])))
    new: list[Reminder] = []

    def remind(kind: ReminderType, title: str, due: date | None, days_before: int, priority: Priority, description: str) -> None:
        if due and due >= now:
            new.append(Reminder(user_id=contract.user_id, contract_id=contract.id, title=title[:200], description=description,
                                reminder_type=kind, due_date=due, remind_days_before=days_before, priority=priority,
                                source=ReminderSource.AUTO))

    end = contract.expiry_date
    if end:
        remind(ReminderType.EXPIRY, f"{contract.title} ends", end, 30, Priority.MEDIUM,
               f"The contract ends on {end.day} {end.strftime('%B %Y')}. Decide whether to renew, renegotiate or leave.")
    notice = result.contract.renewal_notice_days
    if end and contract.auto_renewal and notice:
        deadline = end - timedelta(days=notice)
        remind(ReminderType.RENEWAL_NOTICE, f"Last day to stop the renewal: {contract.title}", deadline, 14, Priority.HIGH,
               f"It renews automatically unless you give {notice} days' notice before {end.day} {end.strftime('%B %Y')}.")
    for p in payments:
        if p.next_due_date:
            remind(ReminderType.PAYMENT, f"Pay {p.description}: {rupees(p.amount)}", p.next_due_date, 3, Priority.MEDIUM,
                   f"Due {p.due_rule}." if p.due_rule else "Payment due.")
    db.add_all(new)
    return len(new)
