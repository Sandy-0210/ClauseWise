"""
One error format for the whole API (docs/api-documentation.md §1):

    { "error": { "code": "CONTRACT_NOT_FOUND", "message": "Contract not found.", "details": null } }

- `code`    — stable, machine-readable; the frontend switches on it (never on the English text).
- `message` — a sentence safe to show to the user.
- `details` — extra data, e.g. which fields failed validation.

FastAPI's own errors (404 unknown route, 405 wrong method, 422 bad input) are converted to the same
shape, so the frontend only ever handles one format. Unexpected crashes become a 500 that hides the
Python traceback from the client (it could reveal file paths or SQL) and logs it with a request id.
"""

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("clausewise")


class AppError(Exception):
    """Raise this in any endpoint: `raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")`."""

    def __init__(self, status_code: int, code: str, message: str, details: Any = None, headers: dict[str, str] | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def error_response(status_code: int, code: str, message: str, details: Any = None, headers: dict[str, str] | None = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details}}
    return JSONResponse(status_code=status_code, content=jsonable_encoder(body), headers=headers)


# Codes for FastAPI/Starlette's built-in HTTP errors.
_HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "NOT_AUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    413: "PAYLOAD_TOO_LARGE",
    429: "TOO_MANY_REQUESTS",
}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        if exc.status_code == 404 and message == "Not Found":
            message = "This address doesn't exist in the API."
        code = _HTTP_CODES.get(exc.status_code, "HTTP_ERROR")
        return error_response(exc.status_code, code, message, headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # A body that isn't JSON at all has no "field" to point at.
        if any(err["type"] == "json_invalid" for err in exc.errors()):
            return error_response(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_JSON", "The request body isn't valid JSON.", None
            )
        # Simplify Pydantic's error list to what a form needs: which field, and what's wrong.
        fields = [
            {
                "field": ".".join(str(part) for part in err["loc"] if part not in ("body", "query", "path")),
                "location": err["loc"][0] if err["loc"] else None,
                "message": err["msg"].removeprefix("Value error, "),
            }
            for err in exc.errors()
        ]
        return error_response(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", "Some fields are invalid.", fields)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.exception("Unhandled error (request_id=%s) on %s %s", request_id, request.method, request.url.path)
        return error_response(
            500,
            "INTERNAL_ERROR",
            "Something went wrong on our side. Please try again.",
            {"request_id": request_id},  # quote this when reporting a problem; it matches the server log
            # Set here too: crashes are answered OUTSIDE the request-id middleware, so it can't add it.
            headers={"X-Request-ID": request_id} if request_id else None,
        )
