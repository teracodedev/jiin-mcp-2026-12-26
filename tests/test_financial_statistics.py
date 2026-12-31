"""財務統計のテスト。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.services import financial_statistics_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "fstats")


def test_calendar_year_income(settings: Settings) -> None:
    result = financial_statistics_service.get_financial_statistics(
        settings, year_from=2025, year_to=2026, period_type="calendar_year", group_by="year"
    )
    series = {item["year"]: item["income_total"] for item in result["series"]}
    assert series[2025] == 10000
    assert series[2026] == 15000
    assert result["membership_fee_income"] == 20000
    assert "寺院管理ソフト" in result["note"]
    assert result["series"][1]["year_over_year_ratio"] == 150.0
