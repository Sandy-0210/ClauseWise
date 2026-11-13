"""
Contracts — /api/v1/contracts  (every endpoint needs a signed-in user)

    GET    /contracts                   list: search, filters, sort, pages          → 200
    POST   /contracts                   create                                      → 201
    GET    /contracts/{id}              everything the details page shows           → 200 / 404
    PATCH  /contracts/{id}              change some fields                          → 200 / 404 / 422
    DELETE /contracts/{id}              delete (and everything inside it)           → 204 / 404
    POST   /contracts/{id}/favorite     toggle the star                             → 200
    POST   /contracts/{id}/archive      hide from "All"                             → 200
    POST   /contracts/{id}/restore      un-archive; status recomputed from dates    → 200
    POST   /contracts/bulk              archive / restore / delete many             → 200

PATH parameter  = WHICH thing: /contracts/101          (part of the address; required)
QUERY parameter = HOW to show a list: ?status=expired&page=2   (after "?"; optional, with defaults)
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.models.enums import ContractType, RiskLevel
from app.schemas.contract import (
    BulkAction,
    BulkResult,
    ContractCreate,
    ContractDetails,
    ContractOut,
    ContractPage,
    ContractUpdate,
    FavoriteOut,
    SortField,
    StatusTab,
)
from app.services import contracts as service

router = APIRouter(prefix="/contracts", tags=["Contracts"])

ContractId = Annotated[int, Path(gt=0, description="Contract id, e.g. 101")]
NOT_FOUND = {404: {"description": "No such contract — or it belongs to someone else",
                   "content": {"application/json": {"example": {"error": {"code": "CONTRACT_NOT_FOUND",
                                                                          "message": "Contract not found.", "details": None}}}}}}


@router.get("", response_model=ContractPage, summary="List my contracts")
def list_contracts(
    user: CurrentUser,
    db: DbSession,
    search: Annotated[str | None, Query(max_length=100, description="Words in the title, counterparty or type")] = None,
    status_tab: Annotated[StatusTab, Query(alias="status", description="'all' hides archived; 'active' includes expiring soon")] = "all",
    contract_type: Annotated[ContractType | None, Query()] = None,
    risk_level: Annotated[RiskLevel | None, Query()] = None,
    favorites_only: Annotated[bool, Query()] = False,
    sort_by: Annotated[SortField, Query()] = "created_at",
    order: Annotated[Literal["asc", "desc"], Query()] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="At most 100 per page")] = 10,
) -> dict:
    """GET = read only. Safe to repeat and to bookmark: every option is in the URL."""
    return service.list_contracts(
        db, user, search=search, status=status_tab, contract_type=contract_type, risk_level=risk_level,
        favorites_only=favorites_only, sort_by=sort_by, order=order, page=page, page_size=page_size,
    )


@router.post("", response_model=ContractOut, status_code=status.HTTP_201_CREATED, summary="Create a contract")
def create_contract(body: ContractCreate, user: CurrentUser, db: DbSession, response: Response) -> ContractOut:
    contract = service.create_contract(db, user, body)
    # Location header: the standard way for a 201 to say where the new thing lives.
    response.headers["Location"] = f"/api/v1/contracts/{contract.id}"
    return ContractOut.model_validate(contract)


@router.get("/{contract_id}", response_model=ContractDetails, responses=NOT_FOUND, summary="One contract with everything on its page")
def get_contract(contract_id: ContractId, user: CurrentUser, db: DbSession) -> dict:
    return service.contract_details(db, user, contract_id)


@router.patch("/{contract_id}", response_model=ContractOut, responses=NOT_FOUND, summary="Change some fields")
def update_contract(contract_id: ContractId, body: ContractUpdate, user: CurrentUser, db: DbSession) -> ContractOut:
    """Only the fields you send change. Editing a date also recomputes the status and marks the matching
    AI-extracted key term as verified."""
    return ContractOut.model_validate(service.update_contract(db, user, contract_id, body))


@router.delete("/{contract_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND, summary="Delete a contract")
def delete_contract(contract_id: ContractId, user: CurrentUser, db: DbSession) -> Response:
    """Deletes its documents, clauses, risks and reminders too. Reports and chat citations keep their text."""
    if service.delete_contracts(db, user, [contract_id]) == 0:
        raise service.NOT_FOUND
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{contract_id}/favorite", response_model=FavoriteOut, responses=NOT_FOUND, summary="Toggle favourite")
def toggle_favorite(contract_id: ContractId, user: CurrentUser, db: DbSession) -> FavoriteOut:
    contract = service.toggle_favorite(db, user, contract_id)
    return FavoriteOut(id=contract.id, is_favorite=contract.is_favorite)


@router.post("/{contract_id}/archive", response_model=ContractOut, responses=NOT_FOUND, summary="Archive")
def archive(contract_id: ContractId, user: CurrentUser, db: DbSession) -> ContractOut:
    if service.archive_contracts(db, user, [contract_id]) == 0:
        raise service.NOT_FOUND
    return ContractOut.model_validate(service.get_owned(db, user, contract_id))


@router.post("/{contract_id}/restore", response_model=ContractOut, responses=NOT_FOUND, summary="Un-archive")
def restore(contract_id: ContractId, user: CurrentUser, db: DbSession) -> ContractOut:
    contract = service.get_owned(db, user, contract_id)  # 404 first; restoring a non-archived one is a no-op
    service.restore_contracts(db, user, [contract_id])
    db.refresh(contract)
    return ContractOut.model_validate(contract)


@router.post("/bulk", response_model=BulkResult, summary="Archive, restore or delete several contracts")
def bulk(body: BulkAction, user: CurrentUser, db: DbSession) -> BulkResult:
    """Ids you don't own are skipped silently (counted as not affected) — no hint that they exist."""
    action = {"archive": service.archive_contracts, "restore": service.restore_contracts, "delete": service.delete_contracts}[body.action]
    return BulkResult(action=body.action, affected=action(db, user, list(set(body.ids))))
