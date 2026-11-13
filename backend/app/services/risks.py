"""
Risks across the whole portfolio, plus key-term verification.

Only contracts with a finished analysis that are still in use count: not archived, not processing,
not a failed draft, and with a risk score (same rule as the Phase 1 Risk Analysis page).
"""

import math

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.errors import AppError
from app.models import Clause, Contract, Document, ExtractedEntity, RiskAssessment, User
from app.models.enums import ContractStatus, RiskCategory, RiskLevel, RiskReviewStatus

RISK_NOT_FOUND = AppError(404, "RISK_NOT_FOUND", "Risk not found.")
ENTITY_NOT_FOUND = AppError(404, "ENTITY_NOT_FOUND", "Key term not found.")
SEVERITY_ORDER = [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]


def _analysed(user: User):
    return (
        Contract.user_id == user.id,
        Contract.risk_score.is_not(None),
        Contract.status.not_in([ContractStatus.ARCHIVED, ContractStatus.PROCESSING, ContractStatus.DRAFT]),
    )


def _first_document_id():
    """The contract's first document (where the risk's page number points)."""
    return (
        select(func.min(Document.id)).where(Document.contract_id == Contract.id).correlate(Contract).scalar_subquery()
    )


def _risk_rows(user: User, *, analysed_only: bool = True):
    """Risks with their contract title/type, first document and source-clause title.
    analysed_only=False: any of the user's risks (e.g. on an archived contract)."""
    source_clause = aliased(Clause)
    return (
        select(
            RiskAssessment,
            Contract.title.label("contract_title"),
            Contract.contract_type.label("contract_type"),
            _first_document_id().label("document_id"),
            source_clause.title.label("clause_title"),
        )
        .join(Contract, Contract.id == RiskAssessment.contract_id)
        .outerjoin(source_clause, source_clause.id == RiskAssessment.clause_id)
        .where(*(_analysed(user) if analysed_only else (Contract.user_id == user.id,)))
    )


def _as_portfolio_risk(row) -> dict:
    r = row.RiskAssessment
    return {
        "id": r.id, "clause_id": r.clause_id, "title": r.title, "category": r.category, "severity": r.severity,
        "explanation": r.explanation, "recommendation": r.recommendation, "page_number": r.page_number,
        "review_status": r.review_status, "contract_id": r.contract_id, "contract_title": row.contract_title,
        "contract_type": row.contract_type, "document_id": row.document_id, "clause_title": row.clause_title,
    }


def list_risks(
    db: Session, user: User, *, severity: str | None, category: str | None, review_status: str | None,
    contract_id: int | None, search: str | None, page: int, page_size: int,
) -> dict:
    query = _risk_rows(user)
    if severity:
        query = query.where(RiskAssessment.severity == severity)
    if category:
        query = query.where(RiskAssessment.category == category)
    if review_status:
        query = query.where(RiskAssessment.review_status == review_status)
    if contract_id:
        query = query.where(RiskAssessment.contract_id == contract_id)
    if search and search.strip():
        pattern = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(or_(RiskAssessment.title.like(pattern, escape="\\"), RiskAssessment.explanation.like(pattern, escape="\\"),
                                Contract.title.like(pattern, escape="\\")))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    total_pages = max(1, math.ceil(total / page_size))
    page = min(page, total_pages)
    # Most severe first (FIELD gives the custom order), then by contract and page.
    severity_rank = func.field(RiskAssessment.severity, *[s.value for s in SEVERITY_ORDER])
    rows = db.execute(
        query.order_by(severity_rank, RiskAssessment.contract_id, RiskAssessment.page_number, RiskAssessment.id)
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {"items": [_as_portfolio_risk(r) for r in rows], "total": total, "page": page, "page_size": page_size,
            "total_pages": total_pages}


def summary(db: Session, user: User) -> dict:
    base = select(RiskAssessment).join(Contract, Contract.id == RiskAssessment.contract_id).where(*_analysed(user)).subquery()
    open_rows = select(base).where(base.c.review_status == RiskReviewStatus.OPEN).subquery()
    by_severity = dict(db.execute(select(open_rows.c.severity, func.count()).group_by(open_rows.c.severity)).all())
    by_category = dict(db.execute(select(open_rows.c.category, func.count()).group_by(open_rows.c.category)).all())
    by_status = dict(db.execute(select(base.c.review_status, func.count()).group_by(base.c.review_status)).all())
    riskiest = db.scalars(
        select(Contract).where(*_analysed(user)).order_by(Contract.risk_score.desc(), Contract.id).limit(5)
    ).all()
    return {
        # Every key present (0 when none), so charts never have gaps.
        "open_by_severity": {level: by_severity.get(level, 0) for level in SEVERITY_ORDER},
        "open_by_category": {cat: by_category.get(cat, 0) for cat in RiskCategory},
        "by_review_status": {st: by_status.get(st, 0) for st in RiskReviewStatus},
        "riskiest_contracts": riskiest,
    }


def set_review_status(db: Session, user: User, risk_id: int, review_status: RiskReviewStatus) -> dict:
    row = db.execute(_risk_rows(user, analysed_only=False).where(RiskAssessment.id == risk_id)).one_or_none()
    if row is None:
        raise RISK_NOT_FOUND  # missing or someone else's
    row.RiskAssessment.review_status = review_status
    db.commit()
    open_count = db.scalar(
        select(func.count()).select_from(RiskAssessment)
        .where(RiskAssessment.contract_id == row.RiskAssessment.contract_id, RiskAssessment.review_status == RiskReviewStatus.OPEN)
    )
    return {"risk": _as_portfolio_risk(row), "contract_open_risks": open_count}


# ---------- key terms ----------


def _owned_entity(db: Session, user: User, entity_id: int) -> ExtractedEntity:
    entity = db.scalar(select(ExtractedEntity).join(Contract).where(ExtractedEntity.id == entity_id, Contract.user_id == user.id))
    if entity is None:
        raise ENTITY_NOT_FOUND
    return entity


def verify_entity(db: Session, user: User, entity_id: int) -> ExtractedEntity:
    """"Mark as correct": the user confirms the AI's value."""
    entity = _owned_entity(db, user, entity_id)
    entity.user_verified = True
    db.commit()
    return entity


def correct_entity(db: Session, user: User, entity_id: int, changes: dict) -> ExtractedEntity:
    entity = _owned_entity(db, user, entity_id)
    for field, value in changes.items():
        setattr(entity, field, value)
    entity.user_verified = True  # a value the user typed is, by definition, verified
    db.commit()
    return entity
