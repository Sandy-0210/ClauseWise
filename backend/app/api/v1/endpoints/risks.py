"""
Risks across the portfolio, and key terms.

    GET   /risks                    filters + pages, most severe first      → 200
    GET   /risks/summary            numbers for tiles and charts            → 200
    PATCH /risks/{id}               {review_status}                         → 200
    POST  /entities/{id}/verify     "Mark as correct"                       → 200
    PATCH /entities/{id}            correct a value (also verifies it)      → 200
"""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.deps import CurrentUser, DbSession
from app.models.enums import RiskCategory, RiskLevel, RiskReviewStatus
from app.schemas.contract import EntityOut
from app.schemas.risk import EntityCorrection, RiskPage, RiskStatusResult, RiskStatusUpdate, RiskSummary
from app.services import risks as service

router = APIRouter(tags=["Risks & key terms"])
Id = Annotated[int, Path(gt=0)]


@router.get("/risks", response_model=RiskPage, summary="All risks across my contracts")
def list_risks(
    user: CurrentUser,
    db: DbSession,
    severity: RiskLevel | None = None,
    category: RiskCategory | None = None,
    review_status: RiskReviewStatus | None = None,
    contract_id: Annotated[int | None, Query(gt=0)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    return service.list_risks(db, user, severity=severity, category=category, review_status=review_status,
                              contract_id=contract_id, search=search, page=page, page_size=page_size)


@router.get("/risks/summary", response_model=RiskSummary, summary="Counts for the Risk Analysis tiles and charts")
def risk_summary(user: CurrentUser, db: DbSession) -> dict:
    return service.summary(db, user)


@router.patch("/risks/{risk_id}", response_model=RiskStatusResult, summary="Mark a risk reviewed / accepted / dismissed / open")
def update_risk(risk_id: Id, body: RiskStatusUpdate, user: CurrentUser, db: DbSession) -> dict:
    return service.set_review_status(db, user, risk_id, body.review_status)


@router.post("/entities/{entity_id}/verify", response_model=EntityOut, summary="Mark a key term as correct")
def verify_entity(entity_id: Id, user: CurrentUser, db: DbSession) -> EntityOut:
    return EntityOut.model_validate(service.verify_entity(db, user, entity_id))


@router.patch("/entities/{entity_id}", response_model=EntityOut, summary="Correct a key term")
def correct_entity(entity_id: Id, body: EntityCorrection, user: CurrentUser, db: DbSession) -> EntityOut:
    return EntityOut.model_validate(service.correct_entity(db, user, entity_id, body.model_dump(exclude_unset=True, exclude_none=True)))
