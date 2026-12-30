"""日付処理。日本時間を基準にし、命日の原文は変更しない。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from datetime import timezone as dt_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from jiin_mcp.errors import app_error

_TOKYO = dt_timezone(timedelta(hours=9), name="Asia/Tokyo")


def resolve_timezone(name: str) -> dt_timezone | ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        if name in {"Asia/Tokyo", "Japan"}:
            return _TOKYO
        raise


def now_in_timezone(timezone: str) -> datetime:
    return datetime.now(resolve_timezone(timezone))


def today_in_timezone(timezone: str) -> date:
    return now_in_timezone(timezone).date()


def parse_iso_date(value: str) -> date:
    text = value.strip()
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise app_error("INVALID_DATE") from None
    if parsed.isoformat() != text:
        raise app_error("INVALID_DATE")
    return parsed


def parse_year(value: int, *, minimum: int = 1000, maximum: int = 2100) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise app_error("INVALID_YEAR")
    if not minimum <= value <= maximum:
        raise app_error("INVALID_YEAR")
    return value


def as_date(value: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
    return None


def western_year_from_era(era_start_year: int | None, era_year: int | None) -> int | None:
    if era_start_year is None or era_year is None:
        return None
    if era_year <= 0:
        return None
    return era_start_year + era_year - 1


def reconstruct_death_date(
    stored: object,
    era_start_year: int | None,
    era_year: int | None,
    month: int | None,
    day: int | None,
) -> tuple[date | None, int | None, bool]:
    """命日、没年、月日不明かどうかを返す。捏造した月日は作らない。"""
    stored_date = as_date(stored)
    if stored_date is not None:
        return stored_date, stored_date.year, False

    western_year = western_year_from_era(era_start_year, era_year)
    if western_year is None:
        return None, None, True
    if month is None or day is None or month <= 0 or day <= 0:
        return None, western_year, True
    try:
        return date(western_year, month, day), western_year, False
    except ValueError:
        return None, western_year, True
