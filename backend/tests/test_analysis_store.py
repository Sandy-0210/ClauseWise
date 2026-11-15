"""Step 6.5 — summaries, saving the analysis from the worker, and automatic reminders."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import store
from app.analysis.pipeline import analyze
from app.analysis.store import next_due
from app.analysis.summary import (
    clauses_to_explain,
    explain,
    explanation_problem,
    llm_summary,
    numbers_supported,
    rupees,
    template_summary,
    tidy_bullets,
)
from app.analysis.types import ClauseResult, PaymentResult
from app.core import storage
from app.models import (
    ActivityLog,
    Clause,
    Contract,
    Document,
    ExtractedEntity,
    PaymentObligation,
    ProcessingJob,
    Reminder,
    RiskAssessment,
    User,
)
from app.models.enums import ClauseType, ContractStatus, PaymentFrequency, Priority, ReminderSource, ReminderType, RiskReviewStatus
from app.processing.clean import clean_pages
from app.processing.extract import extract_pdf
from app.rag.llm import FakeLLM
from app.workers import processor
from tests.api.test_processing import run_worker_until_idle, upload_sample
from tests.factories import auth, make_reminder, make_user

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


@pytest.fixture(autouse=True)
def upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "uploads"
    folder.mkdir()
    monkeypatch.setattr(storage, "upload_root", lambda: folder)
    return folder


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> date:
    day = date(2026, 11, 14)
    monkeypatch.setattr(store, "today", lambda: day)
    return day


@pytest.fixture
def owner(db: Session) -> User:
    return make_user(db)


def processed(client: TestClient, db: Session, user: User, name: str) -> Contract:
    body = upload_sample(client, user, f"{name}.pdf")
    run_worker_until_idle(db)
    return db.get(Contract, body["contract_id"])


def rows(db: Session, model, contract: Contract):
    return db.scalars(select(model).where(model.contract_id == contract.id)).all()


# ---------- the worker saves the analysis ----------


def test_rental_upload_is_analysed_and_saved(client: TestClient, db: Session, owner: User):
    contract = processed(client, db, owner, "rental-agreement")
    clauses = rows(db, Clause, contract)
    assert len(clauses) == 12 and {c.clause_type for c in clauses} >= {ClauseType.PAYMENT, ClauseType.TERMINATION, ClauseType.RENEWAL}
    lock_in = next(c for c in clauses if c.title == "Lock-In Period")
    assert lock_in.original_text.startswith("Neither party may terminate") and lock_in.page_number == 1
    facts = {(f.entity_type.value, f.normalized_value) for f in rows(db, ExtractedEntity, contract)}
    assert ("security_deposit", "150000") in facts and ("expiry_date", "2027-01-31") in facts
    rent = next(p for p in rows(db, PaymentObligation, contract) if p.amount == Decimal(27000))
    assert rent.frequency == PaymentFrequency.MONTHLY and rent.next_due_date == date(2026, 12, 5)  # the 5th after "today"
    risks = rows(db, RiskAssessment, contract)
    assert {r.title for r in risks} == {"Late fee of Rs. 500 for every day", "Lock-in of 6 months", "Fixed exit charge of Rs. 15,000",
                                        "Price can go up by 10%"}
    assert all(r.clause_id is not None and r.review_status == RiskReviewStatus.OPEN for r in risks)
    # the contract's own fields, filled from the text
    assert (contract.effective_date, contract.expiry_date, contract.notice_period_days) == (date(2026, 3, 1), date(2027, 1, 31), 60)
    assert (contract.auto_renewal, contract.governing_law, contract.risk_score, contract.risk_level.value) == (False, "India", 62, "high")
    assert contract.executive_summary.startswith("Rental agreement between Ramesh Iyer and Priya Sharma")  # the template (fake LLM)
    assert contract.status == ContractStatus.ACTIVE
    job = db.scalar(select(ProcessingJob).join(Document).where(Document.contract_id == contract.id))
    assert (job.stage.value, job.status.value, job.error_message) == ("analyzing", "completed", None)
    assert db.scalar(select(ActivityLog.message).where(ActivityLog.action == "analyzed", ActivityLog.user_id == owner.id)).startswith(
        "Analysed Rental agreement: 12 clauses, 4 risk(s)")


def test_automatic_reminders(client: TestClient, db: Session, owner: User):
    rental = processed(client, db, owner, "rental-agreement")
    kinds = {(r.reminder_type, r.due_date) for r in rows(db, Reminder, rental)}
    # no renewal reminder: it doesn't renew automatically
    assert kinds == {(ReminderType.EXPIRY, date(2027, 1, 31)), (ReminderType.PAYMENT, date(2026, 12, 5))}
    service = processed(client, db, owner, "service-agreement-mixed")
    renewal = next(r for r in rows(db, Reminder, service) if r.reminder_type == ReminderType.RENEWAL_NOTICE)
    assert renewal.due_date == date(2027, 9, 1) and renewal.priority == Priority.HIGH  # 31 Oct 2027 − 60 days
    assert "60 days' notice" in renewal.description and all(r.source == ReminderSource.AUTO for r in rows(db, Reminder, service))
    payment = next(r for r in rows(db, Reminder, service) if r.reminder_type == ReminderType.PAYMENT)
    assert payment.due_date == date(2026, 12, 1) and payment.title == "Pay monthly instalments (fees): Rs. 20,000"


def test_reanalysis_keeps_what_the_user_did(client: TestClient, db: Session, owner: User):
    contract = processed(client, db, owner, "rental-agreement")
    risk = next(r for r in rows(db, RiskAssessment, contract) if r.title.startswith("Lock-in"))
    risk.review_status = RiskReviewStatus.ACCEPTED
    contract.governing_law = "India (checked)"  # the user corrected a field
    mine = make_reminder(db, owner, contract, title="Call the landlord", due_date=date(2027, 1, 10))
    db.commit()
    document = db.scalar(select(Document).where(Document.contract_id == contract.id))
    document.status = "failed"
    db.commit()
    assert client.post(f"/api/v1/documents/{document.id}/reprocess", headers=auth(owner)).status_code == 202
    run_worker_until_idle(db)
    db.expire_all()
    assert next(r for r in rows(db, RiskAssessment, contract) if r.title.startswith("Lock-in")).review_status == RiskReviewStatus.ACCEPTED
    assert db.get(Contract, contract.id).governing_law == "India (checked)"
    reminders = rows(db, Reminder, contract)
    assert db.get(Reminder, mine.id) is not None
    assert len([r for r in reminders if r.source == ReminderSource.AUTO]) == 2  # replaced, not doubled
    assert len(rows(db, Clause, contract)) == 12 and len(rows(db, RiskAssessment, contract)) == 4


def test_a_failed_analysis_still_completes_the_document(client: TestClient, db: Session, owner: User, monkeypatch: pytest.MonkeyPatch):
    def broken(*args, **kwargs):
        raise RuntimeError("bug in the analysis")

    monkeypatch.setattr(processor, "analyze", broken)
    contract = processed(client, db, owner, "nda")
    document = db.scalar(select(Document).where(Document.contract_id == contract.id))
    job = db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == document.id))
    assert document.status.value == "completed" and job.status.value == "completed"
    assert job.error_message.startswith("The text is ready, but the contract analysis could not be completed")
    assert rows(db, Clause, contract) == [] and contract.status == ContractStatus.ACTIVE  # searchable, not analysed


def test_the_worker_works_without_an_llm(client: TestClient, db: Session, owner: User, monkeypatch: pytest.MonkeyPatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "analysis_llm", False)
    contract = processed(client, db, owner, "employment-offer")
    assert contract.executive_summary.startswith("Employment offer between") and contract.notice_period_days == 90
    assert all(c.plain_english is None for c in rows(db, Clause, contract))


# ---------- dates for reminders ----------


@pytest.mark.parametrize(("rule", "start", "end", "today", "expected"), [
    ("on or before the 5th day of each month", None, None, date(2026, 11, 14), date(2026, 12, 5)),
    ("on or before the 5th day of each month", None, None, date(2026, 11, 3), date(2026, 11, 5)),
    ("due on the 1st of each month", date(2027, 1, 1), None, date(2026, 11, 14), date(2027, 1, 1)),  # not before the start
    ("due on the 31st of every month", None, None, date(2027, 2, 2), date(2027, 2, 28)),
    ("on the 5th of each month", None, date(2026, 11, 30), date(2026, 11, 14), None),  # after the end: no reminder
    ("within fifteen (15) days", None, None, date(2026, 11, 14), None),
])
def test_next_due(rule: str, start, end, today, expected):
    payment = PaymentResult("rent", Decimal(1), PaymentFrequency.MONTHLY, 1, due_rule=rule)
    assert next_due(payment, start, end, today) == expected


def test_only_monthly_payments_get_a_due_date():
    yearly = PaymentResult("fee", Decimal(1), PaymentFrequency.YEARLY, 1, due_rule="on the 5th of each month")
    assert next_due(yearly, None, None, date(2026, 11, 14)) is None


# ---------- summaries ----------


def rental():
    return analyze(clean_pages([p.text for p in extract_pdf(SAMPLES / "rental-agreement.pdf").pages]), "rental")


def test_rupees_and_number_check():
    assert [rupees(x) for x in (500, 27000, 150000, 1200000, 10000000)] == ["Rs. 500", "Rs. 27,000", "Rs. 1,50,000", "Rs. 12,00,000",
                                                                            "Rs. 1,00,00,000"]
    assert numbers_supported("Rent Rs. 27,000, deposit 150000.", "Rs. 27,000 and Rs. 1,50,000")
    assert not numbers_supported("Deposit Rs. 2,50,000.", "Rs. 1,50,000")
    # 6.7: numbers in words count — "two (2) consecutive months" must not become "three months straight"
    assert not numbers_supported("unpaid for three months straight", "unpaid for more than two (2) consecutive months")
    assert numbers_supported("24 days of leave and two days at home", "twenty-four days of paid leave, two days of remote work")
    assert numbers_supported("No one may sublet it.", "The Tenant shall not sublet.")  # "one" is mostly not a number


def test_template_summary_is_correct_without_any_llm():
    summary, bullets = template_summary(rental(), "rental")
    assert summary.startswith("Rental agreement between Ramesh Iyer and Priya Sharma, from 1 March 2026 to 31 January 2027.")
    assert "Rs. 27,000 a month" in summary and "4 risks found: Late fee of Rs. 500 for every day" in summary
    assert "Notice period: 60 days." in bullets and "It does not renew automatically." in bullets


def test_llm_summary_is_used_only_if_its_numbers_check_out():
    result, text = rental(), "\n".join(p.text for p in clean_pages([p.text for p in extract_pdf(SAMPLES / "rental-agreement.pdf").pages]))
    good = {"executive_summary": "An 11-month lease from 1 March 2026; rent Rs. 27,000 a month.",
            "detailed_summary": ["• Deposit Rs. 1,50,000.", "risks_to_consider:", "Notice: 60 days."]}
    summary, bullets = llm_summary(FakeLLM([json.dumps(good)]), result, "rental", text)
    assert summary == good["executive_summary"] and bullets == ["Deposit Rs. 1,50,000.", "Notice: 60 days."]  # tidied
    invented = {"executive_summary": "Rent is Rs. 30,000 a month.", "detailed_summary": ["x"]}
    assert llm_summary(FakeLLM([json.dumps(invented)]), result, "rental", text) is None  # Rs. 30,000 isn't anywhere
    assert llm_summary(FakeLLM(["not json"]), result, "rental", text) is None


def test_clause_explanations():
    result = rental()
    order = [c.title for c in clauses_to_explain(result)]
    assert set(order[:4]) == {"RENT", "LOCK-IN PERIOD", "PAINTING ON EXIT", "RENT INCREASE"} and len(order) <= 8  # risky ones first
    assert "INSPECTION" not in order and "GOVERNING LAW AND DISPUTES" not in order  # low importance, no risk
    painting = next(c for c in result.clauses if c.title == "PAINTING ON EXIT")
    assert explain(FakeLLM(['{"plain_english": "You pay Rs. 15,000 to repaint when you leave."}']), painting) == \
        "You pay Rs. 15,000 to repaint when you leave."
    assert explain(FakeLLM(['{"plain_english": "You pay Rs. 25,000 to repaint."}']), painting) is None  # wrong figure, twice


def test_a_bad_explanation_gets_one_retry_that_says_what_is_wrong():
    """6.7: at temperature 0 llama3 writes the same computed number ("12 monthly instalments") every time; feedback fixes it."""
    fees = ClauseResult("FEES", ClauseType.PAYMENT, "The annual fee is Rs. 2,40,000, payable in monthly instalments of Rs. 20,000.", 1, 1)
    llm = FakeLLM(['{"plain_english": "Rs. 2,40,000 a year in 12 payments of Rs. 20,000."}',
                   '{"plain_english": "Rs. 2,40,000 a year, paid in monthly instalments of Rs. 20,000."}'])
    assert explain(llm, fees) == "Rs. 2,40,000 a year, paid in monthly instalments of Rs. 20,000."
    assert len(llm.calls) == 2 and "These numbers are not in the clause: 12" in llm.calls[1]["messages"][-1]["content"]
    renewal = ClauseResult("TERM", ClauseType.RENEWAL, "It renews automatically unless either party gives 60 days' notice.", 1, 1)
    placeholder = FakeLLM(['{"plain_english": "Unless {Party A} gives 60 days\' notice, it renews."}',
                           '{"plain_english": "Unless a party gives 60 days\' notice, it renews automatically."}'])
    assert explain(placeholder, renewal).startswith("Unless a party") and "placeholder" in placeholder.calls[1]["messages"][-1]["content"]
    assert explanation_problem("Party B pays Rs. 20,000.", fees).startswith('"Party B" is a placeholder')
    held_out = FakeLLM(['{"plain_english": "It renews for 60 more days unless [Party] gives {Other Party} 60 days\' notice."}'])
    assert explain(held_out, renewal) == "It renews for 60 more days unless a party gives the other party 60 days' notice."


def test_tidy_bullets():
    assert tidy_bullets(["• One.", "risks_to_consider:", "Same.", "Two. " * 70 + "End."], "Same.") == ["One.", "Two.", "End."]
    cut = "The rent is Rs. 27,000. The deposit is Rs. 1,50,000. " + "and then it goes on " * 12  # cut off at the length limit
    assert tidy_bullets([cut[:299]], "x") == ["The rent is Rs. 27,000. The deposit is Rs. 1,50,000."]
    assert tidy_bullets(["word " * 60], "x") == []  # cut off with no full sentence: dropped
    assert tidy_bullets(["You must give notice in time. (Risk: medium)"], "x") == ["You must give notice in time."]  # 6.7
    live = "The rent is Rs. 27,000 per month, payable by the 5th. " + "Late fees apply after the 10th day of each month. " * 4 + \
        "The security deposit is Rs."  # 6.5 live run: cut off right after "Rs."
    assert tidy_bullets([live[:299]], "x")[0].endswith("each month.")


def test_explanations_keep_the_worker_alive_and_stop_when_cancelled():
    from app.workers.isolated import JobCancelled

    beats = []
    analyze(clean_pages([p.text for p in extract_pdf(SAMPLES / "nda.pdf").pages]), "nda", llm=FakeLLM(['{"plain_english": "x"}']),
            plain_english=True, keep_alive=lambda: beats.append(1))
    assert len(beats) >= 3

    def cancelled():
        raise JobCancelled("deleted")

    with pytest.raises(JobCancelled):
        analyze(clean_pages([p.text for p in extract_pdf(SAMPLES / "nda.pdf").pages]), "nda", llm=FakeLLM(['{"plain_english": "x"}']),
                plain_english=True, keep_alive=cancelled)
