"""
The FastAPI application — the entry point Uvicorn runs:

    cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

`app.main:app` means "in the module app/main.py, the variable named app".
--reload restarts the server when you save a file (development only).

Open http://localhost:8000/docs for interactive documentation generated from this code.
"""

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import error_response, register_error_handlers
from app.core.storage import max_bytes

API_PREFIX = "/api/v1"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app() -> FastAPI:
    """Builds the app. A function (not a global) so tests can create a fresh app."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Contract intelligence API — understand every clause, make smarter decisions.",
        docs_url="/docs",  # Swagger UI: try every endpoint in the browser
        redoc_url="/redoc",  # ReDoc: the same docs as a readable page
        openapi_url=f"{API_PREFIX}/openapi.json",  # the machine-readable API description (Postman can import it)
    )

    # CORS: browsers block a page on localhost:5173 from calling localhost:8000 unless the API allows
    # that origin. We allow ONLY our frontend's origins — never "*" — because requests will carry tokens.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def reject_oversized_bodies(request: Request, call_next):
        """Refuse a too-large upload as soon as its headers arrive, before reading the body.
        (Bodies without a Content-Length are still capped while being stored — see app/core/storage.py.)"""
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > max_bytes() + 1024 * 1024:  # +1 MB for the form's other fields
            limit = settings.max_upload_mb
            return error_response(413, "FILE_TOO_LARGE", f"The file is larger than {limit} MB.", {"max_mb": limit})
        return await call_next(request)

    @app.middleware("http")
    async def add_request_id(request: Request, call_next):
        """Give every request an id (or keep the caller's), echo it in the response, use it in logs."""
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if 0 < len(incoming) <= 64 and incoming.replace("-", "").isalnum() else uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        """Step 8.5: on EVERY answer (added last, so it also covers the early 413 above). Contracts are private, so:
        nosniff        the browser must trust the Content-Type (JSON stays JSON, never guessed to be HTML);
        no framing     no other site can show our pages inside its own (clickjacking);
        no-store       nothing is kept in shared or disk caches (an endpoint may set its own, e.g. the PDF);
        no-referrer    our URLs (which hold ids) are never sent to other sites;
        same-origin    other sites can't load our answers with <img>, <script> or <object>."""
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    register_error_handlers(app)
    app.include_router(api_router, prefix=API_PREFIX)
    return app


app = create_app()
