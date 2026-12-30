"""日付と和暦換算のテスト。"""

from datetime import date, datetime

from jiin_mcp.utils.dates import reconstruct_death_date, western_year_from_era


def test_western_year_from_era() -> None:
    assert western_year_from_era(1926, 1) == 1926
    assert western_year_from_era(2019, 8) == 2026


def test_reconstruct_prefers_datetime() -> None:
    death, year, incomplete = reconstruct_death_date(datetime(2021, 5, 20, 0, 0), 2019, 3, 5, 20)
    assert death == date(2021, 5, 20)
    assert year == 2021
    assert incomplete is False


def test_reconstruct_from_era_parts() -> None:
    death, year, incomplete = reconstruct_death_date(None, 2019, 3, 5, 20)
    assert death == date(2021, 5, 20)
    assert year == 2021
    assert incomplete is False


def test_year_only_when_month_missing() -> None:
    death, year, incomplete = reconstruct_death_date(None, 2019, 3, None, None)
    assert death is None
    assert year == 2021
    assert incomplete is True
