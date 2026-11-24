"""
Alembic runs this file for every command (revision, upgrade, downgrade…).

It connects Alembic to two things:
1. target_metadata = our models (app.models). `alembic revision --autogenerate` compares
   these with the real database and writes the difference as a migration script.
2. The database URL, built from backend/.env by app.core.config — so the password never
   appears in alembic.ini or any committed file.

Choose the database with -x:   alembic upgrade head            → clausewise (default)
                               alembic -x db=test upgrade head  → clausewise_test
                               alembic -x db=migrations …       → clausewise_migrations (step 8.3: kept empty,
                                                                  for tests/test_migrations.py)
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import get_settings
from app.models import Base  # importing the package registers all 22 tables

config = context.config
if config.config_file_name is not None:
    # disable_existing_loggers=False: by default fileConfig silences every logger that already exists,
    # so running migrations (as the tests do first) would hide the app's own log messages.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

target_db = context.get_x_argument(as_dictionary=True).get("db")
db_url = get_settings().database_url(test=target_db == "test", migrations=target_db == "migrations")

# Options shared by online and offline mode.
COMPARE_OPTIONS = dict(
    target_metadata=target_metadata,
    compare_type=True,            # notice column type changes (e.g. VARCHAR(120) → VARCHAR(160))
    compare_server_default=True,  # notice changed DEFAULT values
)


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: print the SQL instead of running it (useful for review)."""
    context.configure(url=db_url, literal_binds=True, dialect_opts={"paramstyle": "named"}, **COMPARE_OPTIONS)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(
        db_url,
        poolclass=pool.NullPool,  # a migration is a one-off command: no need to keep connections open
        connect_args={"init_command": "SET time_zone = '+00:00'"},  # same UTC rule as the app
    )
    with engine.connect() as connection:
        context.configure(connection=connection, **COMPARE_OPTIONS)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
