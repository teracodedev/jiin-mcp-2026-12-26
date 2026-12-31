"""金銭・統計の権限制御。"""

import asyncio

import pytest
from fastmcp import Client

from jiin_mcp.config import Settings
from jiin_mcp.errors import AppError
from jiin_mcp.server import create_server
from jiin_mcp.services import membership_fee_service, statistics_service, transaction_service
from jiin_mcp.tools import cemetery, membership_fees, statistics, transactions


def test_finance_disabled_by_default() -> None:
    settings = Settings()
    assert settings.finance_enabled is False
    assert settings.transaction_details_enabled is False
    assert settings.membership_fees_enabled is False
    assert settings.cemetery_enabled is False
    assert settings.cemetery_fees_enabled is False
    assert settings.statistics_enabled is False
    assert settings.individual_payment_status_enabled is False
    assert settings.unpaid_details_enabled is False


def test_tools_reject_when_disabled() -> None:
    result = transactions.list_transaction_categories()
    assert result["status"] == "error"
    assert result["error_code"] == "FINANCE_DISABLED"
    result = membership_fees.get_membership_fee_status("1")
    assert result["error_code"] == "MEMBERSHIP_FEES_DISABLED"
    result = cemetery.search_cemetery_plots(household_id="1")
    assert result["error_code"] == "CEMETERY_DISABLED"
    result = statistics.get_member_statistics("household_count")
    assert result["error_code"] == "STATISTICS_DISABLED"


def test_statistics_alone_cannot_read_payments() -> None:
    settings = Settings(statistics_enabled=True, finance_enabled=False)
    with pytest.raises(AppError):
        statistics_service.get_member_statistics(settings, metric="household_count")
    try:
        membership_fee_service.get_membership_fee_status(settings, household_id=1)
        raise AssertionError("payment details should be denied")
    except AppError as exc:
        assert exc.error_code in {"MEMBERSHIP_FEES_DISABLED", "PAYMENT_DETAILS_DISABLED"}
    try:
        transaction_service.search_transactions(settings, date_from="2026-01-01")
        raise AssertionError("transactions should be denied")
    except AppError as exc:
        assert exc.error_code == "FINANCE_DISABLED"


def test_new_tools_are_registered_and_read_only() -> None:
    async def run() -> None:
        async with Client(create_server()) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            for name in (
                "list_transaction_categories",
                "search_transactions",
                "get_household_transactions",
                "get_membership_fee_status",
                "search_membership_fee_status",
                "get_membership_fee_summary",
                "search_cemetery_plots",
                "get_cemetery_plot",
                "get_cemetery_fee_status",
                "get_cemetery_fee_summary",
                "get_member_statistics",
                "get_deceased_statistics",
                "get_cemetery_statistics",
                "get_financial_statistics",
            ):
                assert name in tools
                assert tools[name].annotations is not None
                assert tools[name].annotations.read_only_hint is True
            assert len(tools) == 34

    asyncio.run(run())
