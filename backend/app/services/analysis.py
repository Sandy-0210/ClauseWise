"""
Step 6.6 — clauses, comparing two contracts, and semantic search across contracts.

- Clauses: list (per contract), read, correct (type / title / your own explanation), and "explain again"
  with the LLM — numbers checked like the analysis does; an explanation that fails the check is refused.
- Compare: a side-by-side table of the facts the analysis found (and the user corrected), plus which
  kinds of clauses and which risks each contract has. Pure facts: no LLM, so it's instant and exact.
- Semantic search: "contracts with auto renewal" — the question is embedded and matched against the
  user's chunks (Phase 5), and the hits are grouped per contract, best passage first.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.facts import sentences
from app.analysis.summary import explain, rupees
from app.analysis.types import ClauseResult
from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Clause, Contract, PaymentObligation, RiskAssessment, User
from app.models.enums import CONTRACT_TYPE_LABELS, ClauseType, RiskReviewStatus
from app.rag.llm import LLMError, get_llm
from app.rag.retrieval import coverage, retrieve
from app.rag.vector_store import VectorStoreUnavailable
from app.schemas.analysis import ClauseUpdate
from app.services.contracts import get_owned as get_contract

CLAUSE_NOT_FOUND = AppError(404, "CLAUSE_NOT_FOUND", "Clause not found.")


def _unavailable(exc: LLMError | VectorStoreUnavailable) -> AppError:
    return AppError(504 if exc.code == "LLM_TIMEOUT" else 503, exc.code, exc.message)


# ---------- clauses ----------


def list_clauses(db: Session, user: User, contract_id: int, clause_type: ClauseType | None = None) -> list[Clause]:
    get_contract(db, user, contract_id)  # 404 for someone else's contract
    query = select(Clause).where(Clause.contract_id == contract_id)
    if clause_type:
        query = query.where(Clause.clause_type == clause_type)
    return list(db.scalars(query.order_by(Clause.page_number, Clause.id)))


def get_clause(db: Session, user: User, clause_id: int) -> Clause:
    clause = db.scalar(select(Clause).join(Contract).where(Clause.id == clause_id, Contract.user_id == user.id))
    if clause is None:
        raise CLAUSE_NOT_FOUND
    return clause


def update_clause(db: Session, user: User, clause_id: int, data: ClauseUpdate) -> Clause:
    clause = get_clause(db, user, clause_id)
    if data.clause_type is not None:
        clause.clause_type = data.clause_type
    if data.title is not None:
        clause.title = data.title
    if data.plain_english is not None:
        clause.plain_english, clause.plain_english_source = data.plain_english, "user"
    db.commit()
    db.refresh(clause)
    return clause


def explain_again(db: Session, user: User, clause_id: int, llm=None) -> Clause:
    clause = get_clause(db, user, clause_id)
    try:
        model = llm or get_llm()
        text = explain(model, ClauseResult(clause.title, clause.clause_type, clause.original_text, clause.page_number,
                                           clause.page_number), raise_llm_errors=True)
    except LLMError as exc:
        raise _unavailable(exc) from None
    if text is None:
        raise AppError(422, "EXPLANATION_FAILED", "The AI couldn't write an explanation that matches the clause's numbers. Try again, "
                                                  "or write your own.")
    clause.plain_english, clause.plain_english_source = text, "ai"
    db.commit()
    db.refresh(clause)
    return clause


# ---------- compare ----------


def _fmt(value) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if hasattr(value, "strftime"):
        return f"{value.day} {value.strftime('%b %Y')}"
    return str(value)


def compare(db: Session, user: User, a_id: int, b_id: int) -> dict:
    if a_id == b_id:
        raise AppError(422, "SAME_CONTRACT", "Choose two different contracts to compare.")
    a, b = get_contract(db, user, a_id), get_contract(db, user, b_id)

    def payments(c: Contract) -> str:
        rows = db.scalars(select(PaymentObligation).where(PaymentObligation.contract_id == c.id).order_by(PaymentObligation.id)).all()
        return "; ".join(f"{p.description} {rupees(p.amount)} ({p.frequency.value.replace('_', ' ')})" for p in rows[:4]) or "—"

    def clause_types(c: Contract) -> dict[ClauseType, list[str]]:
        out: dict[ClauseType, list[str]] = {}
        for clause in db.scalars(select(Clause).where(Clause.contract_id == c.id)):
            out.setdefault(clause.clause_type, []).append(clause.title)
        return out

    def risks(c: Contract) -> list[RiskAssessment]:
        return list(db.scalars(select(RiskAssessment).where(RiskAssessment.contract_id == c.id,
                                                            RiskAssessment.review_status != RiskReviewStatus.DISMISSED)))

    rows = [
        ("Type", CONTRACT_TYPE_LABELS.get(a.contract_type, a.contract_type), CONTRACT_TYPE_LABELS.get(b.contract_type, b.contract_type)),
        ("Counterparty", a.counterparty, b.counterparty),
        ("Starts", a.effective_date, b.effective_date),
        ("Ends", a.expiry_date, b.expiry_date),
        ("Renews automatically", a.auto_renewal, b.auto_renewal),
        ("Notice period", f"{a.notice_period_days} days" if a.notice_period_days else None,
         f"{b.notice_period_days} days" if b.notice_period_days else None),
        ("Contract value", rupees(a.contract_value) if a.contract_value else None, rupees(b.contract_value) if b.contract_value else None),
        ("Governing law", a.governing_law, b.governing_law),
        ("Risk", f"{a.risk_score} ({a.risk_level.value})" if a.risk_score is not None else None,
         f"{b.risk_score} ({b.risk_level.value})" if b.risk_score is not None else None),
        ("Payments", payments(a), payments(b)),
    ]
    ta, tb = clause_types(a), clause_types(b)
    for kind in [t for t in ClauseType if t in ta or t in tb]:
        rows.append((f"Clause: {kind.value.replace('_', ' ')}", ", ".join(ta.get(kind, [])) or None, ", ".join(tb.get(kind, [])) or None))
    ra, rb = risks(a), risks(b)
    rows.append(("Risks found", "; ".join(f"{r.title} ({r.severity.value})" for r in ra) or "none",
                 "; ".join(f"{r.title} ({r.severity.value})" for r in rb) or "none"))
    table = [{"aspect": aspect, "a": _fmt(x), "b": _fmt(y), "same": _fmt(x) == _fmt(y)} for aspect, x, y in rows]
    return {"contract_a": {"id": a.id, "title": a.title}, "contract_b": {"id": b.id, "title": b.title}, "rows": table,
            "differences": [r["aspect"] for r in table if not r["same"]]}


# ---------- semantic search ----------


def snippet_for(content: str, query: str, size: int = 400) -> str:
    """The part of a passage that matches the search best: its sentence with the most query words (found in 6.6: the first
    400 characters of a chunk can be its title while the match is further down)."""
    parts = [x for x in sentences(content) if x.strip()] or [content]
    best = max(range(len(parts)), key=lambda i: (coverage(query, [parts[i]]), -i))
    text = parts[best]
    for extra in parts[best + 1:]:  # add the next sentences while there is room
        if len(text) + 1 + len(extra) > size:
            break
        text = f"{text} {extra}"
    return text[:size]


def semantic_search(db: Session, user: User, query: str, limit: int) -> dict:
    """Contracts whose text matches the meaning of `query`, best first, each with its best passage."""
    s = get_settings().model_copy(update={"retrieval_top_k": 40, "retrieval_final_k": 40, "min_coverage": 0.0})
    try:
        found = retrieve(db, user.id, query, None, settings=s)
    except VectorStoreUnavailable as exc:
        raise _unavailable(exc) from None
    by_contract: dict[int, dict] = {}
    floor = get_settings().min_coverage
    for source in found.sources:  # already filtered by the relevance threshold, best first
        # Each passage must also contain some of the query's own words (live in 6.6, "who won the cricket match" matched a
        # job offer at similarity 0.21 — just above the threshold — with none of its words).
        if coverage(query, [source.content, source.contract_title]) < floor:
            continue
        hit = by_contract.get(source.contract_id)
        if hit is None:
            kind = db.scalar(select(Contract.contract_type).where(Contract.id == source.contract_id))
            by_contract[source.contract_id] = {
                "contract_id": source.contract_id, "contract_title": source.contract_title, "contract_type": kind,
                "document_id": source.document_id, "page_number": source.page_start, "snippet": snippet_for(source.content, query),
                "score": round(source.similarity, 4), "matches": 1}
        else:
            hit["matches"] += 1
    return {"query": query, "results": list(by_contract.values())[:limit]}


def count_clauses(db: Session, contract_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Clause).where(Clause.contract_id == contract_id)) or 0
