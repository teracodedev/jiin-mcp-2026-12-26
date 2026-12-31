"""架空データによる墓地管理費テスト。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.services import cemetery_fee_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "cfees")


def test_household_level_status_without_plot_allocation(settings: Settings) -> None:
    result = cemetery_fee_service.get_cemetery_fee_status(
        settings, household_id=1, fiscal_year=2026, as_of_date="2026-12-31"
    )
    record = result["records"][0]
    assert record["plot_count"] == 2
    assert record["allocation_level"] == "household"
    assert record["payment_status"] == "unknown"
    assert record["paid_amount"] is None
    assert record["outstanding_amount"] is None


def test_summary_separates_plots_and_households(settings: Settings) -> None:
    summary = cemetery_fee_service.get_cemetery_fee_summary(settings, fiscal_year=2026)
    assert summary["registered_plot_count"] == 3
    assert summary["fee_target_household_count"] == 2
    assert summary["expected_total"] is None
    assert summary["paid_total"] is None
    assert summary["collection_rate"] is None
