"""架空データによる入出金検索テスト。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.errors import AppError
from jiin_mcp.services import transaction_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "tx")


def test_list_categories_hides_description(settings: Settings) -> None:
    result = transaction_service.list_transaction_categories(settings)
    names = [item["category_name"] for item in result["categories"]]
    assert "護寺会費" in names
    assert all("説明" not in item for item in result["categories"])
    membership = next(item for item in result["categories"] if item["category_id"] == 1)
    assert membership["membership_fee"] is True


def test_search_requires_condition(settings: Settings) -> None:
    with pytest.raises(AppError) as exc:
        transaction_service.search_transactions(settings)
    assert exc.value.error_code == "SEARCH_CONDITION_REQUIRED"


def test_search_and_household_totals(settings: Settings) -> None:
    result = transaction_service.search_transactions(
        settings, household_id=1, date_from="2026-01-01", date_to="2026-12-31"
    )
    assert result["returned_count"] == 1
    assert result["transactions"][0]["amount"] == 10000
    assert "備考" not in result["transactions"][0]
    household = transaction_service.get_household_transactions(
        settings, household_id=1, date_from="2025-01-01", date_to="2026-12-31", limit=1
    )
    assert household["returned_count"] == 1
    assert household["income_total"] == 20000
    assert household["has_more"] is True
    assert household["page_is_not_full_total"] is True


def test_household_pagination_keeps_full_totals(settings: Settings) -> None:
    first = transaction_service.get_household_transactions(
        settings, household_id=1, date_from="2025-01-01", date_to="2026-12-31", limit=1
    )
    second = transaction_service.get_household_transactions(
        settings,
        household_id=1,
        date_from="2025-01-01",
        date_to="2026-12-31",
        limit=1,
        cursor=first["next_cursor"],
    )
    assert first["income_total"] == 20000
    assert second["income_total"] == 20000
    assert first["transactions"][0]["transaction_id"] != second["transactions"][0]["transaction_id"]
    assert second["has_more"] is False


def test_payment_year_is_unsupported(settings: Settings) -> None:
    with pytest.raises(AppError) as exc:
        transaction_service.search_transactions(settings, payment_year=2026, household_id=1)
    assert exc.value.error_code == "UNSUPPORTED_FIELD"
