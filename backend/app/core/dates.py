"""What day is it? One answer for the whole backend (see APP_TIMEZONE in config)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def today() -> date:
    return datetime.now(ZoneInfo(get_settings().app_timezone)).date()


def days_until(day: date) -> int:
    return (day - today()).days
