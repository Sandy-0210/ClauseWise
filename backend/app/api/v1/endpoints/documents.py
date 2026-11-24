"""
Documents — /api/v1/documents

    POST   /documents/upload             multipart: file (+ contract_id or title/type)   → 202
    GET    /documents                    list with tabs, search, sort, pages              → 200
    GET    /documents/{id}               one document                                     → 200
    GET    /documents/{id}/status        processing progress (the Upload page polls it)   → 200
    GET    /documents/{id}/file          the original PDF, streamed                       → 200
    GET    /documents/{id}/pages/{n}     extracted text of one page                       → 200 / 409 not ready
    GET    /documents/{id}/chunks        the text passages RAG searches (paginated)       → 200 / 409 not ready
    POST   /documents/{id}/reprocess     retry a failed document                          → 202
    DELETE /documents/{id}                                                                → 204 / 409 only document

multipart/form-data: the encoding browsers use for forms with files. The body has several "parts",
one per field; the file part carries the raw bytes. (JSON can't carry a binary file efficiently.)
"""

from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Path, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.models.enums import ContractType
from app.schemas.document import ChunkPage, DocumentPage, DocumentRow, DocumentTab, PageText, ProcessingStatus, UploadAccepted
from app.services import documents as service

router = APIRouter(prefix="/documents", tags=["Documents"])
DocId = Annotated[int, Path(gt=0)]


@router.post(
    "/upload",
    response_model=UploadAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a contract PDF",
    dependencies=[rate_limit("upload")],
    responses={
        400: {"description": "Not a PDF, damaged, password-protected, empty or no pages"},
        404: {"description": "contract_id isn't one of your (non-archived) contracts"},
        409: {"description": "You already uploaded this exact file (details say where)"},
        413: {"description": f"Larger than {get_settings().max_upload_mb} MB"},
    },
)
def upload(
    user: CurrentUser,
    db: DbSession,
    file: Annotated[UploadFile, File(description="The contract, as a PDF")],
    contract_id: Annotated[int | None, Form(gt=0, description="Add as a new version of this contract")] = None,
    title: Annotated[str | None, Form(max_length=255, description="New contract's title (default: from the file name)")] = None,
    contract_type: Annotated[ContractType | None, Form(description="Default: guessed from the file name")] = None,
    counterparty: Annotated[str | None, Form(max_length=255)] = None,
) -> dict:
    """202 Accepted (not 201): the file is safely stored, but the WORK — reading the text, analysing
    clauses and risks — happens in the background. Poll GET /documents/{id}/status for progress."""
    return service.upload(db, user, file.file, file.filename, contract_id=contract_id, title=title,
                          contract_type=contract_type, counterparty=counterparty)


@router.get("", response_model=DocumentPage, summary="All my documents")
def list_documents(
    user: CurrentUser,
    db: DbSession,
    tab: Annotated[DocumentTab, Query(alias="status")] = "all",
    contract_id: Annotated[int | None, Query(gt=0)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    sort_by: Literal["uploaded_at", "name", "size", "pages"] = "uploaded_at",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    return service.list_documents(db, user, tab=tab, contract_id=contract_id, search=search, sort_by=sort_by, order=order,
                                  page=page, page_size=page_size)


@router.get("/{document_id}", response_model=DocumentRow, summary="One document")
def get_document(document_id: DocId, user: CurrentUser, db: DbSession) -> dict:
    return service.document_row(db, user, document_id)


@router.get("/{document_id}/status", response_model=ProcessingStatus, summary="Processing progress")
def get_status(document_id: DocId, user: CurrentUser, db: DbSession) -> dict:
    return service.processing_status(db, user, document_id)


@router.get("/{document_id}/file", response_class=FileResponse, summary="Download / view the original PDF",
            responses={200: {"content": {"application/pdf": {}}}})
def get_file(document_id: DocId, user: CurrentUser, db: DbSession) -> FileResponse:
    """Streamed from disk in chunks (the whole file is never loaded into memory)."""
    document, path = service.file_path(db, user, document_id)
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={
            # inline = show in the browser's PDF viewer; the name is encoded so any characters are safe
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(document.original_filename)}",
            "X-Content-Type-Options": "nosniff",  # browsers must treat it as a PDF, never guess HTML
            "Cache-Control": "private, no-store",  # contracts are private: no shared or disk caching
        },
    )


@router.get("/{document_id}/pages/{page_number}", response_model=PageText, summary="Extracted text of one page")
def get_page(document_id: DocId, page_number: Annotated[int, Path(ge=1)], user: CurrentUser, db: DbSession) -> dict:
    return service.page_text(db, user, document_id, page_number)


@router.get("/{document_id}/chunks", response_model=ChunkPage, summary="Text passages (chunks) of a processed document",
            responses={409: {"description": "TEXT_NOT_READY while processing, PROCESSING_FAILED after a failure"}})
def get_chunks(
    document_id: DocId,
    user: CurrentUser,
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    """What the AI assistant will search (Phase 5): ~900-character passages with the pages they come from."""
    return service.chunks(db, user, document_id, page=page, page_size=page_size)


@router.post("/{document_id}/reprocess", response_model=UploadAccepted, status_code=status.HTTP_202_ACCEPTED,
             summary="Try processing a failed document again")
def reprocess(document_id: DocId, user: CurrentUser, db: DbSession) -> dict:
    return service.reprocess(db, user, document_id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a document")
def delete(document_id: DocId, user: CurrentUser, db: DbSession) -> Response:
    service.delete_document(db, user, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
