"""和暦のみで保存された命日の期間検索。架空の日付だけを使う。"""

from __future__ import annotations

import pytest
from access_support import BASE_SCHEMA, prepare_access_db

from jiin_mcp.config import Settings
from jiin_mcp.services import deceased_service, memorial_service

DATE_SCHEMA = [
    *BASE_SCHEMA,
    "INSERT INTO [UTB001_戸主] ([台帳ID],[氏名],[台帳区分]) VALUES (1, '架空　戸主', 1)",
    # 日時型のみ
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[家族区分],[命日]) "
    "VALUES (21, 1, '日時太郎', 1, #1989-01-07#)",
    # 和暦のみ: 昭和64年1月7日
    "INSERT INTO [UTB002_家族] "
    "([家族ID],[台帳ID],[氏名],[家族区分],[元号ID],[命日年],[命日月],[命日日]) "
    "VALUES (22, 1, '和暦花子', 1, 100, 64, 1, 7)",
    # 両方登録
    "INSERT INTO [UTB002_家族] "
    "([家族ID],[台帳ID],[氏名],[家族区分],[命日],[元号ID],[命日年],[命日月],[命日日]) "
    "VALUES (23, 1, '両方一郎', 1, #1989-01-08#, 200, 1, 1, 8)",
    # 平成31年4月30日（和暦のみ）
    "INSERT INTO [UTB002_家族] "
    "([家族ID],[台帳ID],[氏名],[家族区分],[元号ID],[命日年],[命日月],[命日日]) "
    "VALUES (24, 1, '平成末', 1, 200, 31, 4, 30)",
    # 令和元年5月1日（和暦のみ）
    "INSERT INTO [UTB002_家族] "
    "([家族ID],[台帳ID],[氏名],[家族区分],[元号ID],[命日年],[命日月],[命日日]) "
    "VALUES (25, 1, '令和始', 1, 261, 1, 5, 1)",
    # 令和6年2月29日
    "INSERT INTO [UTB002_家族] "
    "([家族ID],[台帳ID],[氏名],[家族区分],[元号ID],[命日年],[命日月],[命日日]) "
    "VALUES (26, 1, '閏日', 1, 261, 6, 2, 29)",
    # 日時型に時刻あり
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[家族区分],[命日]) "
    "VALUES (27, 1, '時刻あり', 1, #2019-05-01 15:30:00#)",
    # 没年のみ
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[家族区分],[元号ID],[命日年]) "
    "VALUES (28, 1, '年のみ', 1, 261, 1)",
    # 存在しない日付
    "INSERT INTO [UTB002_家族] "
    "([家族ID],[台帳ID],[氏名],[家族区分],[元号ID],[命日年],[命日月],[命日日]) "
    "VALUES (29, 1, '不正日', 1, 261, 1, 2, 30)",
    # 元号マスターにない
    "INSERT INTO [UTB002_家族] "
    "([家族ID],[台帳ID],[氏名],[家族区分],[元号ID],[命日年],[命日月],[命日日]) "
    "VALUES (30, 1, '元号不明', 1, 999, 1, 5, 1)",
]


@pytest.fixture(scope="module")
def date_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return prepare_access_db(tmp_path_factory, "death_dates", DATE_SCHEMA)


def _ids(settings: Settings, **kwargs: object) -> list[str]:
    result = deceased_service.search_deceased(settings, **kwargs)  # type: ignore[arg-type]
    return [item["deceased_id"] for item in result["deceased"]]


def test_exact_date_matches_datetime_and_wareki(date_settings: Settings) -> None:
    assert set(_ids(date_settings, death_date="1989-01-07")) == {"F21", "F22"}
    assert "F23" in _ids(date_settings, death_date="1989-01-08")


def test_wareki_only_records_are_in_range_search(date_settings: Settings) -> None:
    ids = _ids(date_settings, death_date_from="1989-01-07", death_date_to="1989-01-08")
    assert set(ids) >= {"F21", "F22", "F23"}


def test_era_boundary_range(date_settings: Settings) -> None:
    ids = _ids(date_settings, death_date_from="2019-04-30", death_date_to="2019-05-01")
    assert set(ids) >= {"F24", "F25", "F27"}


def test_datetime_with_time_is_included_on_end_date(date_settings: Settings) -> None:
    ids = _ids(date_settings, death_date_from="2019-05-01", death_date_to="2019-05-01")
    assert "F27" in ids
    assert "F25" in ids


def test_incomplete_and_invalid_dates_are_not_invented(date_settings: Settings) -> None:
    ranged = _ids(date_settings, death_date_from="2019-01-01", death_date_to="2019-12-31")
    assert "F28" not in ranged
    assert "F29" not in ranged
    assert "F30" not in ranged
    year_only = deceased_service.search_deceased(date_settings, death_year=2019)
    year_ids = [item["deceased_id"] for item in year_only["deceased"]]
    assert "F28" in year_ids
    detail = deceased_service.get_deceased(date_settings, "F28")
    assert detail["death_date"] is None
    assert detail["death_year"] == 2019


def test_leap_day_exact_and_range(date_settings: Settings) -> None:
    assert _ids(date_settings, death_date="2024-02-29") == ["F26"]
    assert "F26" in _ids(date_settings, death_date_from="2024-02-28", death_date_to="2024-03-01")


def test_memorial_year_search_matches_death_year(date_settings: Settings) -> None:
    memorials = memorial_service.search_memorial_services(
        date_settings, target_year=2020, memorial_year=1, limit=50
    )
    ids = {item["deceased_id"] for item in memorials["memorials"]}
    deceased = set(_ids(date_settings, death_year=2019, limit=50))
    assert ids <= deceased
    assert {"F24", "F25", "F27", "F28"} <= ids
