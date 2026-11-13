"""
Shared test setup (pytest loads this file automatically).

Every test runs against clausewise_test — never the real database — and inside a transaction
that is ROLLED BACK at the end. So tests can insert, update and delete freely, run in any order,
and leave the database exactly as they found it.
"""

import argparse
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine
from sqlalchemy.orm import Session

from app.db.session import make_engine

BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config() -> Config:
    """Alembic config aimed at the TEST database (same as `alembic -x db=test …`)."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.cmd_opts = argparse.Namespace(x=["db=test"])
    return cfg


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """Created once per test run: brings clausewise_test up to the latest migration first."""
    command.upgrade(alembic_config(), "head")
    eng = make_engine(test=True)
    assert eng.url.database == "clausewise_test", "tests must never run against the real database"
    yield eng
    eng.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    conn = engine.connect()
    outer = conn.begin()
    yield conn
    outer.rollback()  # undo everything the test did
    conn.close()


@pytest.fixture
def db(connection: Connection) -> Iterator[Session]:
    """
    An ORM session inside the test's transaction. `create_savepoint` means a session.commit()
    in the code under test only releases a SAVEPOINT — the outer transaction still rolls back.
    """
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
