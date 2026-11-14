"""
Database connection pool and sessions.

- The ENGINE owns a *pool* of open connections. Opening a MySQL connection is slow
  (network + login), so the pool keeps a few open and lends them out.
- A SESSION is one unit of work: read/write some rows, then commit (save) or roll back (undo).
  Phase 3's API opens one session per HTTP request with get_db().
"""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def make_engine(*, test: bool = False) -> Engine:
    return create_engine(
        get_settings().database_url(test=test),
        pool_pre_ping=True,  # test a pooled connection before use (MySQL closes idle ones after 8 h)
        pool_recycle=3600,   # and replace connections older than 1 hour
        # Every connection works in UTC, so NOW() and CURRENT_TIMESTAMP mean the same moment
        # no matter where the server runs. The frontend converts to local time for display.
        connect_args={"init_command": "SET time_zone = '+00:00'"},
    )


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """One session per request; always closed, even if the request fails."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_session_factory():
    """For work that outlives the request's own session (e.g. saving a stopped chat answer). Tests override it."""
    return SessionLocal
