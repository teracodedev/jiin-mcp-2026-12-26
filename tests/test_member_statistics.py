"""門徒統計のテスト。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.services import statistics_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "mstats")


def test_household_and_people_are_distinct(settings: Settings) -> None:
    households = statistics_service.get_member_statistics(settings, metric="household_count")
    people = statistics_service.get_member_statistics(settings, metric="registered_people")
    members = statistics_service.get_member_statistics(settings, metric="member_household_count")
    left = statistics_service.get_member_statistics(settings, metric="left_households")
    assert households["data"]["household_count"] == 3
    assert members["data"]["member_household_count"] == 2
    assert left["data"]["left_households"] == 1
    assert people["data"]["registered_people"] >= people["data"]["household_count"]
    assert "氏名" not in str(households)
