"""
Step 6.6 — reports (decision D9): a JSON SNAPSHOT of a contract, or of the whole portfolio, taken when
the report is made. Later changes to the contract don't change an old report — that's the point of a
report. The content uses the frontend's report layout (the same keys as the demo reports), and the
browser prints it to PDF.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import today
from app.core.errors import AppError
from app.models import Contract, Report, User
from app.models.enums import ContractStatus, ReportKind, RiskReviewStatus
from app.services.activity import log_activity
from app.services.contracts import get_owned as get_contract
from app.services.dashboard import dashboard

NOT_FOUND = AppError(404, "REPORT_NOT_FOUND", "Report not found.")


def _day(d) -> str | None:
    return d.isoformat() if d else None


ALL_SECTIONS = ["summary", "key_terms", "risks", "clauses", "payments_dates"]  # the printed order


def key_dates(contract: Contract) -> list[tuple[str, object]]:
    """Start, the last day to give notice (or to stop the auto-renewal), the end and the next payments, in date order."""
    dates = [("Effective date", contract.effective_date), ("Expiry date", contract.expiry_date)]
    if contract.expiry_date and contract.notice_period_days:
        label = "Last day to stop the auto-renewal" if contract.auto_renewal else "Last day to give notice"
        dates.append((label, contract.expiry_date - timedelta(days=contract.notice_period_days)))
    dates += [(f"Next: {p.description}", p.next_due_date) for p in contract.payments]
    return sorted(((label, d) for label, d in dates if d), key=lambda x: x[1])


def contract_content(contract: Contract, sections: list[str] | None = None) -> dict:
    risks = [r for r in contract.risks if r.review_status != RiskReviewStatus.DISMISSED]
    chosen = [s for s in ALL_SECTIONS if s in (sections or ALL_SECTIONS)]  # known ones, in the printed order
    return {
        "kind": "contract",
        "contract": {"id": contract.id, "title": contract.title, "contractType": contract.contract_type.value,
                     "counterparty": contract.counterparty, "status": contract.status.value, "riskScore": contract.risk_score,
                     "riskLevel": contract.risk_level.value if contract.risk_level else None,
                     "contractValue": float(contract.contract_value) if contract.contract_value is not None else None},
        "sections": chosen,
        "executiveSummary": contract.executive_summary or "",
        "detailedSummary": contract.detailed_summary or [],
        "keyTerms": [{"label": e.label, "value": e.raw_value, "page": e.page_number, "verified": e.user_verified}
                     for e in contract.entities],
        "clauses": [{"title": c.title, "clauseType": c.clause_type.value, "plainEnglish": c.plain_english,
                     "plainEnglishSource": c.plain_english_source, "importance": c.importance.value, "page": c.page_number}
                    for c in sorted(contract.clauses, key=lambda c: (c.page_number, c.id))],
        "risks": [{"title": r.title, "severity": r.severity.value, "category": r.category.value, "explanation": r.explanation,
                   "recommendation": r.recommendation, "page": r.page_number, "reviewStatus": r.review_status.value} for r in risks],
        "payments": [{"description": p.description, "amount": float(p.amount), "frequency": p.frequency.value, "dueRule": p.due_rule,
                      "page": p.page_number} for p in contract.payments],
        "dates": [{"label": label, "date": _day(d)} for label, d in key_dates(contract)],
        "notLegalAdvice": True,
    }


def portfolio_content(db: Session, user: User) -> dict:
    d = dashboard(db, user)
    stats = d["stats"]
    return {
        "kind": "portfolio",
        "totals": {"contracts": stats["total_contracts"], "active": stats["active_contracts"],
                   "portfolioValue": float(stats["portfolio_value"]), "openRisks": stats["open_risks"],
                   "expiringIn30Days": stats["expiring_in_30_days"],
                   "overdueReminders": sum(1 for r in d["upcoming_deadlines"] if r["due_date"] < today())},
        "byType": [{"type": row["type"].value if hasattr(row["type"], "value") else row["type"], "count": row["count"]}
                   for row in d["contracts_by_type"]],
        "riskDistribution": [{"level": row["level"].value if hasattr(row["level"], "value") else row["level"], "count": row["count"]}
                             for row in d["risk_distribution"]],
        "riskiest": [{"title": c.title, "riskScore": c.risk_score, "riskLevel": c.risk_level.value if c.risk_level else None,
                      "openRisks": c.open_risks} for c in d["needs_attention"]],
        "expiring": [{"title": c.title, "expiryDate": _day(c.expiry_date), "autoRenewal": c.auto_renewal} for c in expiring(db, user)],
        "upcoming": [{"title": r["title"], "contractTitle": r["contract_title"], "dueDate": _day(r["due_date"])}
                     for r in d["upcoming_deadlines"]],
        "notLegalAdvice": True,
    }


def expiring(db: Session, user: User, days: int = 90) -> list[Contract]:
    """Contracts in use that end within `days` (the printed report says "in the next 90 days"), soonest first."""
    return list(db.scalars(
        select(Contract).where(Contract.user_id == user.id, Contract.status.not_in([ContractStatus.ARCHIVED, ContractStatus.TERMINATED]),
                               Contract.expiry_date >= today(), Contract.expiry_date <= today() + timedelta(days=days))
        .order_by(Contract.expiry_date, Contract.id).limit(10)))


def create_report(db: Session, user: User, kind: ReportKind, contract_id: int | None, sections: list[str] | None = None) -> Report:
    if kind == ReportKind.CONTRACT:
        if contract_id is None:
            raise AppError(422, "VALIDATION_ERROR", "A contract report needs a contract_id.",
                           [{"field": "contract_id", "location": "body", "message": "Required for a contract report."}])
        contract = get_contract(db, user, contract_id)
        report = Report(user_id=user.id, contract_id=contract.id, kind=kind, title=f"{contract.title} — Contract report"[:255],
                        content=contract_content(contract, sections))
    else:
        if contract_id is not None:
            raise AppError(422, "VALIDATION_ERROR", "A portfolio report covers all contracts: leave contract_id empty.",
                           [{"field": "contract_id", "location": "body", "message": "Must be empty for a portfolio report."}])
        report = Report(user_id=user.id, kind=kind, title=f"Portfolio report — {today().strftime('%d %b %Y')}",
                        content=portfolio_content(db, user))
    db.add(report)
    log_activity(db, user.id, "report_generated", f"Report: {report.title}", contract_id=report.contract_id)
    db.commit()
    db.refresh(report)
    return report


def list_reports(db: Session, user: User) -> list[Report]:
    return list(db.scalars(select(Report).where(Report.user_id == user.id).order_by(Report.generated_at.desc(), Report.id.desc())))


def get_report(db: Session, user: User, report_id: int) -> Report:
    report = db.scalar(select(Report).where(Report.id == report_id, Report.user_id == user.id))
    if report is None:
        raise NOT_FOUND
    return report


def delete_report(db: Session, user: User, report_id: int) -> None:
    db.delete(get_report(db, user, report_id))
    db.commit()
