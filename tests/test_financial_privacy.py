"""金銭情報の権限分離とエラー応答の最小化。"""

from jiin_mcp.config import Settings
from jiin_mcp.errors import AppError
from jiin_mcp.services import financial_statistics_service, membership_fee_service
from jiin_mcp.tools import membership_fees, statistics, transactions


def test_statistics_only_cannot_read_financial_statistics() -> None:
    settings = Settings(statistics_enabled=True, finance_enabled=False)
    try:
        financial_statistics_service.get_financial_statistics(
            settings, year_from=2025, year_to=2026
        )
        raise AssertionError("financial statistics should be denied")
    except AppError as exc:
        assert exc.error_code == "FINANCE_DISABLED"


def test_member_statistics_tool_does_not_return_names() -> None:
    result = statistics.get_member_statistics("household_count")
    assert result["status"] == "error"
    dumped = str(result)
    assert "山田" not in dumped
    assert "JIIN_DB_PATH" not in dumped


def test_disabled_finance_errors_hide_amounts() -> None:
    result = transactions.search_transactions(date_from="2026-01-01")
    assert result["status"] == "error"
    dumped = str(result)
    assert "10000" not in dumped
    assert ".mdb" not in dumped
    membership = membership_fees.get_membership_fee_status("1")
    assert "円" not in str(membership)


def test_individual_payment_requires_flag() -> None:
    settings = Settings(membership_fees_enabled=True, membership_fee_category_ids=(1,))
    try:
        membership_fee_service.get_membership_fee_status(settings, household_id=1)
        raise AssertionError("individual payment should be denied")
    except AppError as exc:
        assert exc.error_code == "PAYMENT_DETAILS_DISABLED"
