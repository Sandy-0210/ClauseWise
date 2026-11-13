"""
The signed-in user's own account — /api/v1/users/me/…

    PATCH  /users/me                         profile (name, email, organisation, theme)  → 200
    POST   /users/me/change-password         also signs out other devices                → 200
    GET    /users/me/settings                notification + AI preferences               → 200
    PATCH  /users/me/settings                change some                                 → 200
    GET    /users/me/sessions                where I'm signed in                         → 200
    POST   /users/me/sessions/revoke-others  sign out everywhere else                    → 200
    DELETE /users/me/sessions/{id}           sign out one device                         → 204
    GET    /users/me/export                  all my data as a JSON file                  → 200
    DELETE /users/me                         delete my account (email + password)        → 204

"me" instead of an id: you can only ever manage YOUR account, so there is no id to guess.
"""

import json
from typing import Annotated

from fastapi import APIRouter, Path, Response, status
from fastapi.encoders import jsonable_encoder

from app.api.deps import CurrentSessionId, CurrentUser, DbSession
from app.schemas.account import (
    AccountDeletion,
    PasswordChange,
    ProfileUpdate,
    RevokedCount,
    SessionOut,
    SettingsOut,
    SettingsPatch,
)
from app.schemas.user import UserOut
from app.services import account as service

router = APIRouter(prefix="/users/me", tags=["My account"])


@router.patch("", response_model=UserOut, summary="Update my profile")
def update_profile(body: ProfileUpdate, user: CurrentUser, db: DbSession) -> UserOut:
    return UserOut.model_validate(service.update_profile(db, user, body))


@router.post("/change-password", response_model=RevokedCount, summary="Change my password")
def change_password(body: PasswordChange, user: CurrentUser, db: DbSession, session_id: CurrentSessionId) -> RevokedCount:
    """Keeps this device signed in; every other device is signed out (`revoked` says how many)."""
    return RevokedCount(revoked=service.change_password(db, user, body, session_id))


@router.get("/settings", response_model=SettingsOut, summary="My preferences")
def get_settings(user: CurrentUser, db: DbSession) -> dict:
    return service.settings_out(service.get_settings(db, user))


@router.patch("/settings", response_model=SettingsOut, summary="Change some preferences")
def update_settings(body: SettingsPatch, user: CurrentUser, db: DbSession) -> dict:
    return service.settings_out(service.update_settings(db, user, body))


@router.get("/sessions", response_model=list[SessionOut], summary="Where I'm signed in")
def sessions(user: CurrentUser, db: DbSession, session_id: CurrentSessionId) -> list[dict]:
    return service.list_sessions(db, user, session_id)


@router.post("/sessions/revoke-others", response_model=RevokedCount, summary="Sign out all other devices")
def revoke_others(user: CurrentUser, db: DbSession, session_id: CurrentSessionId) -> RevokedCount:
    revoked = service.revoke_sessions(db, user, keep=session_id)
    db.commit()
    return RevokedCount(revoked=revoked)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out one device")
def revoke_one(session_id: Annotated[int, Path(gt=0)], user: CurrentUser, db: DbSession) -> Response:
    service.revoke_session(db, user, session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/export", summary="Download all my data (JSON)", response_class=Response,
            responses={200: {"content": {"application/json": {}}, "description": "A JSON file"}})
def export(user: CurrentUser, db: DbSession) -> Response:
    """Content-Disposition: attachment → the browser saves a file instead of showing the JSON."""
    body = json.dumps(jsonable_encoder(service.export_data(db, user)), indent=2, ensure_ascii=False)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="clausewise-export.json"'})


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, summary="Delete my account and all my data")
def delete_account(body: AccountDeletion, user: CurrentUser, db: DbSession) -> Response:
    service.delete_account(db, user, body)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
