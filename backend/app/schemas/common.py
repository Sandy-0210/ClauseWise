"""Types shared by many schemas."""

from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator


def _as_utc(value: datetime) -> datetime:
    # MySQL DATETIME has no time zone; we store UTC (see app/db/session.py). Marking it as UTC
    # makes the JSON end in "Z" ("2026-11-13T13:02:20Z"), so browsers convert it to local time
    # correctly. Without the marker, India would read 13:02 UTC as 13:02 IST — 5½ hours off.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


UtcDateTime = Annotated[datetime, AfterValidator(_as_utc)]
