"""
GET /api/v1/health — "is the API up, and can it reach the database?"

Used by you (quick check), by Docker / a load balancer in Phase 9 (restart the app if unhealthy),
and by the frontend later to show "server unavailable".

Status codes:
- 200 OK                  → everything works
- 503 Service Unavailable → the API runs but MySQL can't be reached. 503 (not 500) says
                            "temporary, try again later" — the API itself didn't crash.
"""

import logging
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSession
from app.core.config import get_settings

router = APIRouter(tags=["Health"])
logger = logging.getLogger("clausewise")


class HealthResponse(BaseModel):
    """The response model: FastAPI validates our output against it and shows it in /docs."""

    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    version: str


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check that the API and database are working",
    responses={503: {"model": HealthResponse, "description": "The database can't be reached"}},
)
def health(response: Response, db: DbSession) -> HealthResponse:
    # `DbSession` = dependency injection: FastAPI calls get_db() for us, hands over a
    # database session, and closes it after the response — the endpoint never manages connections.
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except SQLAlchemyError:
        logger.warning("Health check: database unavailable", exc_info=True)
        database = "unavailable"

    healthy = database == "ok"
    response.status_code = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="ok" if healthy else "degraded", database=database, version=get_settings().app_version)
