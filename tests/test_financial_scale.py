"""架空の大量データで集計が件数上限に依存しないことを確認する。"""

from __future__ import annotations

import time

import pytest
from access_support import BASE_SCHEMA, prepare_access_db

from jiin_mcp.services import financial_statistics_service, statistics_service, transaction_service


def _statements(households: int, transactions: int) -> list[str]:
    statements = [
        *BASE_SCHEMA,
        "CREATE TABLE [MTB010_入出金名] ([入出金名ID] INTEGER, [入出金名] TEXT(18), "
        "[説明] TEXT(50), [表示順] INTEGER)",
        "CREATE TABLE [UTB005_入出金] ([入出金ID] INTEGER, [台帳ID] INTEGER, [行番号] INTEGER, "
        "[入出金名ID] INTEGER, [日付] DATETIME, [入出金記号] TEXT(12), [入金額] CURRENCY, "
        "[出金額] CURRENCY, [備考] TEXT(76), [会計連動FLG] INTEGER, [入金予定額] CURRENCY, "
        "[入出金計] CURRENCY, [CTLID] INTEGER, [N1] INTEGER, [N2] INTEGER)",
        "INSERT INTO [MTB010_入出金名] VALUES (1, '護寺会費', NULL, 1)",
    ]
    for index in range(1, households + 1):
        statements.append(
            "INSERT INTO [UTB001_戸主] ([台帳ID],[氏名],[台帳区分]) "
            f"VALUES ({index}, '架空{index}', 1)"
        )
    for index in range(1, transactions + 1):
        household = ((index - 1) % households) + 1
        statements.append(
            "INSERT INTO [UTB005_入出金] ([入出金ID],[台帳ID],[入出金名ID],[日付],[入金額]) "
            f"VALUES ({index}, {household}, 1, #2026-07-15#, 1000)"
        )
    return statements


@pytest.mark.parametrize(("households", "transactions"), [(100, 1000)])
def test_scale_aggregation_is_not_page_limited(
    tmp_path_factory: pytest.TempPathFactory, households: int, transactions: int
) -> None:
    settings = prepare_access_db(
        tmp_path_factory,
        f"scale{households}",
        _statements(households, transactions),
        finance_enabled=True,
        transaction_details_enabled=True,
        membership_fees_enabled=True,
        statistics_enabled=True,
        fiscal_year_start_month=4,
        membership_fee_category_ids=(1,),
        search_max_limit=50,
    )
    started = time.perf_counter()
    people = statistics_service.get_member_statistics(settings, metric="household_count")
    stats = financial_statistics_service.get_financial_statistics(
        settings, year_from=2026, year_to=2026, period_type="calendar_year"
    )
    page = transaction_service.search_transactions(
        settings, date_from="2026-01-01", date_to="2026-12-31", limit=50
    )
    elapsed = time.perf_counter() - started
    assert people["data"]["household_count"] == households
    assert stats["income_total"] == transactions * 1000
    assert page["returned_count"] == 50
    assert page["matched_summary"]["record_count"] == transactions
    assert elapsed < 60
