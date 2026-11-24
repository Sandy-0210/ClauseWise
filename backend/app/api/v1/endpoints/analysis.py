"""
Contract analysis — /api/v1 (step 6.6)

    GET   /contracts/{id}/clauses        the contract's clauses (?clause_type=)                  → 200
    GET   /clauses/{id}                  one clause                                             → 200
    PATCH /clauses/{id}                  correct type / title, or write your own explanation    → 200
    POST  /clauses/{id}/explain          let the AI explain it again (numbers checked)          → 200 / 422 / 503
    POST  /contracts/compare             {contract_a_id, contract_b_id} → side-by-side table    → 200
    GET   /contracts/search/semantic     ?q=contracts with auto renewal → matching contracts    → 200

The analysis itself runs in the worker after every upload (stage "analyzing"); these endpoints read and
correct its results. This router is registered BEFORE /contracts/{id} so "/contracts/compare" and
"/contracts/search/…" are never mistaken for a contract id.
"""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.deps import CurrentUser, DbSession
from app.core.rate_limit import rate_limit
from app.models.enums import ClauseType
from app.schemas.analysis import ClauseUpdate, CompareRequest, CompareResult, SearchResult
from app.schemas.contract import ClauseOut
from app.services import analysis as service

router = APIRouter(tags=["Analysis"])
Id = Annotated[int, Path(gt=0)]


@router.get("/contracts/search/semantic", response_model=SearchResult, summary="Search my contracts by meaning")
def semantic_search(
    user: CurrentUser,
    db: DbSession,
    q: Annotated[str, Query(min_length=2, max_length=300, description="e.g. 'contracts with auto renewal'")],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> dict:
    """Finds passages with a similar MEANING (not just the same words) in your processed contracts and returns each
    matching contract once, with its best passage and page."""
    return service.semantic_search(db, user, q.strip(), limit)


@router.post("/contracts/compare", response_model=CompareResult, summary="Compare two of my contracts")
def compare(body: CompareRequest, user: CurrentUser, db: DbSession) -> dict:
    return service.compare(db, user, body.contract_a_id, body.contract_b_id)


@router.get("/contracts/{contract_id}/clauses", response_model=list[ClauseOut], summary="A contract's clauses")
def list_clauses(contract_id: Id, user: CurrentUser, db: DbSession, clause_type: ClauseType | None = None) -> list:
    return service.list_clauses(db, user, contract_id, clause_type)


@router.get("/clauses/{clause_id}", response_model=ClauseOut, summary="One clause")
def get_clause(clause_id: Id, user: CurrentUser, db: DbSession):
    return service.get_clause(db, user, clause_id)


@router.patch("/clauses/{clause_id}", response_model=ClauseOut, summary="Correct a clause")
def update_clause(clause_id: Id, body: ClauseUpdate, user: CurrentUser, db: DbSession):
    return service.update_clause(db, user, clause_id, body)


@router.post("/clauses/{clause_id}/explain", response_model=ClauseOut, summary="Explain a clause again (AI)",
             dependencies=[rate_limit("ai")],
             responses={422: {"description": "EXPLANATION_FAILED: the AI's text didn't match the clause's numbers"},
                        503: {"description": "The AI model isn't available"}})
def explain_clause(clause_id: Id, user: CurrentUser, db: DbSession):
    return service.explain_again(db, user, clause_id)
