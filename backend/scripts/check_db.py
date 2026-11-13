"""
Checks the whole chain: backend/.env -> settings -> PyMySQL driver -> MySQL server.

Run from the backend folder:
    .venv/bin/python -m scripts.check_db
"""

import sys

from sqlalchemy import text
from sqlalchemy.exc import OperationalError


def main() -> int:
    try:
        from app.core.config import SettingsError, get_settings  # noqa: F401
        from app.db.session import engine
    except Exception as exc:  # SettingsError is raised while importing session.py
        print(f"✗ {exc}")
        return 1

    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT VERSION(), CURRENT_USER(), DATABASE(), @@character_set_database, @@collation_database")
            ).one()
    except OperationalError as exc:
        # exc.orig is the driver's error, e.g. (1045, "Access denied ...") or (2003, "Can't connect ...")
        code = exc.orig.args[0] if exc.orig and exc.orig.args else "?"
        hints = {
            1045: "Wrong DB_USER or DB_PASSWORD in backend/.env.",
            1049: "The database doesn't exist — run the CREATE DATABASE step.",
            2003: "MySQL isn't running — start it with: sudo /usr/local/mysql/support-files/mysql.server start",
        }
        print(f"✗ Could not connect to MySQL (error {code}). {hints.get(code, str(exc.orig))}")
        return 1

    version, user, database, charset, collation = row
    print(f"✓ Connected to MySQL {version} as {user}")
    print(f"  database: {database}  charset: {charset}  collation: {collation}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
