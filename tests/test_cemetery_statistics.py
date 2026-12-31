"""墓地統計のテスト。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.services import statistics_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "cstats")


def test_plot_and_household_counts(settings: Settings) -> None:
    plots = statistics_service.get_cemetery_statistics(settings, metric="plot_count")
    multi = statistics_service.get_cemetery_statistics(settings, metric="multi_plot_households")
    unused = statistics_service.get_cemetery_statistics(settings, metric="unused_plot_count")
    area = statistics_service.get_cemetery_statistics(settings, metric="area_total")
    assert plots["data"]["plot_count"] == 3
    assert multi["data"]["multi_plot_households"] == 1
    assert unused["data"]["unused_plot_count"] is None
    assert area["data"]["area_total"] is None
