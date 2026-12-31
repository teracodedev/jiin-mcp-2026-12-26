"""入出金の統計。宗教法人全体の決算とは区別する。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_finance_mapping
from jiin_mcp.errors import app_error, from_database_error
from jiin_mcp.repositories.statistics_repository import financial_series
from jiin_mcp.services.validation import optional_text, require_financial_statistics
from jiin_mcp.utils.dates import today_in_timezone
from jiin_mcp.utils.fiscal_year import calendar_year_range, fiscal_year_range, moving_average
from jiin_mcp.utils.money import (
    json_amount,
    json_ratio,
    year_over_year_difference,
    year_over_year_ratio,
)


def get_financial_statistics(
    settings: Settings,
    *,
    year_from: int | None = None,
    year_to: int | None = None,
    period_type: str | None = None,
    category_ids: list[int] | None = None,
    transaction_type: str | None = None,
    group_by: str | None = None,
    basis: str | None = None,
) -> dict[str, Any]:
    require_financial_statistics(settings)
    period = (period_type or "calendar_year").strip()
    if period not in {"calendar_year", "fiscal_year", "month"}:
        raise app_error("INVALID_SEARCH_CONDITION", "period_type が不正です。")
    basis_v = (basis or "transaction_date").strip()
    if basis_v not in {"transaction_date", "payment_year"}:
        raise app_error("INVALID_SEARCH_CONDITION", "basis が不正です。")
    if basis_v == "payment_year":
        raise app_error(
            "UNSUPPORTED_FIELD",
            "納付対象年度基準の集計は、対象年度カラムが確認できないため利用できません。",
        )
    group = (group_by or ("month" if period == "month" else "year")).strip()
    if group not in {"year", "fiscal_year", "month", "category"}:
        raise app_error("INVALID_SEARCH_CONDITION", "group_by が不正です。")
    if year_from is None or year_to is None:
        raise app_error("INVALID_YEAR", "year_from と year_to を指定してください。")
    if year_from > year_to:
        raise app_error("INVALID_DATE_RANGE")
    if year_to - year_from + 1 > settings.statistics_max_years:
        raise app_error("INVALID_DATE_RANGE", "統計の対象年数が上限を超えています。")
    ids = _category_ids(category_ids)
    tx_type = optional_text(transaction_type, "transaction_type")
    if tx_type in {"入金", "income"}:
        tx_type = "income"
    elif tx_type in {"出金", "expense"}:
        tx_type = "expense"
    elif tx_type in {None, "both", "両方"}:
        tx_type = None
    else:
        raise app_error("INVALID_SEARCH_CONDITION", "transaction_type が不正です。")

    start: date
    end: date
    start_month = None
    if period == "fiscal_year" or group == "fiscal_year":
        start, _ = fiscal_year_range(year_from, settings.fiscal_year_start_month)
        _, end = fiscal_year_range(year_to, settings.fiscal_year_start_month)
        start_month = settings.fiscal_year_start_month
        group = "fiscal_year" if group == "year" else group
    else:
        start, _ = calendar_year_range(year_from)
        _, end = calendar_year_range(year_to)

    try:
        verify_finance_mapping(settings)
        series = financial_series(
            settings,
            date_from=start,
            date_to=end,
            category_ids=ids,
            transaction_type=tx_type,
            group_by=group,
            start_month=start_month,
        )
        membership = None
        cemetery = None
        if settings.membership_fee_category_ids:
            membership = financial_series(
                settings,
                date_from=start,
                date_to=end,
                category_ids=settings.membership_fee_category_ids,
                transaction_type="income",
                group_by=group if group != "category" else "year",
                start_month=start_month,
            )
        if settings.cemetery_fee_category_ids:
            cemetery = financial_series(
                settings,
                date_from=start,
                date_to=end,
                category_ids=settings.cemetery_fee_category_ids,
                transaction_type="income",
                group_by=group if group != "category" else "year",
                start_month=start_month,
            )
    except DatabaseError as exc:
        raise from_database_error(exc) from None

    income_total = _sum_known(series, "income_total")
    expense_total = _sum_known(series, "expense_total")
    series = _with_yoy(series, group)
    amounts = [row.get("income_total") for row in series]
    averages = moving_average(amounts, 3) if len(amounts) >= 3 else [None] * len(amounts)
    for index, row in enumerate(series):
        row["moving_average_3"] = averages[index]
        share_base = income_total if income_total else None
        row["income_share"] = (
            json_ratio(year_over_year_ratio(row.get("income_total"), share_base))
            if share_base and row.get("income_total") is not None
            else None
        )
    return {
        "metric": "financial_statistics",
        "period_type": period,
        "basis": "transaction_date",
        "group_by": group,
        "year_from": year_from,
        "year_to": year_to,
        "currency": "JPY",
        "income_total": income_total,
        "expense_total": expense_total,
        "net_amount": (
            None if income_total is None or expense_total is None else income_total - expense_total
        ),
        "membership_fee_income": _sum_income(membership),
        "cemetery_fee_income": _sum_income(cemetery),
        "membership_and_cemetery_income": _combined(membership, cemetery),
        "series": series,
        "membership_series": membership,
        "cemetery_series": cemetery,
        "data_completeness": "complete",
        "retrieved_on": today_in_timezone(settings.timezone).isoformat(),
        "note": (
            "寺院管理ソフトに登録された入出金の集計です。"
            "宗教法人全体の正式な収支決算を意味しません。"
            "入金日基準であり、納付対象年度基準ではありません。"
        ),
        "category_ids": list(ids) if ids else None,
        "membership_fee_configured": bool(settings.membership_fee_category_ids),
        "cemetery_fee_configured": bool(settings.cemetery_fee_category_ids),
    }


def _category_ids(values: list[int] | None) -> tuple[int, ...] | None:
    if not values:
        return None
    ids: list[int] = []
    for value in values:
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise app_error("INVALID_SEARCH_CONDITION", "category_ids が不正です。")
        if value not in ids:
            ids.append(value)
    if len(ids) > 20:
        raise app_error("INVALID_SEARCH_CONDITION", "費目IDが多すぎます。")
    return tuple(ids)


def _sum_known(series: list[dict[str, Any]], key: str) -> int | None:
    total = 0
    seen = False
    unknown = False
    for row in series:
        value = row.get(key)
        if value is None:
            unknown = True
            continue
        seen = True
        total += int(value)
    if unknown:
        return None
    return total if seen or series == [] else None


def _sum_income(series: list[dict[str, Any]] | None) -> int | None:
    if series is None:
        return None
    return _sum_known(series, "income_total")


def _combined(left: list[dict[str, Any]] | None, right: list[dict[str, Any]] | None) -> int | None:
    if left is None and right is None:
        return None
    return (_sum_income(left) or 0) + (_sum_income(right) or 0)


def _with_yoy(series: list[dict[str, Any]], group: str) -> list[dict[str, Any]]:
    ordered = sorted(
        series,
        key=lambda row: (
            row.get("year") or row.get("fiscal_year") or 0,
            row.get("month") or 0,
            row.get("category_id") or 0,
        ),
    )
    if group == "category":
        for row in ordered:
            row["year_over_year_difference"] = None
            row["year_over_year_ratio"] = None
        return ordered
    previous = None
    for row in ordered:
        current = row.get("income_total")
        row["year_over_year_difference"] = json_amount(
            year_over_year_difference(current, previous)
            if previous is not None and current is not None
            else None
        )
        row["year_over_year_ratio"] = json_ratio(
            year_over_year_ratio(current, previous)
            if previous is not None and current is not None
            else None
        )
        previous = current
    return ordered
