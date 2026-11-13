"""GET /api/v1/dashboard — everything the Dashboard page shows, in one response."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.dashboard import Dashboard
from app.services.dashboard import dashboard

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard", response_model=Dashboard, summary="Stats, charts, deadlines and activity for the Dashboard")
def get_dashboard(user: CurrentUser, db: DbSession) -> dict:
    return dashboard(db, user)
