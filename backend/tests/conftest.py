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
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine
from sqlalchemy.orm import Session

from app.db.session import get_db, get_session_factory, make_engine
from app.main import create_app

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


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """
    Calls the API in-process (no real server needed). The app's get_db dependency is swapped for
    the test session, so API calls hit clausewise_test inside the test's rolled-back transaction.
    """
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    # work outside the request (a stopped chat answer) also stays inside the test's transaction
    app.dependency_overrides[get_session_factory] = lambda: (lambda: Session(bind=db.get_bind(), join_transaction_mode="create_savepoint"))
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def vector_store_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Every test gets its own empty ChromaDB folder: the real storage/chroma index is never touched."""
    from app.core.config import get_settings
    from app.rag import vector_store

    folder = tmp_path / "chroma"
    monkeypatch.setattr(get_settings(), "chroma_mode", "embedded")  # one process: no server needed
    monkeypatch.setattr(get_settings(), "chroma_dir", str(folder))
    vector_store._store.cache_clear()
    yield folder
    vector_store._store.cache_clear()


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never call Ollama or Gemini: the worker's analysis gets the scripted fake LLM."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_provider", "fake")


@pytest.fixture(autouse=True)
def fresh_rate_limits() -> Iterator[None]:
    """Step 8.6: the limits stay ON in every test (as in real use), but each test starts with empty counts."""
    from app.core.rate_limit import limiter

    limiter.reset()
    yield
    limiter.reset()
