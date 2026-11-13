"""
Authentication endpoints — /api/v1/auth/…

Step 3.2: register. (Step 3.3 adds login, me, refresh and logout.)
"""

from fastapi import APIRouter, status

from app.api.deps import DbSession
from app.schemas.user import RegisterRequest, UserOut
from app.services.users import register_user

router = APIRouter(prefix="/auth", tags=["Auth"])

ERROR_EXAMPLE = {
    "error": {"code": "EMAIL_TAKEN", "message": "An account with this email already exists. Sign in instead.", "details": None}
}


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
    responses={
        409: {"description": "Email already registered", "content": {"application/json": {"example": ERROR_EXAMPLE}}},
        422: {"description": "Invalid fields (see error.details)"},
    },
)
def register(body: RegisterRequest, db: DbSession) -> UserOut:
    """
    `body: RegisterRequest` tells FastAPI: read the JSON body and validate it with RegisterRequest.
    If validation fails, FastAPI answers 422 and this function never runs.

    Why POST: it CREATES something and isn't safe to repeat (a second call gets 409).
    Why 201 Created (not 200): the standard way to say "a new resource now exists".
    """
    user = register_user(db, body)
    return UserOut.model_validate(user)

