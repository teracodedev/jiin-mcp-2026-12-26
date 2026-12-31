"""入出金検索のカーソルページネーション。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.services import cemetery_service, transaction_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "pages")


def test_transaction_cursor_does_not_rescan_from_start(settings: Settings) -> None:
    first = transaction_service.search_transactions(
        settings, date_from="2025-01-01", date_to="2026-12-31", limit=1
    )
    assert first["has_more"] is True
    assert first["next_cursor"]
    second = transaction_service.search_transactions(
        settings,
        date_from="2025-01-01",
        date_to="2026-12-31",
        limit=1,
        cursor=first["next_cursor"],
    )
    first_id = first["transactions"][0]["transaction_id"]
    second_id = second["transactions"][0]["transaction_id"]
    assert second_id > first_id


def test_cemetery_search_requires_condition(settings: Settings) -> None:
    from jiin_mcp.errors import AppError

    with pytest.raises(AppError) as exc:
        cemetery_service.search_cemetery_plots(settings)
    assert exc.value.error_code == "SEARCH_CONDITION_REQUIRED"
