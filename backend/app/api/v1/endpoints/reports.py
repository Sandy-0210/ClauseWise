"""
Reports — /api/v1/reports (step 6.6, decision D9)

    POST   /reports        {kind: contract | portfolio, contract_id?} → a JSON snapshot   → 201
    GET    /reports        my reports, newest first                                    → 200
    GET    /reports/{id}   one report with its content                                 → 200
    DELETE /reports/{id}                                                               → 204

A report is a snapshot: it shows the contract as it was when the report was made. The frontend renders
the content and the browser prints it to PDF.
"""

from typing import Annotated

from fastapi import APIRouter, Path, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.analysis import ReportCreate, ReportOut, ReportRow
from app.services import reports as service

router = APIRouter(prefix="/reports", tags=["Reports"])
ReportId = Annotated[int, Path(gt=0)]


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED, summary="Make a report")
def create_report(body: ReportCreate, user: CurrentUser, db: DbSession):
    return service.create_report(db, user, body.kind, body.contract_id, body.sections)


@router.get("", response_model=list[ReportRow], summary="My reports")
def list_reports(user: CurrentUser, db: DbSession):
    return service.list_reports(db, user)


@router.get("/{report_id}", response_model=ReportOut, summary="One report")
def get_report(report_id: ReportId, user: CurrentUser, db: DbSession):
    return service.get_report(db, user, report_id)


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a report")
def delete_report(report_id: ReportId, user: CurrentUser, db: DbSession) -> Response:
    service.delete_report(db, user, report_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
