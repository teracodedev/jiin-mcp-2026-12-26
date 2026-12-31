"""墓地管理費。区画への充当が確認できない入金は世帯単位で返す。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_cemetery_mapping, verify_finance_mapping
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import cemetery_repository, transaction_repository
from jiin_mcp.repositories.statistics_repository import cemetery_overview, financial_series
from jiin_mcp.services.payment_calculator import assess_payment, collection_rate
from jiin_mcp.services.validation import (
    normalize_limit,
    optional_date,
    optional_int_id,
    optional_text,
    parse_cursor_id,
    require_cemetery_fees,
    require_individual_payment,
    require_statistics,
    require_unpaid_details,
)
from jiin_mcp.utils.dates import today_in_timezone
from jiin_mcp.utils.fiscal_year import fiscal_year_range
from jiin_mcp.utils.money import json_amount, json_ratio, to_decimal


def get_cemetery_fee_status(
    settings: Settings,
    *,
    fiscal_year: int | None = None,
    household_id: str | int | None = None,
    cemetery_id: str | int | None = None,
    payment_status: str | None = None,
    as_of_date: str | None = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> dict[str, Any]:
    require_cemetery_fees(settings)
    require_individual_payment(settings)
    household_v = optional_int_id(household_id, "household_id")
    cemetery_v = optional_int_id(cemetery_id, "cemetery_id")
    status_filter = optional_text(payment_status, "payment_status")
    if status_filter in {"unpaid", "partial"}:
        require_unpaid_details(settings)
    as_of = optional_date(as_of_date) or today_in_timezone(settings.timezone)
    start = end = None
    if fiscal_year is not None:
        start, end = fiscal_year_range(fiscal_year, settings.fiscal_year_start_month)
    limit_n = normalize_limit(settings, limit)
    after_id = parse_cursor_id(cursor)
    _ready(settings)
    try:
        if cemetery_v is not None:
            plot = cemetery_repository.get_plot(settings, cemetery_v)
            if plot is None:
                raise app_error("CEMETERY_NOT_FOUND")
            household_v = int(plot["household_id"]) if plot.get("household_id") else household_v
        if household_v is not None:
            item = _household_fee_status(
                settings,
                household_id=household_v,
                cemetery_id=cemetery_v,
                fiscal_year=fiscal_year,
                start=start,
                end=end,
                as_of=as_of if isinstance(as_of, date) else None,
            )
            records = [item] if not status_filter or item["payment_status"] == status_filter else []
            return {
                "returned_count": len(records),
                "limit": limit_n,
                "has_more": False,
                "next_cursor": None,
                "records": records,
                "note": "同一の入金を複数区画へ重複計上していません。",
            }
        household_ids = cemetery_repository.household_ids_with_plots(
            settings, after_id=after_id, limit=limit_n + 1
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    has_more = len(household_ids) > limit_n
    page_ids = household_ids[:limit_n]
    records = []
    try:
        for hid in page_ids:
            item = _household_fee_status(
                settings,
                household_id=hid,
                cemetery_id=None,
                fiscal_year=fiscal_year,
                start=start,
                end=end,
                as_of=as_of if isinstance(as_of, date) else None,
            )
            if status_filter and item["payment_status"] != status_filter:
                continue
            records.append(item)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    return {
        "returned_count": len(records),
        "limit": limit_n,
        "has_more": has_more,
        "next_cursor": str(page_ids[-1]) if has_more and page_ids else None,
        "records": records,
        "note": "同一の入金を複数区画へ重複計上していません。区画への充当は判定していません。",
    }


def _household_fee_status(
    settings: Settings,
    *,
    household_id: int,
    cemetery_id: int | None,
    fiscal_year: int | None,
    start: date | None,
    end: date | None,
    as_of: date | None,
) -> dict[str, Any]:
    plots = cemetery_repository.plots_for_household(settings, household_id)
    categories = settings.cemetery_fee_category_ids
    paid: dict[str, Any] = {
        "paid_amount": None,
        "payment_count": 0,
        "last_payment_date": None,
        "paid_decimal": None,
    }
    if categories and settings.finance_enabled:
        paid = transaction_repository.paid_by_household(
            settings,
            household_id=household_id,
            category_ids=categories,
            date_from=start,
            date_to=end,
        )
    fees = [plot.get("management_fee") for plot in plots]
    known_fees = [to_decimal(value) for value in fees if value is not None]
    expected = sum(known_fees) if known_fees and len(known_fees) == len(fees) else None
    paid_for_assess = (
        paid.get("paid_decimal") if paid.get("payment_count") else (0 if categories else None)
    )
    assessment = assess_payment(
        eligible=bool(plots) if plots else False,
        expected_amount=expected,
        paid_amount=paid_for_assess if paid_for_assess is not None else 0,
        payment_count=int(paid.get("payment_count") or 0),
        exempt=None,
        as_of=as_of,
        obligation_confirmed=False,
        payment_year_confirmed=False,
    )
    paid_amount = json_amount(assessment.paid_amount) if categories else None
    reason = (
        "入出金記録に墓地IDがないため、区画ごとの充当は判定できません。"
        "現在の管理費設定額を過去年度の請求額としては使いません。"
    )
    if not categories:
        reason += " 墓地管理費の費目が未設定のため、入金額は集計していません。"
        paid_amount = None
    return {
        "fiscal_year": fiscal_year,
        "household_id": str(household_id),
        "cemetery_id": cemetery_id,
        "plot_count": len(plots),
        "management_fee_setting": json_amount(expected) if expected is not None else None,
        "expected_amount": None,
        "paid_amount": paid_amount,
        "outstanding_amount": None,
        "overpaid_amount": None,
        "last_payment_date": paid.get("last_payment_date") if categories else None,
        "payment_status": assessment.payment_status if categories else "unknown",
        "assessment_basis": assessment.assessment_basis,
        "reason": reason,
        "allocation_level": "household",
        "currency": "JPY",
        "as_of_date": as_of.isoformat() if as_of is not None else None,
        "data_completeness": "unknown",
        "category_configured": bool(categories),
    }


def get_cemetery_fee_summary(
    settings: Settings,
    *,
    fiscal_year: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    location_id: int | None = None,
    group_by: str | None = None,
    basis: str | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    require_cemetery_fees(settings)
    require_statistics(settings)
    basis_v = (basis or "transaction_date").strip()
    if basis_v == "payment_year":
        raise app_error(
            "UNSUPPORTED_FIELD",
            "納付対象年度基準の集計は、対象年度カラムが確認できないため利用できません。",
        )
    start = end = None
    if fiscal_year is not None:
        start, end = fiscal_year_range(fiscal_year, settings.fiscal_year_start_month)
    _ready(settings)
    try:
        overview = cemetery_overview(settings)
        paid_total = None
        series: list[dict[str, Any]] = []
        if settings.cemetery_fee_category_ids and settings.finance_enabled:
            series = financial_series(
                settings,
                date_from=start,
                date_to=end,
                category_ids=settings.cemetery_fee_category_ids,
                transaction_type="income",
                group_by="year",
                start_month=settings.fiscal_year_start_month,
            )
            paid_total = sum(int(row.get("income_total") or 0) for row in series)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    return {
        "fiscal_year": fiscal_year,
        "year_from": year_from,
        "year_to": year_to,
        "location_id": location_id,
        "group_by": group_by,
        "basis": "transaction_date",
        "registered_plot_count": overview["plot_count"],
        "fee_target_plot_count": None,
        "fee_target_household_count": overview["household_count"],
        "expected_total": None,
        "current_fee_setting_total": overview["fee_total_known"],
        "paid_total": paid_total,
        "outstanding_total": None,
        "overpaid_total": None,
        "paid_households": None,
        "partial_households": None,
        "unpaid_households": None,
        "unknown_households": overview["household_count"],
        "collection_rate": json_ratio(collection_rate(paid_total, None)),
        "year_over_year_difference": None,
        "year_over_year_ratio": None,
        "currency": "JPY",
        "series": series,
        "data_completeness": "partial",
        "as_of_date": (
            optional_date(as_of_date) or today_in_timezone(settings.timezone)
        ).isoformat(),
        "note": (
            "区画数と世帯数は区別しています。現在の管理費設定総額と実際の入金総額は別項目です。"
            "過去年度の請求額が不明なため、現在額を過去へ遡って適用していません。"
            "墓地管理費の費目が未設定の場合、入金集計は行いません。"
        ),
        "fee_unknown_plot_count": overview["fee_unknown_count"],
        "category_configured": bool(settings.cemetery_fee_category_ids),
    }


def _ready(settings: Settings) -> None:
    try:
        verify_cemetery_mapping(settings)
        if settings.finance_enabled:
            verify_finance_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None
