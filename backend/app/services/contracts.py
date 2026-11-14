"""
Contract business logic.

THE ownership rule: every query starts with `Contract.user_id == user.id`. A contract that belongs to
someone else is treated exactly like one that doesn't exist (404) — so an attacker trying ids
101, 102, 103… can't even learn which ones exist. (403 "forbidden" would confirm that it does.)
"""

import math
from datetime import date, timedelta

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.dates import today
from app.core.errors import AppError
from app.core.storage import delete_files
from app.models import Contract, Document, ExtractedEntity, User
from app.models.enums import CONTRACT_TYPE_LABELS, ContractStatus, EntityType, ReminderStatus
from app.rag import vector_store
from app.schemas.contract import ContractCreate, ContractUpdate, SortField, StatusTab
from app.services.documents import document_ids_of, stored_files_of

EXPIRING_WITHIN_DAYS = 30
NOT_FOUND = AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

# Statuses that follow the dates. draft / processing / terminated / archived are set by people or the pipeline.
DATE_DRIVEN = (ContractStatus.ACTIVE, ContractStatus.EXPIRING_SOON, ContractStatus.EXPIRED)


def status_from_dates(expiry: date | None) -> ContractStatus:
    """Same rule as the frontend: past expiry → expired; within 30 days → expiring soon; else active."""
    if expiry is None:
        return ContractStatus.ACTIVE
    days = (expiry - today()).days
    if days < 0:
        return ContractStatus.EXPIRED
    if days <= EXPIRING_WITHIN_DAYS:
        return ContractStatus.EXPIRING_SOON
    return ContractStatus.ACTIVE


def refresh_statuses(db: Session, user_id: int) -> None:
    """
    Dates don't change, but TODAY does: yesterday's "expiring soon" may be "expired" now. Before
    listing, bring date-driven statuses up to date in ONE UPDATE (only rows that actually change).
    (A nightly job can do this for everyone later; doing it here keeps answers correct meanwhile.)
    """
    t = today()
    computed = case(
        (Contract.expiry_date.is_(None), ContractStatus.ACTIVE.value),
        (Contract.expiry_date < t, ContractStatus.EXPIRED.value),
        (Contract.expiry_date <= t + timedelta(days=EXPIRING_WITHIN_DAYS), ContractStatus.EXPIRING_SOON.value),
        else_=ContractStatus.ACTIVE.value,
    )
    db.execute(
        update(Contract)
        .where(Contract.user_id == user_id, Contract.status.in_(DATE_DRIVEN), Contract.status != computed)
        .values(status=computed)
        .execution_options(synchronize_session=False)
    )
    db.commit()


def get_owned(db: Session, user: User, contract_id: int) -> Contract:
    contract = db.scalar(select(Contract).where(Contract.id == contract_id, Contract.user_id == user.id))
    if contract is None:
        raise NOT_FOUND  # missing OR someone else's — the same answer on purpose
    return contract


# ---------- list ----------


