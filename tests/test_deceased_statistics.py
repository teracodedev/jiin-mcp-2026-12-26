"""過去帳統計のテスト。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.services import statistics_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "dstats")


def test_unknown_age_is_not_zero(settings: Settings) -> None:
    avg = statistics_service.get_deceased_statistics(settings, metric="average_age")
    years = statistics_service.get_deceased_statistics(
        settings, metric="deaths_by_year", year_from=2016, year_to=2018
    )
    assert avg["data"]["unknown_age_count"] >= 1
    assert avg["data"]["average_age_at_death"] == 80
    counts = {item["year"]: item["count"] for item in years["data"]["series"]}
    assert counts[2016] == 1
    assert counts[2018] == 1
