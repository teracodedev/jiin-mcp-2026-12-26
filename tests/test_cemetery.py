"""架空データによる墓地検索テスト。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.services import cemetery_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "cemetery")


def test_search_by_household(settings: Settings) -> None:
    result = cemetery_service.search_cemetery_plots(settings, household_id=1)
    assert result["returned_count"] == 2
    assert all(item["plot_number"] is None for item in result["plots"])
    assert all("墓地備考" not in item for item in result["plots"])


def test_get_plot_does_not_invent_units(settings: Settings) -> None:
    plot = cemetery_service.get_cemetery_plot(settings, 10)
    assert plot["cemetery_id"] == 10
    assert plot["area_unit"] is None
    assert plot["dimension_unit"] is None
    assert plot["usage_status"] is None