def _escape_like(text: str) -> str:
    """% and _ are wildcards in SQL LIKE; a user searching "50%" means the characters, not "50 + anything"."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_contracts(
    db: Session,
    user: User,
    *,
    search: str | None,
    status: StatusTab,
    contract_type: str | None,
    risk_level: str | None,
    favorites_only: bool,
    sort_by: SortField,
    order: str,
    page: int,
    page_size: int,
) -> dict:
    refresh_statuses(db, user.id)

    # 1. Every filter EXCEPT status — the tab counts are computed from this.
    conditions = [Contract.user_id == user.id]
    if search and search.strip():
        pattern = f"%{_escape_like(search.strip())}%"
        types = [t for t, label in CONTRACT_TYPE_LABELS.items() if search.strip().lower() in label.lower()]
        conditions.append(or_(Contract.title.like(pattern, escape="\\"), Contract.counterparty.like(pattern, escape="\\"),
                              Contract.contract_type.in_(types)))
    if contract_type:
        conditions.append(Contract.contract_type == contract_type)
    if risk_level:
        conditions.append(Contract.risk_level == risk_level)
    if favorites_only:
        conditions.append(Contract.is_favorite.is_(True))

    by_status = dict(db.execute(select(Contract.status, func.count()).where(*conditions).group_by(Contract.status)).all())
    count = lambda *statuses: sum(by_status.get(s, 0) for s in statuses)  # noqa: E731
    status_counts = {
        "all": sum(n for s, n in by_status.items() if s != ContractStatus.ARCHIVED),
        "active": count(ContractStatus.ACTIVE, ContractStatus.EXPIRING_SOON),
        "expiring_soon": count(ContractStatus.EXPIRING_SOON),
        "expired": count(ContractStatus.EXPIRED),
        "archived": count(ContractStatus.ARCHIVED),
    }

    # 2. The status tab.
    if status == "all":
        conditions.append(Contract.status != ContractStatus.ARCHIVED)
    elif status == "active":
        conditions.append(Contract.status.in_([ContractStatus.ACTIVE, ContractStatus.EXPIRING_SOON]))
    else:
        conditions.append(Contract.status == status)
    total = status_counts[status]

    # 3. Sort (empty values last in BOTH directions), then cut out one page.
    column = getattr(Contract, sort_by)
    direction = column.asc() if order == "asc" else column.desc()
    total_pages = max(1, math.ceil(total / page_size))
    page = min(page, total_pages)  # asking for page 9 of 3 returns page 3 (like the frontend)
    rows = db.scalars(
        select(Contract)
        .where(*conditions)
        .order_by(column.is_(None), direction, Contract.id.desc())  # id: a stable tie-breaker for paging
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": rows, "total": total, "page": page, "page_size": page_size, "total_pages": total_pages,
            "status_counts": status_counts}


# ---------- one contract ----------


def contract_details(db: Session, user: User, contract_id: int) -> dict:
    refresh_statuses(db, user.id)
    contract = get_owned(db, user, contract_id)
    by_id = lambda model: model.id  # noqa: E731
    return {
        "contract": contract,
        "executive_summary": contract.executive_summary,
        "detailed_summary": contract.detailed_summary or [],
        "governing_law": contract.governing_law,
        "entities": sorted(contract.entities, key=by_id),
        "clauses": sorted(contract.clauses, key=lambda c: (c.page_number, c.id)),
        "risks": sorted(contract.risks, key=by_id),
        "payments": sorted(contract.payments, key=by_id),
        "documents": db.scalars(select(Document).where(Document.contract_id == contract.id).order_by(Document.uploaded_at.desc())).all(),
        "reminders": sorted((r for r in contract.reminders if r.status != ReminderStatus.DISMISSED), key=lambda r: (r.due_date, r.id)),
    }


def _reload(db: Session, contract: Contract) -> Contract:
    """Re-read after a change, so computed values (open_risks, updated_at) are fresh."""
    db.expire(contract)
    db.refresh(contract)
    return contract


def create_contract(db: Session, user: User, data: ContractCreate) -> Contract:
    contract = Contract(user_id=user.id, **data.model_dump(), status=status_from_dates(data.expiry_date))
    db.add(contract)
    db.commit()
    return _reload(db, contract)


# Editing a value the AI extracted = the user vouches for it → mark that key term verified.
_ENTITY_FOR_FIELD = {
    "effective_date": EntityType.EFFECTIVE_DATE,
    "expiry_date": EntityType.EXPIRY_DATE,
    "notice_period_days": EntityType.NOTICE_PERIOD,
    "contract_value": EntityType.PAYMENT_AMOUNT,
}


def update_contract(db: Session, user: User, contract_id: int, data: ContractUpdate) -> Contract:
    contract = get_owned(db, user, contract_id)
    changes = data.model_dump(exclude_unset=True)  # ONLY fields the client sent — that is what PATCH means

    # The schema only saw the request. Check the RESULT (stored values + changes) BEFORE touching the
    # contract, so the user gets a clear 422 instead of the database's CHECK error turned into a 500 —
    # and since nothing was changed yet, there is nothing to undo.
    effective = changes.get("effective_date", contract.effective_date)
    expiry = changes.get("expiry_date", contract.expiry_date)
    if effective and expiry and expiry < effective:
        field = "expiry_date" if "expiry_date" in changes else "effective_date"
        raise AppError(422, "VALIDATION_ERROR", "Some fields are invalid.", [
            {"field": field, "location": "body", "message": "The expiry date can't be before the effective date."}
        ])

    for field, value in changes.items():
        setattr(contract, field, value)
    if contract.status in DATE_DRIVEN:
        contract.status = status_from_dates(contract.expiry_date)

    for field, entity_type in _ENTITY_FOR_FIELD.items():
        if field in changes:
            value = changes[field]
            db.execute(
                update(ExtractedEntity)
                .where(ExtractedEntity.contract_id == contract.id, ExtractedEntity.entity_type == entity_type)
                .values(normalized_value=None if value is None else str(value), user_verified=True)
            )
    if changes.get("counterparty"):
        db.execute(
            update(ExtractedEntity)
            .where(ExtractedEntity.contract_id == contract.id, ExtractedEntity.label == "Counterparty")
            .values(raw_value=changes["counterparty"], user_verified=True)
        )
    db.commit()
    return _reload(db, contract)


def delete_contracts(db: Session, user: User, ids: list[int]) -> int:
    """ON DELETE CASCADE removes documents, pages, clauses, risks and reminders in the same statement.
    The database doesn't know about files on disk, so their names are collected first and the files
    are deleted after the commit (if the commit failed, the files must still be there)."""
    files = stored_files_of(db, user_id=user.id, contract_ids=ids)
    document_ids = document_ids_of(db, user_id=user.id, contract_ids=ids)
    result = db.execute(delete(Contract).where(Contract.id.in_(ids), Contract.user_id == user.id))
    db.commit()
    delete_files(files)
    vector_store.delete_documents_quietly(document_ids)
    return result.rowcount


def toggle_favorite(db: Session, user: User, contract_id: int) -> Contract:
    contract = get_owned(db, user, contract_id)
    contract.is_favorite = not contract.is_favorite
    db.commit()
    return _reload(db, contract)


def archive_contracts(db: Session, user: User, ids: list[int]) -> int:
    result = db.execute(
        update(Contract).where(Contract.id.in_(ids), Contract.user_id == user.id).values(status=ContractStatus.ARCHIVED)
    )
    db.commit()
    return result.rowcount


def restore_contracts(db: Session, user: User, ids: list[int]) -> int:
    """Un-archive; the status is recomputed from the dates (it may have expired while archived)."""
    archived = db.scalars(
        select(Contract).where(Contract.id.in_(ids), Contract.user_id == user.id, Contract.status == ContractStatus.ARCHIVED)
    ).all()
    for contract in archived:
        contract.status = status_from_dates(contract.expiry_date)
    db.commit()
    return len(archived)

