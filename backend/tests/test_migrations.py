"""
Step 8.3 — every migration, up and down, on an EMPTY database (clausewise_migrations).

The rest of the suite only ever upgrades clausewise_test to the latest version, so a broken downgrade, or an upgrade
that fails on a database that already holds data, would never be noticed. Here:

1. start from nothing, go up ONE migration at a time and record the schema after each;
2. at the latest version the schema must match the models exactly (`alembic check`);
3. go down one at a time: after each step the schema must be exactly what it was on the way up;
4. at the bottom only Alembic's own bookkeeping table may be left; then up and down once more (nothing left behind);
5. rows written at the FIRST version must survive every later migration (and old explanations get their label).

The database is left empty. Set it up once (as MySQL root):
    CREATE DATABASE clausewise_migrations CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
    GRANT ALL PRIVILEGES ON clausewise_migrations.* TO 'clausewise_app'@'localhost';
"""

import argparse
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.models import Base
from tests.conftest import BACKEND_DIR


def migrations_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.cmd_opts = argparse.Namespace(x=["db=migrations"])
    return cfg


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    eng = create_engine(get_settings().database_url(migrations=True), connect_args={"init_command": "SET time_zone = '+00:00'"})
    assert eng.url.database == "clausewise_migrations"
    try:
        eng.connect().close()
    except OperationalError as exc:
        pytest.skip(f"clausewise_migrations is not set up (see this file's docstring): {exc.orig}")
    command.downgrade(migrations_config(), "base")  # a run that crashed half-way may have left tables
    yield eng
    command.downgrade(migrations_config(), "base")  # leave it empty
    eng.dispose()


def revisions() -> list[str]:
    """Oldest first."""
    return [r.revision for r in reversed(list(ScriptDirectory.from_config(migrations_config()).walk_revisions()))]


def schema(conn: Connection) -> dict[str, list[tuple]]:
    """Everything a migration can change: tables, columns (type, null, default), indexes, foreign keys, checks."""
    q = lambda sql: [tuple(r) for r in conn.execute(text(sql)).all()]  # noqa: E731
    where = "TABLE_SCHEMA = DATABASE()"
    return {
        "tables": q(f"SELECT TABLE_NAME, ENGINE, TABLE_COLLATION FROM information_schema.TABLES WHERE {where} ORDER BY 1"),
        "columns": q(f"SELECT TABLE_NAME, COLUMN_NAME, ORDINAL_POSITION, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, EXTRA "
                     f"FROM information_schema.COLUMNS WHERE {where} ORDER BY 1, 3"),
        "indexes": q(f"SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE, SEQ_IN_INDEX, COLUMN_NAME "
                     f"FROM information_schema.STATISTICS WHERE {where} ORDER BY 1, 2, 4"),
        "foreign_keys": q("SELECT CONSTRAINT_NAME, TABLE_NAME, REFERENCED_TABLE_NAME, UPDATE_RULE, DELETE_RULE "
                          "FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA = DATABASE() ORDER BY 1"),
        "checks": q("SELECT c.CONSTRAINT_NAME, c.CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS c "
                    "WHERE c.CONSTRAINT_SCHEMA = DATABASE() ORDER BY 1"),
    }


def tables(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        return {t[0] for t in schema(conn)["tables"]}


def test_every_migration_goes_up_and_down_cleanly(engine: Engine):
    cfg, chain = migrations_config(), revisions()
    assert len(chain) >= 5 and tables(engine) <= {"alembic_version"}  # starts empty
    seen: list[dict] = []
    for rev in chain:
        command.upgrade(cfg, rev)
        with engine.connect() as conn:
            seen.append(schema(conn))
    assert tables(engine) == {t.name for t in Base.metadata.sorted_tables} | {"alembic_version"}
    command.check(cfg)  # the migrated database matches the models: no column, index or constraint missing

    for i in range(len(chain) - 1, 0, -1):
        command.downgrade(cfg, chain[i - 1])
        with engine.connect() as conn:
            assert schema(conn) == seen[i - 1], f"downgrade from {chain[i]} did not restore the schema of {chain[i - 1]}"
    command.downgrade(cfg, "base")
    assert tables(engine) == {"alembic_version"}

    command.upgrade(cfg, "head")  # a second round: nothing was left behind that would break it
    with engine.connect() as conn:
        assert schema(conn) == seen[-1]
    command.downgrade(cfg, "base")
    assert tables(engine) == {"alembic_version"}


def test_data_written_at_the_first_version_survives_every_upgrade(engine: Engine):
    cfg, chain = migrations_config(), revisions()
    command.upgrade(cfg, chain[0])
    with engine.begin() as conn:  # rows in each table a later migration changes, with only the first version's columns
        conn.execute(text("INSERT INTO users (id, email, password_hash, full_name) VALUES (1, 'old@example.com', 'x', 'Old User')"))
        conn.execute(text("INSERT INTO contracts (id, user_id, title, contract_type) VALUES (1, 1, 'Old lease', 'rental')"))
        conn.execute(text("INSERT INTO documents (id, contract_id, original_filename, stored_filename, file_size_bytes, sha256_hash) "
                          "VALUES (1, 1, 'lease.pdf', 'a.pdf', 10, REPEAT('a', 64))"))
        conn.execute(text("INSERT INTO processing_jobs (id, document_id) VALUES (1, 1)"))
        conn.execute(text("INSERT INTO document_pages (document_id, page_number, text) VALUES (1, 1, 'Rent is Rs. 25,000.')"))
        conn.execute(text("INSERT INTO clauses (contract_id, clause_type, title, original_text, plain_english, page_number) VALUES "
                          "(1, 'payment', 'Rent', 'Rent is Rs. 25,000.', 'You pay Rs. 25,000 a month.', 1), "
                          "(1, 'other', 'Notices', 'Notices in writing.', NULL, 1)"))
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        job = conn.execute(text("SELECT attempts, worker_id, heartbeat_at, run_after FROM processing_jobs WHERE id = 1")).one()
        assert tuple(job) == (0, None, None, None)  # new columns take their defaults
        assert conn.execute(text("SELECT text, ocr_confidence FROM document_pages")).one() == ("Rent is Rs. 25,000.", None)
        labels = conn.execute(text("SELECT title, plain_english_source FROM clauses ORDER BY title")).all()
        assert [tuple(r) for r in labels] == [("Notices", None), ("Rent", "ai")]  # an old explanation is labelled
    command.downgrade(cfg, "base")  # every downgrade works with rows in the tables too
    assert tables(engine) == {"alembic_version"}
