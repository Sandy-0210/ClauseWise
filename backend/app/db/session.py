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
