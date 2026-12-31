"""年忌法要の計算。データベース接続は不要。"""

from __future__ import annotations

from calendar import isleap
from dataclasses import dataclass
from datetime import date

from jiin_mcp.errors import app_error

_KANJI_DIGITS = "零一二三四五六七八九"


@dataclass(frozen=True)
class MemorialOccurrence:
    memorial_year: int
    memorial_name: str
    target_year: int
    memorial_date: str | None
    elapsed_years: int
    date_status: str
    leap_day_policy: str | None = None


def elapsed_years_for(memorial_year: int) -> int:
    if memorial_year < 1:
        raise app_error("INVALID_MEMORIAL_YEAR")
    if memorial_year == 1:
        return 1
    return memorial_year - 1


def memorial_year_from_elapsed(elapsed_years: int) -> int | None:
    if elapsed_years == 1:
        return 1
    if elapsed_years >= 2:
        return elapsed_years + 1
    return None


def kanji_number(value: int) -> str:
    if value <= 10:
        special = {10: "十"}
        if value in special:
            return special[value]
        return _KANJI_DIGITS[value]
    if value < 20:
        return "十" + _KANJI_DIGITS[value - 10]
    if value < 100:
        tens, ones = divmod(value, 10)
        text = _KANJI_DIGITS[tens] + "十"
        if ones:
            text += _KANJI_DIGITS[ones]
        return text
    if value == 100:
        return "百"
    return str(value)


def memorial_name(memorial_year: int) -> str:
    if memorial_year == 1:
        return "一周忌"
    return f"{kanji_number(memorial_year)}回忌"


def target_year_for(death_year: int, memorial_year: int) -> int:
    return death_year + elapsed_years_for(memorial_year)


def death_year_for(target_year: int, memorial_year: int) -> int:
    return target_year - elapsed_years_for(memorial_year)


def death_years_for_target(target_year: int, memorial_years: tuple[int, ...]) -> dict[int, int]:
    return {year: death_year_for(target_year, year) for year in memorial_years}


def _memorial_calendar_date(
    death: date, target_year: int, leap_day_policy: str
) -> tuple[date | None, str, str | None]:
    if death.month == 2 and death.day == 29 and not isleap(target_year):
        if leap_day_policy == "feb28":
            return date(target_year, 2, 28), "adjusted", "feb28"
        if leap_day_policy == "mar01":
            return date(target_year, 3, 1), "adjusted", "mar01"
        return None, "needs_review", "review"
    try:
        return date(target_year, death.month, death.day), "ok", None
    except ValueError:
        return None, "invalid", None


def occurrence_for(
    death: date | None,
    death_year: int | None,
    memorial_year: int,
    leap_day_policy: str = "review",
) -> MemorialOccurrence | None:
    if death_year is None:
        return None
    target = target_year_for(death_year, memorial_year)
    if death is None:
        return MemorialOccurrence(
            memorial_year=memorial_year,
            memorial_name=memorial_name(memorial_year),
            target_year=target,
            memorial_date=None,
            elapsed_years=elapsed_years_for(memorial_year),
            date_status="year_only",
        )
    memorial_date, status, policy = _memorial_calendar_date(death, target, leap_day_policy)
    return MemorialOccurrence(
        memorial_year=memorial_year,
        memorial_name=memorial_name(memorial_year),
        target_year=target,
        memorial_date=memorial_date.isoformat() if memorial_date else None,
        elapsed_years=elapsed_years_for(memorial_year),
        date_status=status,
        leap_day_policy=policy,
    )


def schedule_for(
    death: date | None,
    death_year: int | None,
    memorial_years: tuple[int, ...],
    leap_day_policy: str = "review",
    from_year: int | None = None,
    to_year: int | None = None,
) -> list[MemorialOccurrence]:
    items: list[MemorialOccurrence] = []
    for memorial_year in memorial_years:
        item = occurrence_for(death, death_year, memorial_year, leap_day_policy)
        if item is None:
            continue
        if from_year is not None and item.target_year < from_year:
            continue
        if to_year is not None and item.target_year > to_year:
            continue
        items.append(item)
    return items


def occurrence_matches_period(
    occurrence: MemorialOccurrence,
    target_month: int | None,
    target_day: int | None,
) -> bool:
    """年忌基準日が指定の月・日に一致するか。命日の月日は使わない。"""
    if target_month is None and target_day is None:
        return True
    if occurrence.memorial_date is None:
        return False
    memorial = date.fromisoformat(occurrence.memorial_date)
    month_ok = target_month is None or memorial.month == target_month
    day_ok = target_day is None or memorial.day == target_day
    return month_ok and day_ok


def leap_day_review_relevant(
    death: date | None,
    target_year: int,
    leap_day_policy: str,
    target_month: int | None,
    target_day: int | None,
) -> bool:
    if death is None or leap_day_policy != "review":
        return False
    if death.month != 2 or death.day != 29 or isleap(target_year):
        return False
    if target_month is None and target_day is None:
        return False
    # 2月28日・2月29日・3月1日は独立した条件として扱う。
    if target_month == 2:
        if target_day is None:
            return True
        return target_day in {28, 29}
    if target_month == 3:
        if target_day is None:
            return True
        return target_day == 1
    return False


def period_label(target_year: int, current_year: int) -> str:
    if target_year < current_year:
        return "past"
    if target_year == current_year:
        return "current"
    return "future"
