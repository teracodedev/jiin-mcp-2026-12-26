"""暦年・会計年度・納付対象年度を区別する。開始月未設定なら会計年度を確定しない。"""

from __future__ import annotations

from calendar import monthrange
from datetime import date

from jiin_mcp.errors import app_error


def require_fiscal_start_month(start_month: int | None) -> int:
    if start_month is None:
        raise app_error("FISCAL_YEAR_NOT_CONFIGURED")
    if (
        not isinstance(start_month, int)
        or isinstance(start_month, bool)
        or not 1 <= start_month <= 12
    ):
        raise app_error("INVALID_FISCAL_YEAR", "会計年度の開始月が不正です。")
    return start_month


def fiscal_year_for(day: date, start_month: int) -> int:
    start = require_fiscal_start_month(start_month)
    if start == 1:
        return day.year
    if day.month >= start:
        return day.year
    return day.year - 1


def fiscal_year_range(fiscal_year: int, start_month: int) -> tuple[date, date]:
    start = require_fiscal_start_month(start_month)
    if not isinstance(fiscal_year, int) or isinstance(fiscal_year, bool):
        raise app_error("INVALID_FISCAL_YEAR")
    if fiscal_year < 1000 or fiscal_year > 2100:
        raise app_error("INVALID_FISCAL_YEAR")
    start_date = date(fiscal_year, start, 1)
    if start == 1:
        end_date = date(fiscal_year, 12, 31)
    else:
        end_year = fiscal_year + 1
        end_month = start - 1
        end_date = date(end_year, end_month, monthrange(end_year, end_month)[1])
    return start_date, end_date


def calendar_year_range(year: int) -> tuple[date, date]:
    if not isinstance(year, int) or isinstance(year, bool) or year < 1000 or year > 2100:
        raise app_error("INVALID_YEAR")
    return date(year, 1, 1), date(year, 12, 31)


def month_range(year: int, month: int) -> tuple[date, date]:
    if month < 1 or month > 12:
        raise app_error("INVALID_DATE", "月の指定が不正です。")
    last = monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)


def moving_average(values: list[float | int | str | None], window: int) -> list[float | None]:
    if window < 1:
        raise app_error("INVALID_STATISTICS_METRIC", "移動平均の期間が不正です。")
    result: list[float | None] = []
    for index in range(len(values)):
        if index + 1 < window:
            result.append(None)
            continue
        chunk = values[index + 1 - window : index + 1]
        if any(item is None for item in chunk):
            result.append(None)
            continue
        result.append(sum(float(item) for item in chunk) / window)
    return result
