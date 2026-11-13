"""
Reusable dependencies for endpoints.

`Annotated[Session, Depends(get_db)]` packs "this is a Session, and FastAPI should get it by calling
get_db()" into one name. Endpoints then just write `db: DbSession`.
(Later steps add CurrentUser here: "the signed-in user, or a 401".)
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.session import get_db

DbSession = Annotated[Session, Depends(get_db)]
