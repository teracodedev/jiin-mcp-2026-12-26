"""会計年度計算の単体テスト。"""

from datetime import date

import pytest

from jiin_mcp.errors import AppError
from jiin_mcp.utils.dates import today_in_timezone
from jiin_mcp.utils.fiscal_year import (
    calendar_year_range,
    fiscal_year_for,
    fiscal_year_range,
    moving_average,
    require_fiscal_start_month,
)


def test_april_start_boundaries() -> None:
    assert fiscal_year_for(date(2026, 1, 1), 4) == 2025
    assert fiscal_year_for(date(2026, 3, 31), 4) == 2025
    assert fiscal_year_for(date(2026, 4, 1), 4) == 2026
    assert fiscal_year_for(date(2026, 12, 31), 4) == 2026
    start, end = fiscal_year_range(2026, 4)
    assert start == date(2026, 4, 1)
    assert end == date(2027, 3, 31)


def test_january_start_and_leap_day() -> None:
    assert fiscal_year_for(date(2024, 2, 29), 1) == 2024
    start, end = calendar_year_range(2024)
    assert start == date(2024, 1, 1)
    assert end == date(2024, 12, 31)


def test_unconfigured_start_month() -> None:
    with pytest.raises(AppError) as exc:
        require_fiscal_start_month(None)
    assert exc.value.error_code == "FISCAL_YEAR_NOT_CONFIGURED"


def test_tokyo_today() -> None:
    today = today_in_timezone("Asia/Tokyo")
    assert today.isoformat()


def test_moving_average() -> None:
    assert moving_average([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]
