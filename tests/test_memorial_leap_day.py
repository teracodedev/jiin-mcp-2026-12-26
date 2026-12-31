"""2月29日命日の年忌法要検索テスト。架空の命日だけを使う。"""

from datetime import date

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.services import memorial_service
from jiin_mcp.services.memorial_calculator import occurrence_for, schedule_for


def _settings(policy: str) -> Settings:
    return Settings(
        db_enabled=True,
        db_path=r"C:\dummy.mdb",
        search_enabled=True,
        deceased_search_enabled=True,
        memorial_search_enabled=True,
        memorial_leap_day=policy,
    )


LEAP_DECEASED = {
    "deceased_id": "F90",
    "secular_name": "架空故人",
    "dharma_name": "釋架空",
    "death_date": "2024-02-29",
    "death_year": 2024,
    "age_at_death": 80,
    "household_id": "1",
    "memorial_notice_excluded": False,
    "householder_name": "架空戸主",
}


def _patch_repo(monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, object]]) -> None:
    monkeypatch.setattr(memorial_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(
        memorial_service.deceased_repository,
        "search_deceased",
        lambda settings, **kwargs: rows,
    )
    monkeypatch.setattr(
        memorial_service.deceased_repository,
        "fetch_deceased_batch",
        lambda settings, **kwargs: rows,
    )
    monkeypatch.setattr(
        memorial_service.deceased_repository,
        "get_deceased",
        lambda settings, deceased_id: rows[0],
    )


@pytest.mark.parametrize("policy", ["review", "feb28", "mar01"])
def test_schedule_and_search_agree_on_leap_day(
    monkeypatch: pytest.MonkeyPatch, policy: str
) -> None:
    _patch_repo(monkeypatch, [LEAP_DECEASED])
    settings = _settings(policy)
    schedule = memorial_service.get_memorial_schedule(settings, "F90", from_year=2025, to_year=2025)
    item = schedule["schedule"][0]
    annual = memorial_service.search_memorial_services(
        settings, target_year=2025, memorial_year=1, limit=10
    )
    assert annual["memorials"][0]["memorial_date"] == item["memorial_date"]
    assert annual["memorials"][0]["date_status"] == item["date_status"]


def test_mar01_month_and_day_search(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_repo(monkeypatch, [LEAP_DECEASED])
    settings = _settings("mar01")
    annual = memorial_service.search_memorial_services(settings, target_year=2025, memorial_year=1)
    february = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=2, memorial_year=1
    )
    march = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=3, memorial_year=1
    )
    feb28 = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=2, target_day=28, memorial_year=1
    )
    mar01 = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=3, target_day=1, memorial_year=1
    )
    assert annual["returned_count"] == 1
    assert february["returned_count"] == 0
    assert march["returned_count"] == 1
    assert feb28["returned_count"] == 0
    assert mar01["returned_count"] == 1
    assert mar01["memorials"][0]["memorial_date"] == "2025-03-01"
    assert mar01["memorials"][0]["death_date"] == "2024-02-29"


def test_feb28_month_and_day_search(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_repo(monkeypatch, [LEAP_DECEASED])
    settings = _settings("feb28")
    february = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=2, memorial_year=1
    )
    march = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=3, memorial_year=1
    )
    feb28 = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=2, target_day=28, memorial_year=1
    )
    mar01 = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=3, target_day=1, memorial_year=1
    )
    assert february["returned_count"] == 1
    assert march["returned_count"] == 0
    assert feb28["returned_count"] == 1
    assert mar01["returned_count"] == 0
    assert feb28["memorials"][0]["memorial_date"] == "2025-02-28"


def test_review_does_not_match_unrelated_month_day(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_repo(monkeypatch, [LEAP_DECEASED])
    settings = _settings("review")
    feb1 = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=2, target_day=1, memorial_year=1
    )
    mar28 = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=3, target_day=28, memorial_year=1
    )
    feb28 = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=2, target_day=28, memorial_year=1
    )
    mar01 = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=3, target_day=1, memorial_year=1
    )
    assert feb1["needs_review_count"] == 0
    assert mar28["needs_review_count"] == 0
    assert feb28["needs_review_count"] == 1
    assert mar01["needs_review_count"] == 1


def test_review_keeps_unconfirmed_people_visible(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_repo(monkeypatch, [LEAP_DECEASED])
    settings = _settings("review")
    annual = memorial_service.search_memorial_services(settings, target_year=2025, memorial_year=1)
    february = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=2, memorial_year=1
    )
    march = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=3, memorial_year=1
    )
    assert annual["returned_count"] == 1
    assert annual["memorials"][0]["date_status"] == "needs_review"
    assert annual["memorials"][0]["memorial_date"] is None
    assert february["returned_count"] == 0
    assert march["returned_count"] == 0
    assert february["needs_review_count"] == 1
    assert march["needs_review_count"] == 1
    assert february["needs_review"][0]["deceased_id"] == "F90"


def test_leap_year_target_keeps_february_29() -> None:
    item = occurrence_for(date(2024, 2, 29), 2024, 3, "mar01")
    assert item is not None
    # 三回忌は 2026年。2026年は平年。
    assert item.memorial_date == "2026-03-01"
    leap_target = occurrence_for(date(2020, 2, 29), 2020, 5, "review")
    # 五回忌相当の経過ではなく、うるう年の対象年を直接確認する。
    memorial = occurrence_for(date(2016, 2, 29), 2016, 5, "review")
    assert memorial is not None
    # 2016 + 4 = 2020 は五回忌ではなく、回忌5は経過4年。2020はうるう年。
    assert memorial.target_year == 2020
    assert memorial.memorial_date == "2020-02-29"
    _ = leap_target


@pytest.mark.parametrize("kai", [1, 3, 7, 13])
def test_calculator_policies_for_major_memorials(kai: int) -> None:
    death = date(2024, 2, 29)
    review = occurrence_for(death, 2024, kai, "review")
    feb = occurrence_for(death, 2024, kai, "feb28")
    mar = occurrence_for(death, 2024, kai, "mar01")
    assert review is not None and feb is not None and mar is not None
    if review.target_year % 4 == 0:
        assert review.memorial_date == f"{review.target_year}-02-29"
        return
    assert review.date_status == "needs_review"
    assert feb.memorial_date == f"{feb.target_year}-02-28"
    assert mar.memorial_date == f"{mar.target_year}-03-01"


def test_schedule_for_leap_day_policies() -> None:
    death = date(2024, 2, 29)
    years = (1, 3, 7, 13)
    review = schedule_for(death, 2024, years, "review")
    assert review[0].date_status == "needs_review"
