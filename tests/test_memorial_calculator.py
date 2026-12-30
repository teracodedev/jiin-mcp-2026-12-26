"""年忌法要計算の単体テスト。架空の命日だけを使う。"""

from datetime import date

from jiin_mcp.services.memorial_calculator import (
    death_year_for,
    death_years_for_target,
    memorial_name,
    occurrence_for,
    schedule_for,
    target_year_for,
)

DEATH = date(2026, 5, 20)
YEARS = (1, 3, 7, 13, 17, 25, 33, 50)


def test_memorial_dates_from_example() -> None:
    expected = {
        1: "2027-05-20",
        3: "2028-05-20",
        7: "2032-05-20",
        13: "2038-05-20",
        17: "2042-05-20",
        25: "2050-05-20",
        33: "2058-05-20",
        50: "2075-05-20",
    }
    schedule = schedule_for(DEATH, 2026, YEARS)
    got = {item.memorial_year: item.memorial_date for item in schedule}
    assert got == expected
    assert schedule[0].memorial_name == "一周忌"
    assert "一回忌" not in {item.memorial_name for item in schedule}


def test_reverse_death_years_for_2027() -> None:
    mapping = death_years_for_target(2027, YEARS)
    assert mapping == {
        1: 2026,
        3: 2025,
        7: 2021,
        13: 2015,
        17: 2011,
        25: 2003,
        33: 1995,
        50: 1978,
    }


def test_hundredth_and_custom_years() -> None:
    assert memorial_name(100) == "百回忌"
    assert target_year_for(1926, 100) == 2025
    custom = schedule_for(DEATH, 2026, (1, 23, 27))
    assert [item.memorial_year for item in custom] == [1, 23, 27]
    excluded = schedule_for(DEATH, 2026, (1, 3))
    assert [item.memorial_year for item in excluded] == [1, 3]


def test_leap_day_requires_review_by_default() -> None:
    item = occurrence_for(date(2024, 2, 29), 2024, 1, "review")
    assert item is not None
    assert item.memorial_date is None
    assert item.date_status == "needs_review"


def test_leap_day_policies() -> None:
    feb = occurrence_for(date(2024, 2, 29), 2024, 1, "feb28")
    mar = occurrence_for(date(2024, 2, 29), 2024, 1, "mar01")
    assert feb is not None and feb.memorial_date == "2025-02-28"
    assert mar is not None and mar.memorial_date == "2025-03-01"


def test_year_only_does_not_invent_month_day() -> None:
    item = occurrence_for(None, 2020, 7, "review")
    assert item is not None
    assert item.target_year == 2026
    assert item.memorial_date is None
    assert item.date_status == "year_only"


def test_null_death_year_returns_none() -> None:
    assert occurrence_for(None, None, 1) is None


def test_month_end_and_year_boundary() -> None:
    item = occurrence_for(date(2024, 12, 31), 2024, 1)
    assert item is not None
    assert item.memorial_date == "2025-12-31"
    assert death_year_for(2027, 1) == 2026
